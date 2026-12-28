"""The files of profiles, catalogues and releases: TOML, front matter, rule and amendment files and the
schemas, and the safe paths and new files the tool writes."""

import errno
import json
import os
import posixpath
import re
import stat
import string
import tomllib

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

from .base import HEADING, SECTIONS, common_part, spec_doc
from .text import fenced, plain


def read_file(path, limit=1 << 24):
    """The bytes of a regular file of at most limit bytes, else OSError. For files of an audited repository,
    where a link to a pipe, a device or an endless file would block the audit or fill the memory."""
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOCTTY", 0) | getattr(os, "O_BINARY", 0))
    with open(fd, "rb") as handle:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise OSError(errno.EINVAL, "not a regular file", str(path))
        data = handle.read(limit + 1)
    if len(data) > limit:
        raise OSError(errno.EFBIG, f"larger than {limit} bytes", str(path))
    return data


DEEPEST = 100  # levels of nesting; no file of a repository that the tool reads needs a tenth of it


def parse(loads, data):
    """loads(data), json.loads or tomllib.loads, with a ValueError also for data nested so deeply that it, or
    a later step that walks it, would end the audit with a RecursionError."""
    try:
        found = loads(data)
    except RecursionError:
        raise ValueError("is nested too deeply") from None
    level = [found]
    for _ in range(DEEPEST):
        level = [child for item in level if isinstance(item, (dict, list))
                 for child in (item.values() if isinstance(item, dict) else item)]
        if not level:
            return found
    raise ValueError("is nested too deeply")


def read_toml(path, findings, where):
    try:
        return plain(parse(tomllib.loads, read_file(path).decode("utf-8")))
    except OSError as error:
        hint = (f"Create {where}; for a new handbook, handbook.py init writes a skeleton."
                if where == "handbook.toml" else f"Make {where} a readable file.")
        findings.error(where, f"cannot be read: {error.strerror}", hint)
    except UnicodeDecodeError:
        findings.error(where, "is not UTF-8 text", f"Save {where} as UTF-8.")
    except ValueError as error:
        findings.error(where, f"does not parse: {error}", f"Fix the TOML syntax of {where} where the "
                       "message points.")
    return None


def front_matter(path):
    """(front matter, the lines after it) of a file that starts with a +++ block; raises ValueError."""
    lines = path.read_text(encoding="utf-8").split("\n")
    if lines[0].rstrip() != "+++":
        raise ValueError("does not start with a +++ front matter block")
    end = next((i for i in range(1, len(lines)) if lines[i].rstrip() == "+++"), None)
    if end is None:
        raise ValueError("the front matter block is not closed with +++")
    try:
        return plain(tomllib.loads("\n".join(lines[1:end]))), lines[end + 1:]
    except tomllib.TOMLDecodeError as error:
        raise ValueError(f"the front matter does not parse: {error}") from None


def parse_amendment_file(path):
    """(front matter, Markdown body) of amend/<ID>.<lang>.md; raises ValueError with the reason. The body
    has no first- or second-level headings, because the build puts it below the rule's Rule section."""
    meta, lines = front_matter(path)
    for line, in_fence in fenced(lines):
        heading = HEADING.match(line) if not in_fence else None
        if heading and len(heading[1]) <= 2:
            raise ValueError(f"has the heading '{line.strip()}'; an amendment's text uses headings of level "
                             "three or lower")
    return meta, "\n".join(lines).strip("\n")


def parse_rule_file(path):
    """Returns (front matter, {section: text}); raises ValueError with the reason."""
    meta, lines = front_matter(path)
    sections, current = {}, None
    for line, in_fence in fenced(lines):
        if not in_fence and line.startswith("## "):
            current = line[3:].strip()
            if current not in SECTIONS:
                raise ValueError(f"unknown section '## {current}'; sections are {', '.join(SECTIONS)}")
            if current in sections:
                raise ValueError(f"section '## {current}' appears twice")
            sections[current] = []
        elif current is None:
            if line.strip():
                raise ValueError("text before the first section")
        else:
            sections[current].append(line)
    return meta, {name: "\n".join(body).strip("\n") for name, body in sections.items()}


def load_schemas(root):
    """Schemas of the source and the schemas of common by file name, resolved by their $id without
    network access."""
    schemas, resources = {}, []
    common = common_part(root, "schemas")
    paths = sorted((root / "schemas").rglob("*.schema.json"))
    paths += [] if common.is_relative_to(root / "schemas") else sorted(common.glob("*.schema.json"))
    for path in paths:
        schema = json.loads(path.read_text(encoding="utf-8"))
        resources.append((schema["$id"], Resource.from_contents(schema)))
        if path.parent.name == "v1":
            schemas[path.name] = schema
    return schemas, Registry().with_resources(resources)


# Where each schema is explained, for the hints of validation errors.
SCHEMA_DOCS = {
    "handbook.schema.json": ("profiles.md", "profile file"),
    "exceptions.schema.json": ("deviations.md", None),
    "rule.schema.json": ("rules.md", None),
    "amendment.schema.json": ("profiles.md", "amendments"),
    "component.schema.json": ("kit.md", None),
    "repository.schema.json": ("profiles.md", "repository declaration"),
}


# Fields of rules and amendments that handbook-base had before 0.7.0.
REMOVED = {"must_from", "review_by", "mappings", "widen"}


def schema_hint(name, error, where):
    """How to fix one validation error, naming the file and the field."""
    if name not in SCHEMA_DOCS:  # a file the build writes, such as manifest.json or kit.json
        return ("Build the release again with handbook.py build and vendor it unchanged; never edit "
                "the files of a release.")
    field = ".".join(map(str, error.absolute_path))
    doc = spec_doc(*SCHEMA_DOCS[name])
    if error.validator == "required":
        missing = re.match(r"'([^']+)'", error.message)
        key = missing[1] if missing else "the missing field"
        return f"Add {field + '.' if field else ''}{key} to {where}, as {doc} describes."
    if error.validator == "additionalProperties":
        gone = sorted(REMOVED & set(re.findall(r"'([^']+)'", error.message)))
        if gone:
            return f"Remove {', '.join(gone)} from {where}: handbook-base 0.7.0 no longer has it."
        return (f"Remove the unknown field{' of ' + field if field else ''} from {where}, or correct its "
                f"spelling ({doc}).")
    return f"Correct {field or 'the content'} in {where} so that it matches {doc}."


def validate(schemas, registry, name, data, where, findings):
    """Validates data against a schema by file name; reports every error. True if valid."""
    validator = Draft202012Validator(schemas[name], registry=registry, format_checker=FormatChecker())
    errors = sorted(validator.iter_errors(data), key=lambda e: [str(p) for p in e.absolute_path])
    for error in errors:
        path = "/".join(map(str, error.absolute_path)) or "(root)"
        findings.error(where, f"{path}: {error.message}", schema_hint(name, error, where))
    return not errors


def placeholders(text):
    """The names of the {placeholders} of a label."""
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def safe_path(path):
    """A normalised relative POSIX path inside the repository, or None if it would leave it."""
    normal = posixpath.normpath(path)
    if posixpath.isabs(normal) or normal == ".." or normal.startswith("../") or "\\" in normal:
        return None
    return normal


def inside(path, folder):
    """Whether path is folder or lies in it, ignoring case (file systems may ignore it too)."""
    path, folder = str(path).casefold(), str(folder).casefold().rstrip("/" + os.sep)
    return path == folder or path.startswith(folder + "/") or path.startswith(folder + os.sep)


def reserved_target(path, base):
    """Whether a target path lies in .git/ or in the handbook folder base, where no kit file goes."""
    return any(inside(path, posixpath.normpath(folder)) for folder in (".git", base))


def create_file(dest, data):
    """Writes a new file; fails if anything, also a link, is already there (O_EXCL)."""
    with open(dest, "xb") as handle:
        handle.write(data)


def applies(applies_to, declaration):
    """Whether applies_to of a rule or component covers a repository; without a declaration, yes."""
    if declaration is None:
        return True
    kinds, visibility = applies_to["kind"], applies_to["visibility"]
    return ("all" in kinds or bool(set(kinds) & set(declaration["kind"]))) and (
        "all" in visibility or declaration["visibility"] in visibility
    )


def chosen_targets(targets, declaration):
    """The targets of a component that count for a repository: those of its visibility (private without a
    declaration) and kinds. A target for certain kinds takes the place of one for the same path without."""
    visibility = declaration["visibility"] if declaration else "private"
    kinds = set(declaration["kind"]) if declaration else set()
    mine = [target for target in targets if target.get("visibility", visibility) == visibility
            and ("kind" not in target or kinds & set(target["kind"]))]
    special = {target["path"] for target in mine if "kind" in target}
    return [target for target in mine if "kind" in target or target["path"] not in special]
