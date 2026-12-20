# The reference tool: oc_release.py

`tools/oc_release.py` is the reference implementation of the [release contract](../spec/releases.md)
and of the exit codes of the [tooling contract](../spec/tooling.md). It uses the Python standard
library only, so every base ships it in `tools/` of its release and a vendored base runs offline.
This document describes how it behaves; what a release must be is in the specification, and
another implementation may differ wherever this document goes beyond it.

## Command line

```sh
python3 oc_release.py verify <dist> [<dist> ...]
python3 oc_release.py zip <dist> <out.zip> <top-folder>
python3 oc_release.py --help
```

- `verify` checks each folder against its manifest and prints its problems as
  `<folder>: <problem>`, then one line per folder, `verify: <folder>: ok` or the number of its
  problems. It exits with 0 when every folder matches, 1 when one does not, and 2 for a wrong
  command line, which also prints the usage.
- `zip` writes the archive of a release, see below, and prints its path.
- Output is UTF-8 on every system; files are written with the permissions of the umask `022`.

## Library

| Function | What it does |
| --- | --- |
| `write_manifest(dist, name, version, standard=None, executable=(), extra=None, image_sizes=True)` | Writes `manifest.json`: every file of `dist` except the manifest and `SHA256SUMS` with its SHA-256 and size, the width and height of every PNG (unless `image_sizes` is false), the sorted `executable` list and the fields of `extra`; JSON indented by two spaces, UTF-8 without escapes, `\n` line endings. |
| `write_sha256sums(dist)` | Writes `SHA256SUMS` in the format of `sha256sum`, every file including the manifest, sorted by path. |
| `verify(dist)` | Returns the problems of a release, empty when it matches its manifest: an unreadable manifest, symbolic links (reported alone, since a link could lead anywhere), files listed but missing or present but not listed, a different hash or size, an `executable` list that is missing or names no file of the release, a missing executable bit where the file system has one, and a `SHA256SUMS` that does not match. |
| `replace_problem(out, name)` | Says why a build may not replace the folder `out` with a release called `name`, or nothing when it may: a missing or empty folder and an earlier release of the same name may be replaced; a symbolic link, a file, a foreign release and a folder of other files are refused. |
| `deterministic_zip(dist, out, top)` | Packs exactly the files of `dist` below one top folder, sorted by path, with the fixed date 1980-01-01 and the modes `0755` for executable files and `0644` for the others. |
| `SEMVER` | A regular expression for a version `X.Y.Z[-pre-release]` without leading zeros. |

## Systems

- Text files are written with `\n` line endings on every system, so the hashes are the same
  everywhere.
- On Windows, which has no executable bit, `verify` checks only that every file under
  `executable` is a file of the release.
