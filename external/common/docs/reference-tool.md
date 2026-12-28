# 🧰 The reference tools: oc_release.py, oc_publish.py and oc_tools.py

`tools/oc_release.py` is the reference tool of the [release contract](../spec/releases.md)
and of the exit codes of the [tooling contract](../spec/tooling.md). It uses the Python standard
library only, so every base ships it in `tools/` of its release and a vendored base runs offline.
This document describes how it behaves; what a release must be is in the specification, and
another implementation may differ wherever this document goes beyond it.

## 💻 Command line

```sh
python3 oc_release.py verify [--vendir <vendir.yml>] <dist> [<dist> ...]
python3 oc_release.py zip <dist> <out.zip> <top-folder>
python3 oc_release.py --help
```

- `verify` checks each folder against its manifest and prints its problems as
  `<folder>: <problem>`, then one line per folder, `verify: <folder>: ok` or the number of its
  problems; what it could not check is a line `<folder>: warning: <text>`, which does not count. It
  exits with 0 when every folder matches, 1 when one does not, and 2 for a file that cannot be read
  or a wrong command line, which also prints the usage.
- `verify --vendir <vendir.yml>` checks a folder that a content of `vendir.yml` fills with
  `includePaths` or `excludePaths` as the subset they select, matched against the paths of the
  source before `newRootPath`, as vendir matches them; the selection must include `manifest.json`.
  Every other folder is checked in full. A folder whose manifest has another version than the tag
  `vX.Y.Z` in `vendir.yml` is a problem too: an update service that cannot read one of the sources
  changes only the tag, and the old release still matches its own manifest. A folder that no content
  of `vendir.yml` fills gives a warning, since there is no tag to compare.
- `--vendir` reads the plain block form `vendir.yml` is usually written in (mappings, lists, one-line
  scalars and the empty `[]` and `{}`; no other flow style, anchors or multi-line scalars). For a
  file in another form it checks every folder in full and warns that it could not compare the tags;
  a `vendir.yml` that does not exist is a problem.
- `zip` checks the release like `verify`, writes its archive, see below, and prints its path. The
  archive must not lie in the release.
- Output is UTF-8 on every system; files are written with the permissions of the umask `022`.

## 🧰 Library

| Function | What it does |
| --- | --- |
| `write_manifest(dist, name, version, standard=None, executable=(), extra=None, image_sizes=True)` | Writes `manifest.json`: every file of `dist` except the manifest and `SHA256SUMS` with its SHA-256 and size, the width and height of every PNG (unless `image_sizes` is false), the sorted `executable` list and the fields of `extra`; JSON indented by two spaces, UTF-8 without escapes, `\n` line endings. |
| `write_sha256sums(dist)` | Writes `SHA256SUMS` in the format of `sha256sum`, every file including the manifest, sorted by the parts of its path, so the order is the same on every system. |
| `verify(dist, include=(), exclude=(), root="")` | Returns the problems of a release, empty when it matches its manifest: an unreadable manifest or one without a name or a version, symbolic links and a `dist` that is one itself (reported alone, since a link could lead anywhere), files listed but missing or present but not listed, a different or missing hash or size, an `executable` that is no list or names no file of the release, a missing executable bit where the file system has one, and a `SHA256SUMS` that does not hold exactly these files and hashes, in any order. With `include` or `exclude`, the patterns of vendir matched against `root/<path>`, it checks a subset: listed files that the selection leaves out may be missing (also under `executable`), the lines of `SHA256SUMS` count for the files that are there, and a pattern of `include` that selects no file of the release is a problem, as is a pattern that is not valid, such as `[z-a]`, which stops the verification. |
| `advice(dist)` | Returns what `verify` could not check in a release it accepts: the executable bits, when the manifest has no `executable` list, as in a release made before the contract. Its hashes are checked like any other's. |
| `glob_match(pattern, path)` | Whether a path matches a pattern of `includePaths` or `excludePaths`: it reads them as doublestar 1, which vendir uses. `*` and `?` stay within one folder; `**` spans folders (also none) only as a whole part of the path, so `dist/**.svg` is `dist/*.svg`; `{a,b}` is either, also nested; `[^...]` negates a class and `[!...]` does not; a backslash takes the next character as it is. The pattern is made plain first (`./dist//a` is `dist/a`), `**` out of braces is a `*`, and more than 1000 alternatives are no valid pattern. |
| `vendir_contents(vendir_file)`, `vendir_selection(vendir_file, dist)`, `vendir_ref_problem(vendir_file, dist)` | The contents of a `vendir.yml` (vendored folder, kind of source, URL and ref of a git source, `includePaths`, `excludePaths`, `newRootPath`), read without a YAML library, or `None` for a file in another form; the selection of the content that fills `dist`, or `None`; why `dist` does not hold the release of the tag that `vendir.yml` names, or `None`. |
| `replace_problem(out, name)` | Says why a build may not replace the folder `out` with a release called `name`, or nothing when it may: a missing or empty folder and an earlier release of the same name may be replaced; a symbolic link, a file, a foreign release and a folder of other files are refused. |
| `deterministic_zip(dist, out, top)` | Packs the files the manifest lists, the manifest and `SHA256SUMS` below one top folder, sorted by path, with the fixed date 1980-01-01 and the modes `0755` for executable files and `0644` for the others. The same release gives the same bytes with the same version of zlib; another one may compress differently. |
| `SEMVER` | A regular expression for a version `X.Y.Z[-pre-release]` without leading zeros. |

## 📦 Making a release: oc_publish.py

`tools/oc_publish.py` makes the release of a repository whose `dist/` follows the contract, such as
a handbook, a brand or a design system. Every base ships it in `tools/`, and `init` writes
`scripts/release`, a short script that calls it. It needs Git and, only for `--publish`, the
GitHub CLI `gh`.

```sh
scripts/release --dry-run    # check everything, write the notes and the ZIP; no tag
scripts/release              # also create the signed tag; nothing is pushed
scripts/release --publish    # also push the tag and create the GitHub release
```

1. It refuses a working tree with uncommitted changes, a `VERSION` without its section in
   `CHANGELOG.md`, a `dist/` that does not verify, holds another version or is not completely in
   Git, and a tag that marks another commit or that only `origin` has; it says how to go on. It also
   takes `dist/` out of the commit, with the bytes and executable bits Git records, and verifies
   that copy: Git does not show a difference when it converts line endings or, with `core.fileMode`
   off, loses an executable bit.
2. It runs the check gate: `scripts/check`, or the command after `--gate`, such as
   `--gate "nix flake check"`. The gate does not see the tokens of `gh` and of a GitHub Actions job.
   The commit of the checks above stays the one of the release: when `HEAD` moves during the gate,
   there is no release.
3. It writes the notes, the section of the version with the link definitions it uses, and the ZIP of
   `dist/` from the commit (`deterministic_zip`) into `release/`, which ignores itself in Git; the
   notes are a text file, so that a check gate that lints Markdown leaves them alone.
4. It creates the tag `v<VERSION>` with `git tag -s`. An annotated tag that already marks the commit
   is used as it is, so CI can run `--publish` for a tag that a person signed and pushed. The tool
   does not check a signature: whoever may push tags can start such a job, so protect the tags `v*`
   with the rules of the platform.

`--publish` works only for a commit on the main branch of `origin`, and the release goes to the
GitHub repository of `origin`, whatever other remotes there are. It does what is missing: push the
tag, create the release, upload the ZIP or publish a draft. So the same command completes a run that
broke off; in a draft it uploads a ZIP again that is not the right one. It never moves a tag and
never replaces a published file. When it refuses a ZIP with another hash that another machine made,
compare the contents: the compressed bytes can differ with the version of zlib. A CI job for a
pushed tag needs the full history (`fetch-depth: 0`) and the annotated tag. Without GitHub, push the
tag and upload the two files of `release/` by hand. The exit codes are those of the tooling
contract; there is no `--json`.

An existing repository copies this script to `scripts/release`, with its own base and title:

```sh
#!/bin/sh
cd "$(dirname "$0")/.." || exit 1
exec python3 -B external/brand-base/tools/oc_publish.py . --title "Example Co" "$@"
```

The dry run needs a `VERSION` that has no tag yet, or one whose tag marks this commit; raise
`VERSION` in the commit of the release, before the dry run. In CI, a job for pushed tags publishes
the commit of the tag; it needs `permissions: { contents: write }`. The checkout leaves its token in
the clone, where the gate can reach it too, so run this job only for tags, never for pull requests:

```yaml
- uses: actions/checkout@<commit>
  with: { fetch-depth: 0 }
- run: git fetch --force origin "refs/tags/$GITHUB_REF_NAME:refs/tags/$GITHUB_REF_NAME"
- run: scripts/release --publish
  env: { GH_TOKEN: "${{ github.token }}" }
```

## 📱 Platform differences

- Text files are written with `\n` line endings on every system, so the hashes are the same
  everywhere.
- On Windows, which has no executable bit, `verify` checks only that every file under
  `executable` is a file of the release.

## 🧰 Shared code of the tools: oc_tools.py

`tools/oc_tools.py` holds the code that two or more tools of the bases (`handbook.py`, `brand.py`,
`ds.py`) share, so that they read and write findings, `REUSE.toml`, versions and contrast in one way.
It uses the Python standard library only, imports `oc_release` from its own folder and ships next to
it in `tools/` of every base release. It has no command line.

| Name | What it does |
| --- | --- |
| `Finding(where, message, hint=None, level="error", rule=None)` | One finding: a string `<where>: <message>` with its fields; `as_text()` gives `<level>: <where>: <message>` and an indented `hint:` line, `as_json()` the object of `findings.schema.json` (with `hint` and `rule` only when set), `replace(**changes)` a copy of the same class. A tool may subclass it for fields of its own. |
| `Findings` | A list of findings with `add(where, message, hint=None, level="error", rule=None)`, `count_of(level)`, `print_text(stream)` and `as_json(levels)`. |
| `exit_code(findings)`, `print_findings(findings, stream=None)` | 1 when a finding is an error, else 0; the text form of each finding, to stderr by default. |
| `findings_object(tool, version, command, target, findings)`, `findings_json(…)` | The findings object of `--json`, with `ok` true when no finding is an error; as text indented by two spaces, UTF-8 without escapes and with a closing line ending. |
| `utf8_output()` | Writes stdout and stderr as UTF-8 on every system. |
| `UsageError(message, hint=None, where=None)`, `ArgumentParser` | A wrong command line (exit code 2); the parser raises it with the command as `where` instead of exiting, so that a tool reports it as a finding, also with `--json`. |
| `read_json(path)`, `write_text(path, text)` | Reads UTF-8 JSON; writes UTF-8 text with `\n` line endings and creates the folders above it. |
| `release_version(base)` | The version of a base: from `manifest.json` when it is a vendored release, else from `VERSION`. |
| `compare_trees(expected, actual)` | The files that `actual` lacks, has in addition or holds with other bytes than `expected`, each as sorted relative paths. A symbolic link is never followed and counts as a difference, and so does a lost executable bit. |
| `link_below(root, path)`, `write_new(root, path, text, executable=False)` | The first symbolic link on the way from a folder to a path in it, or nothing; creates a new file below a folder, never through a link and never over a file, for tools that write into a repository they did not make. |
| `replace_folder(fresh, out)` | Replaces a folder with a copy of another, made next to it first, so that an interruption never leaves a part of it; `replace_problem` says before whether it may. |
| `GITATTRIBUTES` | The `.gitattributes` that every `init` writes: LF line endings, and no conversion for releases and licence texts. |
| `toml_string(text, ascii=False)`, `toml_value(value, ascii=False)` | A TOML basic string (JSON's escapes, and `\U` for characters beyond U+FFFF); a boolean, number, array or string. `ascii` also escapes every character outside ASCII. |
| `reuse_annotation(path, licence, copyright=None, precedence=None, comment=None, ascii=False)`, `reuse_toml(annotations, comment=None)` | One `[[annotations]]` table of `REUSE.toml`, and the file from such tables in order (the last match wins) with a comment above `version = 1`. |
| `is_version(text)`, `version_tuple(version)`, `version_key(version)` | Whether a text is a version `X.Y.Z[-pre-release]` without leading zeros; its major, minor and patch; a key in the order of Semantic Versioning, a pre-release before its release and `rc.2` before `rc.10`. |
| `breaking(previous, version)`, `next_breaking(version)` | Whether a version may break an earlier one (a higher major, or a higher minor below 1.0.0), and the first version that may. |
| `changelog_section(text, version)` | The text below the heading `## [X.Y.Z]` (brackets and a link optional) of a changelog up to the next second-level heading outside a code block, or nothing. |
| `LICENCE_ID`, `own_terms(licence)`, `spdx_url(licence)`, `holds_placeholder(path, marker, at_start=False)` | One SPDX identifier or `LicenseRef-…`; whether a licence is own terms; the link of an official text; whether a file holds the placeholder an `init` wrote. |
| `relative_luminance(rgb)`, `contrast_ratio(a, b)` | The relative luminance and the contrast ratio of WCAG 2.2, from sRGB components between 0 and 1. |
