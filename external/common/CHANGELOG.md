# Changelog

All notable changes to this repository are documented here. The format follows
[Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Repository scaffold: dev shell, check gate, licences (REUSE), agent instructions.
- The shared parts of every base, moved from handbook-base (decision 0026 of the project
  handbook): the specifications `spec/releases.md`, `spec/tooling.md`,
  `spec/extension-model.md` and `spec/glossary.md`, the release library `tools/oc_release.py`
  with its tests, and the schemas `schemas/v1/manifest.schema.json` and
  `schemas/v1/findings.schema.json`, now with the `$id`s
  `https://openconventions.github.io/common/schemas/v1/<name>`.
- `spec/README.md`: the conformance language and the documents of the shared specification.
- `scripts/build` and `dist/`: the release of `common` for vendoring, with `VERSION`, the
  changelog, the specification, the schemas, the release library, its licence texts and
  `REUSE.toml`, `manifest.json` and `SHA256SUMS` written by its own `oc_release.py`, checked for
  freshness by the gate.
