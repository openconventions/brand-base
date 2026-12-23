"""The commands init and init-repository: a new handbook repository, or the declaration and agent
instructions of a repository."""

import json
import os
import re
import textwrap
import tomllib
from pathlib import Path

import oc_release
from oc_tools import (
    GITATTRIBUTES, LICENCE_ID, holds_placeholder, own_terms, reuse_annotation, reuse_toml, spdx_url, toml_string, toml_value,
)

from .base import (
    APPLIES, CANONICAL, DEFAULT_HANDBOOK_DIR, KIT_FILE, LANG, PLACEHOLDER, REPOSITORY_FILE, TOOL, TOOL_ROOT,
    Findings, UsageError, base_version,
)
from .files import applies, create_file, parse_rule_file, safe_path
from .labels import Locale
from .repository import (
    REPOSITORY_NAME, NameSource, linked_worktree, of_release, repository_files, repository_name,
)

RELEASE_NAME = re.compile(r"^[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)+$")
GIT_URL = re.compile(r"^([a-z][a-z0-9+.-]*://|[\w.-]+@[\w.-]+:)")
TAG = re.compile(r"^v(?P<version>(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-[0-9A-Za-z.-]+)?)$")
KINDS = ("code", "docs", "assets", "data", "infra")


def wrapped(text, prefix=""):
    """A paragraph or list item of a written Markdown file, wrapped at 100 characters."""
    return textwrap.fill(text, width=100, initial_indent=prefix, subsequent_indent=" " * len(prefix),
                         break_long_words=False, break_on_hyphens=False)


EXPLANATION_COMMENT = ("# Deviations of this repository from SHOULD rules of the handbook (spec/deviations.md of\n"
                       "# handbook-base): one [[explanation]] per rule, with a reason that is not empty. A deviation\n"
                       "# from a MUST rule needs only an exception in exceptions.toml of the organisation whose scope\n"
                       "# covers this repository; it is not repeated here.\n"
                       "# [[explanation]]\n"
                       '# rule = "DOC-8"\n'
                       '# reason = "The scanned minutes keep the names the archive\'s scanner gives them."\n')


def base_labels(catalogue, language, findings):
    """The labels of the catalogue in a language, for the files that init and init-repository write."""
    folders = [folder for folder in (catalogue / "locales", TOOL_ROOT / "locales")
               if (folder / f"{CANONICAL}.toml").is_file()]
    return Locale(folders[:1], language, findings)


def source_spec(source, ref, folder, what):
    """(vendir contents of a release, its version or None) for a path or a Git URL with a tag."""
    if GIT_URL.match(source):
        tag = TAG.match(ref or "")
        if not tag:
            raise UsageError(f"--ref {ref} is not a release tag vX.Y.Z",
                             f"Pass the tag of a release of {what} with --ref, such as --ref v{base_version()}.")
        contents = [f"git:\n  url: {json.dumps(source)}\n  ref: {json.dumps(ref)}\n  depth: 1",
                    "lazy: true  # asks the source only after a change here; vendir sync --lazy=false always does",
                    'includePaths:\n  - "dist/**/*"', "newRootPath: dist"]
        return contents, tag["version"]
    path = Path(os.path.abspath(source)).resolve()
    if not path.is_dir():
        raise UsageError(f"--source {source} is neither a folder nor a Git URL",
                         f"Pass the dist/ folder of {what} or its Git URL with --source.")
    folder = Path(os.path.abspath(folder)).resolve()
    shared = Path(os.path.commonpath([path, folder]))
    if shared in (Path(shared.anchor), Path.home().resolve()) or linked_worktree(path) or linked_worktree(folder):
        # Only the root or the home folder in common, such as a temporary copy, or a linked Git worktree,
        # which goes away: a relative path would hold only there, so the path is absolute and marked as
        # one of this machine.
        return [f"# A folder of this machine only (a temporary copy or a Git worktree): replace it with the\n"
                f"# Git source of the release before others use this repository.\n"
                f"directory:\n  path: {json.dumps(path.as_posix())}"], None
    relative = Path(os.path.relpath(path, folder)).as_posix()
    return [f"directory:\n  path: {json.dumps(relative)}"], None


def vendir_yml(entries, comment=""):
    """vendir.yml that vendors each (folder, name, contents) entry into folder/name."""
    lines = ["# Vendored releases (https://carvel.dev/vendir/): vendir sync writes them and vendir.lock.yml.",
             "# To update one, change its ref (or the folder it is copied from) after reading its CHANGELOG,",
             "# then run vendir sync and the checks again.",
             "apiVersion: vendir.k14s.io/v1alpha1", "kind: Config", "directories:"]
    for folder in dict.fromkeys(entry[0] for entry in entries):
        lines += [f"  - path: {json.dumps(folder)}", "    contents:"]
        for _, name, contents in (entry for entry in entries if entry[0] == folder):
            lines.append(f"      - path: {json.dumps(name)}")
            for block in contents:
                lines += ["        " + line for line in block.split("\n")]
    return "\n".join(lines) + "\n" + comment


def placeholder_licence(licence, what="the organisation's own texts"):
    if own_terms(licence):  # there is no text to fetch
        return (f"{PLACEHOLDER}: replace this whole file.\n\n"
                f"This file stands for the terms of {licence}, the licence of {what}.\n"
                "Replace it with the terms the organisation chose, such as \"All rights reserved.\"\n"
                "Choosing them is a legal decision of the organisation.\n")
    return (f"{PLACEHOLDER}: replace this whole file.\n\n"
            f"This file stands for the text of {licence}, the licence of {what}.\n"
            f"Replace it with the full text from {spdx_url(licence)}.\n"
            "Choosing the licence is a legal decision of the organisation.\n")


def is_placeholder(path):
    """Whether a file is a licence placeholder that init wrote and nobody replaced yet."""
    return holds_placeholder(path, PLACEHOLDER, at_start=True)


def declared_params(root, packs):
    """{name: (declaration, rule or component)} of the rules and kit components of the packs in root."""
    found = {}
    for path in sorted((root / "catalog" / "rules").glob(f"*/*.{CANONICAL}.md")):
        try:
            meta, _ = parse_rule_file(path)
        except ValueError:
            continue
        if meta.get("pack") in packs and meta.get("status") in APPLIES:
            for name, spec in meta.get("params", {}).items():
                found.setdefault(name, (spec, meta["id"]))
    for path in sorted((root / "kit").glob("*/component.toml")):
        meta = tomllib.loads(path.read_text(encoding="utf-8"))
        if meta.get("pack") in packs:
            for name, spec in meta.get("options", {}).items():
                found.setdefault(name, (spec, meta["id"]))
    return found


def write_files(folder, files, findings, out):
    """Creates each file that does not exist yet; never replaces anything. Returns (written, kept)."""
    written = kept = 0
    for rel, content in files.items():
        path = folder / rel
        if path.exists() or path.is_symlink():
            kept += 1
            print(f"kept: {rel} (exists)", file=out)
            findings.note(rel, "kept, it exists")
            continue
        if not path.parent.resolve().is_relative_to(folder.resolve()):
            raise UsageError(f"{rel} would be written outside {folder}, because a folder above it is a link",
                             f"Make it a folder inside {folder} and run the command again.")
        path.parent.mkdir(parents=True, exist_ok=True)
        create_file(path, content if isinstance(content, bytes) else content.encode("utf-8"))
        if rel == "scripts/release":
            path.chmod(0o755)
        written += 1
        print(f"written: {rel}", file=out)
        findings.note(rel, "written")
    return written, kept


def check_target_folder(folder, target, force):
    if folder.exists() and not folder.is_dir():
        raise UsageError(f"{target} is not a folder", "Pass a new or empty folder.")
    if folder.is_dir() and any(folder.iterdir()) and not force:
        raise UsageError(f"{target} is not empty",
                         "Pass a new or empty folder, or --force to add only the missing files; init never "
                         "replaces a file.")


def own_gate(script, tool, packs):
    """scripts/release with the check of the handbook as its gate; the pack reference brings scripts/check."""
    if "reference" in packs:
        return script
    return (script.replace("# Another check gate than scripts/check: add --gate '<command>'.",
                           "# The gate is the check of the handbook; without --gate it is a scripts/check of your own.")
            .replace(' "$@"\n', f' --gate {toml_string(f"{tool} build . --check")} "$@"\n'))


def init(args, out):
    """Writes a minimal handbook repository that check and build pass once handbook-base is vendored."""
    try:
        from oc_publish import script as release_script  # only a release of handbook-base ships it, for this command
    except ModuleNotFoundError:
        raise UsageError("a new handbook starts with a release of handbook-base; this tool belongs to the handbook of an "
                         "organisation", "Run init with dist/tools/handbook.py of a handbook-base release. A repository "
                         "that follows this handbook starts with init-repository.") from None
    findings, folder = Findings(), Path(os.path.abspath(args.dir))
    name, copyright_line = args.name.strip(), args.copyright.strip()
    if not name:
        raise UsageError("--name is empty", 'Pass the name of the organisation, such as --name "Example Co".')
    if not LANG.match(args.language):
        raise UsageError(f"--language {args.language} is not a BCP 47 language tag",
                         "Pass a language tag such as --language en, de or es-419.")
    if not LICENCE_ID.match(args.licence):
        raise UsageError(f"--licence {args.licence} is not an SPDX identifier",
                         "Pass the licence of the organisation's own texts, such as --licence CC-BY-4.0, or "
                         "--licence LicenseRef-<name> for terms of its own.")
    if not copyright_line or "\n" in copyright_line:
        raise UsageError("--copyright is not one line", 'Pass the copyright line, such as --copyright "2026 Example Co".')
    release = args.release or f"{re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')}/handbook"
    if not RELEASE_NAME.match(release):
        raise UsageError(f"the release name {release} is not <owner>/<repository>",
                         "Pass the release name with --release, such as --release example-co/handbook.")
    contents, version = source_spec(args.source, args.ref, folder, "handbook-base")
    catalogue = TOOL_ROOT
    if version is not None and not (catalogue / "catalog" / "catalog.toml").is_file():
        raise UsageError(f"this {TOOL} belongs to a handbook release, which holds no catalogue",
                         f"Run init with {TOOL} of a release of handbook-base, or pass the dist/ folder of one "
                         "with --source.")
    if version is None:  # a folder: its catalogue is the one that will be vendored
        catalogue = Path(os.path.abspath(args.source))
        if not (catalogue / "catalog" / "catalog.toml").is_file() or not (catalogue / "VERSION").is_file():
            raise UsageError(f"--source {args.source} holds no release of handbook-base",
                             "Pass the dist/ folder of a release of handbook-base, which holds catalog/ and VERSION.")
        version = (catalogue / "VERSION").read_text(encoding="utf-8").strip()
    available = list(tomllib.loads((catalogue / "catalog" / "catalog.toml").read_text(encoding="utf-8"))["packs"])
    packs = list(dict.fromkeys(["core", *(p.strip() for p in args.packs.split(",") if p.strip())]))
    unknown = [pack for pack in packs if pack not in available]
    if unknown:
        raise UsageError(f"--packs: {', '.join(unknown)} not in the catalogue",
                         f"Choose packs from {', '.join(available)}, such as --packs core,software.")
    check_target_folder(folder, args.dir, args.force)

    params = []
    for key, (spec, owner) in sorted(declared_params(catalogue, packs).items()):
        if key == "prose_language" and args.language.split("-")[0] != CANONICAL:
            continue  # set below: a German handbook is written in German
        choice = f" One of {', '.join(map(str, spec['enum']))}." if "enum" in spec else ""
        params.append(f"# {key} = {toml_value(spec['default'])}   # {owner}: {spec.get('description', '')}{choice}")
    holders = toml_string(copyright_line)
    handbook_toml = "\n".join([
        f"# The handbook profile of {name} (external/handbook-base/spec/profiles.md), started by handbook.py init.",
        f"release = {toml_string(release)}   # the name of the release; its version is in VERSION",
        f"packs = {toml_value(packs)}",
        "",
        "[standard]",
        'source = "external/handbook-base"   # the catalogue release, vendored by vendir; its VERSION is the catalogue\'s',
        f"language = {toml_string(args.language)}",
        "",
        "[organisation]",
        f"name = {toml_string(name)}",
        f"copyright = {holders}",
        f"licence = {toml_string(args.licence)}   # the licence of the organisation's own texts; LICENSES/{args.licence}.txt",
        "",
        "[params]",
        "# The parameters of the rules and kit components of the packs, with their defaults; remove the",
        "# # of a line to set a value.",
        *([f"prose_language = {toml_string(args.language)}"] if args.language.split("-")[0] != CANONICAL else []),
        *params,
    ]) + "\n"
    exceptions_toml = "\n".join([
        f"# Deviations of {name} from its handbook (external/handbook-base/spec/deviations.md). An explanation",
        "# leaves a SHOULD rule with a reason; an exception leaves a MUST rule with a reason. Only rule,",
        "# scope and reason are required; the rest records what the organisation's governance asks for.",
        "# Examples:",
        "#",
        "# [[explanation]]",
        '# rule = "GIT-1"',
        '# scope = ["website"]',
        '# reason = "Content edits come from the editor of the hosting, which writes its own commit messages."',
        "#",
        "# [[exception]]",
        '# rule = "AGT-4"',
        '# scope = ["deploy-bot"]',
        '# reason = "The repository only deploys the static website, so merging is deploying."',
        '# risk = "A faulty merge reaches the live website without a separate release step."',
        '# mitigation = "Branch protection with a required preview check; a rollback is one revert."',
        '# approver = "Owner"',
        "# granted = 2026-02-01",
        "# expires = 2027-02-01  # optional: the audit warns 30 days before",
    ]) + "\n"
    if args.repository:
        repository = args.repository
        if not REPOSITORY_NAME.match(repository):
            raise UsageError(f"--repository {repository} has other characters than letters, digits, '.', '_' "
                             "and '-'", "Pass the name of the handbook repository, such as --repository handbook.")
    else:
        repository, origin = repository_name(folder)
        if not REPOSITORY_NAME.match(repository):
            repository, origin = "handbook", NameSource.DEFAULT
        findings.note(REPOSITORY_FILE, f"the repository's name {repository} comes from {origin.value}",
                      "Pass --repository <name> to name it otherwise.")
    tool = "python3 external/handbook-base/tools/handbook.py"
    t = base_labels(catalogue, args.language, findings)  # the files people read follow the handbook's language
    agents_md = "\n\n".join([
        f"# AGENTS.md – {repository}",
        wrapped(t("agents_read_handbook", organisation=name)),
        f"## {t('commands')}",
        "\n".join(wrapped(f"`{command}` – {t(key)}", "- ") for command, key in [
            ("vendir sync --lazy=false", "command_vendir"),
            (f"{tool} check . --json", "command_check"),
            (f"{tool} build .", "command_build"),
            (f"{tool} apply .", "command_apply"),
            (f"{tool} apply . --check", "command_apply_check"),
            (f"{tool} audit . . ../<repository> --markdown conformance.md", "command_audit_all"),
        ]),
        f"## {t('hard_rules')}",
        "\n".join([wrapped(t('rule_generated'), "- "), wrapped(t('rule_version'), "- ")]),
        wrapped(t("agents_deviations")),
    ]) + "\n"
    readme_md = "\n\n".join([
        f"# {t('handbook', organisation=name)}",
        wrapped(t("readme_intro", organisation=name)),
        "\n".join(wrapped(f"`{file}`: {t(key)}", "- ") for file, key in [
            ("handbook.toml", "readme_profile"), ("exceptions.toml", "readme_exceptions"),
            ("rules/`, `amend/`, `kit/", "readme_rules"), ("VERSION", "readme_version"),
        ]),
        t("readme_commands"),
    ]) + "\n"
    changelog_md = "\n\n".join([
        f"# {t('changelog')}",
        wrapped(t("changelog_intro")),
        "## [0.1.0]",
        f"### {t('changelog_added')}",
        wrapped(t("changelog_first", organisation=name, version=version, packs=", ".join(packs)), "- "),
    ]) + "\n"
    repository_toml = "\n".join([
        "# The declaration of this repository (external/handbook-base/spec/profiles.md): the handbook repository",
        "# follows its own handbook like every other repository.",
        f"name = {toml_string(repository)}",
        'kind = ["docs"]',
        f"visibility = {toml_string(args.visibility)}",
    ]) + "\n\n" + EXPLANATION_COMMENT
    reuse = reuse_toml([reuse_annotation("**", args.licence, copyright_line, precedence="closest")], "\n".join([
        "Licences of this repository (REUSE 3.3, https://reuse.software): the organisation's own files",
        "carry its licence. The vendored releases in external/ and the built release in dist/ carry their",
        "own REUSE.toml, which \"closest\" leaves in charge of their files; REUSE reads the licence texts of",
        "all of them from LICENSES/."]))
    own_handbook = "\n".join([
        "      # After the first build this repository follows its own release like every other one:",
        "      # remove the # of the next three lines, run vendir sync and then handbook.py apply. Once",
        "      # it is published, use the Git source of its latest release tag instead.",
        "      # - path: handbook",
        "      #   directory:",
        "      #     path: dist",
    ]) + "\n"
    files = {
        "handbook.toml": handbook_toml,
        "VERSION": "0.1.0\n",
        "scripts/release": own_gate(release_script("external/handbook-base/tools/oc_publish.py",
                                                   t("handbook", organisation=name)), tool, packs),
        "exceptions.toml": exceptions_toml,
        "repository.toml": repository_toml,
        "AGENTS.md": agents_md,
        "README.md": readme_md,
        "CHANGELOG.md": changelog_md,
        ".gitattributes": GITATTRIBUTES,
        "REUSE.toml": reuse,
        "vendir.yml": vendir_yml([("external", "handbook-base", contents)], own_handbook),
    }
    shipped = TOOL_ROOT / "LICENSES" / f"{args.licence}.txt"
    files[f"LICENSES/{args.licence}.txt"] = shipped.read_bytes() if shipped.is_file() else placeholder_licence(args.licence)
    # The vendored base needs the texts of its release in LICENSES/; run from the repository of handbook-base,
    # LICENSES/ there also holds texts that are no part of the release.
    released = catalogue if (catalogue / oc_release.MANIFEST).is_file() else catalogue / "dist"
    for text in sorted((released / "LICENSES").glob("*.txt")):
        if not of_release(text, released):
            continue
        files.setdefault(f"LICENSES/{text.name}", text.read_bytes())
    folder.mkdir(parents=True, exist_ok=True)
    written, kept = write_files(folder, files, findings, out)
    if is_placeholder(folder / "LICENSES" / f"{args.licence}.txt"):  # not for a kept text of the people
        findings.warning(f"LICENSES/{args.licence}.txt", "is a placeholder, not a licence text",
                         f"Replace LICENSES/{args.licence}.txt with the text of {args.licence} before the first "
                         "release; the organisation chooses the terms.")
        print(f"warning: LICENSES/{args.licence}.txt is a placeholder: replace it with the text of "
              f"{args.licence}", file=out)
    print(f"init: {args.dir}: {written} file(s) written, {kept} kept; next: vendir sync, then "
          f"{tool} check . and build .", file=out)
    return 0, findings


def private_handbook_here():
    """Whether the current folder is a handbook repository that declares itself private."""
    try:
        declared = tomllib.loads(Path(REPOSITORY_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return Path("handbook.toml").is_file() and declared.get("visibility") == "private"


def init_repository(args, out):
    """Writes repository.toml, AGENTS.md and optionally vendir.yml of a consuming repository."""
    findings, folder = Findings(), Path(os.path.abspath(args.repo))
    if folder.exists() and not folder.is_dir():
        raise UsageError(f"{args.repo} is not a folder", "Pass the folder of the repository.")
    name, origin = (args.name, None) if args.name else repository_name(folder)
    if origin:
        findings.note(REPOSITORY_FILE, f"the repository's name {name} comes from {origin.value}",
                      "Pass --name <name> to name it otherwise.")
    if not REPOSITORY_NAME.match(name):
        raise UsageError(f"the repository name {name} has other characters than letters, digits, '.', '_' "
                         "and '-'", "Pass the repository's name with --name.")
    kinds = list(dict.fromkeys(k.strip() for k in args.kind.split(",") if k.strip()))
    if not kinds or any(kind not in KINDS for kind in kinds):
        raise UsageError(f"--kind {args.kind} is not a list of {', '.join(KINDS)}",
                         "Pass what the repository holds, such as --kind code,docs.")
    base = args.handbook_dir
    if not base.endswith("/") or safe_path(base) is None or base.startswith("./") or "//" in base:
        raise UsageError(f"--handbook-dir {base} is not a folder inside the repository ending in /",
                         f"Pass a folder such as --handbook-dir {DEFAULT_HANDBOOK_DIR}.")
    lines = [
        "# The declaration of this repository (spec/profiles.md of handbook-base).",
        f"name = {toml_string(name)}",
        f"kind = {toml_value(kinds)}",
        f"visibility = {toml_string(args.visibility)}",
    ]
    if base != DEFAULT_HANDBOOK_DIR:  # the search of apply skips tool folders and stops two levels deep
        lines.append(f"handbook_dir = {toml_string(base)}   # the folder of the vendored handbook release")
    files = {REPOSITORY_FILE: "\n".join(lines) + "\n\n" + EXPLANATION_COMMENT}
    if args.source:
        parent, _, leaf = base.rstrip("/").rpartition("/")
        if not parent:
            raise UsageError(f"--handbook-dir {base} has no parent folder for vendir",
                             "Vendir manages a whole folder: pass a handbook folder below one, such as "
                             f"{DEFAULT_HANDBOOK_DIR}, or write vendir.yml by hand.")
        contents, _ = source_spec(args.source, args.ref, folder, "the organisation's handbook")
        files["vendir.yml"] = vendir_yml([(parent, leaf, contents)])
    # The language: given, else of the handbook release in --source, vendored in the repository or this
    # tool's, else of the profile in the current folder, from which init-repository usually runs.
    language = (args.language or manifest_language(args.source) or manifest_language(folder / base)
                or manifest_language(TOOL_ROOT) or profile_language(Path.cwd()) or CANONICAL)
    if not LANG.match(language):
        raise UsageError(f"--language {language} is not a BCP 47 language tag",
                         "Pass the language of the handbook, such as --language en or de.")
    if bool(args.licence) != bool(args.copyright):
        raise UsageError("--licence and --copyright go together",
                         'Pass both for REUSE.toml, such as --licence Apache-2.0 --copyright "2026 Example Co", '
                         "or neither.")
    if args.licence and not LICENCE_ID.match(args.licence):
        raise UsageError(f"--licence {args.licence} is not an SPDX identifier",
                         "Pass the licence of the repository's own files, such as --licence Apache-2.0.")
    if args.copyright and "\n" in args.copyright.strip():
        raise UsageError("--copyright is not one line", 'Pass the copyright line, such as --copyright "2026 Example Co".')
    # The handbook release, from --source or as the release of this tool: its labels, such as an own
    # wording of agents_read that a rule of the organisation asks for, and its scaffolds come first.
    release = next((Path(candidate) for candidate in (args.source, folder / base, TOOL_ROOT)
                    if candidate and Path(candidate).is_dir() and (Path(candidate) / KIT_FILE).is_file()), None)
    t = base_labels(release or TOOL_ROOT, language, findings)
    scaffolds = release_scaffolds(release, {"kind": kinds, "visibility": args.visibility})
    tool = f"python3 {base}tools/handbook.py"
    agents = folder / "AGENTS.md"
    if not agents.exists() and "AGENTS.md" not in scaffolds:
        files["AGENTS.md"] = "\n\n".join([
            f"# AGENTS.md – {name}",
            wrapped(t("agents_read", folder=base)),
            f"## {t('commands')}",
            "\n".join(wrapped(f"`{command}` – {t(key)}", "- ") for command, key in [
                *([("vendir sync --lazy=false", "command_vendir")] if args.source or (folder / "vendir.yml").is_file() else []),
                (f"{tool} apply . --check", "command_apply_check"),
                (f"{tool} audit {base} .", "command_audit"),
            ]),
            wrapped(t("agents_deviations")),
        ]) + "\n"
    files[".gitattributes"] = GITATTRIBUTES
    shipped = None
    for rel in [rel for rel in (".gitattributes", "AGENTS.md") if rel in scaffolds]:
        files.pop(rel, None)
        if not (folder / rel).exists():
            print(f"left to the kit: {rel} (scaffold {scaffolds[rel]}, copied by handbook.py apply)", file=out)
            findings.note(rel, f"left to the scaffold {scaffolds[rel]} of the handbook release, which handbook.py "
                          "apply copies")
    if args.licence and "REUSE.toml" in scaffolds:
        findings.note("REUSE.toml", f"left to the scaffold {scaffolds['REUSE.toml']} of the handbook release, "
                      "which handbook.py apply copies")
    elif args.licence:
        others = [] if (folder / "REUSE.toml").exists() else third_party_folders(folder, args.licence)
        files["REUSE.toml"] = reuse_toml([
            reuse_annotation("**", args.licence, args.copyright.strip(), precedence="closest"),
            *(reuse_annotation(f"{rel}/**", licence, precedence="closest", comment=(
                f"{rel}/ holds its own licence text {licence}.txt, so its files are not the repository's: add\n"
                "their copyright line here (SPDX-FileCopyrightText), as REUSE requires one for every file."))
              for rel, licence in others),
        ], "\n".join([
            "Licences of this repository (REUSE 3.3, https://reuse.software): its own files carry its licence.",
            "The vendored releases carry their own REUSE.toml, which \"closest\" leaves in charge of their",
            "files; REUSE reads the licence texts of all of them from LICENSES/ (handbook.py apply copies them)."]))
        for rel, licence in others:
            hint = (f"Add SPDX-FileCopyrightText with the copyright line of the files in {rel}/ to its annotation "
                    "in REUSE.toml.")
            findings.warning("REUSE.toml", f"{rel}/ keeps its own licence {licence}, not {args.licence}; its "
                             "annotation lacks the copyright line", hint)
            print(f"warning: REUSE.toml: {rel}/ keeps its own licence {licence}\n  hint: {hint}", file=out)
        # The text from the organisation's handbook release, which carries its own LicenseRef-… terms, else
        # from this tool's release.
        shipped = next((path for root, path in ((root, Path(root) / "LICENSES" / f"{args.licence}.txt")
                                                for root in (release, TOOL_ROOT) if root) if of_release(path, root)), None)
        files[f"LICENSES/{args.licence}.txt"] = (shipped.read_bytes() if shipped is not None and not
                                                 is_placeholder(shipped)
                                                 else placeholder_licence(args.licence, "the repository's own files"))
    folder.mkdir(parents=True, exist_ok=True)
    written, kept = write_files(folder, files, findings, out)
    if args.licence and is_placeholder(folder / "LICENSES" / f"{args.licence}.txt"):
        hint = f"Replace LICENSES/{args.licence}.txt with the text of {args.licence}; the organisation chooses the terms."
        findings.warning(f"LICENSES/{args.licence}.txt", "is a placeholder, not a licence text", hint)
        print(f"warning: LICENSES/{args.licence}.txt is a placeholder\n  hint: {hint}", file=out)
    private = args.visibility == "public" and folder != Path.cwd() and private_handbook_here()
    if private:
        message = "is public, but the handbook in this folder is private; everyone could read the copy there"
        entry = "remove its entry from vendir.yml and " if args.source else ""
        hint = (f"Vendor no private handbook into a public repository: {entry}follow "
                "\"A public repository beside a private handbook\" in the skill's references/handbook.md, or publish "
                "the handbook.")
        findings.warning(REPOSITORY_FILE, message, hint)
        print(f"warning: {REPOSITORY_FILE}: {message}\n  hint: {hint}", file=out)
    if not args.licence:
        findings.note("REUSE.toml", "not written: pass --licence and --copyright to write it")
    if agents.is_file() and "AGENTS.md" not in files and "AGENTS.md" not in scaffolds:
        text = agents.read_text(encoding="utf-8", errors="replace")
        if ".agents/handbook.md" not in text:
            message = "does not tell agents to read .agents/handbook.md"
            hint = f"Start AGENTS.md with: {t('agents_read', folder=base)}"
            findings.warning("AGENTS.md", message, hint)
            print(f"warning: AGENTS.md {message}\n  hint: {hint}", file=out)
    following = (f"say in {args.repo}/AGENTS.md what counts there, as the hint says" if private else
                 f"vendir sync, then handbook.py apply {args.repo}" if args.source else
                 f"vendor the handbook release into {base}, then handbook.py apply {args.repo}")
    print(f"init-repository: {args.repo}: {written} file(s) written, {kept} kept; next: {following}", file=out)
    return 0, findings


# SPDX identifiers (https://spdx.org/licenses/) of licences that third-party files in a repository often
# carry, such as fonts, icons or vendored code; with LicenseRef-…, a file <identifier>.txt is a licence text.
KNOWN_LICENCES = frozenset("""
0BSD AFL-3.0 AGPL-3.0-only AGPL-3.0-or-later Apache-1.1 Apache-2.0 Artistic-2.0 BlueOak-1.0.0 BSD-1-Clause
BSD-2-Clause BSD-2-Clause-Patent BSD-3-Clause BSD-3-Clause-Clear BSD-4-Clause BSL-1.0 Bitstream-Vera CC-BY-1.0
CC-BY-2.0 CC-BY-2.5 CC-BY-3.0 CC-BY-4.0 CC-BY-NC-4.0 CC-BY-NC-ND-4.0 CC-BY-NC-SA-4.0 CC-BY-ND-4.0 CC-BY-SA-3.0
CC-BY-SA-4.0 CC0-1.0 CDDL-1.0 CECILL-2.1 ECL-2.0 EPL-1.0 EPL-2.0 EUPL-1.1 EUPL-1.2 GFDL-1.3-only
GFDL-1.3-or-later GPL-2.0-only GPL-2.0-or-later GPL-3.0-only GPL-3.0-or-later ISC LGPL-2.0-only
LGPL-2.0-or-later LGPL-2.1-only LGPL-2.1-or-later LGPL-3.0-only LGPL-3.0-or-later LPPL-1.3c MIT MIT-0 MPL-1.1
MPL-2.0 MS-PL MulanPSL-2.0 NCSA ODbL-1.0 ODC-By-1.0 OFL-1.0 OFL-1.1 OFL-1.1-RFN OFL-1.1-no-RFN OSL-3.0 PDDL-1.0
PSF-2.0 PostgreSQL Python-2.0 Ruby UPL-1.0 Ubuntu-font-1.0 Unicode-3.0 Unicode-DFS-2016 Unlicense Vim W3C WTFPL
X11 Zlib ZPL-2.1
""".split())


def licence_text_id(name):
    """The licence identifier of a file name <identifier>.txt that names a known SPDX licence or a
    LicenseRef-…, else None; minutes-2026.txt or python-3.12.txt are no licence texts."""
    if not name.endswith(".txt"):
        return None
    stem = name[:-4]
    return stem if stem in KNOWN_LICENCES or re.match(r"^LicenseRef-[A-Za-z0-9.-]+$", stem) else None


def third_party_folders(folder, licence):
    """[(folder, licence)] of the folders of a repository that keep a licence text of their own other than
    the repository's licence, such as src/fonts/OFL-1.1.txt of a brand: their files are not the
    repository's own. Only the repository's own files count (repository_files), and releases (a folder
    with a manifest.json) are left out; a folder inside one that is found already adds nothing."""
    folder, candidates = Path(folder).resolve(), {}
    if not folder.is_dir():
        return []
    for path in repository_files(folder):
        rel, found = path.parent.relative_to(folder), licence_text_id(path.name)
        if not found or found == licence or not rel.parts or any(
                (folder.joinpath(*rel.parts[:depth]) / oc_release.MANIFEST).is_file()
                for depth in range(1, len(rel.parts) + 1)):
            continue
        candidates.setdefault(rel.as_posix(), found)
    chosen = {}
    for rel in sorted(candidates, key=lambda r: (r.count("/"), r)):
        if not any(rel.startswith(outer + "/") for outer in chosen):
            chosen[rel] = candidates[rel]
    return sorted(chosen.items())


def profile_language(folder):
    """The language of the handbook profile in folder, or None."""
    try:
        language = tomllib.loads((Path(folder) / "handbook.toml").read_text(encoding="utf-8"))["standard"]["language"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return language if isinstance(language, str) and LANG.match(language) else None


def release_scaffolds(release, declaration):
    """{path: component} of the scaffolds of a handbook release that apply to a repository and take the
    place of a file that init-repository would write."""
    try:
        kit = json.loads((release / KIT_FILE).read_text(encoding="utf-8")) if release else {"components": []}
        return {target["path"]: component["id"] for component in kit["components"]
                if component.get("delivery") == "scaffold" and applies(component["applies_to"], declaration)
                for target in component["targets"] if target["path"] in (".gitattributes", "AGENTS.md", "REUSE.toml")}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def manifest_language(folder):
    """The language that the manifest of a handbook release in folder names, or None."""
    try:
        language = json.loads((Path(folder) / oc_release.MANIFEST).read_text(encoding="utf-8")).get("language")
    except (OSError, ValueError, AttributeError, TypeError):
        return None
    return language if isinstance(language, str) else None
