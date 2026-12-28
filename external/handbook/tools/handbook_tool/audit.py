"""The command audit: the deviations of the organisation and the conformance of its repositories."""

import fnmatch
import json
import os
import posixpath
import tempfile
import tomllib
from pathlib import Path

import oc_release

from .base import PLACEHOLDERS, REPOSITORY_FILE, STANDARD, Findings
from .files import applies, chosen_targets, parse, read_file
from .labels import advice, say
from .model import InRepository
from .profile import ReleaseHandbook
from .repository import (
    NameSource, foreign_git_owner, git_redirect, handbook_folder_problem, licence_ids, link_as_text, link_state,
    local_vendir_sources, missing_licences, raw_declaration, read_declaration, repository_name, reuse_annotation_glob,
    source_licences, stale_links, target_problem, vendir_contents, vendir_git_sources, vendored_releases,
)
from .runner import own_release, run_checks
from .text import as_date


def in_scope(scope, name):
    return scope == "*" or any(fnmatch.fnmatchcase(name, pattern) for pattern in scope)


AGENT_RIGHTS = "AGT-4"  # the rule about what agents may do; it says what no exception loosens
CLOSED = ("never", "outside-production")  # its values that close something for agents in every repository
EXPIRY_NOTICE_DAYS = 30  # an exception that expires within this many days gets a warning


def audit(hb, repos, today, checks=True, network=False, strict=False, complete=False):
    """Adds the audit findings to hb.findings and returns the conformance report as a dict; checks
    False skips every check (audit --no-checks), network True also runs the checks that need the
    network (audit --network), strict True makes every advice an error (audit --strict), and complete
    True says that repos are all of the organisation's (audit --all)."""
    hb.strict, hb.complete, hb.checks_not_run = strict, complete, set()
    with tempfile.TemporaryDirectory() as tmp:
        # The auditor's own release: the checks run from it, and a vendored release that claims its name
        # and version is compared with it.
        folder, reason = own_release(hb, tmp, repos) if repos else (None, "--no-checks")
        hb.own_release = folder
        return audit_with(hb, repos, today, (folder, reason if checks else "--no-checks", network))


def names_of(repo, hb):
    """The name a repository's declaration gives it, else that of an invalid declaration, else its folder."""
    declaration = read_declaration(repo, hb.schemas, hb.registry, Findings(), "")
    return (declaration or raw_declaration(repo) or {}).get("name") or repo.name


def audit_with(hb, repos, today, checks):
    f = hb.findings
    exceptions, explanations = [], []
    audited = [names_of(Path(repo_dir).resolve(), hb) for repo_dir in repos]
    if isinstance(hb, ReleaseHandbook):
        # A repository that audits itself answers only for the exceptions that cover it.
        hb.deviations["exception"] = [e for e in hb.deviations.get("exception", [])
                                      if any(in_scope(e["scope"], name) for name in audited)]
    for kind in ("exception", "explanation"):
        for index, entry in enumerate(hb.deviations.get(kind, [])):
            rule, where = hb.rules.get(entry["rule"]), f"exceptions.toml: {kind} {entry['rule']}"
            if entry["rule"] in hb.retired_ids() or (rule is not None and rule.meta["status"] == "retired"):
                continue  # check notes it; a retired rule asks nothing, so neither its expiry nor its scope counts
            revision = entry.get("revision")
            if rule and revision is not None and revision < rule.revision:  # still counts, asks for a review
                f.items = [item for item in f.items if item.code != f"review:{kind}:{index}"]
                say(f, "warning", where, "deviation_review", granted=revision, current=rule.revision, rule=rule.id,
                    kind=kind)
            if kind == "explanation":
                explanations.append(dict(entry))
                continue
            status = "valid"
            expires, granted = entry.get("expires"), entry.get("granted")
            if expires is not None and as_date(expires) < today:
                status = "expired"  # a MUST rule is unmet again where the exception covered it
                covers = getattr(hb, "complete", False) or any(in_scope(entry["scope"], name) for name in audited)
                must = rule is not None and rule.level == "MUST"  # an expired exception of a SHOULD rule is advice
                say(f, "error" if covers and must else "warning", where, "exception_expired", date=expires,
                    rule=entry["rule"])
            elif granted is not None and as_date(granted) > today:
                status = "not yet granted"
                say(f, "warning", where, "exception_not_yet", date=granted)
            elif expires is not None and (as_date(expires) - today).days <= EXPIRY_NOTICE_DAYS:
                say(f, "warning", where, "exception_expires_soon", date=expires, days=(as_date(expires) - today).days,
                    rule=entry["rule"])
            exceptions.append({**entry, "status": status})

    report_repos = []
    for repo_dir, claimed in zip(repos, audited):
        repo = Path(repo_dir).resolve()
        before = len(f.items)
        declaration = read_declaration(repo, hb.schemas, hb.registry, f, repo.name)
        raw = None if declaration else raw_declaration(repo)
        # An invalid declaration is advice and the audit goes on with what it still says; one that does
        # not parse hides its parameters, so it stays an error.
        if advice(hb) != "error" and (raw is not None or not (repo / REPOSITORY_FILE).exists()):
            f.items[before:] = [item.replace(level="warning") if item.level == "error" else item
                                for item in f.items[before:]]
        if audited.count(claimed) > 1:  # an exception's scope could match the wrong one
            say(f, "error", f"{repo.name}/{REPOSITORY_FILE}", "name_twice", name=claimed, repository=repo.name)
        elif (declaration or raw or {}).get("name") and claimed != repository_name(repo)[0]:
            found, origin = repository_name(repo)  # a folder name alone is a weak witness: then a note
            say(f, "warning" if origin is NameSource.REMOTE else "note", f"{repo.name}/{REPOSITORY_FILE}",
                "name_differs", name=claimed, found=found,
                origin=origin.value, repository=repo.name)
        name = (declaration or raw or {}).get("name") or repo.name
        report_repos.append(audit_repository(hb, repo, name, declaration, exceptions, explanations, checks, raw))

    if repos and not isinstance(hb, ReleaseHandbook):  # a repository that audits itself sees only its own
        names = [entry["name"] for entry in report_repos]
        for kind, items in (("exception", exceptions), ("explanation", explanations)):
            for entry in items:
                if not any(in_scope(entry["scope"], name) for name in names):  # stale only if all are audited
                    say(f, "warning" if getattr(hb, "complete", False) else "note",
                        f"exceptions.toml: {kind} {entry['rule']}", "unmatched")

    if hb.checks_not_run:  # 0 errors must not read as if they had passed
        say(f, "note", "kit", "checks_not_run", count=len(hb.checks_not_run), checks=", ".join(sorted(hb.checks_not_run)))

    components = [
        {"id": c.id, "kind": c.meta["kind"], "delivery": c.delivery,
         "licence": c.meta.get("licence") if c.sources() else None,
         "implements": c.meta.get("implements", []), "replaces": c.meta.get("replaces")}
        for c in hb.kit_components()
    ]
    return {
        "organisation": hb.organisation,
        "release": {"name": hb.release["name"], "version": hb.release["version"]},
        "standard": {"name": STANDARD, "version": hb.catalogue_version},
        "packs": hb.packs,
        "date": today.isoformat(),
        "exceptions": exceptions,
        "explanations": explanations,
        "components": components,
        "repositories": report_repos,
        "findings": f.as_json(levels=("error", "warning")),
        "summary": {"errors": f.count("error"), "warnings": f.count("warning"),
                    "checks_not_run": len(hb.checks_not_run)},
    }


def audit_licences(f, repo, name, base):
    """Licence texts and root REUSE.toml of a repository with a vendored release (releases.md of common)."""
    releases = vendored_releases(repo, base)
    for text, release in missing_licences(repo, releases) + source_licences(repo, releases):
        folder = (release or text.parent).relative_to(repo).as_posix()
        say(f, "warning", f"{name}/LICENSES/{text.name}", "licence_missing" if release else "licence_in_sources",
            folder=f"{folder}/LICENSES" if release else folder, repository=name)
    for path in sorted((repo / "LICENSES").glob("*.txt")):
        try:
            text = read_file(path)
        except OSError:
            continue
        if any(marker.encode() in text for marker in PLACEHOLDERS):
            say(f, "warning", f"{name}/LICENSES/{path.name}", "licence_placeholder", licence=path.stem)
    texts = {}  # {name: the texts of every vendored release}, which may carry one licence in two forms
    for release in releases:
        for path in sorted((release / "LICENSES").glob("*.txt")):
            texts.setdefault(path.name, []).append((release, path))
    for file, found in sorted(texts.items()):  # a text that an earlier release shipped and the repository kept
        target, release = repo / "LICENSES" / file, found[0][0]
        try:
            differs = target.is_file() and not target.is_symlink() and all(
                target.read_bytes() != path.read_bytes() for _, path in found)
        except OSError:
            differs = False
        if differs:
            say(f, "warning", f"{name}/LICENSES/{file}", "licence_differs",
                release=f"{release.relative_to(repo).as_posix()}/LICENSES/{file}", repository=name)
    shipped = {path.stem for release in releases for path in (release / "LICENSES").glob("*.txt")}
    present = sorted(path for path in (repo / "LICENSES").glob("*.txt") if path.stem not in shipped)
    if present:
        used = licence_ids(repo, {release.resolve() for release in releases})
        for path in present:
            if path.stem not in used:
                say(f, "warning", f"{name}/LICENSES/{path.name}", "licence_unused", file=f"{name}/LICENSES/{path.name}")
    try:
        reuse = parse(tomllib.loads, read_file(repo / "REUSE.toml").decode("utf-8"))
    except (OSError, ValueError):
        return
    probe = f"{posixpath.normpath(base)}/{oc_release.MANIFEST}"
    for annotation in reuse.get("annotations", []):
        precedence = annotation.get("precedence", "closest")
        paths = annotation.get("path", [])
        paths = [paths] if isinstance(paths, str) else paths
        if precedence in ("aggregate", "override") and any(
                isinstance(p, str) and reuse_annotation_glob(p).match(probe) for p in paths):
            say(f, "warning", f"{name}/REUSE.toml", "reuse_precedence", precedence=precedence, base=base,
                repository=name)


def audit_repository(hb, repo, name, declaration, exceptions, explanations, checks, raw=None):
    f = hb.findings
    outside = [rule.id for rule in hb.handbook_rules() if not applies(rule.meta["applies_to"], declaration)]
    result = {
        "name": name,
        "kind": declaration["kind"] if declaration else None,
        "visibility": declaration["visibility"] if declaration else None,
        "handbook": None,
        "rules_not_applying": outside,
        "deviations": [],
        "explanations": [e["rule"] for e in explanations if in_scope(e["scope"], name) and e["rule"] not in outside],
        "exceptions": [e["rule"] for e in exceptions
                       if in_scope(e["scope"], name) and e["rule"] not in outside and e["status"] == "valid"],
        "params": [],
        "kit": [],
        "checks": [],
    }
    if not (repo / "AGENTS.md").is_file():
        say(f, "warning", name, "no_agents", repository=name)
    items = (declaration or raw or {}).get("explanation", [])
    for item in items:
        rule_id, reason = item["rule"], item["reason"]
        where = f"{name}/{REPOSITORY_FILE}: explanation {rule_id}"
        rule = hb.rules.get(rule_id)
        entry = {"rule": rule_id, "level": rule.level if rule else None, "reason": reason,
                 **({"checks": item["checks"]} if item.get("checks") else {})}
        values = {"rule": rule_id, "repository": name}
        if rule_id in hb.retired_ids() or (rule is not None and rule.meta["status"] == "retired"):
            say(f, "note", where, "rule_retired", **values)  # an update that retires a rule breaks nothing
            entry["status"] = "retired rule"
        elif rule is None or not hb.in_handbook(rule):
            say(f, advice(hb), where, "unknown_rule", **values)
            entry["status"] = "unknown rule"
        elif rule_id in outside:
            say(f, "warning", where, "rule_does_not_apply", kinds=", ".join(declaration["kind"]),
                visibility=declaration["visibility"], **values)
            entry["status"] = "does not apply"
        elif rule.level == "MUST":
            covering = [
                e for e in exceptions
                if e["rule"] == rule_id and in_scope(e["scope"], name) and e["status"] == "valid"
            ]
            if covering:  # the organisation's exception is the record; repository.toml need not repeat it
                until = covering[0].get("expires")
                entry["status"] = f"exception until {until}" if until else "exception"
                say(f, "warning", where, "must_explained_twice", **values)
            else:
                say(f, "error", where, "must_without_exception", **values)
                entry["status"] = "no valid exception"
        elif rule.level == "MAY":
            say(f, "warning", where, "may_rule", **values)
            entry["status"] = "not needed"
        else:
            entry["status"] = "explained"
        if rule is not None and "revision" in item:
            entry["revision"] = item["revision"]
            if item["revision"] > rule.revision:
                say(f, advice(hb), where, "explanation_revision_unknown", revision=item["revision"],
                    current=rule.revision, **values)
            elif item["revision"] < rule.revision:
                say(f, "warning", where, "explanation_outdated", revision=item["revision"], current=rule.revision,
                    **values)
        if not reason.strip():
            say(f, advice(hb), where, "reason_empty", **values)
            entry["status"] = "reason empty"
        result["deviations"].append(entry)

    # Deviations that count: the explanations of repository.toml that explain a SHOULD rule or are covered by
    # a valid exception, the organisation's explanations and its valid exceptions for this repository; an
    # expired exception or an empty reason does not let check findings or a looser parameter pass.
    deviating = ({entry["rule"] for entry in result["deviations"]
                  if entry["status"] == "explained" or entry["status"].startswith("exception")}
                 | set(result["explanations"])
                 | {e["rule"] for e in exceptions if in_scope(e["scope"], name) and e["status"] == "valid"})
    audit_params(hb, name, declaration or raw, deviating, set(outside), result)
    # Which findings of checks no longer count: about a rule an exception covers or that does not apply,
    # of any check; about an explained rule, only of the checks the explanation names in checks.
    silenced = {rule: None for rule in set(outside) | {e["rule"] for e in exceptions
                                                        if in_scope(e["scope"], name) and e["status"] == "valid"}}
    explained = set()
    named = [(entry["rule"], entry.get("checks", [])) for entry in result["deviations"] if entry["status"] == "explained"]
    named += [(e["rule"], e.get("checks", [])) for e in explanations
              if in_scope(e["scope"], name) and e["rule"] not in outside]
    for rule, ids in named:
        explained.add(rule)
        if silenced.get(rule, ()) is not None:
            silenced[rule] = set(silenced.get(rule) or ()) | set(ids)
    audit_explained_checks(hb, name, items, explanations)
    # The checks of the auditor's own release, whatever the repository vendors.
    run_checks(hb, checks, repo, name, declaration, result, silenced, set(outside), explained)
    audit_vendir_owners(hb, repo, name, network=checks[2])
    base = hb.handbook_dir()
    audit_vendir_refs(hb, repo, name, base)
    if declaration and declaration.get("handbook_dir", base) != base:  # optional: the handbook's by default
        declared = declaration["handbook_dir"]
        say(f, advice(hb), f"{name}/{REPOSITORY_FILE}", "handbook_dir", declared=declared, base=base,
            repository=name)
        base = declared
    explained = "AGT-3" in {item["rule"] for item in items} or "AGT-3" in result["explanations"] or "AGT-3" in outside
    if handbook_folder_problem(repo, base):
        say(f, "error", f"{name}/{base}", "release_link", problem=handbook_folder_problem(repo, base),
            folder=f"{name}/{base}")
        return result
    manifest = repo / base / oc_release.MANIFEST
    if not manifest.is_file():
        folder = repo / base
        if folder.is_dir() and any(folder.iterdir()):  # files without a manifest: a release that cannot verify
            say(f, "error", f"{name}/{base}", "release_without_manifest", folder=f"{name}/{base}")
        elif not explained:
            say(f, advice(hb), name, "no_release", base=base, repository=name)
        return result
    if private_handbook(hb) and declaration and declaration["visibility"] == "public":
        say(f, "warning", f"{name}/{base}", "private_handbook", folder=f"{name}/{base}", repository=name)
    try:
        data = parse(json.loads, read_file(manifest))
        problems = oc_release.verify(repo / base)
    except (OSError, ValueError) as error:  # verify would name the same, or stop at data nested too deeply
        data, problems = None, [f"no readable {oc_release.MANIFEST}: {error}"]
    for problem in problems:
        say(f, "error", f"{name}/{base}", "release_problem", problem=problem, folder=f"{name}/{base}")
    audit_kit(hb, repo, name, declaration, base, result)
    audit_licences(f, repo, name, base)
    for folder in local_vendir_sources(repo):
        say(f, "note", f"{name}/vendir.yml", "local_source", base=folder.rstrip("/") + "/", repository=name)
    if data is None or not hb.validate("manifest.schema.json", data, f"{name}/{base}{oc_release.MANIFEST}"):
        return result
    result["handbook"] = {"name": data.get("name"), "version": data.get("version"), "verified": not problems}
    if data.get("name") != hb.release["name"]:
        say(f, "error", name, "foreign_release", pinned=data.get("name"), release=hb.release["name"],
            repository=name, base=base)
    elif data.get("version") != hb.release["version"]:
        say(f, "warning", name, "other_version", pinned=data.get("version"), version=hb.release["version"],
            repository=name)
    else:
        differing = differs_from_own(hb, data)
        if differing:
            say(f, "error", f"{name}/{base}", "release_differs", paths=", ".join(differing[:5])
                + (", …" if len(differing) > 5 else ""), folder=f"{name}/{base}", version=hb.release["version"])
    return result


def audit_vendir_refs(hb, repo, name, base):
    """Reports a vendored release whose version is not the one of its tag in vendir.yml: an update that
    changed only the tag, without vendir sync, leaves an older release that matches its own manifest."""
    for release in vendored_releases(repo, base) if vendir_contents(repo) else []:
        folder = release.relative_to(repo).as_posix()
        try:
            parse(json.loads, read_file(release / oc_release.MANIFEST))
        except (OSError, ValueError):
            continue  # missing, no manifest, or a link to a pipe or a device
        problem = None if release.is_symlink() else oc_release.vendir_ref_problem(repo / "vendir.yml", release)
        if problem:
            say(hb.findings, "error", f"{name}/{folder}/", "release_stale", problem=problem, folder=f"{name}/{folder}")


def audit_vendir_owners(hb, repo, name, network=False):
    """Warns about a Git source in vendir.yml that names another owner than the manifest of the release it
    filled, such as the old name of a renamed organisation, which anyone who registers it can take over;
    with audit --network also about a source that the platform forwards elsewhere."""
    for folder, url, release in vendir_git_sources(repo):
        if foreign_git_owner(url, release):
            say(hb.findings, "warning", f"{name}/vendir.yml", "vendir_owner", url=url, release=release,
                folder=f"{folder}/", repository=name)
        if not network:
            continue
        try:
            location = git_redirect(url)
        except OSError as error:
            say(hb.findings, "note", f"{name}/vendir.yml", "vendir_unreachable", url=url,
                error=str(getattr(error, "reason", error)), repository=name)
            continue
        if location:
            say(hb.findings, "warning", f"{name}/vendir.yml", "vendir_redirect", url=url, location=location,
                folder=f"{folder}/", repository=name)


def differs_from_own(hb, manifest):
    """The files in which a vendored release differs from the auditor's own release of the same name and
    version, by the hashes of their manifests; [] when they agree or no own release lies outside."""
    own = getattr(hb, "own_release", None)
    try:
        theirs = json.loads((own / oc_release.MANIFEST).read_text(encoding="utf-8"))["files"] if own else None
    except (OSError, ValueError, KeyError, TypeError):
        return []
    if not isinstance(theirs, dict) or not isinstance(manifest.get("files"), dict):
        return []
    mine = manifest["files"]
    return sorted(path for path in set(mine) | set(theirs)
                  if (mine.get(path) or {}).get("sha256") != (theirs.get(path) or {}).get("sha256"))


def audit_explained_checks(hb, name, items, explanations):
    """checks of an explanation in repository.toml names checks of the handbook that implement its rule,
    and an aspect only of those the check declares."""
    known = {component.id: component.meta for component in hb.kit_components()}
    for item in items:
        for entry in item.get("checks", []):
            cid, _, aspect = entry.partition(":")
            meta = known.get(cid, {})
            if (meta.get("kind") != "check" or item["rule"] not in meta.get("implements", [])
                    or (aspect and aspect not in meta.get("aspects", []))):
                say(hb.findings, advice(hb), f"{name}/{REPOSITORY_FILE}: explanation {item['rule']}",
                    "explanation_check_unknown", check=entry, rule=item["rule"], repository=name)


def audit_params(hb, name, declaration, deviating, outside, result):
    """The parameters a repository sets in its declaration (decision 0027 of the project): a value at
    least as strict as the handbook's, by the order its rules declare, or any value of a parameter
    declared per repository needs no deviation; a looser or other value is a deviation from every rule
    that uses the parameter and applies to the repository. What the handbook says agents never do, and
    everything about them with agent_exceptions = "none", stays also with an exception (AGT-4)."""
    f, table, where = hb.findings, hb.parameter_table(), f"{name}/{REPOSITORY_FILE}"
    own = (declaration or {}).get("params", {})
    for param, value in sorted(own.items()):
        spec = table.get(param)
        values = {"param": param, "value": value, "repository": name}
        entry = {"name": param, "value": value, "handbook": spec["value"] if spec else None}
        result["params"].append(entry)
        if spec is None:
            say(f, advice(hb), where, "param_unknown", **values)
            entry["status"] = "unknown"
            continue
        values["handbook"] = spec["value"]
        if "enum" in spec and value not in spec["enum"]:  # with an order, it cannot be judged at least as strict
            say(f, "error" if spec.get("order") else advice(hb), where, "param_not_allowed",
                allowed=", ".join(map(str, spec["enum"])), **values)
            entry["status"] = "not allowed"
            continue
        rules = [rule for rule in spec["rules"] if rule not in outside]
        order = spec.get("order")
        if value == spec["value"]:
            entry["status"] = "same"
            say(f, "note", where, "param_same", **values)
        elif order and order.index(value) > order.index(spec["value"]):
            entry["status"] = "stricter"
            say(f, "note", where, "param_stricter", **values)
        elif spec.get("per_repository"):  # it describes the repository, such as its check gate: no deviation
            entry["status"] = "repository's own"
            say(f, "note", where, "param_repository", **values)
        elif not rules:
            entry["status"] = "does not apply"
            say(f, "warning", where, "param_not_applying", **values)
        elif order and AGENT_RIGHTS in rules and (
                spec["value"] in CLOSED or "none" in (own.get("agent_exceptions"),
                                                      table.get("agent_exceptions", {}).get("value"))):
            entry["status"] = "not allowed"  # AGT-4: no exception gives agents these rights
            say(f, "error", where, "param_locked", **values)
        else:
            missing = [rule for rule in rules if rule not in deviating]
            entry["status"] = "deviation" if not missing else "no deviation recorded"
            if missing:  # looser than a MUST rule allows is an error; than a SHOULD rule, advice
                must = order and any(hb.rules[rule].level == "MUST" for rule in missing if rule in hb.rules)
                say(f, "error" if must else advice(hb), where, "param_looser" if order else "param_other",
                    rules=", ".join(missing), **values)


def private_handbook(hb):
    """Whether the audited handbook is a repository that declares itself private; a release does not say."""
    try:
        return tomllib.loads((hb.dir / REPOSITORY_FILE).read_text(encoding="utf-8")).get("visibility") == "private"
    except (OSError, ValueError):
        return False


def audit_kit(hb, repo, name, declaration, base, result):
    """Checks the links of the reference components that apply to the repository."""
    f = hb.findings
    deselected = set((declaration or {}).get("kit", {}).get("deselect", []))
    components = hb.kit_components()
    for cid in sorted(deselected - {c.id for c in components}):
        say(f, "warning", f"{name}/{REPOSITORY_FILE}", "deselect_unknown", component=cid, repository=name)
    for component in components:
        if component.id in deselected or not applies(component.meta["applies_to"], declaration):
            continue
        if component.delivery == "fetched":
            continue  # it stays in the release, for tools that fetch it from there
        chosen = chosen_targets(component.path_targets(), declaration)
        targets = [found for found, target in zip(hb.targets(component), component.path_targets())
                   if any(target is one for one in chosen)]
        if component.delivery != "reference":
            audit_scaffold(f, repo, name, component, targets, base, result)
            continue
        for source, path in targets:
            problem = target_problem(repo, path, base)
            if isinstance(source, InRepository):  # apply creates it; a folder of the repository's own is fine
                if not problem and source != path and (repo / source).is_dir() and link_state(
                        repo / path, repo / source) == "missing":
                    say(f, "warning", f"{name}/{path}", "link_missing", component=component.id, repository=name,
                        path=f"{name}/{path}", target=source)
                continue
            values = {"component": component.id, "repository": name, "path": f"{name}/{path}",
                      "target": f"{base}{source}"}
            if path is None or problem:
                if path is not None:
                    say(f, advice(hb), f"{name}/{path}", "target_unsafe", problem=problem, **values)
                continue
            state = link_state(repo / path, repo / base / source)
            result["kit"].append({"component": component.id, "path": path, "status": state})
            where = f"{name}/{path}"
            if state == "missing":
                say(f, "warning", where, "link_missing", **values)
            elif state == "broken":
                say(f, advice(hb), where, "link_broken", base=base, **values)
            elif state == "not a link" and link_as_text(repo / path, os.path.relpath(
                    repo / base / source, (repo / path).parent.resolve())):
                say(f, "warning", where, "link_as_text", **values)
            elif state not in ("ok", "copy"):
                say(f, "warning", where, "link_other", state=state, **values)
    audit_stale_links(f, repo, name, base, {path for c in components for _, path in hb.targets(c) if path})


def audit_scaffold(f, repo, name, component, targets, base, result):
    """Notes the scaffold copies of a component that differ from the original in the release."""
    for source, path in targets:
        if path is None or target_problem(repo, path, base):
            continue
        dest, original = repo / path, repo / base / source
        if not dest.is_file() or dest.is_symlink() or not original.is_file():
            continue
        changed = dest.read_bytes() != original.read_bytes()
        result["kit"].append({"component": component.id, "path": path,
                              "status": "scaffold changed" if changed else "scaffold"})
        if changed:
            say(f, "note", f"{name}/{path}", "scaffold_changed", component=component.id, target=f"{base}{source}")


def audit_stale_links(f, repo, name, base, targets):
    """Warns about links into the vendored handbook whose file the release no longer ships, such as those
    of a kit component that a later release removed."""
    for rel, target in stale_links(repo, base, targets):
        say(f, "warning", f"{name}/{rel}", "link_stale", target=target, path=f"{name}/{rel}")
