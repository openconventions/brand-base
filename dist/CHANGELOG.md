# Changelog

All notable changes to this repository are documented here. The format follows
[Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.6.0] - 2026-12-28

A review of the whole repository: the rights of an artwork reach every file made from it, nothing
comes into a release through a symbolic link, and `check` sees more of what goes wrong later.

### Migration

- Most brands change nothing: vendor the release, run `check`, build again and commit `dist/`.
- A brand whose artwork with its own `licence` or `copyright` is also a web source, or lies in a
  collection, gets these rights in `REUSE.toml` and the manifest of its next release. Tell the
  consumers who use these files, such as the app icons. Where two entries name different rights for
  one source, `check` asks for one.
- A child brand that uses files of its parent as sources, such as the symbol as its favicon, gets
  the parent's rights for them in `REUSE.toml` and the manifest, and the parent's licence texts in
  `LICENSES/` of its release; its consumers add these texts to their own `LICENSES/`. Where both
  brands have own terms of the same name `LicenseRef-…` with different texts, `check` asks for
  another name.
- State the rights of other sources that are not the brand's own, such as a banner by an outside
  illustrator or one icon of a collection, in the new field `rights`.
- Replace symbolic links among the sources with the files or folders themselves, also links inside
  the brand and a vendored parent that is a link.
- `check` now refuses an empty `RIGHTS.md` or licence text, a font file that is no font, a font
  `source` that is no URI, and `NaN` or `Infinity` in a JSON file.
- `check` refuses more office files that load something on opening: with the Word fields `DATABASE`
  or `RD`, the data source of a mail merge, an imported part, a data connection of a workbook, an
  Office add-in, or a DDE link in an OpenDocument file. Remove it and export the file again.

### Added

- `rights` in the identity file, the licence and copyright of single sources by path, and `rights`
  in the manifest, those of single files such as an app icon. Both are optional.
- `check` warns about a shape without a `fill`, which is black, in a logo with the treatment `white`
  or `mono`, and says when a `<style>` element makes it unclear.
- `check` warns about a `width` and `height` that do not fit the `viewBox`, about placeholders in
  the licence texts of artworks, collections and fonts, and about unlisted `.otf`, `.woff` and
  `.TTF` files.

### Changed

- An artwork that `rsvg-convert` cannot render is an error that names the source, no longer a tool
  that could not run.
- `brand.py` on a file instead of a folder ends with exit code 2.

### Fixed

- Platform files, copies in collections and files made from a parent's artwork kept no rights of
  their own: the release gave them the brand's licence and copyright.
- Input that cannot be read, such as a file that is not UTF-8, ended in a traceback, and `--json`
  printed nothing. Now there is always one findings object.
- A build that broke off, for example on a full disk, left a part of a release that the next build
  refused to replace.
- A line break at the end of a value such as `slug` passed `check` and broke the build later.
- A `viewBox` with a number out of range gave a manifest that is no valid JSON.

### Security

- A symbolic link among the sources, for example in a contribution, could put a private file of
  whoever builds into the release: fonts and their licence texts were not checked, and links to
  untracked files inside the brand were allowed everywhere. `check` and `build` now refuse every
  link.
- `init` no longer writes through a linked folder out of the brand, nor `build` through a linked
  `dist/`, and `build --check` reports links in the release.
- The check of office files finds content types in another encoding, parts of another file name and
  script listeners under another prefix.

## [0.5.1] - 2026-12-23

### Fixed

- `check` also names a licence placeholder that `handbook.py init-repository` wrote.
- `RIGHTS.md` or a licence text that is a link out of the brand is an error; the release would hold
  what it points to.
- `oc_publish.py` refuses a `dist/` that is not completely in Git (common 0.5.1).
- The README no longer promises a brand for clients derived from a parent brand; there are
  sub-brands and endorsed brands.

## [0.5.0] - 2026-12-23

### Changed

- That a rebuild of the same tag gives the same files is a recommendation now, no longer a duty. The
  tool and the releases stay as they are.

## [0.4.0] - 2026-12-22

A safer check of SVG files, fewer false alarms and a quick start that works as written.

### Migration

- Most brands change nothing: vendor the release, run `check`, build again and commit `dist/`. The
  files change only in the version of brand-base they name.
- A `parent` with the relation `co-brand` or `independent` inherited nothing: remove `parent`.
- Update design-system-base to 0.5.0 in the design systems that use the brand before or together with
  the first release of the brand built with this version; earlier ones refuse it.

### Added

- `docs/quick-start.md` has the entry for `vendir.yml`, the way without vendir and the packages to
  install without Nix; `brand.py` names them where one is missing. The release ships the page.
- `init` accepts a folder that holds only `external/`, `vendir.yml`, `vendir.lock.yml` and `.git`,
  so it follows vendoring without `--force`.

### Changed

- `check` ignores fields of a parent's manifest that it does not know, warns about a parent built
  with a newer brand-base and refuses only one built with a newer major version. A new field of
  `manifest.json` is no breaking change any more (`spec/release.md`).
- An identity file without `$schema` follows `v1`, without a warning.
- The identity file refuses a `parent.version` that is no version of Semantic Versioning, such as
  `1.0.0-01`; common 0.5.0 does so everywhere.
- The specification no longer carries a version of its own; the release has one.
- This repository follows the handbook of the project, vendored in `external/handbook/`: a
  declaration in `repository.toml`, the same check gate as the other repositories and Git hooks.

### Removed

- The relations `co-brand` and `independent` of a parent.
- The warning about two web files for one face. It was wrong, and so was the sentence about it in
  0.3.0: a browser takes the characters that the last file lacks from an earlier one, so subsets
  need no `unicodeRange` to work.
- The search for scripts, actions and attachments in PDF files: it stopped builds because of chance
  bytes in compressed data and missed what is compressed. `check` does not look for active content in
  a PDF; export it without any (`spec/release.md`).

### Fixed

- Chance bytes in the compressed streams of a PDF no longer read as a copyright notice.

### Security

- An SVG source could hide a script or an external reference by an SPDX tag in the middle of a word,
  which the build then removed. The check now also reads what the build writes.

## [0.3.0] - 2026-12-22

Fewer invented numbers, fonts for the web and for office programs, a check of the treatments and a
release script.

What to do: an existing brand builds without errors. Before its first release built with this version,
or together with it, update design-system-base in the design systems that use it (up to 0.3.0 it
refuses such a brand) and brand-base in its sub-brands (0.2.1 refuses a parent without `minWidth`,
and ignores `web` and `unicodeRange` of inherited fonts). Read the new warnings of `check`, remove a
`minWidth` that nobody decided, and take the release script instead of an own one.

### Added

- `scripts/release`, written by `init` for a brand in a repository of its own, makes a release with
  `oc_publish.py` of common: a clean tree, the check gate, the notes from the changelog, a ZIP of
  `dist/` and the signed tag. Only `--publish` pushes the tag and creates the GitHub release. An
  existing brand copies the lines from `docs/reference-tool.md` and deletes its own script.
- `web: false` on a font meant for office programs, such as a static TTF next to a WOFF2: it ships
  without a rule in `fonts.css`. `unicodeRange` on a file with a subset goes into its rule. `check`
  warns about two web files for the same face, of which a browser takes only the last.
- `check` warns about a colour that does not fit the treatment of an artwork, such as a red element
  in a white logo.

### Changed

- `minWidth` of an asset is optional, and so is `px` in it; without it, the manifest and the preview
  give none. `init` no longer writes numbers that nobody decided.
- A page with only a light design sets `data-theme="light"`, and a print style that sets only
  `color-scheme` still prints the dark roles (`spec/release.md`). HTML templates stay in the
  repository or in the product (`spec/assets.md`).
- The README is shorter and starts with the logo, what this repository is, for whom and how to
  start; its sections follow the order of every repository of the project (decision 0034 of the
  project handbook). The way without an agent moved to
  `docs/quick-start.md`.
- The pages in `docs/` have one emoji in the title and in every second-level heading, each with one
  meaning. The links of their headings change, for example `#build` to `#-build`; the links in the
  specification follow.
- The logo is vendored from the release of `brand` into `external/brand/`, only for the README; it
  is no part of the release.

### Fixed

- `LICENSES/<licence>.txt` of a release is the general text from the brand's `LICENSES/`, no longer
  the text of the first font with the notice of its holder, which the audit then asked every
  consumer to copy. `check` warns where several fonts of one licence have different texts and the
  general one is missing: put it into `LICENSES/` (`reuse download OFL-1.1`) and build again. A
  consumer that has the old text replaces it once, as the audit says.

## [0.2.1] - 2026-12-22

Licence texts keep their hash; ships common 0.3.0.

### Fixed

- `init` writes a `.gitattributes` that also keeps the bytes of vendored and built releases and of
  licence texts (`-text` for `external/**`, `dist/**`, `LICENSES/**` and `OFL*.txt`): the licence
  text of a font may have CRLF line endings, which Git changed on commit, so the hash in the
  manifest no longer matched. An existing brand adds these lines, runs `git add --renormalize .`
  once and builds again.

### Changed

- common 0.3.0: a vendored release whose manifest has no list `executable` verifies with a warning.

## [0.2.0] - 2026-12-21

Less ceremony: logo variants and the contact point are recommended; optional web colours, font
licence texts and a place for motion.

### Added

- `web.themeColor` and `web.backgroundColor` in the identity file: the colours of the web app
  manifest as references to palette colours, by default still the light context's `brand` and
  `background`.
- `fonts[].licenceText`: the licence text of a font where it differs from `fonts/<licence>.txt`,
  such as two OFL fonts with their own copyright headers; listed in the release manifest's `fonts`.
- `check` warns about token groups other than `color.palette`, `color.context` and `color.role`
  (such as `font`, `space` or `color.status`), which `tokens.json` would otherwise ship unnoticed.
- The specification describes the naming of font files, an animated logo as a collection of an own
  kind such as `x-motion` and a product's own animated copy, the habits of a generator of sources
  (input outside `identity.json`, a `--check` mode in the gate), the attribute `data-theme` for
  pages that switch the scheme with a class, a public copy of a few files of a private brand without
  its manifest, a self-contained text of an own licence, near-black ink as treatment `mono`, and a
  margin inside a logo file as part of its clear space. `docs/reference-tool.md` names the limits of
  the profile `web-2026` (the Apple touch icon from `maskable`, `icon.svg` outside the web app
  manifest) that a later profile changes.

### Changed

- Less ceremony (decision 0032 of the project handbook): only the primary logo for light
  backgrounds is required. The logo and the symbol in colour, black and white are recommended;
  `check` lists the missing ones in a note, and `deviations` is optional, a deviation for a variant
  the brand has is a warning instead of an error.
- `clearSpace` of an asset and `$schema` of the identity file are optional; without `$schema`
  `check` reads the file as v1 and warns.
- A logo or web source without `<title>` or `role="img"` is a warning: the build adds the brand's
  name as the title and `role="img"`. An SVG of a collection without a title is no longer an error
  and ships without `role="img"`.
- An own role without a contrast pair is unchecked and a warning instead of an error; a font file in
  `src/fonts/` that the identity file does not list, and a collection folder without files, are
  warnings.
- `spec/release.md` says that a consumer falls back to `usage.onLight` where a brand has no
  `onDark`.
- Guidelines are recommended, with whom to ask instead of a required contact; `init` writes the
  logo and the symbol in colour only.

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

[Unreleased]: https://github.com/openconventions/brand-base/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/openconventions/brand-base/compare/v0.2.1...v0.3.0
[0.2.1]: https://github.com/openconventions/brand-base/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/openconventions/brand-base/compare/v0.1.1...v0.2.0
[0.1.1]: https://github.com/openconventions/brand-base/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/openconventions/brand-base/releases/tag/v0.1.0
