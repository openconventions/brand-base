#!/usr/bin/env python3
"""The check of the kit component deny-rules (rule SEC-1): the Claude Code settings of the repository deny
its file tools reading .env files and private keys. A warning names those four rules where nothing
covers them; a note lists every other rule of the settings of the component claude-settings in the same
release that the repository's settings lack, since apply never changes a settings file that exists. A
broader rule covers a narrower one, and an exemption with ! is never missing: a repository may deny
more. A repository with a .sops.yaml gets a warning when the rules against decrypting with sops or age
are among them.

    python3 check.py <repository> [--options <JSON object>]

Prints one findings object to stdout and exits with 0 (no errors), 1 (errors) or 2 (could not run), as
spec/tooling.md of common says. Python standard library only; reads the repository, writes nothing.
"""

import json
import os
import re
import stat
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


ID = "deny-rules"
REQUIRED = ("Read(**/.env)", "Read(**/.env.*)", "Read(**/*.pem)", "Read(**/*.key)")
KIT_SETTINGS = Path(__file__).resolve().parent.parent / "claude-settings" / "settings.json"
DECRYPTING = ("Bash(sops ", "Bash(* sops ", "Bash(age ", "Bash(* age ")


def kit_rules():
    """permissions.deny of the component claude-settings of the release that ships this check, or [] when
    the handbook leaves that component out."""
    try:
        deny = json.loads(KIT_SETTINGS.read_text(encoding="utf-8"))["permissions"]["deny"]
    except (OSError, ValueError, KeyError, TypeError):
        return []
    return [rule for rule in deny if isinstance(rule, str)] if isinstance(deny, list) else []


def split(rule):
    """(tool, pattern) of a permission rule; the pattern is None for a rule about the whole tool."""
    tool, bracket, pattern = rule.partition("(")
    return tool, pattern.removesuffix(")") if bracket else None


def anchor(pattern):
    """Where a path pattern starts: at the root of the system, in the home folder, else in the project."""
    return pattern[:2] if pattern.startswith(("//", "~/")) else ""


def covers(broad, narrow):
    """Whether a deny rule denies all that another one does. For Bash, * is any text; in a path, ** crosses
    folders, * does not, and a pattern without a slash counts in every folder. When in doubt, it says no."""
    (tool, pattern), (other, wanted) = split(broad), split(narrow)
    if broad == narrow or tool != other or wanted is None or pattern is None or pattern.startswith("!"):
        return broad == narrow or (tool == other and pattern is None)
    if tool == "Bash":
        pattern, wanted = (re.sub(r":\*$", " *", text) for text in (pattern, wanted))
        return re.fullmatch(".*".join(map(re.escape, pattern.split("*"))), wanted) is not None
    if anchor(pattern) != anchor(wanted):
        return False
    pattern, wanted = (text if "/" in text else f"**/{text}" for text in (pattern, wanted))
    # The narrow pattern as one path it stands for: a name that only a star matches, ** as two folders.
    path = wanted.replace("**", "\0/\0").replace("*", "\0")
    regex = "".join({"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*"}.get(part, re.escape(part))
                    for part in re.split(r"(\*\*/|\*\*|\*)", pattern))
    return re.fullmatch(regex, path) is not None


def findings(repo, options):
    """Warnings: the deny rules help to follow SEC-1, but missing ones leak nothing by themselves."""
    try:
        settings = parse(json.loads, read_file(repo / ".claude/settings.json"))
    except OSError:
        return [{"level": "warning", "where": ".claude/settings.json", "message": "is missing",
                 "hint": "Run handbook.py apply, which copies the settings of the component claude-settings."}]
    except ValueError:
        return [{"level": "warning", "where": ".claude/settings.json", "message": "is no valid JSON",
                 "hint": "Correct .claude/settings.json."}]
    permissions = settings.get("permissions") if isinstance(settings, dict) else None
    deny = permissions.get("deny", []) if isinstance(permissions, dict) else None
    if not isinstance(deny, list):
        return [{"level": "warning", "where": ".claude/settings.json",
                 "message": "is no settings file with a list permissions.deny",
                 "hint": "Write permissions.deny as a list of rules, as the component claude-settings does."}]
    deny = [rule for rule in deny if isinstance(rule, str)]

    def denied(rule):
        """Whether a rule covers this one and no exemption with ! after it takes all of that back."""
        result = False
        for tool, pattern in map(split, deny):
            if pattern and pattern.startswith("!"):
                result = result and not covers(f"{tool}({pattern[1:]})", rule)
            else:
                result = result or covers(tool if pattern is None else f"{tool}({pattern})", rule)
        return result

    missing = [rule for rule in REQUIRED if not denied(rule)]
    found = [{"level": "warning", "where": ".claude/settings.json", "message": "does not deny "
              + ", ".join(missing), "hint": "Add them to permissions.deny, each also as Edit(…), and remove an exemption with ! that "
              "takes one back."}] if missing else []
    lacking = [rule for rule in kit_rules() if "(!" not in rule and not denied(rule) and rule not in missing]
    decrypting = [rule for rule in lacking if rule.startswith(DECRYPTING)]
    if decrypting and (repo / ".sops.yaml").is_file():
        found.append({"level": "warning", "where": ".claude/settings.json",
                      "message": "does not deny decrypting with sops or age, although the repository has a .sops.yaml: "
                                 + ", ".join(decrypting),
                      "hint": "Add these rules of the component claude-settings to permissions.deny."})
        lacking = [rule for rule in lacking if rule not in decrypting]
    if lacking:
        found.append({"level": "note", "where": ".claude/settings.json",
                      "message": "lacks these rules of the component claude-settings, which apply does not add to "
                                 "a settings file that exists: " + ", ".join(lacking),
                      "hint": "Add the rules to permissions.deny, keeping each exemption with ! after the rule "
                              "it exempts from."})
    return found


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv, ID, findings))
