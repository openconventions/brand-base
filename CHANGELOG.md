# Changelog

All notable changes to this repository are documented here. The format follows
[Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.1] - 2026-12-21

Ships common 0.2.0.

### Changed

- Ships the next release of common: `oc_release.py verify` checks a release vendored in part
  (`--vendir`), and findings may carry an `aspect`.

## [0.1.0] - 2026-12-20

### Added

- The brand format (`spec/`): identity, naming, colour with print and signage values that are
  never derived from screen colours, assets and their safe formats, architecture of brands and
  sub-brands, a guide for designers, and the release of a brand.
- JSON Schemas v1 for a brand's identity, its release manifest and platform profiles; the
  platform profile `web-2026`.
- `tools/brand.py`, the reference tool: `init`, `check` and `build` of a brand release with
  canonical SVG, rendered PNG and PDF and checked office files; documented in
  `docs/reference-tool.md`.

[Unreleased]: https://github.com/openconventions/brand-base/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/openconventions/brand-base/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/openconventions/brand-base/releases/tag/v0.1.0
