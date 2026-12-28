#!/usr/bin/env python3
"""The check of the kit component update-gate (rule CI-3).

An update service such as Renovate merges routine updates once every check of its branch is green,
and it counts a skipped step as green. So every workflow that runs for the service's branches (a push
filter on `renovate/**`) must run the whole gate itself, as one step whose `run` is exactly the gate
command, optionally prefixed by `nix develop --command`; neither that step nor its job has a
condition, lets a failure pass or uses a shell of its own; the push trigger has no path filter; and
outside jobs that run only for version tags the workflow has no secrets and no write rights. No workflow
uses `pull_request_target`: it runs with the rights of the repository, and on the main branch instead of
the update unless it checks out foreign code. A repository with a Renovate configuration but no such
workflow gets a warning: Renovate then merges nothing by itself. A defect of a workflow that runs for
those branches is an error; a workflow that cannot be read is a warning. Each finding about a workflow carries an aspect, gate (does the whole gate run) or safety (secrets, write rights), so that a
repository that splits its gate on purpose explains only `update-gate:gate`. Needs PyYAML
(requirements of the component). The check finds mistakes in workflows the organisation writes
itself; it is no security boundary, and a workflow written to deceive it can.

    python3 check.py <repository> [--options <JSON object>]

Prints one findings object to stdout and exits with 0 (no errors), 1 (errors) or 2 (could not run), as
spec/tooling.md of common says. Reads the repository, writes nothing.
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


ID = "update-gate"
RULE = "CI-3"
SECRETS = re.compile(r"\$\{\{[^}]*\bsecrets\b")
TAG_ONLY = "startsWith(github.ref,'refs/tags/v')"


def as_list(value):
    return [] if value is None else value if isinstance(value, list) else [value]


def gate_line(command):
    """The one line a gate step may run: the command, optionally inside the Nix dev shell."""
    commands = {command, "./" + command.removeprefix("./")}
    alternatives = "|".join(re.escape(c) for c in sorted(commands))
    return re.compile(rf"^(?:nix develop(?: --no-write-lock-file)? (?:--command|-c) )?(?:{alternatives})$")


def tag_only(job):
    """A job whose whole condition is startsWith(github.ref, 'refs/tags/v'), such as publishing."""
    condition = job.get("if")
    if not isinstance(condition, str):  # a mapping of YAML aliases would grow without end as text
        return False
    condition = re.sub(r"\s+", "", condition).removeprefix("${{").removesuffix("}}")
    return condition == TAG_ONLY


def triggers(on):
    """The triggers of a workflow as {event: settings}; `on` may be a word, a list or a mapping."""
    if isinstance(on, str):
        return {on: {}}
    if isinstance(on, list):
        return {str(event): {} for event in on}
    return {str(event): settings if isinstance(settings, dict) else {} for event, settings in on.items()} \
        if isinstance(on, dict) else {}


def glob(pattern):
    """A regular expression for one of GitHub's branch patterns: `*` stops at `/`, `**` does not."""
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**", i):
            out, i = out + ".*", i + 2
        elif pattern[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif pattern[i] == "?":
            out, i = out + ".", i + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    return re.compile(out + r"\Z")


def matches(patterns, branch="renovate/update"):
    """Whether GitHub's branch patterns, read in order with `!` for exclusions, take a branch of the
    update service."""
    taken = False
    for pattern in map(str, as_list(patterns)):
        negated = pattern.startswith("!")
        if glob(pattern[1:] if negated else pattern).match(branch):
            taken = not negated
    return taken


MAIN_BRANCHES = ("main", "master", "trunk", "develop")  # the usual names of the branch that updates go to
UPDATED = ("opened", "synchronize")  # a pull request of the service, and each change of its branch


def misses(settings):
    """The states of a pull request, of those in UPDATED, for which a pull_request trigger does not run."""
    named = [name for name in as_list(settings["types"]) if isinstance(name, str)] if "types" in settings else UPDATED
    return set(UPDATED) - set(named)


# Patterns that name no main branch: release/**, hotfix-1.2, v*, 1.x, v[0-9]+.*
OTHER_BRANCHES = re.compile(r"(?:releases?|hotfix(?:es)?|support|maintenance|backports?)[/-].*"
                            r"|v?(?:\d|\[0-9\]|\*+\.|(?<=v)\*)[\d.*xX+\[\]-]*")


def remote_main(repo):
    """[the main branch of the remote origin], as far as this clone knows it."""
    try:
        text = read_file(repo / ".git/refs/remotes/origin/HEAD").decode("utf-8")
    except (OSError, ValueError):
        return []
    return [text.strip().removeprefix("ref: refs/remotes/origin/")]


def for_main(settings, known):
    """Whether the filter of a pull_request trigger, which names the target, may take the main branch, whose
    name the check does not know for sure: any name counts that is not clearly another branch."""
    names = [*MAIN_BRANCHES, *known]
    if "branches" in settings:
        names += [pattern.replace("*", "x").replace("?", "x") for pattern in as_list(settings["branches"])
                  if isinstance(pattern, str) and not pattern.startswith("!") and not OTHER_BRANCHES.fullmatch(pattern)]
        return any(matches(settings["branches"], name) for name in names)
    return not all(matches(settings.get("branches-ignore"), name) for name in names)


def gates_main(triggers_):
    """Whether triggers of service_triggers surely run for updates: not where main or master is ignored."""
    return any(event != "pull_request" or not any(matches(settings.get("branches-ignore"), name)
                                                  for name in MAIN_BRANCHES[:2])
               for event, settings in triggers_.items())


def service_triggers(on, known=()):
    """The triggers under which the workflow may run for the update service's branches: its pull requests,
    or pushes to its branches. pull_request_target is none: problems reports it."""
    found = {}
    for event, settings in triggers(on).items():
        if event == "pull_request":
            if for_main(settings, known) and len(misses(settings)) < len(UPDATED):
                found[event] = settings
        elif event == "push":
            if "branches" in settings:
                runs = matches(settings["branches"])
            elif "branches-ignore" in settings:
                runs = not matches(settings["branches-ignore"])
            else:
                runs = not {"tags", "tags-ignore"} & set(settings)  # filtered by tags only: no branch
            if runs:
                found[event] = settings
    return found


def holds_secrets(node):
    """Whether a part of the workflow refers to secrets; each node is visited once, so YAML aliases
    that share nodes cannot make the walk grow."""
    seen, stack = set(), [node]
    while stack:
        item = stack.pop()
        if id(item) in seen:
            continue
        seen.add(id(item))
        if isinstance(item, dict):
            if "secrets" in item:
                return True
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)
        elif isinstance(item, str) and SECRETS.search(item):
            return True
    return False


def read_only(permissions):
    if permissions is None:
        return True
    if isinstance(permissions, str):
        return permissions == "read-all"
    return isinstance(permissions, dict) and set(map(str, permissions.values())) <= {"read", "none"}


def own_defaults(workflow, job):
    """Whether the workflow or the job sets a default shell or working directory for its steps."""
    return any(isinstance(scope.get("defaults"), dict) and isinstance(scope["defaults"].get("run"), dict)
               and {"shell", "working-directory"} & set(scope["defaults"]["run"]) for scope in (workflow, job))


def predecessors(jobs, name):
    """Every job that a job needs, directly or through others."""
    found, stack = set(), [name]
    while stack:
        job = jobs.get(stack.pop())
        for need in map(str, as_list(job.get("needs")) if isinstance(job, dict) else []):
            if need not in found:
                found.add(need)
                stack.append(need)
    return found


def problems(workflow, gate, command, known=()):
    """The findings' messages, hints and aspects for one workflow that runs for the update service's
    branches, or None for a workflow that does not: gate for whether the whole gate runs, safety for
    secrets and write rights. pull_request_target is reported in any workflow."""
    found, on = [], workflow.get("on", workflow.get(True))
    if "pull_request_target" in triggers(on):
        found.append(("runs on pull_request_target, with the rights of the repository and without testing the "
                      "update: it checks out the main branch, or foreign code with those rights",
                      "Use pull_request instead.", "safety"))
    relevant = service_triggers(on, known)
    if not relevant:
        return found or None
    if "pull_request" in relevant and misses(relevant["pull_request"]):
        found.append(("does not run for every state of an update's pull request",
                      "Remove types from the pull_request trigger, or name opened and synchronize.", "gate"))
    if any({"paths", "paths-ignore"} & set(settings) for settings in relevant.values()):
        found.append(("filters the runs for the update service's branches by changed paths, so some updates "
                      "run no gate", "Remove paths and paths-ignore from those triggers.", "gate"))
    jobs = workflow.get("jobs") if isinstance(workflow.get("jobs"), dict) else {}
    branch_jobs = {name: job for name, job in jobs.items() if isinstance(job, dict) and not tag_only(job)}
    # A job's permissions replace the workflow's; without either, the token has the repository's default.
    limited = bool(branch_jobs) and all(
        read_only(job["permissions"]) if "permissions" in job
        else "permissions" in workflow and read_only(workflow["permissions"])
        for job in branch_jobs.values())
    if not limited:
        found.append(("does not limit its token to read rights outside jobs that run only for version tags",
                      "Set `permissions: contents: read` at the top level and give write rights only to jobs "
                      "whose whole condition is startsWith(github.ref, 'refs/tags/v').", "safety"))
    outside = {key: value for key, value in workflow.items() if key not in ("jobs", "on", True)}
    if holds_secrets(outside) or any(holds_secrets(job) for job in branch_jobs.values()):
        found.append(("uses secrets outside jobs that run only for version tags",
                      "Remove the secrets from the jobs that run for the update service's branches.", "safety"))
    conditional = {name for name, job in jobs.items() if isinstance(job, dict) and "if" in job}
    ok = any(
        isinstance(step, dict)
        and isinstance(step.get("run"), str)
        and gate.match(step["run"].strip())
        and not {"if", "continue-on-error"} & set(job)
        and not {"if", "continue-on-error", "shell", "working-directory"} & set(step)
        and not own_defaults(workflow, job)
        and not predecessors(jobs, name) & conditional  # a skipped need skips the gate, and green it counts
        for name, job in branch_jobs.items()
        for step in as_list(job.get("steps"))
    )
    if not ok:
        found.append(("has no unconditional step that runs the whole gate",
                      f"Add a step of its own whose run is exactly `{command}`, optionally after "
                      "`nix develop --command `, without if, continue-on-error or shell, in a job without a "
                      "condition, a default shell or a need on a job with a condition. A further check, such as one for "
                      "advisories, can be a job of the workflow that runs the gate instead.", "gate"))
    return found


RENOVATE_FILES = tuple(f"{name}{suffix}" for name in ("renovate.json", ".github/renovate.json", ".gitlab/renovate.json")
                       for suffix in ("", "c", "5")) + (".renovaterc", ".renovaterc.json", ".renovaterc.jsonc",
                                                        ".renovaterc.json5")


def configured(repo):
    """Whether the repository has a configuration of Renovate in one of the places that it reads."""
    try:
        package = parse(json.loads, read_file(repo / "package.json"))
    except (OSError, ValueError):
        package = {}
    return any((repo / name).is_file() for name in RENOVATE_FILES) or (isinstance(package, dict) and "renovate" in package)


def findings(repo, options):
    try:
        import yaml  # declared in requirements; imported here so a missing package becomes exit 2
    except ImportError:
        raise CouldNotRun("PyYAML is not installed in the Python that runs the audit",
                          "Install the requirements of the check (pyyaml>=6) into that Python.")

    command = str(options.get("check_command", "scripts/check"))
    gate = gate_line(command)
    found, gate_found = [], False  # whether a workflow for the service's branches is there, good or not
    folder, known = repo / ".github" / "workflows", remote_main(repo)
    for path in sorted([*folder.glob("*.yml"), *folder.glob("*.yaml")]) if folder.is_dir() else []:
        where = path.relative_to(repo).as_posix()
        try:
            workflow = yaml.safe_load(read_file(path).decode("utf-8"))
        except (OSError, UnicodeDecodeError, ValueError, RecursionError, yaml.YAMLError) as error:
            gate_found = True  # unknown: no second finding
            found.append(
                {
                    "level": "warning",
                    "where": where,
                    "rule": RULE,
                    "message": f"cannot be read as YAML ({type(error).__name__})",
                    "hint": f"Fix the YAML of {where}.",
                }
            )
            continue
        if not isinstance(workflow, dict):
            continue
        result = problems(workflow, gate, command, known)
        if result is None:
            continue
        gate_found = gate_found or gates_main(service_triggers(workflow.get("on", workflow.get(True)), known))
        for message, hint, aspect in result:  # a defect: an error, which the audit counts by the rule's level
            found.append({"level": "error", "where": where, "rule": RULE, "aspect": aspect, "message": message,
                          "hint": hint})
    if configured(repo) and not gate_found:
        found.append(
            {
                "level": "warning",
                "where": ".github/workflows",
                "rule": RULE,
                "aspect": "gate",
                "message": "no workflow runs for the update service's branches, so it merges nothing by itself",
                "hint": "Add the check workflow of the kit (check-workflow) with check_on for renovate/**.",
            }
        )
    return found


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv, ID, findings))
