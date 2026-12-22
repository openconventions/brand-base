"""The command line of handbook.py: the parser, the commands and the output of their findings."""

import argparse
import datetime
import io
import json
import sys
import traceback
from pathlib import Path

import oc_tools

from .apply import apply
from .audit import audit
from .base import DEFAULT_HANDBOOK_DIR, STANDARD_URL, TOOL, Findings, UsageError, base_version
from .build import command_build
from .check import compare_ids, compare_releases
from .init import KINDS, init, init_repository
from .labels import localised_finding
from .profile import Handbook, ReleaseHandbook
from .report import render_report
from .update import update

DESCRIPTION = "Checks, builds, updates, audits and applies an organisation's handbook (spec/profiles.md, spec/kit.md)."


def parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true",
                        help="print one findings object (findings.schema.json of common) instead of text")
    main_parser = oc_tools.ArgumentParser(prog=TOOL, description=DESCRIPTION)  # raises UsageError, also for --json
    commands = main_parser.add_subparsers(dest="command", required=True)

    def command(name, help_text):
        return commands.add_parser(name, help=help_text, description=help_text, parents=[common])

    init_parser = command("init", "write a minimal handbook repository that checks and builds green")
    init_parser.add_argument("dir", type=Path, help="new or empty folder of the handbook repository")
    init_parser.add_argument("--name", required=True, help="name of the organisation")
    init_parser.add_argument("--licence", required=True,
                             help="SPDX identifier of the licence of the organisation's own texts, or LicenseRef-…")
    init_parser.add_argument("--copyright", required=True, help='copyright line of those texts, such as "2026 Example Co"')
    init_parser.add_argument("--language", default="en", help="BCP 47 language of the handbook (default: en)")
    init_parser.add_argument("--packs", default="core,agents", help="comma-separated packs; core is always added")
    init_parser.add_argument("--release", help="release name <owner>/<repository> (default: <name>/handbook)")
    init_parser.add_argument("--visibility", choices=("private", "public"), default="private",
                             help="visibility of the handbook repository (default: private)")
    init_parser.add_argument("--repository", help="name of the handbook repository (default: from the Git remote "
                             "origin, else the main working tree, else the folder name)")
    init_parser.add_argument("--source", default=STANDARD_URL,
                             help="handbook-base to vendor: a Git URL (default: the official one) or the path of "
                             "the dist/ folder of a release")
    init_parser.add_argument("--ref", default=f"v{base_version()}",
                             help="release tag of a Git source (default: the tag of this tool's release)")
    init_parser.add_argument("--force", action="store_true",
                             help="write into a folder that is not empty; only missing files are written")
    repository_parser = command("init-repository", "write repository.toml and AGENTS.md of a repository")
    repository_parser.add_argument("repo", type=Path, help="folder of the repository")
    repository_parser.add_argument("--kind", required=True, help=f"comma-separated, from {', '.join(KINDS)}")
    repository_parser.add_argument("--visibility", required=True, choices=("private", "public"))
    repository_parser.add_argument("--name", help="name of the repository (default: the folder name)")
    repository_parser.add_argument("--handbook-dir", default=DEFAULT_HANDBOOK_DIR,
                                   help=f"folder of the vendored handbook release (default: {DEFAULT_HANDBOOK_DIR})")
    repository_parser.add_argument("--source", help="also write vendir.yml for the handbook release: a Git URL of "
                                   "the handbook repository or the path of its dist/ folder")
    repository_parser.add_argument("--ref", help="release tag of a Git source, such as v1.0.0")
    repository_parser.add_argument("--language", help="BCP 47 language of the written AGENTS.md (default: the "
                                   "language of the release in --source, else en)")
    repository_parser.add_argument("--licence", help="SPDX identifier of the licence of the repository's own files; "
                                   "with --copyright, REUSE.toml is written")
    repository_parser.add_argument("--copyright", help='copyright line of those files, such as "2026 Example Co"')
    since_help = ("the dist/ folder of the previous release: report rules, areas and kit components that are gone "
                  "without a major version, and new rules; or, when moving an own handbook onto the bases, a text "
                  "file with one old ID per line, optionally followed by the IDs that now carry it")
    check = command("check", "validate a profile and its catalogue")
    check.add_argument("profile", type=Path, help="folder with handbook.toml")
    check.add_argument("--since", type=Path, metavar="DIST|IDS", help=since_help)
    build = command("build", "build the handbook release")
    build.add_argument("profile", type=Path, help="folder with handbook.toml")
    build.add_argument("--out", type=Path, help="release folder (default: dist/ next to handbook.toml)")
    build.add_argument("--check", action="store_true", help="compare a fresh build with --out")
    build.add_argument("--since", type=Path, metavar="DIST|IDS", help=since_help)
    for quiet in (check, build):
        quiet.add_argument("--verbose", action="store_true", help="also print the notes, such as amendments of MUST "
                           "rules and new rules, instead of only their number")
    update_parser = command("update", "move a handbook to another release of handbook-base: raise the tag in vendir.yml, "
                            "run vendir sync for it, check and build, and say what changed; commits nothing")
    update_parser.add_argument("profile", type=Path, help="folder with handbook.toml")
    update_parser.add_argument("version", nargs="?", help="release of handbook-base, such as 1.2.0 (default: the latest)")
    audit_parser = command("audit", "list deviations and audit repositories")
    audit_parser.add_argument("profile", type=Path, help="folder with handbook.toml, or a built handbook release; "
                              "checks run from a release outside the audited repositories, or from the one this tool lies in")
    audit_parser.add_argument("repos", type=Path, nargs="*", help="repository folders to audit")
    audit_parser.add_argument("--report", type=Path, metavar="FILE", help="also write the conformance report as JSON")
    audit_parser.add_argument("--markdown", type=Path, metavar="FILE",
                              help="also write the conformance report as Markdown")
    audit_parser.add_argument("--verbose", action="store_true", help="print the whole conformance report instead of only "
                              "the errors and warnings")
    audit_parser.add_argument("--today", type=datetime.date.fromisoformat, default=datetime.date.today(),
                              help="date to check expiry against (default: today)")
    audit_parser.add_argument("--no-checks", action="store_true",
                              help="run no check of the kit; the report lists them as skipped")
    audit_parser.add_argument("--network", action="store_true",
                              help="also run the checks of the kit that need the network (network = true)")
    audit_parser.add_argument("--strict", action="store_true",
                              help="a hard gate: report as errors also the advice that the audit reported as errors "
                                   "before it became advisory (unknown rules, empty reasons, missing or foreign "
                                   "releases, invalid declarations, broken links, checks that could not run); by default "
                                   "the audit fails only for an unmet MUST rule, a vendored release that does not "
                                   "verify and a looser parameter without a deviation")
    audit_parser.add_argument("--all", action="store_true", dest="complete",
                              help="the repositories given are all of the organisation's: an entry of "
                                   "exceptions.toml that matches none of them is a warning, not a note")
    apply_parser = command("apply", "link and copy the kit components into a repository")
    apply_parser.add_argument("repo", type=Path, help="repository folder with repository.toml")
    apply_parser.add_argument("--check", action="store_true", help="report missing or wrong links only")
    return main_parser


def require_folder(path, what):
    if not Path(path).is_dir():
        hint = (f"Pass {what}." if not str(path).endswith(".json") else
                "--json takes no file: it prints the findings to stdout. Write the conformance report with "
                f"--report {path}.")
        raise UsageError(f"{path} is not a folder", hint)


def run(args, out, err):
    """Runs one command; returns (exit code, findings)."""
    if args.command == "init":
        return init(args, out)
    if args.command == "init-repository":
        return init_repository(args, out)
    if args.command == "apply":
        require_folder(args.repo, "the folder of the repository, with repository.toml")
        findings = apply(args.repo, args.check, out)
        return (1 if findings.count("error") else 0), findings
    require_folder(args.profile, "the folder with handbook.toml; handbook.py init writes a new one")
    for repo in getattr(args, "repos", []):
        require_folder(repo, "the folder of a repository to audit")
    if args.command == "update":
        return update(args, out)
    if args.command == "audit" and not (args.profile / "handbook.toml").exists() and (
            args.profile / "rules.json").is_file():
        hb = ReleaseHandbook(args.profile)  # a repository audits itself with its vendored release
    else:
        hb = Handbook(args.profile)
    if getattr(args, "since", None) and hb.loaded and not hb.findings.count("error"):
        if args.since.is_file():
            compare_ids(hb, args.since)  # the IDs of an own handbook before the move onto the bases
        else:
            require_folder(args.since, "the dist/ folder of the previous release, or a text file with one old "
                           "ID per line")
            compare_releases(hb, args.since)
    errors = hb.findings.count("error")
    # The audit reports check errors along with its own findings, as long as the profile loaded.
    if args.command == "check" or (errors and (args.command == "build" or not hb.loaded)):
        hb.findings.print(out if args.command == "check" else err, args.verbose)
        rules = len(hb.handbook_rules()) if hb.loaded else 0
        components = len(hb.kit_components()) if hb.loaded else 0
        print(f"check: {args.profile}: {errors} error(s), {hb.findings.count('warning')} warning(s), "
              f"{rules} rules and {components} kit components in the handbook", file=out)
        return (1 if errors else 0), hb.findings
    if args.command == "build":
        return command_build(hb, args.out or hb.dir / "dist", args.check, out, err, args.verbose), hb.findings
    hb.text = hb.locale(Findings())
    report = audit(hb, args.repos, args.today, checks=not args.no_checks, network=args.network,
                   strict=args.strict, complete=args.complete)
    markdown = render_report(report, hb.text, hb.findings.items)
    if args.verbose:
        out.write(markdown)
    else:
        shown = Findings()  # in the handbook's language, like the report
        for item in hb.findings:
            shown.add(item.level, item.where, *localised_finding(item, hb.text))
        shown.print(out, notes=False)
    if args.report:
        args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8",
                               newline="\n")
    if args.markdown:
        args.markdown.write_text(markdown, encoding="utf-8", newline="\n")
    unrun = report["summary"]["checks_not_run"]
    print(f"audit: {report['summary']['errors']} error(s), {report['summary']['warnings']} warning(s)"
          + (f"; {unrun} check(s) of the kit did not run" if unrun else ""), file=err)
    return (1 if report["summary"]["errors"] else 0), hb.findings


def main(argv=None):
    argv = [str(arg) for arg in (sys.argv[1:] if argv is None else argv)]
    as_json = "--json" in argv
    names = ("init", "init-repository", "check", "build", "update", "audit", "apply")
    command = next((arg for arg in argv if arg in names), "")
    out, err = (io.StringIO(), io.StringIO()) if as_json else (sys.stdout, sys.stderr)
    findings, target = Findings(), ""
    try:
        args = parser().parse_args(argv)
        target = str(next(getattr(args, key) for key in ("dir", "repo", "profile") if hasattr(args, key)))
        code, findings = run(args, out, err)
    except UsageError as error:
        message, hint = error.message, error.hint
        if error.where:  # raised by the parser for the command it parsed
            message, hint = f"{error.where}: {message}", f"Run {error.where} --help for its arguments and options."
        findings.error("command line", message, hint)
        if not as_json:
            print(f"error: {message}" + (f"\n  hint: {hint}" if hint else ""), file=sys.stderr)
        code = 2
    except Exception as error:  # noqa: BLE001 - the tool could not run: exit code 2 with a finding
        traceback.print_exc(file=sys.stderr)
        findings.error(TOOL, f"cannot run: {type(error).__name__}: {error}",
                       "Check that the files and folders the message names can be read and written; otherwise "
                       "report the traceback on stderr as a fault of handbook.py.")
        code = 2
    if as_json:
        print(oc_tools.findings_json(TOOL, base_version(), command, target, findings), end="")
    return code
