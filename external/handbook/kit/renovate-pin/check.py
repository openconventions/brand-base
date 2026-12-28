#!/usr/bin/env python3
"""The check of the kit component renovate-pin (rules DEP-1, DEP-2): the configuration of Renovate extends the
preset of the vendored handbook release, at its place in the handbook's repository (release_dir) and at
exactly that release's version, so the rules of the update service change together with the handbook. In a
public repository it also says whether pull requests carry release notes, because those of private
repositories would become public there. In a repository of the kind infra, which steers live systems, it
switches automatic merging off for every package.

It takes the first file of those that Renovate reads, in Renovate's order, and reads only plain JSON.

    python3 check.py <repository> [--options <JSON object>]

Prints one findings object to stdout and exits with 0 (no errors), 1 (errors) or 2 (could not run), as
spec/tooling.md of common says. Python standard library only; reads the repository, writes nothing.
"""

import json
import os
import stat
import sys
import tomllib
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


ID = "renovate-pin"
# Where Renovate looks for its configuration, in its order; after them, the key renovate of package.json.
FILES = tuple(f"{name}{suffix}" for name in ("renovate.json", ".github/renovate.json", ".gitlab/renovate.json")
              for suffix in ("", "c", "5")) + (".renovaterc", ".renovaterc.json", ".renovaterc.jsonc", ".renovaterc.json5")
DEFAULT = "kit/renovate-preset/default.json"
LIVE = "infra"  # the kind of repositories that steer live systems


def declaration(repo):
    try:
        return parse(tomllib.loads, read_file(repo / "repository.toml").decode("utf-8"))
    except (OSError, ValueError):
        return {}


def configuration(repo):
    """(file, configuration) that Renovate reads; the file is None without one, the configuration when it is
    no JSON."""
    name = next((name for name in FILES if (repo / name).is_file()), None)
    try:
        if name:
            return name, parse(json.loads, read_file(repo / name))
        package = parse(json.loads, read_file(repo / "package.json"))
        if isinstance(package, dict) and "renovate" in package:
            return "package.json", package["renovate"]
    except (OSError, ValueError):
        pass
    return name, None


def merges_itself(configs):
    """Whether configurations, each on top of the one before, let any update merge itself. Only a rule for
    every package switches that off; a later one may switch it on again."""
    on = any(config.get("automerge") is True for config in configs)
    for config in configs:
        rules = config.get("packageRules")
        for rule in rules if isinstance(rules, list) else []:
            if not isinstance(rule, dict):
                continue
            limits = {key: value for key, value in rule.items() if key.startswith(("match", "exclude"))}
            if rule.get("automerge") is True:
                on = True
            elif rule.get("automerge") is False and limits in ({"matchPackageNames": ["*"]}, {"matchPackageNames": ["**"]}):
                on = False
    return on


def findings(repo, options):
    """Warnings, as the rules DEP-1 and DEP-2 are SHOULD rules."""
    found = []

    def warn(where, message, hint, rule="DEP-1"):
        found.append({"level": "warning", "where": where, "rule": rule, "message": message, "hint": hint})

    base, place = str(options.get("handbook_dir", "external/handbook/")), str(options.get("release_dir", "dist/"))
    handbook, declared = repo / base, declaration(repo)
    try:
        manifest = parse(json.loads, read_file(handbook / "manifest.json", 1 << 24))
        name, version = str(manifest["name"]), str(manifest["version"])
    except (OSError, ValueError, KeyError, TypeError):
        warn(base, "holds no handbook release with a manifest", "Vendor the handbook release.")
        return found
    file, config = configuration(repo)
    if file is None:
        warn("renovate.json", "is missing", "Run handbook.py apply, which copies renovate.json of the component "
             "renovate-config.")
        return found
    if config is None:
        warn(file, "is no plain JSON, which this check reads", f"Correct {file}, or write it without comments "
             "and trailing commas; it extends the preset of the handbook release.")
        return found
    config = config if isinstance(config, dict) else {}
    extends = config.get("extends", [])
    presets = [entry for entry in (extends if isinstance(extends, list) else [])
               if isinstance(entry, str) and entry.partition(">")[2].startswith(f"{name}//")]
    # A warning, because the check cannot know whether a source is private; any explicit value is an answer.
    if declared.get("visibility") == "public" and "fetchChangeLogs" not in config:
        warn(file, "does not set fetchChangeLogs in a public repository, so Renovate copies the release notes of "
             "private repositories, such as the handbook's, into public pull requests",
             'Add "fetchChangeLogs": "off"; where every source is public, say so with "fetchChangeLogs": "pr".')
    if not (handbook / DEFAULT).is_file():
        warn(base, f"ships no Renovate preset ({DEFAULT}), so {file} extends nothing",
             "Keep the component renovate-preset in the handbook, or deselect renovate-config and renovate-pin with it.")
    expected = f"github>{name}//{place}{DEFAULT.removesuffix('.json')}#v{version}"
    if not presets:
        warn(file, f"does not extend the Renovate preset of the handbook release {name}", f"Add {expected} to extends.")
    configs = []
    for entry in presets:
        path, _, tag = entry.partition("//")[2].partition("#")
        inner = path.removeprefix(place).removesuffix(".json") + ".json"
        if tag != f"v{version}":
            warn(file, f"extends {entry}, but the vendored handbook release is {version}",
                 f"Raise the tag to #v{version} together with the vendored handbook, in one change.")
        if not path.startswith(place) or (inner != DEFAULT and not (handbook / inner).is_file()):
            warn(file, f"extends {entry}, which the handbook's repository does not hold there: its release lies in "
                 f"{place}", f"Correct the path, such as {expected}.")
        try:
            configs.append(parse(json.loads, read_file(handbook / inner)))
        except (OSError, ValueError):
            pass  # reported above
    kinds = declared.get("kind")
    if isinstance(kinds, list) and LIVE in kinds and merges_itself([c for c in [*configs, config] if isinstance(c, dict)]):
        warn(file, f"lets updates merge themselves, although the repository steers live systems (kind {LIVE})",
             'Add {"matchPackageNames": ["*"], "automerge": false} at the end of packageRules, or explain DEP-2 in '
             'repository.toml with checks = ["renovate-pin"].', "DEP-2")
    return found


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv, ID, findings))
