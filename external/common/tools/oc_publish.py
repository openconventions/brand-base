"""Releases a repository whose dist/ is a release (spec/releases.md), such as a brand or a design system.

Python standard library, git and, only for --publish, the GitHub CLI gh. It lies next to oc_release.py
and oc_tools.py, which it imports.

Command line:
    python3 oc_publish.py <repository> [--dry-run | --publish] [--gate <command>] [--title <title>]

VERSION names the version, the tag is v<VERSION>, the notes are the version's section of CHANGELOG.md.
It checks that the working tree is clean and dist/ is that version, runs the check gate, writes the
notes and a ZIP of dist/ into release/ and creates the signed tag. It pushes nothing. --dry-run also
creates no tag. --publish then pushes the tag and creates the GitHub release; run again after a broken
run, it does only what is missing and never replaces a published file. The exit code is 0, 1 when
something stands against the release, or 2 for a wrong command line.
"""

import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # __pycache__ would be a stray file of the release this tool lies in

from oc_release import MANIFEST, deterministic_zip, verify
from oc_tools import ArgumentParser, UsageError, changelog_section, is_version, read_json, utf8_output, write_text

FOLDER = "release"  # where the notes and the ZIP go; it ignores itself in Git
TOKENS = ("GH_TOKEN", "GITHUB_TOKEN")  # the gate runs without them


class Refused(Exception):
    """Why there is no release: the message says what to do."""


def script(tool, title):
    """scripts/release of a repository, as init of a base writes it: this tool at its vendored path, with
    the title of the release."""
    return (
        "#!/bin/sh\n"
        "# Releases the version in VERSION: checks, the notes from CHANGELOG.md, a ZIP of dist/ and the signed\n"
        "# tag. --dry-run creates no tag; only --publish pushes the tag and creates the GitHub release.\n"
        "# Another check gate than scripts/check: add --gate '<command>'.\n"
        'cd "$(dirname "$0")/.." || exit 1\n'
        f'exec python3 -B {shlex.quote(tool)} . --title {shlex.quote(title)} "$@"\n')


def notes_of(changelog, version):
    """The release notes: the section of version without its heading and without the links of the
    versions at the end of the file; None without a section or an empty one."""
    section = changelog_section(changelog, version)
    if section is None:
        return None
    section = re.sub(r"\A[ \t]*[-–—·]?[ \t]*\(?\d{4}-\d\d-\d\d[^\n]*", "", section)  # the date of the heading
    section = re.sub(r"^\[(Unreleased|\d+\.\d+\.\d+[^\]\n]*)\]:[^\n]*\n?", "", section, flags=re.M)
    return section.strip() or None


class Repository:
    def __init__(self, root):
        self.root = Path(root).resolve()

    def ask(self, *command):
        """The finished command, whatever its exit code."""
        try:
            return subprocess.run(command, cwd=self.root, capture_output=True, text=True, encoding="utf-8",
                                  stdin=None if command[:2] == ("git", "tag") else subprocess.DEVNULL)
        except OSError as error:
            raise Refused(f"{command[0]} cannot run: {error.strerror or error}") from None

    def run(self, *command, hint=""):
        done = self.ask(*command)
        if done.returncode:
            reason = (done.stderr.strip() or done.stdout.strip()).splitlines()
            raise Refused(f"{' '.join(command[:3])} failed: {' '.join(reason[-3:])}" + (f"\n  hint: {hint}" if hint else ""))
        return done.stdout.strip()

    def require_clean(self, when=""):
        if self.run("git", "status", "--porcelain"):
            raise Refused(f"the working tree has uncommitted changes{when}; commit them first")


def check_gate(repo, command):
    command = shlex.split(command) if command else ["scripts/check"]
    if command == ["scripts/check"] and not (repo.root / "scripts/check").is_file():
        raise Refused("there is no scripts/check; name the check gate with --gate '<command>'")
    print(f"release: running {shlex.join(command)}", flush=True)
    environment = {key: value for key, value in os.environ.items() if key not in TOKENS}
    try:
        code = subprocess.run(command, cwd=repo.root, env=environment).returncode
    except OSError as error:
        raise Refused(f"the check gate cannot run: {error}") from None
    if code:
        raise Refused(f"the check gate failed with exit code {code}")
    repo.require_clean(" after the check gate")


def tag_state(repo, tag, publishing):
    """(whether the tag marks HEAD here already, whether origin has it); refuses a tag that cannot become or
    stay the one of this release. Without --publish, an origin that cannot be asked is only named."""
    kind = repo.ask("git", "cat-file", "-t", f"refs/tags/{tag}")
    asked = repo.ask("git", "ls-remote", "origin", f"refs/tags/{tag}")
    if asked.returncode:
        if publishing:
            raise Refused(f"origin cannot be asked for its tags: {asked.stderr.strip()}")
        print(f"release: origin cannot be asked whether it has {tag} already")
    remote = asked.stdout.split()
    if kind.returncode:
        if remote:
            raise Refused(f"origin has the tag {tag}, this checkout does not: run git fetch origin tag {tag}, then this "
                          "again; for a new release raise VERSION")
        return False, False
    own = f"if it was never pushed, delete it with git tag -d {tag}"
    if kind.stdout.strip() != "tag":
        raise Refused(f"{tag} is no annotated tag; " + (f"in a shallow checkout run git fetch --force origin "
                      f"refs/tags/{tag}:refs/tags/{tag}" if remote else own))
    if remote and remote[0] != repo.run("git", "rev-parse", f"refs/tags/{tag}"):
        raise Refused(f"origin has another tag {tag}, and a published tag never moves: delete yours with git tag -d {tag}, "
                      f"run git fetch origin tag {tag}, and raise VERSION if that marks another commit")
    if repo.run("git", "rev-parse", f"refs/tags/{tag}^{{commit}}") != repo.run("git", "rev-parse", "HEAD"):
        raise Refused(f"{tag} marks another commit than HEAD: check that commit out, or "
                      + ("raise VERSION" if remote else own))
    return True, bool(remote)


def github_repository(repo):
    """HOST/OWNER/REPO of origin, where the tag goes: gh alone prefers a remote called upstream or github. The
    host of an SSH address may be an alias of the SSH configuration, which ssh -G resolves."""
    url = repo.run("git", "remote", "get-url", "origin")
    match = (re.fullmatch(r"(https?|ssh)://(?:[^@/]*@)?([^:/]+)(?::\d+)?/([^/]+/[^/]+?)(?:\.git)?/?", url)
             or re.fullmatch(r"()(?:[^@/:]+@)?([^:/]+):/?([^/:]+/[^/:]+?)(?:\.git)?/?", url))
    host = match[2] if match else ""
    if match and not match[1].startswith("http") and shutil.which("ssh"):
        found = re.search(r"^hostname (\S+)$", repo.ask("ssh", "-G", "--", host).stdout, re.M)
        host = found[1] if found else host
    if "." not in host:
        raise Refused("the address of the remote origin names no repository on GitHub (git remote get-url origin): correct "
                      "it, or push the tag and upload the files by hand")
    return f"{'github.com' if host == 'ssh.github.com' else host}/{match[3]}"


def check_remote(repo, tag):
    """Refuses to publish what is not on the main branch of origin, or for another pushed tag."""
    pushed = os.environ.get("GITHUB_REF_NAME") if os.environ.get("GITHUB_REF_TYPE") == "tag" else None
    if pushed and pushed != tag:
        raise Refused(f"the pushed tag {pushed} is not {tag}, the version in VERSION")
    head = re.search(r"^ref: refs/heads/(\S+)\s+HEAD$", repo.run("git", "ls-remote", "--symref", "origin", "HEAD"), re.M)
    branch = head[1] if head else "main"
    repo.run("git", "fetch", "--quiet", "origin", branch)
    if repo.ask("git", "merge-base", "--is-ancestor", "HEAD", "FETCH_HEAD").returncode:
        raise Refused(f"HEAD is not on {branch} of origin: push or merge it first (a checkout in CI needs the full history)")


def github_release(repo, tag, github):
    """The GitHub release of the tag, or None; also proves that gh may ask, before anything is pushed."""
    found = repo.ask("gh", "release", "view", tag, "--json", "assets,isDraft", "--repo", github)
    if found.returncode == 0:
        return json.loads(found.stdout)
    if "release not found" not in found.stderr:
        raise Refused(f"gh release view failed: {found.stderr.strip()}")
    return None


def publish(repo, tag, title, archive, notes, github, pushed, release):
    """Pushes the tag and creates the GitHub release, each only where it is missing."""
    if not pushed:
        repo.run("git", "push", "origin", f"refs/tags/{tag}")
    if release is None:
        prerelease = ["--prerelease"] if "-" in tag else []
        repo.run("gh", "release", "create", tag, str(archive), "--verify-tag", "--title", title,
                 "--notes-file", str(notes), *prerelease, "--repo", github)
        return
    asset = next((item for item in release["assets"] if item["name"] == archive.name), None)
    if asset is None:
        repo.run("gh", "release", "upload", tag, str(archive), "--repo", github)
    elif asset.get("digest") != f"sha256:{hashlib.sha256(archive.read_bytes()).hexdigest()}":
        raise Refused(f"the release {tag} has another {archive.name}, or one without a hash; a published file is "
                      "never replaced: compare them, and raise VERSION if the content differs")
    if release["isDraft"]:
        repo.run("gh", "release", "edit", tag, "--draft=false", "--repo", github)


def release(args):
    repo = Repository(args.repository)
    if not (repo.root / "VERSION").is_file():
        raise UsageError(f"{args.repository} holds no VERSION", "Pass the root of the repository to release.")
    version = (repo.root / "VERSION").read_text(encoding="utf-8").strip()
    if not is_version(version):
        raise Refused(f"VERSION holds {version!r}, no version X.Y.Z")
    tag, dist, changelog = f"v{version}", repo.root / "dist", repo.root / "CHANGELOG.md"
    notes = notes_of(changelog.read_text(encoding="utf-8"), version) if changelog.is_file() else None
    if notes is None:
        raise Refused(f"CHANGELOG.md has no section ## [{version}] with text")
    problems = verify(dist)
    if problems:
        raise Refused(f"dist/ is no complete release, build it again: {problems[0]}")
    manifest = read_json(dist / MANIFEST)
    if manifest["version"] != version:
        raise Refused(f"dist/ holds version {manifest['version']}, VERSION says {version}: build it again and commit")
    repo.require_clean()
    committed = set(repo.run("git", "ls-tree", "-r", "-z", "--name-only", "HEAD", "dist/").split("\0"))
    missing = [name for name in sorted({MANIFEST, *manifest["files"]}) if f"dist/{name}" not in committed]
    if missing:  # git status does not name them, because .gitignore hides them
        raise Refused(f"{len(missing)} file(s) of dist/ are not in the commit, such as dist/{missing[0]}, so the tag "
                      "would hold no complete release: take them out of .gitignore and commit them")
    exists, pushed = tag_state(repo, tag, args.publish)
    if args.publish:
        if not shutil.which("gh"):
            raise Refused("--publish needs the GitHub CLI gh; on another platform push the tag and upload the files by hand")
        github = github_repository(repo)
        check_remote(repo, tag)
        published = github_release(repo, tag, github)
    check_gate(repo, args.gate)
    name = f"{manifest['name'].replace('/', '-')}-{tag}"
    folder = repo.root / FOLDER
    if not (folder / ".gitignore").exists():
        write_text(folder / ".gitignore", "*\n")
    archive = deterministic_zip(dist, folder / f"{name}.zip", name)
    notes_file = folder / f"{name}-notes.txt"  # no .md: a check gate that lints Markdown would read it
    write_text(notes_file, notes + "\n")
    title = f"{args.title or manifest['name']} {tag}"
    print(f"release: {title}: {FOLDER}/{archive.name} and {FOLDER}/{notes_file.name}")
    if args.dry_run:
        print(f"release: dry run, {'the tag exists already' if exists else f'the tag {tag} is not created'}")
        return
    if not exists:
        repo.run("git", "tag", "-s", tag, "-m", title,
                 hint=f"Set up signing in Git, or create the annotated tag {tag} yourself and run this again.")
        print(f"release: created the signed tag {tag}")
    if args.publish:
        publish(repo, tag, title, archive, notes_file, github, pushed, published)
        print(f"release: {tag} is published")
    else:
        print(f"release: nothing is pushed. --publish pushes {tag} and creates the GitHub release")


def main(argv=None):
    parser = ArgumentParser(prog="oc_publish.py", description=__doc__.splitlines()[0])
    parser.add_argument("repository", type=Path, help="root of the repository, with VERSION, CHANGELOG.md and dist/")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="check everything, write the notes and the ZIP, create no tag")
    mode.add_argument("--publish", action="store_true", help="also push the tag and create the GitHub release")
    parser.add_argument("--gate", metavar="COMMAND", help="the check gate (default: scripts/check)")
    parser.add_argument("--title", help="title of the release before its tag (default: the name in the manifest)")
    try:
        release(parser.parse_args(argv))
    except UsageError as error:
        print(f"error: {error.message}\n  hint: {error.hint or 'Run oc_publish.py --help.'}", file=sys.stderr)
        return 2
    except Refused as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    os.umask(0o022)
    utf8_output()
    sys.exit(main())
