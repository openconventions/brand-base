#!/usr/bin/env python3
"""The check of the kit component external-releases (rule CODE-8): every release vendored into the
repository still matches its manifest. It takes the folders that vendir.yml fills and every folder of
external/ that hold a manifest.json (a folder that vendir.yml fills in part without one is a note), except the handbook release in handbook_dir, which the audit verifies
itself, and verifies each with oc_release.py of the release that ships this check: a folder that
vendir.yml fills with includePaths or excludePaths as the subset they select (releases.md of common),
every other one in full. A problem is an error, which the audit counts as a warning while CODE-8 is a
SHOULD rule. A folder that is a symbolic link, or lies behind one, is an error and is not read.

    python3 check.py <repository> [--options <JSON object>]

Prints one findings object to stdout and exits with 0 (no errors), 1 (errors) or 2 (could not run), as
spec/tooling.md of common says. Python standard library only; reads the repository, writes nothing.
"""

import json
import posixpath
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


ID = "external-releases"
RULE = "CODE-8"
# oc_release.py of common: in a release next to kit/, in the repository of handbook-base in external/common/.
# Importing it writes no byte code, which would be a stray file of the vendored release.
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent.parent.parent
for tools in (HERE / "tools", HERE / "external" / "common" / "tools"):
    if (tools / "oc_release.py").is_file():
        sys.path.insert(0, str(tools))
        break
try:
    import oc_release
except ImportError:  # reported as a check that could not run
    oc_release = None


def behind_link(repo, folder):
    """Whether the folder, or a folder above it inside the repository, is a symbolic link."""
    path = repo
    for part in folder.split("/"):
        path = path / part
        if path.is_symlink():
            return True
    return False


def release_folders(repo, handbook_dir):
    """({folder: selection or None} of the releases vendored into the repository, without the handbook's;
    [folder] that vendir.yml fills in part, but without a manifest.json to verify against)."""
    folders, unverifiable = {}, []
    handbook = posixpath.normpath(str(handbook_dir))
    for content in oc_release.vendir_contents(repo / "vendir.yml") or []:
        folder = posixpath.normpath(content["folder"])
        if folder.startswith(("../", "/")) or folder in ("..", "."):
            continue
        selection = (content["include"], content["exclude"], content["root"])
        folders[folder] = selection if content["include"] or content["exclude"] else None
        if (folders[folder] and folder != handbook and not behind_link(repo, folder)
                and (repo / folder).is_dir() and not (repo / folder / "manifest.json").is_file()):
            unverifiable.append(folder)
    external = repo / "external"
    if external.is_dir() and not external.is_symlink():
        for path in sorted(external.iterdir()):
            folders.setdefault(f"external/{path.name}", None)
    return {folder: selection for folder, selection in sorted(folders.items()) if folder != handbook
            and (behind_link(repo, folder) or (repo / folder / "manifest.json").is_file())}, unverifiable


def findings(repo, options):
    """Errors about the vendored releases, which the audit counts by the level of CODE-8."""
    if oc_release is None:
        raise CouldNotRun("oc_release.py of common is not next to the check",
                          "Run the check from a handbook release, which ships tools/oc_release.py.")
    found = []
    if (repo / "vendir.yml").is_file() and oc_release.vendir_contents(repo / "vendir.yml") is None:
        found.append({"level": "note", "where": "vendir.yml", "rule": RULE,
                      "message": "uses YAML beyond the plain block form this check reads, so every release is "
                                 "verified in full"})
    releases, unverifiable = release_folders(repo, options.get("handbook_dir", "external/handbook/"))
    for folder in unverifiable:
        found.append({"level": "note", "where": f"{folder}/", "rule": RULE,
                      "message": "is filled in part by vendir.yml without its manifest.json, so it cannot be "
                                 "verified",
                      "hint": f"Add the manifest, such as dist/manifest.json, to includePaths of {folder} in "
                              "vendir.yml if the source is a release."})
    for folder, selection in releases.items():
        if behind_link(repo, folder):
            found.append({"level": "error", "where": f"{folder}/", "rule": RULE,
                          "message": "is a symbolic link or lies behind one, so it is no vendored release",
                          "hint": f"Vendor the release as a real folder at {folder}/ (vendir sync)."})
            continue
        problems = oc_release.verify(repo / folder, *selection) if selection else oc_release.verify(repo / folder)
        for problem in problems:
            found.append({"level": "error", "where": f"{folder}/", "rule": RULE, "message": problem,
                          "hint": f"Vendor the release again (vendir sync --lazy=false) and never edit {folder}/ by hand; "
                                  "a change goes to the repository that makes the release."})
        found += [{"level": "warning", "where": f"{folder}/", "rule": RULE, "message": text,
                   "hint": "Its hashes were checked; a newer release of that repository lists its executable files."}
                  for text in oc_release.advice(repo / folder)]
    return found


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv, ID, findings))
