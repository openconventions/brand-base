#!/usr/bin/env python3
"""The check of the kit component agents-entry (rule AGT-3): AGENTS.md of a repository tells agents to
read .agents/handbook.md, and that path resolves to a file, such as the link to the agents' core of the
vendored handbook release.

    python3 check.py <repository> [--options <JSON object>]

Prints one findings object to stdout and exits with 0 (no errors), 1 (errors) or 2 (could not run), as
spec/tooling.md of common says. Python standard library only; reads the repository, writes nothing.
"""

import json
import sys
from pathlib import Path

ID = "agents-entry"
CORE = ".agents/handbook.md"


def version():
    """The version of the release that ships this check, else 0.0.0."""
    try:
        manifest = Path(__file__).resolve().parent.parent.parent / "manifest.json"
        return str(json.loads(manifest.read_text(encoding="utf-8"))["version"])
    except (OSError, ValueError, KeyError, TypeError):
        return "0.0.0"


def findings(repo):
    """Warnings, as rule AGT-3 is a SHOULD rule."""
    found = []
    agents = repo / "AGENTS.md"
    if not agents.is_file():
        found.append({"level": "warning", "where": "AGENTS.md", "message": "is missing",
                      "hint": f"Add AGENTS.md and start it with an instruction to read {CORE}."})
    elif CORE not in agents.read_text(encoding="utf-8", errors="replace"):
        found.append({"level": "warning", "where": "AGENTS.md", "message": f"does not tell agents to read {CORE}",
                      "hint": f"Start AGENTS.md with an instruction to read {CORE}, the agents' core of the handbook."})
    if not (repo / CORE).is_file():
        found.append({"level": "warning", "where": CORE, "message": "does not resolve to a file",
                      "hint": "Run handbook.py apply, which links the agents' core of the vendored handbook release."})
    return found


def main(argv):
    args = argv[1:]
    if len(args) == 3 and args[1] == "--options":
        args = args[:1]
    if len(args) != 1 or not Path(args[0]).is_dir():
        result = {"tool": ID, "version": version(), "command": "check", "target": " ".join(argv[1:2]), "ok": False,
                  "findings": [{"level": "error", "where": "command line", "message": "expects the folder of a repository",
                                "hint": "Run python3 check.py <repository> [--options <JSON object>]."}]}
        print(json.dumps(result, indent=2))
        return 2
    found = findings(Path(args[0]))
    ok = not any(item["level"] == "error" for item in found)
    print(json.dumps({"tool": ID, "version": version(), "command": "check", "target": args[0], "ok": ok,
                      "findings": found}, indent=2, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv))
