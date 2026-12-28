#!/usr/bin/env python3
"""The check of the kit component hooks-path (rule GIT-1): the dev shell of flake.nix points Git at the
hooks in .githooks, the commit-msg hook is there, and core.hooksPath of the working tree, if set, names a
folder that exists: with a missing one Git runs no hook and says nothing.

    python3 check.py <repository> [--options <JSON object>]

Prints one findings object to stdout and exits with 0 (no errors), 1 (errors) or 2 (could not run), as
spec/tooling.md of common says. Python standard library only; reads the repository, writes nothing.
"""

import json
import os
import re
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


ID = "hooks-path"
LINE = re.compile(r"git\s+config\s+core\.hooksPath\s+\.githooks\b")


def hooks_path(repo):
    """core.hooksPath in the Git configuration of the working tree repo, or None when it is unset, repo is
    no root of a working tree or Git cannot say."""
    if not (repo / ".git").exists():
        return None
    try:
        done = subprocess.run(["git", "-C", str(repo), "config", "--local", "--type=path", "--get", "core.hooksPath"],
                              capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout.rstrip("\n") or None if done.returncode == 0 else None


def findings(repo, options):
    """Warnings, as rule GIT-1 is a SHOULD rule."""
    found = []
    path = hooks_path(repo)
    if path and not (repo / path).is_dir():
        found.append({"level": "warning", "where": ".git/config", "message": f"core.hooksPath names {path}, which "
                      "does not exist here, so Git runs no hook", "hint": "Run git config core.hooksPath .githooks, "
                      "and take the shellHook of the component nix-flake, which repairs such a value."})
    try:
        flake = read_file(repo / "flake.nix").decode("utf-8", "replace")
    except OSError:
        flake = None
    if flake is None:
        found.append({"level": "warning", "where": "flake.nix", "message": "is missing, so no dev shell activates "
                      "the hooks", "hint": "Run handbook.py apply for the component nix-flake, or deselect hooks-path "
                      "and activate the hooks another way."})
    elif not LINE.search(flake):
        found.append({"level": "warning", "where": "flake.nix", "message": "does not run git config "
                      "core.hooksPath .githooks in its dev shell", "hint": "Add the line "
                      "`git config core.hooksPath .githooks` to the shellHook of the dev shell."})
    if not (repo / ".githooks/commit-msg").is_file():
        found.append({"level": "warning", "where": ".githooks/commit-msg", "message": "does not resolve to a file",
                      "hint": "Run handbook.py apply, which links the hooks of the component git-hooks."})
    return found


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv, ID, findings))
