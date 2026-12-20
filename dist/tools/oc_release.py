"""The release contract of Open Conventions (spec/releases.md), shared by every base.

Python standard library only. Functions:

- write_manifest(dist, name, version, standard=None, executable=(), extra=None, image_sizes=True)
- write_sha256sums(dist)
- verify(dist) -> list of problems (offline: manifest, hashes, sizes, executable bits where the
  file system has them, no strays, no symbolic links, SHA256SUMS)
- replace_problem(out, name) -> why out may not be replaced by a release called name, or None
- deterministic_zip(dist, out, top) -> Path
- SEMVER: a regular expression for a version X.Y.Z[-pre-release] without leading zeros

Text files are written with \n line endings on every system, so hashes are the same everywhere.

Command line:
    python3 oc_release.py verify <dist> [<dist> ...]
    python3 oc_release.py zip <dist> <out.zip> <top-folder>
    python3 oc_release.py --help

verify checks each folder and prints its problems as <folder>: <problem>, then one line per folder;
the exit code is 0 when every folder matches its manifest, 1 when one does not and 2 for a wrong
command line (spec/tooling.md).
"""

import hashlib
import json
import os
import re
import stat
import struct
import sys
import zipfile
from pathlib import Path

MANIFEST = "manifest.json"
SUMS = "SHA256SUMS"
ZIP_DATE = (1980, 1, 1, 0, 0, 0)
SEMVER = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-[0-9A-Za-z.-]+)?$")
# Windows file systems have no executable bit: there, verify checks only that executable files are
# files of the release, and the bit is set when the release is checked out or unpacked elsewhere.
_EXECUTABLE_BITS = os.name != "nt"


def _files(dist: Path):
    """Every file of the release except the top-level manifest and checksum list."""
    for path in sorted(dist.rglob("*")):
        if path.is_file() and path.relative_to(dist).as_posix() not in (MANIFEST, SUMS):
            yield path


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _png_size(path: Path):
    head = path.read_bytes()[:24]
    if head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
        return struct.unpack(">II", head[16:24])
    return None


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
        for path in sorted(dist.rglob("*"))
        if path.is_file() and path.relative_to(dist).as_posix() != SUMS
    ]
    return "\n".join(lines) + "\n"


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
        manifest = json.loads((out / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return f"{out} is not empty and holds no release; refusing to replace it"
    found = manifest.get("name") if isinstance(manifest, dict) else None
    if found != name:
        return f"{out} holds the release '{found}', not '{name}'; refusing to replace it"
    return None


def verify(dist):
    """Checks a vendored release offline; returns a list of problems (empty if it matches)."""
    dist = Path(dist)
    problems = []
    try:
        manifest = json.loads((dist / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return [f"no readable {MANIFEST}: {error}"]
    if not isinstance(manifest, dict) or not isinstance(manifest.get("files"), dict):
        return [f"{MANIFEST} has no files table"]
    links = sorted(p.relative_to(dist).as_posix() for p in dist.rglob("*") if p.is_symlink())
    if links:  # a release holds only files and folders; a link could lead anywhere
        return [f"{rel}: is a symbolic link; a release holds no links" for rel in links]
    listed = manifest["files"]
    present = {p.relative_to(dist).as_posix() for p in _files(dist)}
    for rel in sorted(set(listed) - present):
        problems.append(f"{rel}: listed but missing")
    for rel in sorted(present - set(listed)):
        problems.append(f"{rel}: present but not listed")
    for rel in sorted(set(listed) & present):
        entry = listed[rel]
        if not isinstance(entry, dict) or not isinstance(entry.get("sha256"), str):
            problems.append(f"{rel}: the manifest entry has no sha256")
            continue
        if _sha256(dist / rel) != entry["sha256"]:
            problems.append(f"{rel}: content differs from the manifest")
        elif "bytes" in entry and entry["bytes"] != (dist / rel).stat().st_size:
            problems.append(f"{rel}: size differs from the manifest")
    executable = manifest.get("executable")
    if not isinstance(executable, list):
        problems.append(f"{MANIFEST}: executable is missing or not a list")
        executable = []
    for rel in executable:
        if not isinstance(rel, str) or rel not in listed:
            problems.append(f"{MANIFEST}: executable entry {rel!r} is not a file of the release")
            continue
        path = dist / rel
        if not path.is_file() or (_EXECUTABLE_BITS and not path.stat().st_mode & stat.S_IXUSR):
            problems.append(f"{rel}: must be executable")
    sums = dist / SUMS
    if sums.is_file() and sums.read_text(encoding="utf-8") != _sums_text(dist):
        problems.append(f"{SUMS}: does not match the files of the release")
    return problems


def deterministic_zip(dist, out, top):
    """Packs exactly the files of dist under one top folder, with fixed dates and modes."""
    dist, out = Path(dist), Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    executable = set(json.loads((dist / MANIFEST).read_text(encoding="utf-8")).get("executable", []))
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(p for p in dist.rglob("*") if p.is_file()):
            rel = path.relative_to(dist).as_posix()
            info = zipfile.ZipInfo(f"{top}/{rel}", ZIP_DATE)
            info.external_attr = (0o755 if rel in executable else 0o644) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, path.read_bytes())
    return out


def usage():
    """The command-line part of the module's documentation."""
    return __doc__[__doc__.index("Command line:"):].strip()


def main(argv):
    args = argv[1:]
    if args and args[0] in ("-h", "--help", "help"):
        print(usage())
        return 0
    if len(args) >= 2 and args[0] == "verify" and not any(arg.startswith("-") for arg in args[1:]):
        failed = 0
        for folder in args[1:]:
            problems = verify(folder)
            for problem in problems:
                print(f"{folder}: {problem}")
            print(f"verify: {folder}: {'ok' if not problems else f'{len(problems)} problem(s)'}")
            failed += bool(problems)
        return 1 if failed else 0
    if len(args) == 4 and args[0] == "zip":
        print(deterministic_zip(args[1], args[2], args[3]))
        return 0
    print(f"oc_release.py: wrong command line: {' '.join(args) or '(none)'}\n\n{usage()}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    os.umask(0o022)
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv))
