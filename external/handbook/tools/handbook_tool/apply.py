"""The command apply: links and copies the kit components of the vendored handbook release into a
repository."""

import json
import os
from pathlib import Path

import oc_release

from .base import DEFAULT_HANDBOOK_DIR, KIT_FILE, REPOSITORY_FILE, TOOL_ROOT, VENDOR_HINT, Findings, spec_doc
from .files import applies, create_file, load_schemas, safe_path, validate
from .repository import (
    SYMLINK_HINT, TOOL_FOLDERS, handbook_folder_problem, licences_problem, link_as_text, link_state,
    missing_licences, read_declaration, source_licences, stale_links, target_problem, vendored_releases,
)


def vendored_handbook_dir(repo, declaration):
    """The folder of the vendored handbook release: handbook_dir of repository.toml if it says one, else
    the default external/handbook/ if a release lies there, else the one folder up to two levels deep
    whose release names that very folder as its handbook_dir in kit.json (such as dist/handbook/ of a
    handbook repository that follows its own release). The handbook's parameter handbook_dir is thus
    stated once, in handbook.toml."""
    if declaration and "handbook_dir" in declaration:
        return declaration["handbook_dir"]
    if (repo / DEFAULT_HANDBOOK_DIR / KIT_FILE).is_file():
        return DEFAULT_HANDBOOK_DIR
    found = []
    for first in sorted(p for p in repo.iterdir() if p.is_dir() and not p.is_symlink() and p.name not in TOOL_FOLDERS):
        for folder in [first, *sorted(p for p in first.iterdir() if p.is_dir() and not p.is_symlink())]:
            rel = folder.relative_to(repo).as_posix() + "/"
            try:
                kit = json.loads((folder / KIT_FILE).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(kit, dict) and kit.get("handbook_dir") == rel and (folder / oc_release.MANIFEST).is_file():
                found.append(rel)
    return found[0] if len(found) == 1 else DEFAULT_HANDBOOK_DIR


GATE_SCRIPT = "check-script"  # the scaffold of scripts/check


def own_gate(declaration, path):
    """Whether the repository names a check gate of its own that does not run the scaffold's script."""
    command = declaration.get("params", {}).get("check_command")
    return isinstance(command, str) and str(path) not in command


def link_folder(repo, path, folder, base, check, cid, report):
    """Links path to a folder of the repository itself, such as .claude/skills to .agents/skills/, when the
    folder exists; whatever lies at path already belongs to the repository and stays."""
    note, problem, done = report
    if folder is None or folder == path or not (repo / folder).is_dir():
        note("skipped", path, f" (no folder {folder} to link to)" if folder != path else " (it is that folder)")
        return
    unsafe = target_problem(repo, path, base)
    if unsafe or not (repo / folder).resolve().is_relative_to(repo):
        problem(path, unsafe or f"{folder} leads out of the repository", f"Add {cid} to kit.deselect in "
                f"{REPOSITORY_FILE}, or make {folder} a folder of the repository.")
        return
    dest, link = repo / path, os.path.relpath(repo / folder, (repo / path).parent.resolve())
    state = link_state(dest, repo / folder)
    if state == "missing" and check:
        problem(path, f"missing -> {link}", "Run handbook.py apply without --check.")
    elif state == "missing":
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.symlink_to(link)
        except OSError as error:
            problem(path, f"cannot be written: {error.strerror or error}", "Make the folder writable for the tool "
                    "and run handbook.py apply again.")
            return
        done["linked"] += 1
        note("linked", path, f" -> {link}")
    else:
        note("ok" if state == "ok" else "kept", path, f" -> {link}" if state == "ok" else " (the repository's own)")


def apply(repo, check, out):
    """Links reference components and copies scaffold components into a repository.

    Prints one line per target to out and returns the findings: every problem is an error, every
    change and every kept or skipped target a note.
    """
    repo, findings, events = Path(repo).resolve(), Findings(), Findings()
    schemas, registry = load_schemas(TOOL_ROOT)
    declaration = read_declaration(repo, schemas, registry, findings, repo.name,
                                   missing=f"has no {REPOSITORY_FILE}; declare the repository first "
                                   f"({spec_doc('profiles.md', 'repository declaration')})")
    base = vendored_handbook_dir(repo, declaration)
    release = repo / base
    vendor_hint = VENDOR_HINT.format(folder=f"{repo.name}/{base}")

    def done_with(result):
        result.items = events.items + findings.items
        return result

    problem = handbook_folder_problem(repo, base) if declaration is not None else None
    if problem:
        findings.error(f"{repo.name}/{base}", f"the folder of the vendored handbook cannot be used: {problem}",
                       f"Vendor the handbook release as a real folder at {repo.name}/{base} (vendir sync), not "
                       "as a link to another place.")
        findings.print(out)
        return done_with(Findings())
    if declaration is not None and "handbook_dir" not in declaration and not (release / oc_release.MANIFEST).is_file():
        findings.error(f"{repo.name}/{base}", "no handbook release here, and none found up to two levels deep "
                       "that names its own folder in kit.json",
                       f"Vendor the handbook release into {repo.name}/{base} (vendir sync), or name its folder as "
                       f'handbook_dir = "<folder>/" in {REPOSITORY_FILE}.')
        findings.print(out)
        return done_with(Findings())
    if declaration is not None:
        for problem in oc_release.verify(release):
            findings.error(f"{repo.name}/{base}", problem, vendor_hint)
    if findings.count("error"):
        findings.print(out)
        return done_with(Findings())
    try:
        kit = json.loads((release / KIT_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        kit = None
    if kit is None or not validate(schemas, registry, "kit.schema.json", kit, f"{repo.name}/{base}{KIT_FILE}",
                                   findings):
        if kit is None:
            findings.error(f"{repo.name}/{base}", f"the release has no readable {KIT_FILE}",
                           f"Vendor a complete handbook release, built by handbook.py build, into {repo.name}/{base}.")
        findings.print(out)
        return done_with(Findings())
    if kit["handbook_dir"] != base:
        findings.error(f"{repo.name}/{REPOSITORY_FILE}", f"handbook_dir is {base}, but the release was built for "
                       f"{kit['handbook_dir']}; the generated files name that folder, so both must match",
                       f'Vendor the release into {kit["handbook_dir"]} and remove handbook_dir from {REPOSITORY_FILE} '
                       f'(or set it to "{kit["handbook_dir"]}"), or build the handbook with the parameter '
                       f'handbook_dir = "{base}".')
        findings.print(out)
        return done_with(Findings())
    deselected = set(declaration.get("kit", {}).get("deselect", []))
    for cid in sorted(deselected - {c["id"] for c in kit["components"]}):
        findings.warning(f"{repo.name}/{REPOSITORY_FILE}", f"kit.deselect: {cid} is not a component of the release",
                         f"Remove {cid} from kit.deselect in {REPOSITORY_FILE}.")
    problems, done = 0, {"linked": 0, "copied": 0, "licences": 0}

    def problem(path, message, hint):
        nonlocal problems
        problems += 1
        print(f"problem: {path}: {message}", file=out)
        events.error(path, message, hint)

    def note(label, path, text):
        print(f"{label}: {path}{text}", file=out)
        events.note(path, f"{label}{text}")

    def own_copy(dest, vendored, path, cid):
        """Replaces a link of an earlier release, in which the scaffold was a reference, by a copy, which
        says the same. True if dest is such a link."""
        if not (dest.is_symlink() and dest.exists() and dest.resolve() == vendored.resolve()):
            return False
        text = f" (scaffold of {cid}, in place of the link into {base})"
        if check:
            note("would copy", path, text)
            return True
        dest.unlink()
        create_file(dest, vendored.read_bytes())
        dest.chmod(vendored.stat().st_mode & 0o777)
        done["copied"] += 1
        note("copied", path, text)
        return True

    write_hint = "Make the folder writable for the tool and run handbook.py apply again."
    # Links to a folder of the repository come last, since the other targets may create it.
    for component in sorted(kit["components"], key=lambda c: any("link" in target for target in c["targets"])):
        cid = component["id"]
        if cid in deselected or not applies(component["applies_to"], declaration):
            note("skipped", cid, f" ({'deselected' if cid in deselected else 'does not apply'})")
            for target in component["targets"] if component["delivery"] == "scaffold" else []:
                path = safe_path(target["path"])
                if "source" not in target or not path or target_problem(repo, path, base):
                    continue
                try:
                    own_copy(repo / path, release / target["source"], path, cid)
                except OSError as error:
                    problem(path, f"cannot be written: {error.strerror or error}", write_hint)
            continue
        for target in component["targets"]:
            if target.get("visibility", declaration["visibility"]) != declaration["visibility"]:
                continue
            path = safe_path(target["path"])
            if cid == GATE_SCRIPT and own_gate(declaration, path):
                note("skipped", path, f" (scaffold of {cid}; check_command in {REPOSITORY_FILE} names another gate)")
                continue
            if "link" in target:
                link_folder(repo, path, safe_path(target["link"]), base, check, cid, (note, problem, done))
                continue
            vendored = release / target["source"]
            unsafe = target_problem(repo, path, base)
            if unsafe or safe_path(target["source"]) is None or not vendored.is_file():
                problem(target["path"], unsafe or f"its source {target['source']} is not part of the release",
                        f"Correct the target of {cid} in the handbook's component.toml and build the handbook "
                        f"again, or add {cid} to kit.deselect in {REPOSITORY_FILE}.")
                continue
            dest = repo / path
            try:
                if component["delivery"] == "reference":
                    link = os.path.relpath(vendored, dest.parent.resolve())
                    state = link_state(dest, vendored)
                    if state in ("ok", "copy"):
                        note("ok", path, f" -> {link}" if state == "ok" else f" (a copy of {base}{target['source']})")
                    elif state == "missing" and not check:
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        try:
                            dest.symlink_to(link)
                        except OSError:  # Windows without Developer Mode: a copy does the same until the next release
                            create_file(dest, vendored.read_bytes())
                            dest.chmod(vendored.stat().st_mode & 0o777)
                            done["copied"] += 1
                            note("copied", path, f" (no symbolic links here; copy it again after an update of {base})")
                            continue
                        done["linked"] += 1
                        note("linked", path, f" -> {link}")
                    elif state == "missing":
                        problem(path, f"{state} -> {link}", "Run handbook.py apply without --check.")
                    elif state == "not a link" and link_as_text(dest, link):
                        problem(path, f"a text file that holds the link {link}: Git checked the symbolic link "
                                "out as a file; kept", SYMLINK_HINT.format(path=path, cid=cid,
                                                                             declaration=REPOSITORY_FILE))
                    else:
                        problem(path, f"{state} -> {link}; kept, remove it or deselect {cid}",
                                f"Remove {path} and run handbook.py apply again, or add {cid} to kit.deselect "
                                f"in {REPOSITORY_FILE}.")
                elif own_copy(dest, vendored, path, cid):
                    pass
                elif dest.exists() or dest.is_symlink():
                    differs = dest.is_symlink() or not dest.is_file() or dest.read_bytes() != vendored.read_bytes()
                    note("kept", path, f" (scaffold of {cid}, owned by the repository"
                         + ("; it differs from the release's copy, and apply merges nothing into it: compare it "
                            f"with {base}{target['source']} and add what it lacks by hand)" if differs else ")"))
                elif check:
                    note("would copy", path, f" (scaffold of {cid})")
                else:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    create_file(dest, vendored.read_bytes())
                    dest.chmod(vendored.stat().st_mode & 0o777)
                    done["copied"] += 1
                    note("copied", path, f" (scaffold of {cid})")
            except OSError as error:
                problem(path, f"cannot be written: {error.strerror or error}", write_hint)
    kept = {safe_path(target["path"]) for component in kit["components"] for target in component["targets"]}
    for path, target in list(stale_links(repo, base, kept)):
        if check:
            note("would remove", path, f" (links to {target}, which the release no longer ships)")
            continue
        try:
            (repo / path).unlink()
            if not any((repo / path).parent.iterdir()):
                (repo / path).parent.rmdir()
            note("removed", path, f" (linked to {target}, which the release no longer ships)")
        except OSError as error:
            problem(path, f"cannot be removed: {error.strerror or error}", write_hint)
    unsafe = licences_problem(repo)
    releases = vendored_releases(repo, base)
    # The licence texts of the vendored releases, and those of the repository's own sources that it names
    # but keeps elsewhere, such as src/fonts/OFL-1.1.txt of a brand.
    for text, origin in (missing_licences(repo, releases) + source_licences(repo, releases)) if not unsafe else []:
        rel = f"LICENSES/{text.name}"
        of = f" (licence text of {(origin or text.parent).relative_to(repo).as_posix()}/)"
        if check:
            note("would copy", rel, of)
            continue
        try:
            (repo / "LICENSES").mkdir(exist_ok=True)
            create_file(repo / rel, text.read_bytes())
            done["licences"] += 1
            note("copied", rel, of)
        except OSError as error:
            problem(rel, f"cannot be written: {error.strerror or error}", write_hint)
    if unsafe:
        problem("LICENSES", f"{unsafe}; no licence texts copied",
                "Make LICENSES/ a folder inside the repository and run handbook.py apply again.")
    findings.print(out)
    mode = "apply --check" if check else "apply"
    print(f"{mode}: {repo.name}: {done['linked']} linked, {done['copied']} copied, {done['licences']} "
          f"licence text(s), {problems} problem(s)", file=out)
    return done_with(Findings())
