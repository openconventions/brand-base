#!/usr/bin/env python3
"""The check of the kit component workflow-pins (rule CI-2): every GitHub Actions workflow sets its token's
permissions, never `write-all`, and `concurrency`, none runs on `pull_request_target`, every action or
reusable workflow from another repository is pinned by its full commit SHA and every `docker://` image by
its digest, also in the repository's own actions below `.github/actions/`, every job that runs steps sets
`timeout-minutes` (a job that calls another workflow with `uses:` has no steps of its own), and every
`actions/checkout` step sets `persist-credentials: false`.
It reads the block style of YAML that workflows use, line by line, without the text of block scalars such as
`run: |`. What it does not see: `uses` or `permissions` in flow style (`{uses: …}`) or behind an alias (`*x`),
a trigger behind an alias, a workflow that sets permissions or concurrency only in some of its jobs, single
write rights that a workflow gives every job, own actions in another folder, and the image of a `container:`.
A quoted or plain text that goes on over several lines can look like a key to it. A linked folder of
workflows or actions is a warning and is not read.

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


ID = "workflow-pins"
# A key, plain or in quotes, with its value on the same line or alone on the next one, behind an anchor or not.
VALUE = r"""(?:[ \t]*(?:\#[^\n]*)?\n[ \t]+|[ \t]+)(?:&\S+[ \t]+)?['"]?"""
USES = re.compile(r"""^[ \t]*(?:-[ \t]+)*(?:uses|'uses'|"uses")[ \t]*:""" + VALUE + r"""([^'"\s#&]+)""", re.M)
PERMISSIONS = re.compile(r"""^[ \t]*(['"]?)permissions\1[ \t]*:""", re.M)
WRITE_ALL = re.compile(PERMISSIONS.pattern + VALUE + r"write-all\b", re.M)
SCALAR = re.compile(r"""^([ \t]*(?:-[ \t]+)*)([^\s#][^#]*:[ \t]+)?(?:&\S+[ \t]+)?[|>][-+0-9]*[ \t]*(?:\#.*)?$""")
PINNED = re.compile(r"@[0-9a-f]{40}$")
IMAGE = re.compile(r"^docker://.+@sha256:[0-9a-f]{64}$")
ON = re.compile(r"^(?:on|'on'|\"on\")[ \t]*:")
FOREIGN = "pull_request_target"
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


def without_scalars(text):
    """The text of a workflow with the lines of its block scalars (`run: |`) left empty: they are no YAML."""
    lines, column = [], None
    for line in text.removeprefix("\ufeff").split("\n"):
        if column is not None and (not line.strip() or indent(line) > column):
            lines.append("")
            continue
        scalar = SCALAR.match(line.rstrip("\r"))
        column = None
        if scalar:  # its text is indented deeper than the key, or than the dash of an item without one
            column = len(scalar[1]) if scalar[2] else indent(line)
        lines.append(line)
    return "\n".join(lines)


def checkout_steps(text):
    """(line number, lines of the step) of every step that uses actions/checkout."""
    found, lines = [], text.split("\n")
    for match in USES.finditer(text):
        if not match[1].startswith("actions/checkout@"):
            continue
        i = text.count("\n", 0, match.start())
        line = lines[i]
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


def flow_names(text):
    """The items of a flow list, or the keys of a flow mapping, in the first level of text such as
    `[push, pull_request]` or `{ push: { branches: [main] } }`; a plain word is the only name."""
    names, depth, value = [], 0, False
    for token in re.findall(r"""'[^']*'|"[^"]*"|[\[\]{},:]|[^\s\[\]{},:'"]+""", text):
        if token in "[{":
            depth += 1
        elif token in "]}":
            depth -= 1
        elif token in ",:" and depth <= 1:
            value = token == ":"
        elif depth <= 1 and not value and token not in ",:":
            names.append(token.strip("'\""))
    return names


def runs_on_target(lines):
    """The number of the line of the trigger pull_request_target in the block `on:`, or None."""
    start = next((i for i, line in enumerate(lines) if ON.match(line)), None)
    if start is None:
        return None
    head = re.sub(r"^\s*&\S+", "", ON.sub("", re.sub(r"(^|\s)#.*", "", lines[start])))  # without an anchor
    block = [(start + 1, head)]
    for number, line in enumerate(lines[start + 1:], start + 2):
        code = re.sub(r"(^|\s)#.*", "", line)
        if code.strip() and indent(code) == 0 and not code.startswith(("-", "]", "}")):
            break
        block.append((number, code))
    inner = [(number, code) for number, code in block[1:] if code.strip()]
    if head.strip() or inner and inner[0][1].strip()[0] in "[{":
        # a word, or a list or mapping in flow style, which may go on over the next lines
        return start + 1 if FOREIGN in flow_names("\n".join(code for _, code in block)) else None
    for number, code in inner:
        name = re.match(r"""(?:-[ \t]+)?(['"]?)([\w-]+)\1[ \t]*(?::|$)""", code.strip())
        if indent(code) == indent(inner[0][1]) and name and name[2] == FOREIGN:
            return number
    return None


def unpinned(where, text):
    """An error for every `uses` that names a tag or a branch, which can be moved."""
    found = []
    for match in USES.finditer(text):
        target, line = match[1], text.count("\n", 0, match.start()) + 1
        if target.startswith("./") or PINNED.search(target) or IMAGE.match(target):
            continue
        image = target.startswith("docker://")
        found.append({"level": "error", "where": f"{where}:{line}", "message": f"uses {target}, which is not "
                      f"pinned by {'its digest' if image else 'a full commit SHA'}", "hint": "Pin it as "
                      + ("docker://image:tag@sha256:<digest>" if image else "owner/repo@<40-character SHA> # vX.Y.Z")
                      + "; an update service keeps the pin current."})
    return found


def unsafe_checkouts(where, text):
    return [{"level": "warning", "where": f"{where}:{number}", "message": "checks out with "
             "persist-credentials left on, so the token stays in .git/config for later steps",
             "hint": "Add `with: persist-credentials: false` to the checkout step, and give a "
                     "later step that needs the token its own."}
            for number, step in checkout_steps(text) if not NO_CREDENTIALS.search("\n".join(step))]


def findings(repo, options):
    """Errors for an unpinned action, a token without permissions or with all of them, and
    pull_request_target; warnings for the rest."""
    found = []

    def read(path):
        """(path in the repository, text) of a workflow or action; a warning and no text when it has none."""
        where = path.relative_to(repo).as_posix()
        try:
            return where, without_scalars(read_file(path).decode("utf-8", "replace"))
        except OSError:
            found.append({"level": "warning", "where": where, "message": "cannot be read as a file of at most 1 MiB",
                          "hint": f"Make {where} an ordinary file."})
            return where, None

    def linked(folder):
        """Whether a folder is, or lies behind, a symbolic link, with a warning: it may lead anywhere."""
        link = next((path for path in (repo / ".github", folder) if path.is_symlink()), None)
        if link and folder.is_dir():
            found.append({"level": "warning", "where": folder.relative_to(repo).as_posix(), "message": "is, or lies "
                          "behind, a symbolic link, so its files were not checked", "hint": "Make it a real folder."})
        return link is not None

    actions = repo / ".github/actions"
    for path in sorted(actions.rglob("*")) if actions.is_dir() and not linked(actions) else []:  # follows no link
        if path.is_symlink() and path.is_dir():
            linked(path)
        if path.name not in ("action.yml", "action.yaml"):
            continue
        where, text = read(path)
        if text is None:
            continue
        found += unpinned(where, text) + unsafe_checkouts(where, text)
    folder = repo / ".github/workflows"
    for path in sorted([*folder.glob("*.yml"), *folder.glob("*.yaml")]) if folder.is_dir() and not linked(folder) else []:
        where, text = read(path)
        if text is None:
            continue
        if not PERMISSIONS.search(text):
            found.append({"level": "error", "where": where, "message": "sets no permissions for its token",
                          "hint": "Add `permissions: contents: read` at the top level and grant more only to the "
                                  "jobs that need it."})
        for match in WRITE_ALL.finditer(text):
            found.append({"level": "error", "where": f"{where}:{text.count(chr(10), 0, match.start()) + 1}",
                          "message": "gives its token every right (write-all)",
                          "hint": "Name only the rights that the job needs, such as `contents: read`."})
        lines = text.split("\n")
        target = runs_on_target(lines)
        if target:
            found.append({"level": "error", "where": f"{where}:{target}", "message": "runs on pull_request_target, "
                          "which gives a run for foreign code the rights and secrets of the repository",
                          "hint": "Use pull_request instead."})
        found += unpinned(where, text)
        if not CONCURRENCY.search(text):
            found.append({"level": "warning", "where": where, "message": "sets no concurrency, so an older run "
                          "for the same branch is not cancelled by a newer one",
                          "hint": "Add `concurrency: { group: ${{ github.workflow }}-${{ github.ref }}, "
                                  "cancel-in-progress: true }`, with cancel-in-progress false for a release."})
        for number, name, block in jobs(lines):
            own = [line for line in block if indent(line) == min((indent(b) for b in block if b.strip()), default=0)]
            keys = {KEY.match(line)[2] for line in own if KEY.match(line)}
            if "steps" in keys and "timeout-minutes" not in keys:
                found.append({"level": "warning", "where": f"{where}:{number}", "message": f"job {name} sets no "
                              "timeout-minutes", "hint": f"Add `timeout-minutes:` to the job {name}, such as 20."})
        found += unsafe_checkouts(where, text)
    return found


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv, ID, findings))
