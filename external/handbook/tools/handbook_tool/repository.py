"""A repository as audit, apply and init-repository see it: its declaration, its own files and
licences, its vendored releases and links, and its name."""

import enum
import http.client
import json
import os
import posixpath
import re
import subprocess
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import oc_release

from .base import CHECK_ENVIRONMENT, REPOSITORY_FILE
from .files import inside, parse, read_file, read_toml, reserved_target, safe_path, validate
from .labels import say
from .text import plain


def read_declaration(repo, schemas, registry, findings, where, missing=None):
    """repository.toml of a repository if it is valid; reports a missing or invalid one.

    A missing declaration is a warning in the audit, which falls back to the folder name; missing
    is the error message for commands that cannot do without it.
    """
    path = repo / REPOSITORY_FILE
    hint = (f"Write {REPOSITORY_FILE} with name, kind and visibility at the root of {where} "
            "(handbook.py init-repository does).")
    if not path.is_file():
        if missing:
            findings.error(where, missing, hint)
        else:
            say(findings, "warning", where, "no_declaration", repository=where)
        return None
    data = read_toml(path, findings, f"{where}/{REPOSITORY_FILE}")
    if data is None or not validate(schemas, registry, "repository.schema.json", data,
                                    f"{where}/{REPOSITORY_FILE}", findings):
        return None
    return data


def target_problem(repo, path, base):
    """Why a kit target may not be written into the repository, judged on resolved paths, or None."""
    if path is None:
        return "leaves the repository"
    folder = (repo / path).parent.resolve()
    if not folder.is_relative_to(repo):
        return "its folder resolves to a place outside the repository"
    if reserved_target(path, base) or any(
        inside(folder / posixpath.basename(path), (repo / reserved).resolve()) for reserved in (".git", base)
    ):
        return f"lies in .git/ or in the handbook folder {base}"
    return None


def stale_links(repo, base, targets):
    """(path, target) of every link into the vendored handbook in base whose file the release no longer
    ships, but for the paths in targets, which the kit owns today. Another repository inside this one,
    such as a worktree or a submodule, is left alone."""
    release, top = os.path.realpath(repo / base), os.path.realpath(repo)
    for root, folders, files in os.walk(repo):
        here = Path(root)
        links = [entry for entry in [*files, *folders] if (here / entry).is_symlink()]
        folders[:] = [d for d in folders if d not in (".git", "node_modules") and d not in links
                      and os.path.realpath(here / d) != release and not (here / d / ".git").exists()]
        for entry in sorted(links):
            path = here / entry
            rel, target = path.relative_to(repo).as_posix(), os.path.realpath(path)
            if rel not in targets and not path.exists() and (target == release or target.startswith(release + os.sep)):
                yield rel, Path(target).relative_to(top).as_posix()


def link_state(dest, vendored):
    """How dest relates to a relative link to vendored: ok, copy (a file with the same content, for systems
    without symbolic links), missing, broken, not a link or other link."""
    if dest.is_symlink():
        if os.path.isabs(os.readlink(dest)) or os.path.realpath(dest) != os.path.realpath(vendored):
            return "other link"
        return "ok" if vendored.exists() else "broken"
    if not dest.exists():
        return "missing"
    same = dest.is_file() and vendored.is_file() and dest.read_bytes() == vendored.read_bytes()
    return "copy" if same else "not a link"


def licences_problem(repo):
    """Why licence texts may not be written into the repository's LICENSES/, or None."""
    folder = repo / "LICENSES"
    if folder.is_symlink() and not folder.resolve().is_relative_to(repo):
        return "resolves to a place outside the repository"
    if folder.exists() and not folder.is_dir():
        return "is not a folder"
    return None


def link_as_text(dest, link):
    """Whether dest is a small file that holds only the text of the link: a symbolic link that Git
    checked out as a file (core.symlinks=false, as on Windows without Developer Mode)."""
    try:
        return (dest.is_file() and not dest.is_symlink() and dest.stat().st_size < 4096
                and dest.read_text(encoding="utf-8").strip().replace("\\", "/") == link.replace("\\", "/"))
    except (OSError, UnicodeDecodeError):
        return False


SYMLINK_HINT = ("Turn on symbolic links and check {path} out again (on Windows: Developer Mode and git config "
                "core.symlinks true, or work in WSL), or add {cid} to kit.deselect in {declaration} and keep a "
                "file of your own.")


def vendored_releases(repo, base):
    """The vendored releases of a repository, the handbook's first: base, and every folder with a
    manifest.json next to it and in external/ (such as the brand's), inside the repository."""
    found = [repo / base]
    for parent in dict.fromkeys([posixpath.dirname(posixpath.normpath(base)), "external"]):
        folder = repo / parent
        if not parent or not folder.is_dir() or not folder.resolve().is_relative_to(repo):
            continue
        for child in sorted(folder.iterdir()):
            if (child.is_dir() and (child / oc_release.MANIFEST).is_file()
                    and child.resolve() != (repo / base).resolve() and child.resolve().is_relative_to(repo)):
                found.append(child)
    return found


def of_release(path, release):
    """Whether path is a file of the release itself: a release holds no links, and one would copy a file from
    elsewhere on this machine."""
    return path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(Path(release).resolve())


def missing_licences(repo, releases):
    """Licence texts of the vendored releases that the repository's LICENSES/ lacks (REUSE reads only there):
    [(text, release)], each name once.

    Anything at the path, also a link, counts as present and is never replaced.
    """
    found = {}
    for release in releases:
        for path in sorted((release / "LICENSES").glob("*.txt")):
            if not of_release(path, release):
                continue
            target = repo / "LICENSES" / path.name
            if not (target.exists() or target.is_symlink()):
                found.setdefault(path.name, (path, release))
    return [found[name] for name in sorted(found)]


TOOL_FOLDERS = {".git", "node_modules", ".venv", "venv", ".direnv", ".claude", ".tox", ".nox", "__pycache__",
                ".cache", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".ds-tools"}  # without Git: not own files


def git_files(repo):
    """The files of a Git working tree below repo that are tracked or untracked and not ignored
    (.gitignore), relative to it, or None without Git. The repository's own configuration runs no
    program: core.fsmonitor is turned off and no pager starts."""
    environment = {key: os.environ[key] for key in (*CHECK_ENVIRONMENT, "PATH") if key in os.environ}
    environment.update(GIT_PAGER="cat", GIT_TERMINAL_PROMPT="0")
    try:
        done = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(repo), "ls-files", "-z", "-c", "-o",
                               "--exclude-standard"], capture_output=True, timeout=GIT_SECONDS,
                              stdin=subprocess.DEVNULL, env=environment)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if done.returncode != 0:
        return None
    return sorted({name for name in done.stdout.decode("utf-8", "replace").split("\0") if name})


def repository_files(repo, skip=()):
    """The repository's own files: with Git those that git ls-files lists (tracked, or untracked and not
    ignored), without Git those outside the folders of TOOL_FOLDERS; never files in a LICENSES/ folder,
    symbolic links, or files in the folders of skip (the resolved vendored releases)."""
    repo, skip = Path(repo).resolve(), [Path(folder) for folder in skip]
    listed = git_files(repo)
    if listed is None:
        listed = []
        for root, folders, files in os.walk(repo):
            here = Path(root)
            folders[:] = sorted(d for d in folders if d not in TOOL_FOLDERS and not (here / d).is_symlink())
            listed += [(here / name).relative_to(repo).as_posix() for name in sorted(files)]
    found = []
    for rel in listed:
        parts = rel.split("/")
        path = repo / rel
        if "LICENSES" in parts[:-1] or ".git" in parts or path.is_symlink() or not path.is_file():
            continue
        resolved = path.resolve()
        if resolved.is_relative_to(repo) and not any(resolved.is_relative_to(folder) for folder in skip):
            found.append(path)
    return found


def licence_ids(repo, skip):
    """SPDX identifiers the repository names: in its REUSE.toml files, .license files and file headers of
    its own files (repository_files), outside the folders in skip (the vendored releases)."""
    # REUSE-IgnoreStart
    found, header = set(), re.compile(r"SPDX-License-Identifier\s*[:=]\s*\"?([^\"\n]+)")
    # REUSE-IgnoreEnd
    for path in repository_files(repo, skip):
        name = path.name
        try:
            if name == "REUSE.toml" or name.endswith(".license"):
                head = read_file(path)
            else:
                with open(path, "rb") as handle:
                    head = handle.read(4096)
        except OSError:
            continue
        for match in header.finditer(head.decode("utf-8", "replace")):
            found.update(re.findall(r"[A-Za-z0-9.+-]+", match[1].replace(" AND ", " ").replace(" OR ", " ")))
    return found


def reuse_annotation_glob(pattern):
    """A REUSE.toml path pattern as a regular expression: ** matches across folders, * within one."""
    parts = re.split(r"(\*\*|\*)", re.sub(r"\*{3,}", "**", pattern))  # a long run of * would match for hours
    return re.compile("".join(".*" if p == "**" else "[^/]*" if p == "*" else re.escape(p) for p in parts) + "$")


def source_licences(repo, releases):
    """Licence texts of the repository's own sources that its LICENSES/ lacks: for every licence that the
    repository names (REUSE.toml, .license files, headers) and no vendored release ships, a file
    <licence>.txt elsewhere in the repository, such as the licence of the fonts in src/fonts/OFL-1.1.txt
    of a brand. [(text, None)], the first in path order for each name."""
    skip = {release.resolve() for release in releases}
    shipped = {path.name for release in releases for path in (release / "LICENSES").glob("*.txt")}
    wanted = {f"{licence}.txt" for licence in licence_ids(repo, skip)} - shipped
    wanted = {name for name in wanted if not ((repo / "LICENSES" / name).exists()
                                              or (repo / "LICENSES" / name).is_symlink())}
    found = {}
    if not wanted:
        return []
    for path in repository_files(repo, skip):
        if path.name in wanted:
            found.setdefault(path.name, path)
    return [(found[name], None) for name in sorted(found)]


def vendir_contents(repo):
    """oc_release.vendir_contents of the vendir.yml of a repository; [] when it is missing, cannot be read or
    is no regular file."""
    try:
        read_file(repo / "vendir.yml")
    except OSError:
        return []
    return oc_release.vendir_contents(repo / "vendir.yml") or []


def local_vendir_sources(repo):
    """The folders that vendir.yml of the repository fills from a directory: source, a folder of this
    machine, read line by line (the tool needs no YAML library). A folder is the path of a directory
    entry joined with the path of its content, so both `external` + `handbook` and `external/handbook`
    + `.` give external/handbook."""
    try:
        lines = read_file(repo / "vendir.yml").decode("utf-8").split("\n")
    except (OSError, UnicodeDecodeError):
        return []
    entry = re.compile(r"^(\s*)- path:\s*[\"']?([^\"'#]+?)[\"']?\s*(#.*)?$")
    directory, folder, found = None, None, []
    for line in lines:
        match = entry.match(line)
        if match:
            depth, path = len(match[1]), match[2].strip()
            if directory is None or depth <= directory[0]:
                directory, folder = (depth, path), None
            else:
                folder = posixpath.normpath(posixpath.join(directory[1], path))
            continue
        if folder and re.match(r"^\s*directory:\s*$", line) and folder not in found:
            found.append(folder)
    return found


def git_path(url):
    """The path of a Git URL on its host without .git, such as example-co/handbook, for https://, ssh://
    and the form git@host:path; None for another URL, also for one that does not parse."""
    url = str(url).strip()
    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError:  # such as an unclosed [ of an IPv6 host
        return None
    if parsed.scheme in ("https", "http", "ssh", "git") and parsed.netloc:
        path = parsed.path
    else:
        match = re.match(r"^[\w.-]+@[\w.-]+:(?!//)(.+)$", url)
        if not match:
            return None
        path = match[1]
    path = path.strip("/").removesuffix(".git").strip("/")
    return path or None


def owner(path):
    """The top-level owner of a path owner/repository, also with nested groups (owner/group/repository),
    in lower case: a release of example-co may live in example-co/infra/handbook."""
    return path.split("/", 1)[0].casefold() if "/" in path else ""


def vendir_git_sources(repo):
    """[(folder, url, release name)] of the contents of vendir.yml that come from Git and whose folder holds
    a release with a readable manifest."""
    found = []
    for content in vendir_contents(repo):
        folder = safe_path(content["folder"])
        if content["source"] != "git" or not content["url"] or folder in (None, "."):
            continue
        manifest = repo / folder / oc_release.MANIFEST
        if any(part.is_symlink() for part in [repo / folder, *(repo / folder).parents] if inside(part, repo)):
            continue
        try:
            name = parse(json.loads, read_file(manifest))["name"]
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if isinstance(name, str):
            found.append((folder, str(content["url"]), name))
    return found


def foreign_git_owner(url, name):
    """Whether the owner in a Git URL of vendir.yml differs from that of the release's manifest name, such as
    a URL that still names an organisation's old name, which a forwarding of the platform resolves
    until someone registers it."""
    path = git_path(url)
    if name.startswith("@"):  # the scope of an npm package, such as @example-co/brand, is no owner on a Git host
        return False
    return path is not None and "/" in path and "/" in name and owner(path) != owner(name)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D102 - report, do not follow
        return None


def git_redirect(url, timeout=10):
    """Where the platform forwards an https:// Git URL to (the Location of its first redirect for the
    smart HTTP request that git makes), None when it answers without one; OSError when it cannot be
    asked, also for a URL that is not valid. Asks once and follows nothing."""
    try:
        if urllib.parse.urlsplit(url).scheme != "https":
            return None
        probe = url.rstrip("/") + "/info/refs?service=git-upload-pack"
        opener = urllib.request.build_opener(_NoRedirect)
        request = urllib.request.Request(probe, method="GET", headers={"User-Agent": "git/2 (handbook.py audit)"})
        with opener.open(request, timeout=timeout):
            return None
    except urllib.error.HTTPError as error:
        if error.code in (301, 302, 303, 307, 308):
            return error.headers.get("Location") or "?"
        return None  # such as 401 for a private repository: nothing to tell
    except (ValueError, http.client.InvalidURL) as error:  # such as a port that is no number
        raise OSError(f"not a valid URL: {error}") from None
    except http.client.HTTPException as error:  # an answer that is no HTTP
        raise OSError(f"no valid answer: {type(error).__name__}: {error}") from None


def raw_declaration(repo):
    """What an invalid repository.toml still says that the audit must not ignore: its name, its
    parameters and its explanations, as far as they have the right form, or None. A looser parameter
    thus counts even beside an unknown key."""
    try:
        data = parse(tomllib.loads, read_file(repo / REPOSITORY_FILE).decode("utf-8"))
    except (OSError, ValueError):
        return None
    raw = {}
    if isinstance(data.get("name"), str) and REPOSITORY_NAME.match(data["name"]):
        raw["name"] = data["name"]
    if isinstance(data.get("params"), dict):
        raw["params"] = plain(data["params"])
    items = data.get("explanation")
    raw["explanation"] = [
        {key: value for key, value in item.items()
         if key in ("rule", "reason") or (key == "revision" and isinstance(value, int) and not isinstance(value, bool))}
        for item in (items if isinstance(items, list) else [])
        if isinstance(item, dict) and isinstance(item.get("rule"), str) and isinstance(item.get("reason"), str)]
    for item, source in zip(raw["explanation"], [i for i in (items if isinstance(items, list) else [])
                                                 if isinstance(i, dict) and isinstance(i.get("rule"), str)
                                                 and isinstance(i.get("reason"), str)]):
        if isinstance(source.get("checks"), list) and all(isinstance(c, str) for c in source["checks"]):
            item["checks"] = source["checks"]
    return raw


def handbook_folder_problem(repo, base):
    """Why the folder of the vendored handbook cannot hold the repository's own copy: it, or a folder on
    its way, is a symbolic link, or it resolves outside the repository; else None."""
    folder, here = repo / base.rstrip("/"), repo
    for part in Path(base.rstrip("/")).parts:
        here = here / part
        if here.is_symlink():
            return f"{here.relative_to(repo).as_posix()} is a symbolic link"
    if folder.exists() and not folder.resolve().is_relative_to(repo.resolve()):
        return "it resolves to a place outside the repository"
    return None


REPOSITORY_NAME = re.compile(r"^[A-Za-z0-9._-]+$")


def linked_worktree(path):
    """Whether path, or the nearest folder above it that exists, lies in a linked Git worktree (git
    worktree add), whose folder goes away with it."""
    path = Path(path)
    while not path.is_dir() and path != path.parent:
        path = path.parent
    own = git(path, "rev-parse", "--path-format=absolute", "--git-dir")
    common = git(path, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return bool(own and common) and Path(own).resolve() != Path(common).resolve()


GIT_SECONDS = 10


def git(folder, *args):
    """The output of a Git command in folder, or None without Git or without an answer."""
    try:
        result = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True,
                                timeout=GIT_SECONDS, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 and result.stdout.strip() else None


class NameSource(enum.Enum):
    """Where the name of a repository comes from; the value is how findings say it."""

    REMOTE = "the Git remote origin"
    MAIN_WORKTREE = "the main working tree of its Git repository"
    FOLDER = "the folder name"
    DEFAULT = "the default"


def repository_name(folder):
    """(name, NameSource) of the repository in folder: the Git remote origin, else the folder of the
    main working tree (so that a linked worktree does not lend its name), else the folder."""
    if folder.is_dir() and git(folder, "rev-parse", "--show-toplevel") is not None and \
            Path(git(folder, "rev-parse", "--show-toplevel")).resolve() == folder.resolve():
        remote = git(folder, "remote", "get-url", "origin")
        if remote:
            name = re.sub(r"\.git$", "", remote.rstrip("/").replace(":", "/").rsplit("/", 1)[-1])
            if REPOSITORY_NAME.match(name):
                return name, NameSource.REMOTE
        common = git(folder, "rev-parse", "--path-format=absolute", "--git-common-dir")
        if common:
            common = Path(common)
            name = common.parent.name if common.name == ".git" else re.sub(r"\.git$", "", common.name)
            if REPOSITORY_NAME.match(name):
                return name, NameSource.MAIN_WORKTREE
    return folder.name, NameSource.FOLDER
