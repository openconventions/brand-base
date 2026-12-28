"""The command update: a handbook repository moves to another release of handbook-base. It changes only
the working tree; reviewing, VERSION, the changelog and the commit stay with the people."""

import contextlib
import json
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

import oc_release
from oc_tools import changelog_section, is_version, version_key

from .base import CANONICAL, STANDARD, TOOL, Findings, UsageError
from .files import parse_amendment_file, parse_rule_file, read_toml

NETWORK = "Check the network and the access to the source, such as gh auth setup-git for a private repository."


def run(folder, *command):
    """The output of a program that update needs; a UsageError when it is missing or fails."""
    if not shutil.which(command[0]):
        raise UsageError(f"{command[0]} is not installed", f"Install {command[0]}"
                         + (" (https://carvel.dev/vendir/), or update by hand: replace the folder of the release with dist/ "
                            "of the new tag, set its ref in vendir.yml if there is one, then run check and build."
                            if command[0] == "vendir" else "."))
    done = subprocess.run(command, cwd=folder, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if done.returncode:
        raise UsageError(f"{' '.join(command[:2])} failed (exit code {done.returncode}):\n{reason(done)}", NETWORK)
    return done.stdout


def reason(done):
    """What a failed program says about its failure: the lines with an error, else the last ten."""
    lines = [line.rstrip() for line in (done.stderr.strip() or done.stdout.strip()).splitlines() if line.strip()]
    return "\n".join([line for line in lines if re.search(r"fatal:|error:|Error", line)] or lines[-10:]) or "no output"


@contextlib.contextmanager
def restoring(folder, source):
    """Puts vendir.yml, its lock and the vendored release back when update is aborted in any way, also by
    Ctrl-C or a request to terminate: no tag without its files."""
    def terminate(*_):
        raise SystemExit(143)

    files = {path: path.read_bytes() if path.is_file() else None
             for path in (folder / "vendir.yml", folder / "vendir.lock.yml")}
    main = threading.current_thread() is threading.main_thread()
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(source, Path(tmp) / "release", symlinks=True)
        before = signal.signal(signal.SIGTERM, terminate) if main else None
        try:
            yield
        except BaseException:
            for path, data in files.items():
                path.unlink(missing_ok=True) if data is None else path.write_bytes(data)
            shutil.rmtree(source, ignore_errors=True)
            shutil.copytree(Path(tmp) / "release", source, symlinks=True)
            raise
        finally:
            if main:
                signal.signal(signal.SIGTERM, before)


def latest(folder, url):
    """The tag of the latest release of a Git source, without pre-releases."""
    tags = re.findall(r"refs/tags/v(\S+)$", run(folder, "git", "ls-remote", "--tags", "--refs", "--", url), re.M)
    versions = [version for version in tags if is_version(version) and "-" not in version]
    if not versions:
        raise UsageError(f"{url} has no release tag vX.Y.Z", "Name the version, such as update . 1.2.0.")
    return max(versions, key=version_key)


def synced_commit(folder, path):
    """The commit that vendir.lock.yml records for the folder path, or None."""
    try:
        lines = (folder / "vendir.lock.yml").read_text(encoding="utf-8").split("\n")
    except (OSError, ValueError):
        return None
    commit = None
    for line in lines:  # the keys of a content are sorted: git with its sha comes before path
        found = re.match(r"^\s*(?:- )?(sha|path): [\"']?([^\"'\s]+)", line)
        if found and found[1] == "sha":
            commit = found[2]
        elif found:
            if commit and (found[2] == path or path.endswith(f"/{found[2]}")):
                return commit
            commit = commit if found[2] == "." else None  # then the path of the directory names the folder
    return None


def with_ref(text, leaf, old, new):
    """vendir.yml with the ref of the content whose path ends in leaf, everything else as it is."""
    lines, inside = text.split("\n"), False
    for index, line in enumerate(lines):
        path = re.match(r"^\s*- path:\s*[\"']?([^\"'#\s]+)", line)
        if path:
            inside = (inside and path[1] == ".") or path[1].rstrip("/").endswith(leaf)
        elif inside and re.match(rf"^\s*ref:\s*[\"']?{re.escape(old)}[\"']?\s*(#.*)?$", line):
            lines[index] = line.replace(old, new, 1)
            return "\n".join(lines)
    raise UsageError(f"vendir.yml: the ref {old} of {leaf} was not found", "Raise the ref by hand and run vendir sync --lazy=false.")


def catalogue(source, packs):
    """({rule ID: its canonical front matter}, {rule ID: its texts in every language, those of the adopted
    packs included}) of a release."""
    rules, texts = {}, {}
    for path in sorted((source / "catalog").rglob("*.md")):
        rule_id = path.name.split(".")[0]
        if path.is_relative_to(source / "catalog" / "rules"):
            meta, sections = parse_rule_file(path)
            texts.setdefault(rule_id, []).append(sections.get("Rule", ""))
            if path.name == f"{rule_id}.{CANONICAL}.md":
                rules[rule_id] = meta
        elif path.parent.name in packs:
            texts.setdefault(rule_id, []).append(parse_amendment_file(path)[1])
    return rules, texts


def words(text):
    return {word for word in re.findall(r"[^\W_]{4,}", text.casefold())}


def covered(amendment, texts):
    """(the sentences of an amendment whose words the rule's texts nearly all hold, the number of all, with
    how many are too short to compare). A single letter with a dot, as in "e. g.", ends no sentence."""
    known = words("\n".join(texts))
    parts = [part for part in re.split(r"(?<=[.;:!?])(?<!\b[^\W\d_]\.)\s+|\n\s*[-|*]\s*|\n\n", amendment)
             if re.search(r"\w", part)]
    sentences = [(" ".join(part.split()).removeprefix("- "), found) for part in parts if len(found := words(part)) >= 4]
    short = f" ({len(parts) - len(sentences)} too short to compare)" if len(parts) > len(sentences) else ""
    return ([part for part, found in sentences if len(found & known) >= 0.75 * len(found)],
            f"{len(parts)} sentence(s){short}")


def changes(folder, source, packs, before, version):
    """Notes about what the new release changes for this handbook: the changelog, rules with another
    revision, and amendments of retired rules or that the rule says itself since this release."""
    findings, (old, earlier), (new, texts) = Findings(), before["catalogue"], catalogue(source, packs)
    amended = {path.name.split(".")[0]: path for path in sorted((folder / "amend").glob("[!.]*.md"))}
    text = (source / "CHANGELOG.md").read_text(encoding="utf-8")
    for found in re.findall(r"^## \[?([^\]\s]+)", text, re.M):
        if is_version(found) and version_key(before["version"]) < version_key(found) <= version_key(version):
            findings.note(f"CHANGELOG.md {found}", changelog_section(text, found).partition("\n")[2].strip())
    for rule_id, meta in new.items():
        if meta["pack"] not in packs:  # gone_rules names those that the handbook had
            continue
        was = old.get(rule_id)
        if was is None:
            findings.note("rules", f"{rule_id} is new ({meta['level']}, pack {meta['pack']}): {meta['title']}")
        elif meta.get("status") == "retired" != was.get("status"):
            findings.note("rules", f"{rule_id} is retired")
        elif was["revision"] != meta["revision"]:
            findings.note("rules", f"{rule_id} has revision {meta['revision']}, before {was['revision']}"
                          + ("; the organisation amends it" if rule_id in amended else ""))
    for rule_id, path in amended.items():
        if new.get(rule_id, {}).get("status") == "retired":
            findings.note(f"amend/{path.name}", f"{rule_id} is retired: delete the file, or move its text to "
                          + (", ".join(new[rule_id].get("replaced_by", [])) or "another rule"))
            continue
        try:
            text = parse_amendment_file(path)[1]
        except (OSError, ValueError):
            continue  # check reports the file
        same, total = covered(text, texts.get(rule_id, []))
        known = covered(text, earlier.get(rule_id, []))[0]  # an earlier update named these already
        same = [sentence for sentence in same if sentence not in known]
        if not same:
            continue
        listed = "".join(f"\n  - {sentence}" for sentence in same)
        if new[rule_id]["level"] == "MUST":  # the words are the same, the duty may not be
            findings.warning(f"amend/{path.name}", f"{len(same)} of {total} use the words of {rule_id} or "
                             f"its text of a pack, but may ask for more:{listed}",
                             f"Delete a sentence only where {rule_id} or another MUST rule asks for the same: \"not even "
                             "on instruction\" is stricter than \"only on instruction\", and a SHOULD rule keeps no duty.")
        else:
            findings.note(f"amend/{path.name}", f"{len(same)} of {total} nearly repeat {rule_id} or its text "
                          f"of a pack: compare them and delete what is said twice:{listed}")
    return findings


def built_rules(folder):
    """The rules of the handbook release in dist/, or [] without a readable one."""
    try:
        return json.loads((folder / "dist" / "rules.json").read_text(encoding="utf-8"))["rules"]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def gone_rules(source, before, after):
    """A warning per pack about catalogue rules that the handbook had and that a pack it does not adopt now
    has: they leave the handbook without a word otherwise."""
    findings, still, packs = Findings(), {rule["id"] for rule in after}, {}
    rules = catalogue(source, [])[0]
    for rule in before:
        if rule["id"] not in still and rule["origin"] == "catalogue" and rule["id"] in rules:
            packs.setdefault(rules[rule["id"]]["pack"], []).append(rule["id"])
    for pack, ids in packs.items():
        findings.warning("handbook.toml", f"the handbook loses {', '.join(ids)}: they are now in the pack {pack}, "
                         "which it does not adopt", f'Add "{pack}" to packs in handbook.toml, unless the '
                         "organisation wants to leave these rules out.")
    return findings


def gone_from_the_core(before, after):
    """Notes about what the agents' core of the previous build showed and the new one does not: the lines
    of own rules, and that the organisation amends a MUST rule. A release before the mark for core
    rules (without core in rules.json) had a line for every rule and named every amendment."""
    findings, old = Findings(), {rule["id"]: rule for rule in before}
    own = [rule["id"] for rule in after if rule["origin"] == "own" and not rule["core"]
           and old.get(rule["id"], {"core": False}).get("core", True)]
    silent = [rule["id"] for rule in after if rule["level"] == "MUST" and rule["amendments"]
              and not any(item.get("short") for item in rule["amendments"])
              and "core" not in old.get(rule["id"], {"core": True})]
    if own:
        findings.note("agents/handbook.md", f"no longer has the own rule(s) {', '.join(own)}: mark one that every "
                      "session needs with core = true, or add it to settings.core.add")
    if silent:
        findings.note("agents/handbook.md", f"no longer shows the organisation's amendment of the MUST rule(s) "
                      f"{', '.join(silent)}: give each amendment a short")
    return findings


def update(args, out):
    """update <profile> [<version>]: raises the ref of handbook-base in vendir.yml, runs vendir sync for it,
    and check and build with the tool of the new release; then says what changed."""
    # Only what update needs from the profile: its catalogue is older than this tool, which may be the one
    # of the new release, so nothing is checked or rendered before the sync.
    folder, broken = args.profile.resolve(), Findings()
    profile = read_toml(folder / "handbook.toml", broken, "handbook.toml")
    if profile is None:
        broken.print(out)
        return 1, broken
    source = (folder / str(profile.get("standard", {}).get("source", ""))).resolve()
    path = source.relative_to(folder).as_posix() if source.is_relative_to(folder) else None
    content = next((c for c in oc_release.vendir_contents(folder / "vendir.yml") or [] if c["folder"] == path), None)
    if content is None or not content["url"] or not content["ref"]:
        raise UsageError(f"vendir.yml fills {path or source} from no Git source with a ref",
                         f"Let vendir.yml vendor {STANDARD} from its Git repository at a release tag, or update "
                         "the folder by hand.")
    version = (args.version or latest(folder, content["url"])).removeprefix("v")
    if not is_version(version):
        raise UsageError(f"{args.version} is not a version X.Y.Z", "Pass a release, such as update . 1.2.0.")
    packs = profile.get("packs", [])
    try:
        before = {"version": (source / "VERSION").read_text(encoding="utf-8").strip(),
                  "catalogue": catalogue(source, packs)}
    except (OSError, ValueError) as error:
        raise UsageError(f"{path} holds no readable release of {STANDARD}: {error}", "Run vendir sync --lazy=false first.") from None
    if version == before["version"] and content["ref"] == f"v{version}":
        print(f"update: {STANDARD} is at {version} already", file=out)
        return 0, Findings()
    with restoring(folder, source):
        return move(args, folder, source, packs, before, version, content, path, out)


def move(args, folder, source, packs, before, version, content, path, out):
    """The part of update that changes files, once everything it needs is known."""
    print(f"update: fetches v{version} from {content['url']}", file=out)
    vendir_yml = folder / "vendir.yml"
    vendir_yml.write_text(with_ref(vendir_yml.read_text(encoding="utf-8"), path.rsplit("/", 1)[-1], content["ref"], f"v{version}"),
                          encoding="utf-8", newline="\n")
    run(folder, "vendir", "sync", "--directory", path)  # only this release: another source may be unreadable here
    print(f"update: {STANDARD} {before['version']} -> {version}, commit {synced_commit(folder, path) or 'unknown'}; "
          "check and build now run the tool of this release", file=out)
    findings, rules = changes(folder, source, packs, before, version), built_rules(folder)
    for item in findings:
        print(f"{item.where}: {item.message}" if item.level == "note" else item.as_text(), file=out)
    tool = [sys.executable, "-B", str(source / "tools" / TOOL)]  # the new release checks and builds itself
    for command in ("check", "build"):
        done = subprocess.run([*tool, command, str(folder), "--json"], capture_output=True, text=True,
                              stdin=subprocess.DEVNULL)
        try:
            found = [(item["level"], item["where"], item["message"], item.get("hint"))
                     for item in json.loads(done.stdout)["findings"]]
        except (ValueError, KeyError, TypeError):
            found = [("error", command, f"did not run: {(done.stderr.strip() or 'no output').splitlines()[-1]}",
                      f"Run {TOOL} {command} {args.profile} and read its output.")]
        shown = Findings()
        for level, *rest in found:
            if level != "note" and not any((item.where, item.message) == tuple(rest[:2]) for item in findings):
                shown.add(level, *rest)
        shown.print(out)
        findings += shown
        print(f"update: {command}: {shown.count('error')} error(s), {shown.count('warning')} warning(s)", file=out)
        if shown.count("error"):
            break
    else:
        lost = gone_rules(source, rules, built_rules(folder))
        lost.print(out)
        findings += lost
        gone = gone_from_the_core(rules, built_rules(folder))
        for item in gone:
            print(f"{item.where}: {item.message}", file=out)
        findings += gone
    print("update: nothing is committed. Next: read the changes above, raise VERSION and write the changelog, build "
          "again, vendor the handbook's own release (vendir sync), run apply and review the diff.", file=out)
    return (1 if findings.count("error") else 0), findings
