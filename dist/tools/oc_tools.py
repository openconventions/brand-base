"""Shared code of the tools of the bases of Open Conventions (spec/tooling.md).

Python standard library only. It lies next to oc_release.py, which it imports, and ships with it in
tools/ of every base release, so a vendored base runs offline on its own. It holds what two or more
of the tools share:

- Findings and their output: Finding, Findings, findings_object, findings_json, print_findings,
  exit_code, and utf8_output for UTF-8 on every system.
- The command line: UsageError and ArgumentParser, which raises it instead of exiting.
- Files: read_json, write_text, release_version, compare_trees, replace_folder and GITATTRIBUTES, and
  link_below and write_new, which write only inside a folder and never through a symbolic link.
- TOML and REUSE.toml: toml_string, toml_value, reuse_annotation and reuse_toml.
- Versions and changelogs: is_version, version_tuple, version_key, breaking, next_breaking and
  changelog_section.
- Licences: LICENCE_ID, own_terms, spdx_url and holds_placeholder.
- Contrast (WCAG 2.2): relative_luminance and contrast_ratio.
"""

import argparse
import json
import os
import re
import shutil
import stat
import sys
import tempfile
from collections import namedtuple
from pathlib import Path

from oc_release import MANIFEST, SEMVER

LEVELS = ("error", "warning", "note")

# Findings ---------------------------------------------------------------------------------------


class Finding(str):
    """One finding of spec/tooling.md: as a string `<where>: <message>`, with its level, where,
    message, hint and the rule it is about. A tool may subclass it to carry fields of its own."""

    def __new__(cls, where, message, hint=None, level="error", rule=None):
        self = super().__new__(cls, f"{where}: {message}")
        self.where, self.message, self.hint, self.level, self.rule = str(where), message, hint, level, rule
        return self

    def replace(self, **changes):
        """A copy with some fields changed, such as replace(level="warning")."""
        values = {**vars(self), **changes}
        copy = str.__new__(type(self), f"{values['where']}: {values['message']}")
        vars(copy).update(values)
        return copy

    def as_text(self):
        """The text form: `<level>: <where>: <message>`, then an indented `hint:` line when there is
        a hint."""
        return f"{self.level}: {self.where}: {self.message}" + (f"\n  hint: {self.hint}" if self.hint else "")

    def as_json(self):
        """The finding as findings.schema.json describes it."""
        data = {"level": self.level, "where": self.where, "message": self.message}
        if self.hint:
            data["hint"] = self.hint
        if self.rule:
            data["rule"] = self.rule
        return data


class Findings(list):
    """Findings in the order they were found."""

    def add(self, where, message, hint=None, level="error", rule=None):
        finding = Finding(where, message, hint, level, rule)
        self.append(finding)
        return finding

    def count_of(self, level):
        return sum(1 for finding in self if finding.level == level)

    def print_text(self, stream=None):
        print_findings(self, stream)

    def as_json(self, levels=LEVELS):
        return [finding.as_json() for finding in self if finding.level in levels]


def exit_code(findings):
    """1 when a finding is an error, else 0."""
    return 1 if any(finding.level == "error" for finding in findings) else 0


def print_findings(findings, stream=None):
    """The text form of every finding, to stderr unless another stream is given."""
    for finding in findings:
        print(finding.as_text(), file=sys.stderr if stream is None else stream)


def findings_object(tool, version, command, target, findings):
    """The findings object of a command (findings.schema.json); ok is true when no finding is an
    error."""
    return {"tool": tool, "version": version, "command": command, "target": str(target),
            "ok": not exit_code(findings), "findings": [finding.as_json() for finding in findings]}


def findings_json(tool, version, command, target, findings):
    """The findings object as the text that --json prints: indented by two spaces, UTF-8 without
    escapes, with a closing line ending."""
    return json.dumps(findings_object(tool, version, command, target, findings), indent=2, ensure_ascii=False) + "\n"


def utf8_output():
    """Writes stdout and stderr as UTF-8 on every system, also on consoles of another code page."""
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")


# Command line -----------------------------------------------------------------------------------


class UsageError(Exception):
    """A wrong command line, or a target the command cannot work on: exit code 2. where names the
    command whose arguments are wrong, such as `ds.py init`, when the parser raised it."""

    def __init__(self, message, hint=None, where=None):
        super().__init__(message)
        self.message, self.hint, self.where = message, hint, where


class ArgumentParser(argparse.ArgumentParser):
    """Raises UsageError instead of exiting, so that a tool reports a wrong command line as a finding,
    also with --json."""

    def error(self, message):
        raise UsageError(message, where=self.prog)


# Files ------------------------------------------------------------------------------------------


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_text(path, text):
    """Writes UTF-8 text with \\n line endings on every system, so builds are byte-identical; creates
    the folders above it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def release_version(base):
    """The version of a base: from its release manifest when it is a vendored release, else from
    VERSION of its repository."""
    base = Path(base)
    if (base / MANIFEST).is_file():
        return read_json(base / MANIFEST)["version"]
    return (base / "VERSION").read_text(encoding="utf-8").strip()


TreeDifferences = namedtuple("TreeDifferences", "missing stray differing")


# The .gitattributes that every init writes (spec/releases.md): LF in every checkout, but the bytes of
# releases and licence texts as they are, because manifests hold their hashes. A font's licence text
# with CRLF line endings would otherwise change in Git and no longer verify.
GITATTRIBUTES = """\
# Text files keep LF line endings in every checkout, also on Windows.
* text=auto eol=lf
# Vendored and built releases and licence texts keep their bytes: manifests list their hashes.
external/** linguist-generated -text
dist/** -text
LICENSES/** -text
OFL*.txt -text
"""


def compare_trees(expected, actual):
    """The files of two folders, compared byte for byte: those of expected that actual lacks
    (missing), those of actual that expected lacks (stray) and those that differ (differing), each as
    sorted paths relative to the folder. A folder that does not exist has no files. A symbolic link is
    never followed: it counts as a file that differs, or as a stray one. So does a file that lost the
    executable bit it has in expected, where the file system has one."""
    def listing(folder):
        folder = Path(folder)
        found = folder.rglob("*") if folder.is_dir() else []
        return {path.relative_to(folder).as_posix(): path for path in found if path.is_symlink() or path.is_file()}

    def differs(want, have):
        if want.is_symlink() or have.is_symlink():
            return True
        lost = os.name != "nt" and want.stat().st_mode & ~have.stat().st_mode & stat.S_IXUSR
        return bool(lost) or want.read_bytes() != have.read_bytes()

    want, have = listing(expected), listing(actual)
    return TreeDifferences(
        sorted(set(want) - set(have)),
        sorted(set(have) - set(want)),
        sorted(rel for rel in set(want) & set(have) if differs(want[rel], have[rel])),
    )


def link_below(root, path):
    """The first symbolic link on the way from the folder root to path, path itself included, or None.
    A path that is not below root, also through `..`, raises ValueError. root itself may be a link: it is
    the folder the user named. A tool that writes into a folder it did not make asks this first, because
    a link in a prepared repository would lead the file to a place outside it."""
    root, path = Path(root), Path(path)
    steps = (path.relative_to(root) if path.is_absolute() or not root.is_absolute() else path).parts
    if ".." in steps:
        raise ValueError(f"{path} leads out of {root}")
    current = root
    for step in steps:
        current = current / step
        if current.is_symlink():
            return current
    return None


def write_new(root, path, text, executable=False):
    """Creates the file path below the folder root, with the text as write_text writes it. Raises
    FileExistsError when the file exists, also as a dangling link, and OSError when a folder on the way
    is a symbolic link."""
    path = Path(path) if Path(path).is_absolute() else Path(root) / path
    link = link_below(root, path)
    if link == path:
        raise FileExistsError(f"{path} exists as a symbolic link")
    if link:
        raise OSError(f"{link} is a symbolic link; nothing is written through it")
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    if executable:
        path.chmod(0o755)


def _remove(folder):
    """Deletes a folder, also with folders in it that are write-protected."""
    for path in [folder, *folder.rglob("*")]:
        if path.is_dir() and not path.is_symlink():
            path.chmod(0o755)
    shutil.rmtree(folder)


def replace_folder(fresh, out):
    """Replaces the folder out with a copy of the folder fresh; the caller checked with
    oc_release.replace_problem that out may go. The copy is made next to out first and then renamed, so
    a full disk or an interruption never leaves a part of the new release in out."""
    fresh, out = Path(fresh), Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    beside = Path(tempfile.mkdtemp(prefix=f".{out.name}-", dir=out.parent))
    new, old = beside / "new", beside / "old"
    try:
        shutil.copytree(fresh, new)
        if out.exists():
            out.rename(old)
        try:
            new.rename(out)
        except BaseException:  # also Ctrl+C between the two steps
            if old.exists() and not out.exists():
                old.rename(out)  # when this fails too, the old release stays in beside
            raise
    except BaseException:
        if out.exists() or not old.exists():
            shutil.rmtree(beside, ignore_errors=True)
        raise
    _remove(beside)


# TOML and REUSE.toml ----------------------------------------------------------------------------


def toml_string(text, ascii=False):
    """A TOML basic string; JSON's escapes are valid TOML escapes, but TOML also wants the character
    U+007F escaped. ascii also escapes every character outside ASCII."""
    def escape(match):
        code = ord(match[0])
        return f"\\u{code:04x}" if code <= 0xffff else f"\\U{code:08x}"  # TOML knows no surrogate pairs

    return re.sub(r"[^\x00-\x7e]" if ascii else "\x7f", escape, json.dumps(text, ensure_ascii=False))


def toml_value(value, ascii=False):
    """A TOML value: a boolean, a number, an array of a list or tuple, else a string."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(toml_value(item, ascii) for item in value) + "]"
    return toml_string(str(value), ascii)


def reuse_annotation(path, licence, copyright=None, precedence=None, comment=None, ascii=False):
    """One [[annotations]] table of REUSE.toml (REUSE 3.3): path and copyright are a string or a list of
    them, a comment goes above it as # lines."""
    lines = [f"# {line}" for line in comment.split("\n")] if comment else []
    lines += ["[[annotations]]", f"path = {toml_value(path, ascii)}"]
    if precedence:
        lines.append(f"precedence = {toml_string(precedence)}")
    if copyright is not None:
        lines.append(f"SPDX-FileCopyrightText = {toml_value(copyright, ascii)}")
    lines.append(f"SPDX-License-Identifier = {toml_string(licence, ascii)}")
    return "\n".join(lines)


def reuse_toml(annotations, comment=None):
    """REUSE.toml from the tables of reuse_annotation, in order (the last match wins), with a comment
    as # lines above `version = 1`."""
    header = "".join(f"# {line}\n" for line in comment.split("\n")) if comment else ""
    return "\n\n".join([header + "version = 1", *annotations]) + "\n"


# Versions and changelogs ------------------------------------------------------------------------


def is_version(text):
    """Whether text is a version X.Y.Z[-pre-release] of Semantic Versioning without leading zeros."""
    return isinstance(text, str) and SEMVER.fullmatch(text) is not None


def version_tuple(version):
    """(major, minor, patch) of a version, or None if it is none."""
    match = SEMVER.match(version)
    return tuple(int(match[i]) for i in (1, 2, 3)) if match else None


def version_key(version):
    """A version in the order of Semantic Versioning: a pre-release comes before its release, numbers of
    a pre-release are compared as numbers and come before words (rc.2 before rc.10, 1 before rc)."""
    match = SEMVER.fullmatch(version)
    if not match:
        raise ValueError(f"{version!r} is not a version X.Y.Z")
    major, minor, patch, pre = match.groups()
    parts = tuple((0, int(part), "") if part.isdigit() else (1, 0, part) for part in (pre or "")[1:].split(".")) if pre else ()
    return int(major), int(minor), int(patch), pre is None, parts


def breaking(previous, version):
    """Whether version may break previous: a higher major, or a higher minor below 1.0.0."""
    old, new = version_tuple(previous), version_tuple(version)
    return new[0] > old[0] or (new[0] == old[0] == 0 and new[1] > old[1])


def next_breaking(version):
    """The first version after version that may break it: the next major, below 1.0.0 the next
    minor."""
    major, minor, _ = version_tuple(version)
    return f"{major + 1}.0.0" if major else f"0.{minor + 1}.0"


def changelog_section(text, version):
    """The text of the section ## [version] of a changelog (Keep a Changelog) after the version and its
    link in the heading, or None if it has none. A line in a fenced code block is no heading, unless the
    block is never closed."""
    heading = re.compile(rf"##\s+\[?{re.escape(version)}\]?(?:\([^)\n]*\))?(?=\s|$)")
    lines = text.splitlines(keepends=True)
    code, opened, fence, indented = set(), 0, None, False  # the numbers of the lines in closed code blocks
    for number, line in enumerate(lines):
        if fence and indented and re.match(r"##\s", line):  # the list item with the open block ends here
            fence = None
        marker = re.match(r" {0,3}(`{3,}|~{3,})([^\n]*)", line)
        if fence and marker and marker[1].startswith(fence) and not marker[2].strip():
            code.update(range(opened, number))
            fence = None
        elif not fence and marker and not (marker[1][0] == "`" and "`" in marker[2]):
            opened, fence, indented = number, marker[1], line[0] == " "
    start, at = None, 0
    for number, line in enumerate(lines):
        if number not in code and re.match(r"##\s", line):
            if start is not None:
                return text[start:at]
            found = heading.match(line)
            if found:
                start = at + found.end() + line[found.end():found.end() + 1].isspace()
        at += len(line)
    return None if start is None else text[start:]


# Licences ---------------------------------------------------------------------------------------

LICENCE_ID = re.compile(r"^(LicenseRef-[A-Za-z0-9.-]+|[A-Za-z0-9][A-Za-z0-9.+-]*)$")  # one, no expression


def own_terms(licence):
    """Whether a licence is own terms (LicenseRef-…), whose text no list holds."""
    return licence.startswith("LicenseRef-")


def spdx_url(licence):
    """Where the official text of an SPDX licence is."""
    return f"https://spdx.org/licenses/{licence}.html"


def holds_placeholder(path, marker, at_start=False):
    """Whether a file holds the placeholder marker that an init wrote (at its start, with at_start);
    False for a file that cannot be read."""
    try:
        data = Path(path).read_bytes()
    except OSError:
        return False
    return data.startswith(marker.encode()) if at_start else marker.encode() in data


# Contrast ---------------------------------------------------------------------------------------


def relative_luminance(rgb):
    """The relative luminance of an sRGB colour (WCAG 2.2) from its red, green and blue as 0 to 1;
    further components, such as alpha, are ignored."""
    def channel(value):
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

    return 0.2126 * channel(rgb[0]) + 0.7152 * channel(rgb[1]) + 0.0722 * channel(rgb[2])


def contrast_ratio(a, b):
    """The contrast ratio of two opaque sRGB colours (WCAG 2.2), from 1 to 21."""
    high, low = sorted((relative_luminance(a), relative_luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)
