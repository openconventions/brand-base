# Releases

> Copy of `spec/releases.md` of the release openconventions/common 0.6.0, shipped with this release; do not edit it. The source is the repository openconventions/common.

This contract is shared by every base repository of Open Conventions, by the repository `common`
that holds it and by every release an organisation builds from them (handbook, brand, design
system).

## The `dist/` contract

- A release MUST be a tag `vX.Y.Z` (a pre-release `vX.Y.Z-<label>` is allowed) whose `dist/` folder
  is the only contract with consumers. Versions follow SemVer without leading zeros (`1.10.0`,
  never `1.010.0`), in the manifest, in `VERSION` and in every schema.
- `dist/manifest.json` MUST validate against [`manifest.schema.json`](../../schemas/common/v1/manifest.schema.json)
  and list every file of `dist/` with its SHA-256 and size, except itself and `SHA256SUMS`,
  which is derived from it.
- Files that must be executable MUST be listed under `executable`; a release SHOULD carry the list
  also when it is empty. A manifest without it, as in a release made before this contract, is
  accepted: verification checks every hash as always and warns that it could not check the
  executable bits.
- `dist/` MUST hold only files and folders, no symbolic links, which could lead out of the release,
  and is no link itself; verification reports every link. A matching manifest proves that a folder
  is complete and unchanged since it was written, not who wrote it: whoever can change the files can
  also write a new manifest.
- `dist/SHA256SUMS` SHOULD repeat the hashes in the format of `sha256sum`, including
  `manifest.json`, so anyone can verify a release without tooling; if present, it MUST hold exactly
  these files and hashes, in any order.
- A consumer SHOULD verify the vendored files against the manifest offline, without access to the
  source repository.
- A consumer MAY vendor a subset of a release, selected by path patterns such as vendir's
  `includePaths` and `excludePaths`, together with `manifest.json`. Verification of a subset accepts
  listed files that the selection leaves out; it still checks every file that is there, reports
  files that are not listed and selected files that are missing, and reports a pattern that selects
  no file of the release, such as one for a file a later release removed. The patterns mean what
  they mean to the tool that vendors, so that both select the same files. Without the selection, a
  verifier checks the release in full. A verifier that reads the record of the origin SHOULD also
  report a release whose version is not the one the record names: such a copy matches its own
  manifest, but the repository claims a version it does not have.
- A consumer MUST ignore fields it does not know in `manifest.json` and in the other data files of a
  release made by someone else, so that a new optional field is a minor change. Only the tool that
  writes a file is strict about its fields. A consumer that knows a base only up to a certain
  version SHOULD warn about a newer one and refuse only a newer major version.
- A release of a base carries its documentation: `dist/` of every base holds its `VERSION`, its
  `CHANGELOG.md` and its `spec/`, so that the hints of its tools and the adoption skill point into
  the vendored release, in the version that is in use, instead of to a moving branch.

### Line endings and executable files

- Every text file of a release is written with `\n` line endings on every system, and every
  repository that vendors or builds releases keeps them in its checkouts with a `.gitattributes`
  of `* text=auto eol=lf`; otherwise a checkout on Windows changes the bytes and the release no
  longer verifies.
- Files that a release takes from elsewhere keep the line endings they came with, such as the
  licence text of a font with CRLF. So that Git does not change them, the same `.gitattributes`
  turns the conversion off, `-text`, for `external/**`, `dist/**`, `LICENSES/**` and `OFL*.txt`.
  Every `init` writes these lines; a repository that adds them later runs
  `git add --renormalize .` once.
- Windows file systems have no executable bit: there, verification checks only that the files
  listed under `executable` are files of the release. The bit is set again where the release is
  checked out or unpacked on a system that has it.
- Tools write their output in UTF-8 on every system.

## Licences

A release MUST carry the licence texts of its files in `dist/LICENSES/<SPDX identifier>.txt` and a
`dist/REUSE.toml` that gives every file of the release its copyright and licence, following the
[REUSE specification 3.3](https://reuse.software/spec-3.3/), so that a vendored release is
compliant on its own. A release built from a base names the base, its version and its licence in
the copyright text (attribution), for example "Open Conventions contributors: catalogue
openconventions/handbook-base 0.1.0, …, CC-BY-4.0, adapted by Example Co". Every licence that a
file of the release uses has its text in the release.

REUSE reads licence texts only from `LICENSES/` at the root of a project, while the release's
`REUSE.toml` applies to the vendored folder as it is. A consuming repository that follows REUSE
therefore keeps the licence texts of its vendored releases in its own `LICENSES/`; the handbook's
`apply` copies the missing ones and never overwrites one, and the audit reports missing ones
([kit][kit] of handbook-base).

[kit]: https://github.com/openconventions/handbook-base/blob/main/spec/kit.md#in-the-build-and-in-repositories

- The repository's root `REUSE.toml` MUST NOT cover the vendored release with an annotation of
  `precedence = "aggregate"` or `"override"`: `aggregate` silently adds the repository's licence
  to every file of the release, and `override` ignores the release's `REUSE.toml`. A pattern such
  as `src/**` that leaves the folder out, or the default `closest`, keeps the release's data. The
  audit warns about such an annotation.
- `apply` never removes a licence text. When the handbook changes a licence, the old text stays
  in `LICENSES/`, and `reuse lint` fails with an unused licence until it is removed; the audit
  warns about texts that the vendored release does not ship and that nothing else in the
  repository names.

## Publishing

A published release never changes: its tag does not move and its files are not replaced; a mistake
gets a new version. Where the platform can enforce that, the setting SHOULD be on, such as GitHub's
[immutable releases][immutable], which also sign what was published (`gh release verify <tag>`).

An update service or vendir can record the subject of the release's commit in the consumer's
repository, as `commitTitle` of `vendir.lock.yml`. Where a private release is vendored into a public
repository, the subject SHOULD therefore hold nothing private; `chore(release): <version>` says enough.

[immutable]: https://docs.github.com/en/code-security/concepts/supply-chain-security/immutable-releases

## Version source

The version of the next release MUST come from one file `VERSION` next to the sources of the
release; no other file repeats it. handbook-base ships its `VERSION` in `dist/`, where it is the
catalogue's version; an organisation's handbook keeps its own `VERSION` next to `handbook.toml`.

## Versioning

Versions follow [Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html). Before 1.0.0 a
minor version may hold what the table calls major; its changelog says what to change.

| Change | Version |
| --- | --- |
| Removing or renaming a file, a token, a rule ID or a parameter, other than by retiring a rule | major |
| A new required field in a configuration, or a change after which a valid file is invalid | major |
| A new `MUST` rule, or a rule raised to `MUST` | major, announced one minor version earlier as `SHOULD` |
| A new `revision` of a `MUST` rule that tightens it; a rule moved to another pack | major |
| A new `revision` that refines or loosens a rule; a rule lowered from `MUST` to `SHOULD` | minor |
| Retiring a rule: its ID stays known and is never reused, and every entry about it (an amendment, an explanation, an exception, a mapping of an old ID) becomes a note, so nothing breaks | minor, without a deprecation step |
| A new optional field in a configuration, a manifest or another data file | minor |
| A new `SHOULD` or `MAY` rule, a new pack, a wider `applies_to`, a new parameter with a default, a new file | minor |
| Wording, translations, fixes that keep the meaning | patch |

Deprecation comes first: a rule, file or token MUST be marked deprecated for at least one minor
version before a major removes it. A rule that is retired rather than removed asks nothing of
anyone any more, like a rule lowered to `SHOULD`, and needs no such step.

## Changelog

`CHANGELOG.md` SHOULD follow [Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/) with
the categories Added, Changed, Deprecated, Removed, Fixed and Security. Organisations MAY translate
the headings and MAY use category names of their own below a version. The release notes of a
version are its section of the changelog, `## [X.Y.Z]`, and every release MUST have one. A major
version that follows an earlier release MUST come with migration notes in a subsection
`### Migration` of its section: what consumers change when they update. A first release, also
`1.0.0`, has none, since nobody updates to it. These two headings are all that tools check: a tool that
checks or builds a release reports a `VERSION` without its section, and one that compares a
release with the previous one reports a major version without `### Migration`. A missing section is
a warning while someone works on the release and an error when it is made. A tool MAY also
accept the migration heading translated into the language of the changelog and after one emoji,
such as `### 🧭 Migration`.
