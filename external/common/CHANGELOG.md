# Changelog

All notable changes to this repository are documented here. The format follows
[Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.6.0] - 2026-12-28

What a review of the whole repository found.

### Migration

- `oc_release.py verify` reports a manifest without `name`, `version` or the size of a file, which
  the schema always required, and a release folder that is itself a symbolic link: vendor the
  release into a folder of its own.
- Patterns of `includePaths` and `excludePaths` mean what they mean to vendir: `**` spans folders
  only as a whole part of the path, so write `dist/**/*.svg` instead of `dist/**.svg`, and only
  `[^...]` negates a class, not `[!...]`.
- `oc_publish.py` refuses a commit whose `dist/` differs from the working tree, such as one with
  converted line endings: add `dist/** -text` to `.gitattributes` and run
  `git add --renormalize dist`.
- `oc_publish.py` refuses a `VERSION` or `CHANGELOG.md` that is a symbolic link: put the file itself
  there.

### Added

- `oc_tools.py`: `link_below` and `write_new`, which write into a repository but never through a
  symbolic link, and `replace_folder`, which never leaves a part of a release after an interruption.
- `verify --vendir` warns about a folder that `vendir.yml` does not name, whose tag it cannot
  compare.

### Changed

- `oc_publish.py` takes the version, the notes and `dist/` from the commit, not from the working
  tree, and tags the commit it checked: when `HEAD` moves during the gate, there is no release.
- `oc_publish.py` completes a draft whose upload broke off, and looks again after the gate at what
  another run published in the meantime.
- `deterministic_zip` packs only what the manifest lists, and the command `zip` verifies first.
- `compare_trees` follows no symbolic link and reports a lost executable bit.

### Fixed

- `verify` rejected every complete release on Windows, where paths sort without regard to case;
  `SHA256SUMS` may be in any order, and a build has the same order everywhere.
- Files that cannot be read end with a message and exit code 2 instead of a traceback; a manifest
  that is a pipe or nested without end is a problem and stops nothing.
- `vendir.yml` with `null`, `~` or an apostrophe inside a plain value was read wrongly.
- Release notes keep the links that are defined elsewhere in `CHANGELOG.md`; a heading with a link
  and a line `##` in a code block are read rightly.
- `toml_string` wrote characters beyond U+FFFF, such as emojis, in a form TOML refuses.
- The files that `oc_publish.py` writes into `release/` are no uncommitted changes of the next run,
  and untracked files count whatever `status.showUntrackedFiles` says.

### Security

- `oc_publish.py` compares a release with the main branch of `origin` also when a tag has the same
  name, and keeps the tokens for GitHub Enterprise and of a GitHub Actions job from the check gate.
  The documentation says that it does not check the signature of a tag.

## [0.5.1] - 2026-12-23

What a trial run and a security review before the publication found.

### Fixed

- `oc_publish.py` refuses a `dist/` of which `.gitignore` keeps a file out of the commit. Before,
  only the manifest was looked for, and the tag could hold an incomplete release.
- `spec/releases.md` says that a minor version may break before 1.0.0, as every base already did.
- The documentation says that the check gate can reach the token of the checkout in a CI job that
  publishes, so that job runs only for tags.

## [0.5.0] - 2026-12-22

One name for the same thing in every base, and room to grow without breaking anyone.

### Added

- `spec/extension-model.md`: the configuration of every base calls the name of the release
  `release`, the display name `name` and the prefix of CSS variables `cssPrefix`; a file that names
  no schema follows `v1`, and a change that makes valid files invalid gets `schemas/v2/`.
- `spec/releases.md`: consumers ignore fields they do not know, so a new optional field is a minor
  change. A published release never changes; GitHub's immutable releases enforce it. The subject of
  a private release's commit can reach a public repository through `vendir.lock.yml` and should
  hold nothing private.
- `docs/reference-tool.md` shows the CI job that publishes a tag a person signed.

### Changed

- `oc_release.py verify --vendir` reports a `vendir.yml` that does not exist, and warns about one it
  cannot read, instead of leaving out the comparison of the tags in silence.
- Versions follow Semantic Versioning in full: `1.0.0-01` and `1.0.0-..` are no versions, and
  `version_key` puts `rc.2` before `rc.10`.
- `oc_publish.py` writes the notes as `release/<name>-notes.txt`, which a check gate that lints
  Markdown leaves alone.
- A missing section of the changelog is a warning while someone works and an error at the release.
- This repository follows the handbook of the project, vendored in `external/handbook/`: a
  declaration in `repository.toml`, the same check gate as the other repositories and Git hooks.
- The specification no longer carries a version of its own; the release has one.

### Fixed

- `oc_publish.py` no longer writes `__pycache__` into the release it lies in, which then did not
  verify any more.
- The glossary described an exception stricter than the specification and did not name the delivery
  `fetched`.

## [0.4.0] - 2026-12-22

One tool for the releases of brands and design systems.

### Added

- `tools/oc_publish.py` makes the release of a repository with a `dist/`: a clean tree, the check
  gate, the notes from `CHANGELOG.md`, a ZIP of `dist/` and the signed tag `v<VERSION>`. `--dry-run`
  creates no tag, only `--publish` pushes the tag and creates the GitHub release, and a second run
  completes one that broke off. It replaces scripts of an organisation's own that do this:
  `docs/reference-tool.md` shows the three lines of `scripts/release` that call it.

### Changed

- `spec/releases.md`: only a major version that follows an earlier release needs `### Migration`; a
  first release, also `1.0.0`, does not.
- The README is shorter and starts with the logo, what this repository is, for whom and how to
  start; its sections follow the order of every repository of the project (decision 0034 of the
  project handbook).
- The pages in `docs/` have one emoji in the title and in every second-level heading, each with one
  meaning. The links of their headings change, for example `#command-line` to `#-command-line`; the
  links in the specification follow.
- The logo is vendored from the release of `brand` into `external/brand/`, only for the README; it
  is no part of the release.

## [0.3.0] - 2026-12-22

Partial updates are found, older manifests verify with a warning, and licence texts keep their hash.

### Added

- `oc_release.py verify --vendir` reports a folder whose version is not the one of its tag in
  `vendir.yml` (`vendir_ref_problem` in the library): `vendir sync` fails as a whole when one source
  cannot be read, and an update that changed only the tag passed the gate with the old release. Run
  `vendir sync`.

### Changed

- The reader of `vendir.yml` takes the empty list `[]`, such as `legalPaths: []`; before, it read
  nothing of such a file and verified a partly vendored release in full.
- `vendir_contents` also gives the `ref` of a Git source.
- `oc_release.py verify` accepts a manifest without the list `executable`, as in releases made before
  the contract: every hash is checked as before, and a warning says that the executable bits are not
  (`advice(dist)` in the library). The list is optional in the manifest schema.
- `.gitattributes` for repositories with releases (`spec/releases.md`, `GITATTRIBUTES` in
  `oc_tools.py`): besides `* text=auto eol=lf`, `external/**`, `dist/**`, `LICENSES/**` and `OFL*.txt`
  are `-text`, so that a licence text with CRLF line endings keeps its hash. An existing repository
  adds the lines and runs `git add --renormalize .` once.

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

[Unreleased]: https://github.com/openconventions/common/compare/v0.4.0...HEAD
[0.4.0]: https://github.com/openconventions/common/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/openconventions/common/compare/v0.2.1...v0.3.0
[0.2.1]: https://github.com/openconventions/common/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/openconventions/common/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/openconventions/common/releases/tag/v0.1.0
