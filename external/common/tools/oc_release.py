"""The release contract of Open Conventions (spec/releases.md), shared by every base.

Python standard library only. Functions:

- write_manifest(dist, name, version, standard=None, executable=(), extra=None, image_sizes=True)
- write_sha256sums(dist)
- verify(dist, include=(), exclude=(), root="") -> list of problems (offline: manifest, hashes, sizes,
  executable bits where the file system has them, no strays, no symbolic links, SHA256SUMS); with
  include or exclude, of a vendored subset of the release
- advice(dist) -> what verify could not check but nothing contradicts, such as the executable bits of
  a release whose manifest has no list of executable files
- glob_match(pattern, path) -> whether a path matches a pattern of vendir's includePaths
- vendir_contents(vendir_file) -> the contents of a vendir.yml (folder, source, git url and ref,
  include, exclude, root), or None when the file uses YAML beyond the plain block form vendir.yml is written in
- vendir_selection(vendir_file, dist) -> (include, exclude, root) of the vendir.yml content that fills
  dist, or None
- vendir_ref_problem(vendir_file, dist) -> why dist is not the release whose tag vendir.yml names, or None
- replace_problem(out, name) -> why out may not be replaced by a release called name, or None
- deterministic_zip(dist, out, top) -> Path
- SEMVER: a regular expression for a version X.Y.Z[-pre-release] without leading zeros

Text files are written with \n line endings on every system, so hashes are the same everywhere.

Command line:
    python3 oc_release.py verify [--vendir <vendir.yml>] <dist> [<dist> ...]
    python3 oc_release.py zip <dist> <out.zip> <top-folder>
    python3 oc_release.py --help

verify checks each folder and prints its problems as <folder>: <problem>, and what it could not check
as <folder>: warning: <text>, then one line per folder;
the exit code is 0 when every folder matches its manifest, 1 when one does not and 2 for a wrong
command line or a file that cannot be read (spec/tooling.md). zip packs only a folder that verifies. With --vendir, a folder that vendir.yml fills with includePaths or
excludePaths is checked as the subset they select (spec/releases.md); every other folder is checked in
full. A folder whose version is not that of the tag vX.Y.Z in vendir.yml has a problem as well: the
folder was not updated after the tag changed. A vendir.yml that does not exist is a problem; one in a
form this tool does not read, or that names no such folder, gives a warning, since the tag and the
selection are then not checked.
"""

import hashlib
import json
import os
import posixpath
import re
import stat
import struct
import sys
import zipfile
from pathlib import Path

MANIFEST = "manifest.json"
SUMS = "SHA256SUMS"
MAX_ALTERNATIVES = 1000  # a pattern with braces stands for at most so many others
ZIP_DATE = (1980, 1, 1, 0, 0, 0)
_PRE = r"(?:0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*)"  # one identifier of a pre-release
SEMVER = re.compile(rf"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-{_PRE}(?:\.{_PRE})*)?$")
# Windows file systems have no executable bit: there, verify checks only that executable files are
# files of the release, and the bit is set when the release is checked out or unpacked elsewhere.
_EXECUTABLE_BITS = os.name != "nt"


def _all_files(dist: Path):
    """Every file below dist, sorted by the parts of its path: paths themselves sort without regard to
    case on Windows, and the order must be the same everywhere."""
    return sorted((path for path in dist.rglob("*") if path.is_file()), key=lambda path: path.relative_to(dist).parts)


def _files(dist: Path):
    """Every file of the release except the top-level manifest and checksum list."""
    for path in _all_files(dist):
        if path.relative_to(dist).as_posix() not in (MANIFEST, SUMS):
            yield path


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _png_size(path: Path):
    head = path.read_bytes()[:24]
    if head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
        return struct.unpack(">II", head[16:24])
    return None


def _read_manifest(dist: Path):
    """The parsed manifest of a release. A file of someone else may be anything: a pipe or a device, which
    would never end, and nesting without end raise ValueError like text that is no JSON."""
    path = dist / MANIFEST
    if path.exists() and not path.is_file():
        raise ValueError("it is no regular file")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except RecursionError:
        raise ValueError("it is nested too deeply") from None


def write_manifest(dist, name, version, standard=None, executable=(), extra=None, image_sizes=True):
    """Writes dist/manifest.json listing every file of dist with SHA-256 and size."""
    dist = Path(dist)
    files = {}
    for path in _files(dist):
        rel = path.relative_to(dist).as_posix()
        entry = {"sha256": _sha256(path), "bytes": path.stat().st_size}
        size = _png_size(path) if image_sizes and path.suffix == ".png" else None
        if size:
            entry["width"], entry["height"] = size
        files[rel] = entry
    manifest = {"name": name, "version": version}
    if standard:
        manifest["standard"] = standard
    manifest["executable"] = sorted(executable)
    manifest["files"] = files
    if extra:
        manifest.update(extra)
    (dist / MANIFEST).write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8",
                              newline="\n")
    return manifest


def _sums_text(dist: Path) -> str:
    lines = [
        f"{_sha256(path)}  {path.relative_to(dist).as_posix()}"
        for path in _all_files(dist)
        if path.relative_to(dist).as_posix() != SUMS
    ]
    return "\n".join(lines) + "\n"


def _sums(text):
    """{path: hash} of a list in the format of sha256sum, in any order; None for a line of another form
    or a path that is there twice."""
    sums = {}
    for line in text.split("\n"):
        if not line:
            continue
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        if not match or match[2] in sums:
            return None
        sums[match[2]] = match[1]
    return sums


def write_sha256sums(dist):
    """Writes dist/SHA256SUMS in the format of sha256sum, including manifest.json."""
    dist = Path(dist)
    (dist / SUMS).write_text(_sums_text(dist), encoding="utf-8", newline="\n")


def replace_problem(out, name):
    """Why the folder out may not be replaced by a release called name, or None if it may.

    A missing or empty folder may be replaced, and so may an earlier release of the same name.
    Anything else (a file, a foreign release, a folder of other files) is refused.
    """
    out = Path(out)
    if out.is_symlink():
        return f"{out} is a symbolic link; give the folder itself"
    if not out.exists():
        return None
    if not out.is_dir():
        return f"{out} is not a folder"
    if not any(out.iterdir()):
        return None
    try:
        manifest = _read_manifest(out)
    except (OSError, ValueError):
        return f"{out} is not empty and holds no release; refusing to replace it"
    found = manifest.get("name") if isinstance(manifest, dict) else None
    if found != name:
        return f"{out} holds the release '{found}', not '{name}'; refusing to replace it"
    return None


def glob_match(pattern, path):
    """Whether a path relative to a source matches a pattern of vendir's includePaths or excludePaths, as
    doublestar 1, which vendir uses, reads it: `*` and `?` stay within one folder, `**` spans folders only
    as a whole part of the path (`a/**/b` also matches `a/b`; in `a**` it is a `*`), `{x,y}` is either,
    also nested, `[...]` one character of a class and `[^...]` one outside it (`[!...]` negates nothing),
    and a backslash takes the next character as it is. A pattern is made plain first, so ./dist//a is
    dist/a. Raises re.error for a pattern that is not valid,
    such as the class [z-a]; verify reports such a pattern as a problem."""
    return re.fullmatch(_glob_regex(pattern), path) is not None


def _glob_regex(pattern):
    pattern = posixpath.normpath(pattern).lstrip("/")  # vendir joins it to a folder, which does the same
    try:
        options = _alternatives(pattern)
    except RecursionError:
        raise re.error("too many braces", pattern) from None
    if len(options) > MAX_ALTERNATIVES:
        raise re.error("too many alternatives in braces", pattern)
    return "|".join(f"(?:{_parts_regex(option)})" for option in options)


def _alternatives(pattern):
    """The patterns without braces that a pattern stands for."""
    depth, start, cuts, i = 0, None, [], 0
    while i < len(pattern):
        char = pattern[i]
        if char == "\\":
            i += 1
        elif char == "[" and not depth:  # a class of its own; a brace in it is a character
            i = _class_end(pattern, i)
        elif char == "{":
            depth += 1
            if depth == 1:
                start, cuts = i, [i]
        elif char == "}" and depth:
            depth -= 1
            if not depth:
                cuts.append(i)
                found = []
                for a, b in zip(cuts, cuts[1:]):
                    found += _alternatives(_one_part(pattern[:start] + pattern[a + 1:b] + pattern[i + 1:], start))
                    if len(found) > MAX_ALTERNATIVES:
                        break
                return found
        elif char == "," and depth == 1:
            cuts.append(i)
        i += 1
    if depth:
        raise re.error("a brace is not closed", pattern, start)
    return [pattern]


def _one_part(pattern, at):
    """A pattern whose part of the path at the index at came out of braces: there, ** is only a *."""
    begin = pattern.rfind("/", 0, at) + 1
    end = pattern.find("/", begin)
    end = len(pattern) if end < 0 else end
    return pattern[:begin] + "*" + pattern[end:] if pattern[begin:end] == "**" else pattern


def _class_end(pattern, start):
    """The index of the bracket that closes the class at pattern[start]."""
    i = start + 1
    while i < len(pattern) and pattern[i] != "]":
        i += 2 if pattern[i] == "\\" else 1
    if i >= len(pattern) or i == start + 1:
        raise re.error("a class is empty or not closed", pattern, start)
    return i


def _parts_regex(pattern):
    """The regular expression of a pattern without braces, part by part of the path."""
    parts, part, i = [], "", 0  # a part is None for **
    begin = 0
    while i <= len(pattern):
        char = pattern[i] if i < len(pattern) else "/"
        if char == "/":
            if pattern[begin:i] != "**":
                parts.append(part)
            elif not parts or parts[-1] is not None:  # ** twice in a row says nothing more
                parts.append(None)
            part, begin = "", i + 1
        elif char == "*":
            part += "[^/]*"
        elif char == "?":
            part += "[^/]"
        elif char == "\\":
            i += 1
            if i == len(pattern):
                raise re.error("a backslash at the end", pattern, i - 1)
            part += re.escape(pattern[i])
        elif char == "[":
            end = _class_end(pattern, i)
            part += _class_regex(pattern, i, end)
            i = end
        else:
            part += re.escape(char)
        i += 1
    out = ""
    for index, part in enumerate(parts):
        last = index == len(parts) - 1
        if part is None:
            out += ".+" if last else "(?:[^/]+/)*"
        else:
            out += part + ("" if last else "/")
    return out


def _class_regex(pattern, start, end):
    """The regular expression of the class pattern[start:end + 1]; it never matches a slash."""
    body, negated = pattern[start + 1:end], pattern[start + 1] == "^"
    characters = re.findall(r"\\.|.", body[negated:], re.S)
    ranges, i = "", 0
    while i < len(characters):
        low = high = characters[i]
        if low == "-":
            raise re.error("a class with a range that has no start", pattern, start)
        if characters[i + 1:i + 2] == ["-"]:
            if i + 2 >= len(characters) or characters[i + 2] == "-":
                raise re.error("a class with a range that has no end", pattern, start)
            high = characters[i + 2]
            i += 2
        low, high = low[-1], high[-1]
        if low > high:
            raise re.error(f"bad character range {low}-{high}", pattern, start)
        ranges += re.escape(low) + ("" if low == high else "-" + re.escape(high))
        i += 1
    if not ranges:
        raise re.error("a class is empty", pattern, start)
    return f"(?!/)[{'^' if negated else ''}{ranges}]"


def verify(dist, include=(), exclude=(), root=""):
    """Checks a vendored release offline; returns a list of problems (empty if it matches).

    With include or exclude, the folder holds a subset of the release, selected as vendir's
    includePaths and excludePaths do, matched against root/<path in the release> (root is vendir's
    newRootPath, so the patterns are those of vendir.yml): a listed file that the selection leaves out
    may be missing, while every present file is checked as always, every selected one must be
    present, and a pattern of include that selects no file of the release is a problem.
    """
    dist = Path(dist)
    if dist.is_symlink():  # it could lead anywhere, also out of the repository
        return ["is a symbolic link; a release is a folder of its own"]
    problems = []
    include, exclude = list(include), list(exclude)
    subset = bool(include or exclude)
    root = root.strip("/")

    def source(rel):
        return f"{root}/{rel}" if root else rel

    def selected(rel):
        return ((not include or any(glob_match(p, source(rel)) for p in include))
                and not any(glob_match(p, source(rel)) for p in exclude))

    for pattern in [*include, *exclude]:
        try:
            re.compile(_glob_regex(pattern))
        except re.error as error:
            problems.append(f"the pattern {pattern!r} is not valid: {error}")
    if problems:
        return problems

    try:
        manifest = _read_manifest(dist)
    except (OSError, ValueError) as error:
        return [f"no readable {MANIFEST}: {error}"]
    if not isinstance(manifest, dict) or not isinstance(manifest.get("files"), dict):
        return [f"{MANIFEST} has no files table"]
    if not isinstance(manifest.get("name"), str) or not manifest["name"]:
        problems.append(f"{MANIFEST} has no name")
    if not isinstance(manifest.get("version"), str) or not SEMVER.fullmatch(manifest["version"]):
        problems.append(f"{MANIFEST} has no version X.Y.Z")
    links = sorted(p.relative_to(dist).as_posix() for p in dist.rglob("*") if p.is_symlink())
    if links:  # a release holds only files and folders; a link could lead anywhere
        return [f"{rel}: is a symbolic link; a release holds no links" for rel in links]
    for path in sorted(dist.rglob("*")):
        if not path.is_file() and not path.is_dir():
            problems.append(f"{path.relative_to(dist).as_posix()}: is neither a file nor a folder")
    listed = manifest["files"]
    present = {p.relative_to(dist).as_posix() for p in _files(dist)}
    for rel in sorted(set(listed) - present):
        if not subset or selected(rel):
            problems.append(f"{rel}: listed but missing")
    for pattern in include:
        if not any(glob_match(pattern, source(rel)) for rel in [*listed, MANIFEST, SUMS]):
            problems.append(f"the pattern {pattern!r} of includePaths selects no file of the release")
    for rel in sorted(present - set(listed)):
        problems.append(f"{rel}: present but not listed")
    for rel in sorted(set(listed) & present):
        entry = listed[rel]
        if not isinstance(entry, dict) or not isinstance(entry.get("sha256"), str):
            problems.append(f"{rel}: the manifest entry has no sha256")
            continue
        if _sha256(dist / rel) != entry["sha256"]:
            problems.append(f"{rel}: content differs from the manifest")
        elif "bytes" not in entry:
            problems.append(f"{rel}: the manifest entry has no bytes")
        elif entry["bytes"] != (dist / rel).stat().st_size:
            problems.append(f"{rel}: size differs from the manifest")
    executable = manifest.get("executable", [])  # missing in a release from before the contract: advice()
    if not isinstance(executable, list):
        problems.append(f"{MANIFEST}: executable is not a list")
        executable = []
    for rel in executable:
        if not isinstance(rel, str) or rel not in listed:
            problems.append(f"{MANIFEST}: executable entry {rel!r} is not a file of the release")
            continue
        path = dist / rel
        if subset and rel not in present and not selected(rel):
            continue  # left out of the subset; reported above when it should be there
        if not path.is_file() or (_EXECUTABLE_BITS and not path.stat().st_mode & stat.S_IXUSR):
            problems.append(f"{rel}: must be executable")
    if (dist / SUMS).is_file():
        stated, actual = _sums((dist / SUMS).read_bytes().decode("utf-8", "replace").replace("\r\n", "\n")), _sums(_sums_text(dist))
        if subset and stated is not None:  # the lines of the files that are there
            stated = {rel: digest for rel, digest in stated.items() if rel in actual}
        if stated != actual:
            problems.append(f"{SUMS}: does not match the files of the release")
    return problems


def advice(dist):
    """What verify could not check in a release that it accepts; [] for one that follows the contract.
    A manifest without the list of executable files comes from a release made before the contract: its
    hashes were checked like any other's, only the executable bits were not."""
    try:
        manifest = _read_manifest(Path(dist))
    except (OSError, ValueError):
        return []  # a problem of verify
    if isinstance(manifest, dict) and "executable" not in manifest:
        return [f"{MANIFEST} has no list of executable files, so their executable bits are not checked"]
    return []


_YAML_KEY = re.compile(r"^(?P<key>[A-Za-z_][A-Za-z0-9_.-]*):(?:\s+(?P<value>.*))?$")


def _yaml_scalar(text):
    """A plain or quoted scalar of one line, or ValueError for a form this reader does not take."""
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "'\"":
        return text[1:-1].replace("''", "'") if text[0] == "'" else json.loads(text)
    if text in ("[]", "{}"):  # the empty list or mapping, such as `legalPaths: []`
        return json.loads(text)
    if text in ("~", "null", "Null", "NULL"):
        return None
    if text[:1] in "[{&*!|>%@`" or text.startswith(("'", '"')):
        raise ValueError(f"not a plain scalar: {text}")
    return text


def _yaml_content(content):
    """The content of a line without its comment. A quote counts only where the value starts: inside a
    plain value it is a character. A comment starts at a # after a space or a tab."""
    start = 0
    while content[start:start + 2] == "- ":
        start += len(content[start:]) - len(content[start + 1:].lstrip(" "))
    match = _YAML_KEY.match(content[start:])
    if match:
        start += match.start("value") if match["value"] else len(match["key"]) + 1
    if content[start:start + 1] == "#":  # no value, only a comment
        return content[:start].rstrip()
    value = re.match(r"""'(?:[^']|'')*'|"(?:[^"\\]|\\.)*"|""", content[start:])
    comment = re.compile(r"[ \t]#").search(content, start + value.end())
    return (content[:comment.start()] if comment else content).rstrip()


def _yaml_lines(text):
    """(indent, content) of the lines that carry content, without comments."""
    for raw in text.split("\n"):
        line = raw.rstrip()
        content = line.lstrip(" ")
        if not content or content.startswith("#") or content == "---":
            continue
        if "\t" in line[:len(line) - len(content)] or content.startswith("\t"):
            raise ValueError("a tab in the indentation")
        yield len(line) - len(content), _yaml_content(content)


def _yaml_block(lines, at, indent):
    """The block mapping or sequence that starts at lines[at] with this indent, and the next index."""
    if lines[at][1].startswith("- ") or lines[at][1] == "-":
        items = []
        while at < len(lines) and lines[at][0] == indent and (lines[at][1].startswith("- ") or lines[at][1] == "-"):
            rest = lines[at][1][1:].lstrip(" ")
            if not rest:
                if at + 1 >= len(lines) or lines[at + 1][0] <= indent:
                    raise ValueError("an empty item")
                value, at = _yaml_block(lines, at + 1, lines[at + 1][0])
            elif _YAML_KEY.match(rest):  # "- key: value" starts a mapping one column deeper
                inner = indent + len(lines[at][1]) - len(rest)
                lines[at] = (inner, rest)
                value, at = _yaml_block(lines, at, inner)
            else:
                value, at = _yaml_scalar(rest), at + 1
            items.append(value)
        return items, at
    mapping = {}
    while at < len(lines) and lines[at][0] == indent:
        match = _YAML_KEY.match(lines[at][1])
        if not match or match["key"] in mapping:
            raise ValueError(f"not a key of a block mapping: {lines[at][1]}")
        if match["value"]:
            mapping[match["key"]], at = _yaml_scalar(match["value"]), at + 1
        elif at + 1 < len(lines) and (lines[at + 1][0] > indent or (
                lines[at + 1][0] == indent and (lines[at + 1][1] + " ").startswith("- "))):
            mapping[match["key"]], at = _yaml_block(lines, at + 1, lines[at + 1][0])
        else:
            mapping[match["key"]], at = None, at + 1
    if at < len(lines) and lines[at][0] > indent:
        raise ValueError(f"an unexpected indentation: {lines[at][1]}")
    return mapping, at


def vendir_contents(vendir_file):
    """The contents of a vendir.yml as dicts with folder (the vendored folder relative to the file's
    folder), source (git, directory, …), url and ref (of a git source, else None), include and exclude
    (includePaths, excludePaths) and root (newRootPath); None when the file cannot be read or uses YAML
    beyond the plain block form of mappings, lists and one-line scalars that vendir.yml is written in."""
    if not Path(vendir_file).is_file():  # reading a pipe would never end
        return None
    try:
        text = Path(vendir_file).read_text(encoding="utf-8")
        lines = list(_yaml_lines(text))
        data, end = _yaml_block(lines, 0, lines[0][0]) if lines else ({}, 0)
        if end != len(lines) or not isinstance(data, dict):
            return None
        found = []
        for directory in data.get("directories") or []:
            for content in directory.get("contents") or []:
                source = next((key for key in ("git", "directory", "githubRelease", "http", "image", "imgpkgBundle",
                                               "helmChart", "manual", "inline") if key in content), None)
                settings = content.get(source) if isinstance(content.get(source), dict) else {}
                found.append({
                    "folder": posixpath.normpath(posixpath.join(str(directory["path"]), str(content["path"]))),
                    "source": source,
                    "url": settings.get("url") if source == "git" else None,
                    "ref": settings.get("ref") if source == "git" else None,
                    "include": [str(p) for p in content.get("includePaths") or []],
                    "exclude": [str(p) for p in content.get("excludePaths") or []],
                    "root": str(content.get("newRootPath") or ""),
                })
        return found
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError):
        return None


def _vendir_content(vendir_file, dist):
    """The content of vendir.yml that fills the folder dist, or None when it names no such folder or
    cannot be read."""
    try:
        folder = Path(dist).resolve().relative_to(Path(vendir_file).resolve().parent).as_posix()
    except ValueError:
        return None
    return next((content for content in vendir_contents(vendir_file) or [] if content["folder"] == folder), None)


def vendir_selection(vendir_file, dist):
    """(include, exclude, root) of the content of vendir.yml that fills the folder dist, or None when
    vendir.yml names no such folder or cannot be read: then the folder is verified in full."""
    content = _vendir_content(vendir_file, dist)
    return (content["include"], content["exclude"], content["root"]) if content else None


def vendir_ref_problem(vendir_file, dist):
    """Why the folder dist does not hold the release whose tag vX.Y.Z vendir.yml names, or None. An
    update that changes only the tag, without vendir sync, leaves an older release that still matches
    its own manifest. Another ref (a branch, a commit) or a manifest without a version says nothing."""
    ref = str((_vendir_content(vendir_file, dist) or {}).get("ref") or "")
    try:
        version = _read_manifest(Path(dist)).get("version")
    except (OSError, ValueError, AttributeError):
        return None  # a problem of verify
    if not (ref.startswith("v") and SEMVER.match(ref[1:]) and isinstance(version, str)) or version == ref[1:]:
        return None
    return (f"vendir.yml names {ref}, but the folder holds version {version}; update the folder "
            "(vendir sync --lazy=false, or copy the release by hand) or correct the tag")


def deterministic_zip(dist, out, top):
    """Packs the files the manifest of dist lists, the manifest and SHA256SUMS under one top folder, with
    fixed dates and modes; a file that the manifest does not list stays out. The caller verified dist."""
    dist, out = Path(dist), Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((dist / MANIFEST).read_text(encoding="utf-8"))
    executable = set(manifest.get("executable", []))
    names = [*manifest["files"], MANIFEST, *([SUMS] if (dist / SUMS).is_file() else [])]
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for rel in sorted(names, key=lambda rel: rel.split("/")):
            info = zipfile.ZipInfo(f"{top}/{rel}", ZIP_DATE)
            info.create_system = 3  # Unix on every system, or the modes would not count
            info.external_attr = (0o755 if rel in executable else 0o644) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, (dist / rel).read_bytes())
    return out


def usage():
    """The command-line part of the module's documentation."""
    return __doc__[__doc__.index("Command line:"):].strip()


def main(argv):
    try:
        return _run(argv[1:])
    except OSError as error:  # an unreadable file: the tool could not run
        print(f"oc_release.py: {error.filename or 'a file'}: {error.strerror or error}", file=sys.stderr)
        return 2


def _run(args):
    if args and args[0] in ("-h", "--help", "help"):
        print(usage())
        return 0
    vendir = None
    if len(args) >= 3 and args[0] == "verify" and args[1] == "--vendir":
        vendir, args = args[2], [args[0], *args[3:]]
    if len(args) >= 2 and args[0] == "verify" and not any(arg.startswith("-") for arg in args[1:]):
        failed, readable = 0, False
        if vendir and not Path(vendir).is_file():
            print(f"{vendir}: does not exist; leave out --vendir for a folder without vendir.yml")
            failed = 1
        elif vendir and vendir_contents(vendir) is None:
            print(f"{vendir}: warning: not in the plain block form this tool reads, so its tags are not compared with "
                  "the folders, and every folder is checked in full")
        else:
            readable = bool(vendir)
        for folder in args[1:]:
            selection = vendir_selection(vendir, folder) if vendir else None
            problems = verify(folder, *selection) if selection else verify(folder)
            stale = vendir_ref_problem(vendir, folder) if vendir else None
            problems += [stale] if stale else []
            for problem in problems:
                print(f"{folder}: {problem}")
            for text in advice(folder):
                print(f"{folder}: warning: {text}")
            if readable and selection is None:
                print(f"{folder}: warning: {vendir} names no such folder, so its version is not compared with a tag")
            print(f"verify: {folder}: {'ok' if not problems else f'{len(problems)} problem(s)'}")
            failed += bool(problems)
        return 1 if failed else 0
    if len(args) == 4 and args[0] == "zip":
        dist, out = Path(args[1]), Path(args[2])
        problems = verify(dist)
        if out.resolve().is_relative_to(dist.resolve()):
            problems.append(f"the archive {out} would lie in the release; write it to another folder")
        for problem in problems:
            print(f"{dist}: {problem}", file=sys.stderr)
        if problems:
            return 1
        print(deterministic_zip(dist, out, args[3]))
        return 0
    print(f"oc_release.py: wrong command line: {' '.join(args) or '(none)'}\n\n{usage()}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    os.umask(0o022)
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv))
