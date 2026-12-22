#!/usr/bin/env python3
"""The check of the kit component workflow-pins (rule CI-2): every GitHub Actions workflow sets its token's
permissions and `concurrency`, every action or reusable workflow from another repository is pinned by its
full commit SHA, every job that runs steps sets `timeout-minutes` (a job that calls another workflow with
`uses:` has no steps of its own), and every `actions/checkout` step sets `persist-credentials: false`.
It reads the block style of YAML that workflows use, line by line; `uses` in flow style (`{uses: …}`) is
not seen, and a workflow that sets permissions or concurrency only in its jobs counts as setting them.

    python3 check.py <repository> [--options <JSON object>]

Prints one findings object to stdout and exits with 0 (no errors), 1 (errors) or 2 (could not run), as
spec/tooling.md of common says. Python standard library only; reads the repository, writes nothing.
"""

import json
import re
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


ID = "workflow-pins"
USES = re.compile(r"^\s*(?:-\s*)?uses:\s*['\"]?([^'\"\s#]+)", re.M)
PERMISSIONS = re.compile(r"^\s*permissions\s*:", re.M)
PINNED = re.compile(r"@[0-9a-f]{40}$")
CONCURRENCY = re.compile(r"^\s*concurrency\s*:", re.M)
KEY = re.compile(r"^(\s*)([A-Za-z0-9_.-]+)\s*:")
ITEM = re.compile(r"^(\s*)-\s")
NO_CREDENTIALS = re.compile(r"^\s*persist-credentials\s*:\s*['\"]?false['\"]?\s*(#.*)?$", re.M)


def indent(line):
    return len(line) - len(line.lstrip(" "))


def jobs(lines):
    """(line number, name, lines of its block) of every job under the top-level `jobs:`."""
    start = next((i for i, line in enumerate(lines) if re.match(r"^jobs\s*:\s*(#.*)?$", line)), None)
    if start is None:
        return []
    found, depth = [], None
    for i in range(start + 1, len(lines)):
        line = lines[i]
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if indent(line) == 0:
            break
        key = KEY.match(line)
        if depth is None and key:
            depth = indent(line)
        if key and indent(line) == depth:
            found.append([i + 1, key[2], []])
        elif found:
            found[-1][2].append(line)
    return [(number, name, block) for number, name, block in found]


def checkout_steps(lines):
    """(line number, lines of the step) of every step that uses actions/checkout."""
    found = []
    for i, line in enumerate(lines):
        match = USES.match(line)
        if not match or not match[1].startswith("actions/checkout@"):
            continue
        top = i
        while top >= 0 and not (ITEM.match(lines[top]) and indent(lines[top]) <= indent(line)):
            top -= 1
        if top < 0:
            continue
        dash, end = indent(lines[top]), top + 1
        while end < len(lines) and (not lines[end].strip() or (indent(lines[end]) > dash)):
            end += 1
        found.append((i + 1, lines[top:end]))
    return found


def findings(repo, options):
    """Errors for an unpinned action and a token without permissions, which the audit turns into warnings
    for the SHOULD rule CI-2 unless the organisation lists this check in [kit] strict; warnings for the
    rest."""
    found = []
    folder = repo / ".github/workflows"
    for path in sorted([*folder.glob("*.yml"), *folder.glob("*.yaml")]) if folder.is_dir() else []:
        where = path.relative_to(repo).as_posix()
        text = path.read_text(encoding="utf-8", errors="replace")
        if not PERMISSIONS.search(text):
            found.append({"level": "error", "where": where, "message": "sets no permissions for its token",
                          "hint": "Add `permissions: contents: read` at the top level and grant more only to the "
                                  "jobs that need it."})
        for line, match in ((text.count("\n", 0, m.start()) + 1, m) for m in USES.finditer(text)):
            target = match[1]
            if target.startswith(("./", "docker://")) or PINNED.search(target):
                continue
            found.append({"level": "error", "where": f"{where}:{line}", "message": f"uses {target}, which is not "
                          "pinned by a full commit SHA", "hint": "Pin it as owner/repo@<40-character SHA> # vX.Y.Z; "
                          "an update service keeps the pin current."})
        if not CONCURRENCY.search(text):
            found.append({"level": "warning", "where": where, "message": "sets no concurrency, so an older run "
                          "for the same branch is not cancelled by a newer one",
                          "hint": "Add `concurrency: { group: ${{ github.workflow }}-${{ github.ref }}, "
                                  "cancel-in-progress: true }`, with cancel-in-progress false for a release."})
        lines = text.split("\n")
        for number, name, block in jobs(lines):
            own = [line for line in block if indent(line) == min((indent(b) for b in block if b.strip()), default=0)]
            keys = {KEY.match(line)[2] for line in own if KEY.match(line)}
            if "steps" in keys and "timeout-minutes" not in keys:
                found.append({"level": "warning", "where": f"{where}:{number}", "message": f"job {name} sets no "
                              "timeout-minutes", "hint": f"Add `timeout-minutes:` to the job {name}, such as 20."})
        for number, step in checkout_steps(lines):
            if not NO_CREDENTIALS.search("\n".join(step)):
                found.append({"level": "warning", "where": f"{where}:{number}", "message": "checks out with "
                              "persist-credentials left on, so the token stays in .git/config for later steps",
                              "hint": "Add `with: persist-credentials: false` to the checkout step, and give a "
                                      "later step that needs the token its own."})
    return found


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv, ID, findings))
