# Changelog

All notable changes to this repository are documented here. The format follows
[Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.2.1] - 2026-12-21

Logo variants recommended; retiring a rule is a minor change.

### Changed

- The glossary and the extension model call the six logo variants recommended, as brand-base does
  after decision 0032 of the project handbook; a brand needs only its primary logo.
- Versioning (`spec/releases.md`): retiring a rule is a minor change without
  a deprecation step, like lowering a rule from `MUST` to `SHOULD`, because its ID stays known and
  every entry about it becomes a note (decision 0032 of the project handbook).

## [0.2.0] - 2026-12-21

Partial vendoring and aspects of findings.

### Added

- Releases may be vendored in part (`spec/releases.md`): `oc_release.py verify` checks a subset
  selected by vendir's `includePaths` and `excludePaths`, from the library (`verify(dist, include,
  exclude, root)`) or read from `vendir.yml` (`verify --vendir <vendir.yml>`); listed files that the
  selection leaves out may be missing, everything that is there is checked as before.
  `vendir_contents` and `vendir_selection` read `vendir.yml` without a YAML library.
- Findings may carry an `aspect` (`findings.schema.json`, `spec/tooling.md`), so that a deviation
  can name one part of a check and leaves out only its findings.

### Changed

- A runner may pass a check the repository's value of an option that the release declares as a
  description of the repository, such as the name of its check gate (`spec/tooling.md`).
- Tools may accept `### Migration` translated and after one emoji (`spec/releases.md`).

## [0.1.0] - 2026-12-20

### Added

- The release contract (`spec/releases.md`): a release is a tag whose `dist/` folder carries a
  manifest with the SHA-256 of every file, `SHA256SUMS`, its licence texts and `REUSE.toml`;
  versioning, deprecation and a changelog with migration notes for every major version.
- The tooling contract (`spec/tooling.md`): findings as text or as one JSON object, exit codes,
  hints, and the threat model of checks that run against repositories.
- The extension model (`spec/extension-model.md`) and the glossary (`spec/glossary.md`) that every
  base uses.
- JSON Schemas v1 for release manifests and findings.
- `tools/oc_release.py`, the release library: manifest, `SHA256SUMS`, deterministic ZIP and
  offline verification.
- `tools/oc_tools.py`, the code the tools of the bases share: findings and their output, usage
  errors, TOML and `REUSE.toml`, versions and changelog sections, licence placeholders and WCAG
  contrast.
- `docs/reference-tool.md`, the documentation of both modules.

[Unreleased]: https://github.com/openconventions/common/compare/v0.2.1...HEAD
[0.2.1]: https://github.com/openconventions/common/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/openconventions/common/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/openconventions/common/releases/tag/v0.1.0
