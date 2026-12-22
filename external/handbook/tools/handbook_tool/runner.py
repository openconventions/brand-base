"""The runner of the checks of the kit (spec/tooling.md of common): it runs them from the auditor's
own release, isolated from the audited repository, with limits of time and output."""

import json
import os
import posixpath
import re
import signal
import subprocess
import sys
import threading
from pathlib import Path

from jsonschema import Draft202012Validator

from .base import CHECK_ENVIRONMENT, KIT_FILE, REPOSITORY_FILE, TOOL_ROOT, Findings
from .files import applies, load_schemas, safe_path
from .labels import advice, english, say
from .profile import ReleaseHandbook

CHECK_SECONDS = 60  # the time limit of one check
CHECK_OUTPUT = 1 << 20  # at most 1 MiB of each output stream of a check
IN_A_REPOSITORY = "the release lies in an audited repository and this tool is not its own"


def own_release(hb, tmp, repos):
    """(release, reason): the auditor's own handbook release, from which alone checks run, or None and
    why no check runs. A release given to audit counts if it lies outside every audited repository, whose
    files are input and never code, or if this very tool runs from it, as when a repository audits itself with
    its vendored release: whoever started the tool has trusted that release already. A profile is built into
    the temporary folder tmp."""
    if isinstance(hb, ReleaseHandbook):
        if hb.dir != TOOL_ROOT and any(hb.dir.is_relative_to(Path(repo).resolve()) for repo in repos):
            return None, IN_A_REPOSITORY
        return hb.dir, None
    saved, hb.findings = hb.findings, Findings()  # the build's notes are not findings of the audit
    try:
        folder = Path(tmp) / "release"
        folder.mkdir()
        hb.write(folder)
        return folder.resolve(), None
    except Exception as error:  # noqa: BLE001 - reported as one finding, the audit goes on
        say(saved, "error", "kit", "release_not_built", error=f"{type(error).__name__}: {error}")
        return None, "the handbook release could not be built"
    finally:
        hb.findings = saved


def check_components(hb, release):
    """The checks of the auditor's own release: the entries of its kit.json, or, when no check runs,
    the check components of the handbook."""
    if release is not None:
        try:
            kit = json.loads((release / KIT_FILE).read_text(encoding="utf-8"))
            return [c for c in kit["components"] if c.get("kind") == "check"]
        except (OSError, ValueError, KeyError, TypeError):
            return []
    return [{"id": c.id, "applies_to": c.meta["applies_to"], "implements": c.meta.get("implements", []),
             **({"network": True} if c.meta.get("network") else {})}
            for c in hb.kit_components() if c.meta["kind"] == "check"]


def run_checks(hb, checks, repo, name, declaration, result, silenced, outside=frozenset(), explained=frozenset()):
    """Runs the checks of the auditor's own release that apply to the repository (spec/kit.md) and
    adds their findings; checks is (release, reason why none runs, whether checks that need the network
    run). The repository only chooses which checks apply (its kinds, visibility and kit.deselect); it
    never provides code, and the options come from the handbook, except the parameters that the handbook
    declares per repository, which take the repository's value from its declaration (repository_options).
    A check also runs where the repository deviates from the rules it checks: only its findings about
    those rules become notes. Every check of the handbook appears in the report, a skipped one with its
    reason."""
    release, reason, network = checks
    needs_network = "needs the network; audit --network runs it"
    deselected = set((declaration or {}).get("kit", {}).get("deselect", []))
    for component in check_components(hb, release if reason is None else None):
        implements = component.get("implements", [])
        why = ("deselected in repository.toml" if component["id"] in deselected else
               "does not apply to the repository" if not applies(component["applies_to"], declaration) else
               reason if reason is not None else
               "the rules it checks do not apply to the repository" if implements and set(implements) <= outside
               else needs_network if component.get("network") and not network
               else None)
        must = [rule for rule in implements if rule in hb.rules and hb.rules[rule].level == "MUST"
                and rule not in outside]
        if component["id"] in deselected and must:  # no deviation, but nothing checks the MUST rule then
            say(hb.findings, "warning", f"{name}/{REPOSITORY_FILE}", "check_deselected_must", check=component["id"],
                rules=", ".join(must), repository=name)
        if why:
            result["checks"].append({"component": component["id"], "status": "skipped", "reason": why})
            if why in (reason, needs_network):  # it applies here, but this audit did not look
                hb.checks_not_run.add(component["id"])
        else:
            component = {**component, "options": repository_options(hb, component.get("options", {}), declaration)}
            result["checks"].append(run_check(hb, release, repo, name, component, silenced, explained))


def repository_options(hb, options, declaration):
    """The options of a check with the repository's own values of the parameters that the handbook declares
    per repository (spec/rules.md), such as check_command; only for options the check has, only text, and
    only values within the enum of the parameter. Every other option keeps the handbook's value."""
    table, own = hb.parameter_table(), (declaration or {}).get("params", {})

    def describes(name):
        value = own.get(name)
        return (isinstance(value, str) and table.get(name, {}).get("per_repository")
                and value in table[name].get("enum", [value]))

    return {name: own[name] if describes(name) else value for name, value in options.items()}


def search_path(repo):
    """PATH for a check: absolute, non-empty entries outside the audited repository, so that no
    command of the repository is found by name."""
    entries = [entry for entry in os.environ.get("PATH", "").split(os.pathsep)
               if entry and os.path.isabs(entry) and not Path(entry).resolve().is_relative_to(repo)]
    return os.pathsep.join(entries)


def end_group(process):
    """Ends the check and every process it started. On POSIX the check leads a session of its own,
    whose process group is killed; on Windows the standard library ends only the check itself, not
    processes it started (a documented limit)."""
    if os.name == "nt":
        if process.poll() is None:
            process.kill()
        return
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def run_check(hb, release, repo, name, component, silenced=None, explained=frozenset()):
    """Runs one check of the auditor's release on a repository, which is read-only input, and merges
    its findings; a check that fails to run or misbehaves becomes one error. A finding that names a rule
    the repository deviates from becomes a note, and an error becomes a warning unless the rule it is
    about is a MUST rule or the component says level = "error" (spec/kit.md). Returns the entry of the
    conformance report."""
    f = hb.findings
    cid, run = component["id"], component.get("run", "")
    path = (release / run).resolve() if safe_path(run) else None
    python = run.endswith(".py")
    values = {"check": cid, "repository": name, "run": f"{'python3 ' if python else ''}kit/{cid}/"
              f"{posixpath.basename(run)}"}
    entry = {"component": cid, "status": "could not run"}
    implements = component.get("implements", [])
    silenced = silenced or {}

    def quiet(rules, aspect=None):
        """Whether findings about rules no longer count for this check (spec/kit.md): an explanation that
        names the check silences all its findings, one that names <check>:<aspect> those of that aspect."""
        names = {cid, f"{cid}:{aspect}"} if aspect else {cid}
        return bool(rules) and all(rule in silenced and (silenced[rule] is None or names & silenced[rule])
                                   for rule in rules)

    # A check that could not run counts like an error it would have reported: an error where it checks a
    # MUST rule (or says level = "error"), a note where the repository
    # explains every rule it checks, advice otherwise.
    unrun = ("note" if quiet(implements) else
             "error" if error_allowed(hb, component, implements) else advice(hb))

    def failed(key, stderr=b"", **more):
        tail = stderr.decode("utf-8", "replace").strip().splitlines()[-1:] if stderr else []
        say(f, unrun, name, key, detail=f": {tail[0][:200]}" if tail else "", **values, **more)
        return entry

    if path is None or not path.is_relative_to(release) or not path.is_file():
        return failed("check_not_a_file", file=run)
    # Isolated (-I): neither the repository, the folder of the check nor the user's modules come first;
    # -X utf8 because -I ignores PYTHONUTF8.
    isolated = [sys.executable, "-I", "-B", "-X", "utf8"]
    command = [*isolated, str(path)] if python else [str(path)]
    command += [str(repo), "--options", json.dumps(component.get("options", {}), sort_keys=True)]
    environment = {key: os.environ[key] for key in CHECK_ENVIRONMENT if key in os.environ}
    environment.update(PATH=search_path(repo), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    group = {"start_new_session": True}
    if os.name == "nt":  # the working directory is no place to look for commands
        environment["NoDefaultCurrentDirectoryInExePath"] = "1"
        group = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    if component.get("requirements"):
        missing = missing_requirements(isolated, component["requirements"], release, environment)
        if missing is None:
            return failed("check_requirements_unknown")
        if missing:
            return failed("check_requirements", missing=", ".join(missing))
    try:
        process = subprocess.Popen(command, cwd=repo, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, env=environment, **group)
    except OSError as error:
        return failed("check_cannot_start", error=error.strerror or str(error))
    streams = {"out": bytearray(), "err": bytearray()}
    too_long = threading.Event()

    def read(pipe, buffer):
        """Reads one stream while it is written and stops the check once it passes the limit."""
        for chunk in iter(lambda: pipe.read1(65536), b""):
            if len(buffer) + len(chunk) > CHECK_OUTPUT:
                buffer += chunk[:CHECK_OUTPUT - len(buffer)]
                too_long.set()
                end_group(process)
                break
            buffer += chunk
        pipe.close()

    readers = [threading.Thread(target=read, args=(pipe, streams[key]), daemon=True)
               for key, pipe in (("out", process.stdout), ("err", process.stderr))]
    for reader in readers:
        reader.start()
    try:
        code = process.wait(timeout=CHECK_SECONDS)
        timed_out = False
    except subprocess.TimeoutExpired:
        timed_out = True
    end_group(process)  # also what the check left running
    code = process.wait()
    for reader in readers:
        reader.join(timeout=5)
    stdout, stderr = bytes(streams["out"]), bytes(streams["err"])
    if timed_out:
        return failed("check_timeout", seconds=CHECK_SECONDS)
    if too_long.is_set():
        return failed("check_too_much", stderr, mib=CHECK_OUTPUT // (1 << 20))
    try:
        data = json.loads(stdout.decode("utf-8"))
        schemas, registry = load_schemas(TOOL_ROOT)
        valid = not list(Draft202012Validator(schemas["findings.schema.json"], registry=registry)
                         .iter_errors(data))
    except (UnicodeDecodeError, ValueError):
        valid = False
    if not valid:
        if code == 2:
            return failed("check_exit_2", stderr)
        return failed("check_invalid", stderr, code=code)
    wrong = [f"{key} is {data[key]!r}, not {want!r}" for key, want in
             (("tool", cid), ("command", "check"), ("target", str(repo))) if data[key] != want]
    wrong += [f"a finding names the rule {rule!r}, which it does not implement" for rule in
              sorted({item["rule"] for item in data["findings"] if "rule" in item} - set(implements))]
    if wrong:
        return failed("check_wrong", stderr, details="; ".join(wrong))
    errors = False
    for item in data["findings"]:
        inner, rule = item["where"].strip("/"), item.get("rule")
        where = f"{name}/{inner}" if inner not in ("", ".") else name
        level, about = item["level"], [rule] if rule else implements
        silent = quiet(about, item.get("aspect"))  # an exception, a rule that does not apply, or an explanation naming this check
        if silent:
            level = "note"
        elif level == "error" and not error_allowed(hb, component, about):
            level = "warning"
        errors |= level == "error"
        key = ("check_finding_deviating" if silent else
               "check_finding_explained" if rule and rule in explained else
               "check_finding_rule" if rule else "check_finding")
        hint = item.get("hint")
        if hint or level != "error":
            f.add(level, where, english()(f"audit_{key}", message=item["message"], rule=rule, **values), hint,
                  label=(key, {"message": item["message"], "rule": rule, **values}))
        else:
            say(f, level, where, key, message=item["message"], rule=rule, **values)
    if code == 2:
        return failed("check_exit_2", stderr)
    if code not in (0, 1) or (code == 1) != (not data["ok"]):
        return failed("check_exit_mismatch", stderr, code=code, ok=str(data["ok"]).lower())
    entry["status"] = "failed" if errors else "passed"
    return entry


def error_allowed(hb, component, rules):
    """Whether a check may report an error about rules: when one of them is a MUST rule, or the component
    says level = "error"; level = "warning" never allows one. The errors of a
    check that implements no rule are advice: warnings, errors only under audit --strict."""
    level = component.get("level")
    if level:
        return level == "error"
    if not rules:
        return advice(hb) == "error"
    return any(hb.rules[rule].level == "MUST" for rule in rules if rule in hb.rules)


REQUIREMENT = re.compile(r"^\s*(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:>=\s*(?P<least>[0-9]+(?:\.[0-9]+)*))?\s*$")
# Runs in the interpreter of the checks, isolated like them: which requirements it lacks, as JSON.
REQUIREMENTS_PROBE = """import importlib.metadata as metadata, json, re, sys
def release(version):
    match = re.match(r"[0-9]+(?:[.][0-9]+)*", version)
    return [int(part) for part in match[0].split(".")] if match else []
missing = []
for name, least in json.loads(sys.argv[1]):
    try:
        have = metadata.version(name)
    except metadata.PackageNotFoundError:
        missing.append(name + (">=" + least if least else ""))
        continue
    if least and release(have) < release(least):
        missing.append(name + ">=" + least + " (" + have + " is installed)")
print(json.dumps(missing))
"""


def missing_requirements(isolated, requirements, release, environment):
    """The requirements of a Python check that the auditor's isolated interpreter lacks, or None if that
    cannot be found out. The probe is the auditor's own code and runs in its own release folder."""
    wanted = [[m["name"], m["least"]] for m in map(REQUIREMENT.match, requirements) if m]
    try:
        done = subprocess.run([*isolated, "-c", REQUIREMENTS_PROBE, json.dumps(wanted)], cwd=release,
                              stdin=subprocess.DEVNULL, capture_output=True, env=environment, timeout=CHECK_SECONDS)
        missing = json.loads(done.stdout.decode("utf-8")) if done.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None
    return missing if isinstance(missing, list) else None
