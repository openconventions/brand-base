#!/usr/bin/env python3
"""The check of the kit component no-secret-files (rule SEC-1): no file that usually holds a secret, such
as `.env` (but `.env.example`), a private key or a key store, is tracked or waiting to be committed.

Some names are enough, such as `.env` or `id_rsa`. A file whose name only suggests a key, such as `*.pem`
or `ssh_host_ed25519_key`, counts when it holds one, so a certificate or a file that SOPS encrypted passes.
Any other file counts when it is nothing but a private key (PEM, OpenSSH, PuTTY or age), so a text that
shows an example passes; below a test folder it is a note, because keys made up for tests are common there.
Tracked files are read from the index, as they would be committed, and all of them also from the working
tree. Files above 1 MiB, or above 64 KiB without such a name, are not read. A secret inside another file,
such as a password in a configuration, is work for a secret scanner.

    python3 check.py <repository> [--options <JSON object>]

Prints one findings object to stdout and exits with 0 (no errors), 1 (errors) or 2 (could not run), as
spec/tooling.md of common says. Python standard library only; reads the repository, writes nothing.
"""

import fnmatch
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path

# The part every check of the kit shares; each check.py carries a copy, because the audit runs a
# check isolated (python3 -I), so a check cannot import a sibling file.


def version():
    """The version of the release that ships this check, else 0.0.0."""
    try:
        manifest = Path(__file__).resolve().parent.parent.parent / "manifest.json"
        return str(json.loads(manifest.read_text(encoding="utf-8"))["version"])
    except (OSError, ValueError, KeyError, TypeError):
        return "0.0.0"


def read_file(path, limit=1 << 20):
    """The bytes of a regular file of at most limit bytes, else OSError: a link to a pipe, a device or an
    endless file in a repository would block the check or fill the memory."""
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOCTTY", 0) | getattr(os, "O_BINARY", 0))
    with open(fd, "rb") as file:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError(f"{path} is not a regular file")
        data = file.read(limit + 1)
    if len(data) > limit:
        raise OSError(f"{path} is larger than {limit} bytes")
    return data


def parse(loads, data):
    """loads(data), json.loads or tomllib.loads, with a ValueError also for data nested too deeply."""
    try:
        return loads(data)
    except RecursionError:
        raise ValueError("is nested too deeply") from None


class CouldNotRun(Exception):
    """The check could not look at the repository; the message says why, the hint how to fix it."""

    def __init__(self, message, hint):
        super().__init__(message)
        self.message, self.hint = message, hint


def main(argv, tool, findings):
    """Runs findings(repo, options) for `check.py <repository> [--options <JSON object>]` and prints one
    findings object; exit 0 (no errors), 1 (errors) or 2 (could not run), as spec/tooling.md says."""
    args, options = argv[1:], {}
    if len(args) == 3 and args[1] == "--options":
        try:
            options = json.loads(args[2])
        except ValueError:
            options = None
        args = args[:1]
    if len(args) != 1 or not Path(args[0]).is_dir() or not isinstance(options, dict):
        result = {"tool": tool, "version": version(), "command": "check", "target": " ".join(argv[1:2]),
                  "ok": False, "findings": [{"level": "error", "where": "command line",
                                             "message": "expects the folder of a repository and a JSON object",
                                             "hint": "Run python3 check.py <repository> [--options <JSON object>]."}]}
        print(json.dumps(result, indent=2))
        return 2
    try:
        found = findings(Path(args[0]), options)
    except CouldNotRun as problem:
        print(json.dumps({"tool": tool, "version": version(), "command": "check", "target": args[0], "ok": False,
                          "findings": [{"level": "error", "where": ".", "message": problem.message,
                                        "hint": problem.hint}]}, indent=2, ensure_ascii=False))
        return 2
    ok = not any(item["level"] == "error" for item in found)
    print(json.dumps({"tool": tool, "version": version(), "command": "check", "target": args[0], "ok": ok,
                      "findings": found}, indent=2, ensure_ascii=False))
    return 0 if ok else 1


ID = "no-secret-files"
# Files that hold a secret by their name. A test compares these names and KEY_NAME with the deny rules of the
# component claude-settings. Upper and lower case count as the same.
PATTERNS = (".env", ".env.*", "*.p12", "*.pfx", "*.jks", "*.keystore", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519")
# Templates with placeholders (rule SEC-1); the same list as the exemptions of claude-settings and gitignore.
ALLOWED = (".env.example", ".env.*.example", ".env.sample", ".env.template")
# Files that count when they hold a private key anywhere.
KEY_NAME = re.compile(r"id_[^.]+|ssh_host_[^.]+_key|.+\.(pem|key|p8|ppk|agekey)")
KEY_MARKS = (b"PRIVATE KEY-----", b"PRIVATE KEY BLOCK-----", b"PuTTY-User-Key-File-", b"AGE-SECRET-KEY-")
# Files of any name that are nothing but a private key.
ARMOURED = re.compile(rb"(?:\xef\xbb\xbf)?\s*-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----[ \t\r]*\n(.*?)-----END ", re.S)
ENCODED = re.compile(rb"^[A-Za-z0-9+/=]{16,}\r?$", re.M)
PUTTY = re.compile(rb"PuTTY-User-Key-File-\d.*^Private-Lines:", re.S | re.M)
AGE = re.compile(rb"(?:(?:#[^\n]*|[ \t\r]*)\n)*AGE-SECRET-KEY-(?:PQ-)?1[0-9A-Z]{50,}\s*(?:#|AGE-|\Z)")
TEST_FOLDERS = {"test", "tests", "testing", "testdata", "__tests__", "spec", "specs", "fixtures", "__fixtures__"}
KEY_LIMIT, ANY_LIMIT, BATCH = 1 << 20, 1 << 16, 1 << 25  # bytes


def git(repo, *args, data=b""):
    """Runs git in repo with data as input so that the repository's configuration runs no program:
    core.fsmonitor is off, no pager, no prompt, no fetching of missing objects, a small environment."""
    program = shutil.which("git")
    if program is None:
        raise CouldNotRun("git is not on the search path, so the files that would be committed are unknown",
                          "Run the audit with git on the search path.")
    environment = {key: value for key, value in os.environ.items() if key in ("PATH", "HOME", "LANG", "LC_ALL")}
    environment.update(GIT_PAGER="cat", GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1")
    try:
        return subprocess.run([program, "-c", "core.fsmonitor=false", "-C", str(repo), *args], capture_output=True,
                              timeout=20, input=data, env=environment)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise CouldNotRun(f"git could not run: {error}", "Run the audit again; check the Git installation.")


def candidates(repo):
    """{name: object in the index} of the tracked files and of the untracked ones that .gitignore does not
    exclude, whose object is None as is that of a link or a submodule; None outside a Git working tree."""
    here = repo.resolve()
    if shutil.which("git") is None and not any((d / ".git").exists() for d in (here, *here.parents)):
        # such as a copy in a build sandbox
        return None
    probe = git(repo, "rev-parse", "--is-inside-work-tree")
    answer, reason = probe.stdout.strip(), probe.stderr.decode("utf-8", "replace").strip().split("\n")[0]
    if probe.returncode == 0 and answer == b"false":  # inside .git or a bare repository
        return None
    if probe.returncode != 0 and "not a git repository" in reason.lower():
        return None
    if probe.returncode != 0 or answer != b"true":  # such as "dubious ownership": unknown, never "no tree"
        raise CouldNotRun(f"git cannot read the working tree: {reason or f'exit code {probe.returncode}'}",
                          "Fix the working tree, or mark it as safe with git config --global --add "
                          "safe.directory <path> when it belongs to another user.")
    found = {}
    for options in (("-o", "--exclude-standard"), ("-s",)):
        done = git(repo, "ls-files", "-z", *options)
        if done.returncode != 0:
            reason = done.stderr.decode("utf-8", "replace").strip().split("\n")[0]
            raise CouldNotRun(f"git ls-files failed: {reason}", "Fix the working tree, or mark it as safe with "
                              "git config --global --add safe.directory <path> when it belongs to another user.")
        for entry in filter(None, os.fsdecode(done.stdout).split("\0")):
            if "-s" in options:  # <mode> <object> <stage>\t<name>
                (mode, sha, _), entry = entry.split("\t", 1)[0].split(" "), entry.split("\t", 1)[1]
                found[entry] = sha if mode.startswith("100") else None
            else:
                found[entry] = None
    return dict(sorted(found.items()))


def named_as_key(name):
    return KEY_NAME.fullmatch(name.rsplit("/", 1)[-1].lower()) is not None


def limit(name):
    """How many bytes a file may have to be read: one with the name of a key more than any other."""
    return KEY_LIMIT if named_as_key(name) else ANY_LIMIT


def holds_private_key(name, data):
    """Whether a file of this name holds a private key: with the name of a key anywhere, else as its only
    content."""
    if named_as_key(name):
        return any(mark in data for mark in KEY_MARKS)
    armoured = ARMOURED.match(data)
    # A placeholder such as "..." or "xxxx" is no key: 64 characters are the shortest real one.
    body = b"".join(line.strip() for line in ENCODED.findall(armoured[1])) if armoured else b""
    return (len(body) >= 60 and len(set(body)) >= 16) or bool(PUTTY.match(data) or AGE.match(data))


def in_index(repo, files):
    """(the names among files whose content in the index is a private key, those whose content this clone
    lacks, as a partial clone may)."""
    names = {}
    for name, sha in files.items():
        if sha:
            names.setdefault(sha, []).append(name)

    def objects(format_, shas):
        done = git(repo, "cat-file", format_, data="\n".join(shas).encode())
        if done.returncode != 0:
            raise CouldNotRun("git cat-file failed: " + done.stderr.decode("utf-8", "replace").strip().split("\n")[0],
                              "Repair the Git repository (git fsck) and run the audit again.")
        return done.stdout

    sizes = [line.split() for line in objects("--batch-check=%(objectname) %(objectsize)", names).decode().splitlines()]
    wanted = [(sha, int(size)) for sha, size in (line for line in sizes if len(line) == 2) if size.isdigit()
              and sha in names and int(size) <= max(map(limit, names[sha]))]
    missing = sorted(name for line in sizes if line[1:] == ["missing"] for name in names.get(line[0], []))
    found, parts, room = set(), [], 0
    for sha, size in wanted:  # in parts, so a large repository does not fill the memory
        if not parts or size > room or len(parts[-1]) == 1000:
            parts.append([])
            room = BATCH
        parts[-1].append((sha, size))
        room -= size
    for part in parts:
        data, at = objects("--batch", [sha for sha, _ in part]), 0
        for sha, size in part:  # "<object> blob <size>\n<content>\n" each
            at = data.find(b"\n", at) + 1
            found.update(name for name in names[sha] if size <= limit(name)
                         and holds_private_key(name, data[at:at + size]))
            at += size + 1
    return found, missing


def in_working_tree(repo, name):
    """Whether the file in the working tree is a private key; a link, a pipe or a large file is not read."""
    try:
        return not (repo / name).is_symlink() and holds_private_key(name, read_file(repo / name, limit(name)))
    except OSError:
        return False


def filtered(repo, name):
    """Whether Git changes the tracked file on its way into the index, such as git-crypt, which encrypts it:
    then only the index says what is committed. Git LFS stores it as it is, only elsewhere."""
    done = git(repo, "check-attr", "-z", "filter", "--", name)
    return os.fsdecode(done.stdout).split("\0")[2:3] not in ([], ["unspecified"], ["unset"], ["lfs"])


def findings(repo, options):
    """Errors, as rule SEC-1 is a MUST rule."""
    files = candidates(repo)
    if files is None:
        return [{"level": "note", "where": ".", "message": "is no Git working tree; nothing to check"}]
    found, (committed, missing) = [], in_index(repo, files)
    if missing:  # as for a check that could not run: a MUST rule does not pass unseen
        found.append({"level": "error", "where": ".", "message": f"{len(missing)} tracked file(s) could not be checked, "
                      f"because this clone lacks their content, such as {missing[0]}",
                      "hint": "Fetch it (git fetch --refetch --no-filter), or audit a full clone."})
    for name, sha in files.items():
        *folders, base = name.lower().split("/")
        if any(fnmatch.fnmatchcase(base, p) for p in ALLOWED):
            continue
        by_name = any(fnmatch.fnmatchcase(base, p) for p in PATTERNS)
        if not by_name and name not in committed and not (
                in_working_tree(repo, name) and not (sha and filtered(repo, name))):
            continue
        if not by_name and not named_as_key(name) and TEST_FOLDERS & set(folders):
            found.append({"level": "note", "where": name, "message": "is a private key below a test folder",
                          "hint": "Let the test make its key, or revoke this one if anything but the test uses it."})
            continue
        what = "is a file that usually holds a secret" if by_name else "holds a private key"
        found.append({"level": "error", "where": name, "message": f"{what} and is tracked or not ignored",
                      "hint": f"Treat its content as leaked (revoke or rotate it), then remove {name} from Git "
                              "and add its pattern to .gitignore; keep placeholders in a template such as .env.example."})
    return found


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv, ID, findings))
