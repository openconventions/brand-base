# Changelog

All notable changes to this repository are documented here. The format follows
[Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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

[Unreleased]: https://github.com/openconventions/common/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/openconventions/common/releases/tag/v0.1.0
