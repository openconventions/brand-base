# Changelog

All notable changes to this repository are documented here. The format follows
[Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `tools/oc_tools.py`, shipped in `dist/tools/` next to `oc_release.py` (decision 0031 of the
  project handbook): the code that the tools of the bases shared as copies, with its tests. It holds
  the findings model (`Finding`, `Findings`) and its text and JSON output with the exit codes of
  `spec/tooling.md`, `UsageError` and an `ArgumentParser` that raises it, `read_json`,
  `write_text`, `release_version` and `compare_trees`, the writing of TOML strings and of
  `REUSE.toml`, SemVer helpers and the section of a version in a changelog, licence identifiers,
  SPDX links and placeholders, and the relative luminance and contrast ratio of WCAG 2.2.
  `scripts/build` writes `REUSE.toml` and compares `dist/` with it.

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
- `spec/tooling.md`: the interface of checks that a tool runs for one repository, such as the kit
  components of kind `check` of the handbook's audit: an executable or Python file that gets the
  repository and its options (`--options <JSON>`), prints exactly one findings object, uses the
  shared exit codes, uses no network and writes nothing; the runner names the check, puts the
  repository in front of `where` and turns a failing or misbehaving check into an error of its
  own. The glossary has the term "check".
- `oc_release.py --help`, and `verify` takes several folders (`<folder>: <problem>` and one line
  per folder); a wrong command line prints the usage and exits with 2.
- `spec/releases.md` says that the tools check only `## [X.Y.Z]` and, for a major version,
  `### Migration` in a changelog, so own category names below a version are allowed.
- `oc_release.verify` reports every symbolic link in a release (a release holds only files and
  folders), and its problems no longer start with the folder, so `verify` of the command line
  names it once; `spec/releases.md` says what a matching manifest proves.
- `spec/tooling.md`: the trust model of checks (the runner runs only checks of its own release,
  never code of an examined repository, with a small environment, isolated Python and at most 1 MiB
  per output stream) and that the runner checks `tool`, `command` and `target` of a check's
  findings. The runner also runs no check from a release inside an examined repository, passes
  only absolute search-path folders outside it, reads the output while it is written and ends the
  check with every process it started; options come from the release, and check authors run no
  command by a relative path, as the working directory is untrusted input.
- `spec/tooling.md` and `findings.schema.json`, after the second pilot: a finding MAY name the rule
  it is about (`rule`), so that a runner leaves out findings of rules the examined repository
  deviates from; a Python check that needs more than the standard library declares its
  requirements, which the runner provides in its own environment; a check that needs the network
  declares it and runs only when the person running the runner asks for it. The example of
  `--json` names the level `edit` of `git_autonomy`.
- `docs/reference-tool.md`, shipped in `dist/docs/`: how the reference tool `oc_release.py`
  behaves (its command line, functions and limits), separate from the specification (decision 0031
  of the project handbook). `spec/tooling.md` keeps the trust model of checks and leaves the limits
  and the environment of a runner to the documentation of its tool; `spec/releases.md` says which
  changelog headings any tool checks instead of naming the commands of one.

### Changed

- Documentation: `README.md` follows the shared outline of the Open Conventions READMEs (what it
  is, a status note, how a base uses it, an "I want to …" table); `spec/glossary.md` has the term
  "Amendment"; the release library is called the reference tool everywhere, and
  `docs/reference-tool.md` names its section on Windows "Platform differences".
