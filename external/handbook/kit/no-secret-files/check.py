#!/usr/bin/env python3
"""The check of the kit component no-secret-files (rule SEC-1): no file that usually holds a secret, such
as `.env` (but `.env.example`), a private key or a key store, is tracked or waiting to be committed.

    python3 check.py <repository> [--options <JSON object>]

Prints one findings object to stdout and exits with 0 (no errors), 1 (errors) or 2 (could not run), as
spec/tooling.md of common says. Python standard library only; reads the repository, writes nothing.
"""

import fnmatch
import json
import os
import shutil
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
# Files that hold a secret by their name; .pem and .key files only when they hold a private key, so
# public certificates such as a CA bundle pass.
PATTERNS = (".env", ".env.*", "*.p12", "*.pfx", "*.jks", "*.keystore", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519")
# Templates with placeholders (rule SEC-1); the same list as the exemptions of claude-settings and gitignore.
ALLOWED = (".env.example", ".env.*.example", ".env.sample", ".env.template")
KEY_FILES = ("*.pem", "*.key")
PRIVATE_KEY = b"PRIVATE KEY-----"


def git(repo, *args):
    """Runs git in repo so that the repository's configuration runs no program: core.fsmonitor is off,
    no pager, no prompt, a small environment."""
    program = shutil.which("git")
    if program is None:
        raise CouldNotRun("git is not on the search path, so the files that would be committed are unknown",
                          "Run the audit with git on the search path.")
    environment = {key: value for key, value in os.environ.items() if key in ("PATH", "HOME", "LANG", "LC_ALL")}
    environment.update(GIT_PAGER="cat", GIT_TERMINAL_PROMPT="0")
    try:
        return subprocess.run([program, "-c", "core.fsmonitor=false", "-C", str(repo), *args], capture_output=True,
                              timeout=20, stdin=subprocess.DEVNULL, env=environment)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise CouldNotRun(f"git could not run: {error}", "Run the audit again; check the Git installation.")


def candidates(repo):
    """Tracked files and untracked files that .gitignore does not exclude, or None outside a Git
    working tree."""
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
    done = git(repo, "ls-files", "-z", "-c", "-o", "--exclude-standard")
    if done.returncode != 0:
        reason = done.stderr.decode("utf-8", "replace").strip().split("\n")[0]
        raise CouldNotRun(f"git ls-files failed: {reason}", "Fix the working tree, or mark it as safe with "
                          "git config --global --add safe.directory <path> when it belongs to another user.")
    return sorted({name for name in done.stdout.decode("utf-8", "replace").split("\0") if name})


def holds_private_key(path):
    try:
        with open(path, "rb") as file:
            return PRIVATE_KEY in file.read(1 << 20)
    except OSError:
        return False


def findings(repo, options):
    """Errors, as rule SEC-1 is a MUST rule."""
    files = candidates(repo)
    if files is None:
        return [{"level": "note", "where": ".", "message": "is no Git working tree; nothing to check"}]
    found = []
    for name in files:
        base = name.rsplit("/", 1)[-1]
        if any(fnmatch.fnmatchcase(base, p) for p in ALLOWED):
            continue
        if any(fnmatch.fnmatchcase(base, p) for p in PATTERNS) or (
                any(fnmatch.fnmatchcase(base, p) for p in KEY_FILES) and holds_private_key(repo / name)):
            found.append({"level": "error", "where": name,
                          "message": "is a file that usually holds a secret and is tracked or not ignored",
                          "hint": f"Treat its content as leaked (revoke or rotate it), then remove {name} from Git "
                                  "and add its pattern to .gitignore; keep placeholders in a template such as .env.example."})
    return found


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv, ID, findings))
