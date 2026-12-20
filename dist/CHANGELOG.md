# Changelog

All notable changes to this repository are documented here. The format follows
[Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Repository scaffold: dev shell, check gate, licences (REUSE), agent instructions.
- Specification 0.1.0 (draft): assets, naming, identity file, colours and type, release, brand
  architecture.
- JSON Schemas v1 for the identity file and the brand release manifest.
- Offline validation of every specification example against its schema.
- Brand pipeline `tools/brand.py`: `check` validates the identity file, the naming grammar, SVG
  hygiene, tokens and WCAG 2.2 contrast, fonts and a vendored parent; `build` renders logos (SVG,
  PNG, PDF), favicons, web app icons, the link preview and the web app manifest, and writes tokens
  (`brand.css`, `contrast.json`), fonts, `RIGHTS.md`, the manifest and `SHA256SUMS`; `--check`
  compares a rebuild byte for byte.
- Platform profile `profiles/web-2026.json` with its schema `profile.schema.json`.
- `scripts/build`: the release of brand-base itself in `dist/`, checked for freshness by the gate.
- Tests with the fictional fixture brands Example Co and its sub-brand Example Pay.
- `rsvg-convert` (librsvg) in the dev shell.
- Own platform profiles of a brand: `profiles/x-<name>.json` (`design/brand/profiles/` when
  embedded), valid against `profile.schema.json` and named like their file; `web.profile` takes one
  profile or several in order; own web sources and own `usage` entries with `x-`. The check fails
  if two profiles write the same file or fill the same `usage`, or if a profile writes where the
  build writes itself; profile paths may hold no `.` or `..` segment.
- Required variants: the logo and the symbol in `color`, `black` and `white` are checked;
  `deviations` in the identity file names the reason for a missing one, which `check` prints as a
  note.
- Licences travel with releases: required `licence` (SPDX identifier or `LicenseRef-…`, text in
  `LICENSES/`) and `copyright` in the identity file and the release manifest; a brand release
  carries `LICENSES/` and a `REUSE.toml` (shipped fonts with their own entry, which needs the
  font's `copyright`); the release of brand-base carries `LICENSES/Apache-2.0.txt` and a
  `REUSE.toml`, linted by the gate.
- `check` verifies a vendored brand-base against its manifest before it checks anything.
- Own media keys `x-<name>` in colour values; `x-` fields in the identity file and its assets.
- Specification: the extension model of Open Conventions and where a brand extends the base.
- Adoption by agents: findings and exit codes of the tooling contract of the handbook base, as text
  (`<level>: <where>: <message>` and an indented `hint:` line on stderr, a closing summary on
  stdout) and with `--json` for `check`,
  `build` (also `--check`) and `init`; a hint for every error an adopter can fix, naming the
  file and the field, for contrast the pair with its ratio and the minimum, for SVG hygiene what to
  remove and how to export; `where` relative to the brand root where possible (such as
  `src/tokens.json`, `external/brand-base`, `dist/…`), and hints that point into the documentation
  of the vendored release (`external/brand-base/spec/…`).
- The release of brand-base ships `schemas/handbook-base/v1/findings.schema.json`, the findings
  format of the handbook base, so the `--json` output validates offline; the tests validate against
  the vendored schema.
- `brand.py init --licence <id> --copyright <holder>` (both required, so no tool chooses a licence)
  writes a minimal brand that checks and builds at once (identity file, tokens with
  an optional dark context, placeholder SVGs of the required variants and a favicon, `VERSION`,
  `CHANGELOG.md` with a section for it, `RIGHTS.md`, the licence text, a `REUSE.toml` for the files
  it writes, a `.gitattributes` with LF line endings, an `AGENTS.md` with a section Commands, a
  README); `--release` names the release, `--layout stacked` or `none` gives a primary logo that is
  no horizontal logo, such as a crest; `--embedded` writes into `design/brand/` with
  `design/VERSION` and `design/CHANGELOG.md`; it never overwrites and needs `--force` for a
  non-empty folder, and adds the brand's commands to an existing `AGENTS.md` that has none. Every
  text file it writes is UTF-8 with LF line endings on every platform, and `brand.py` writes its
  output as UTF-8. `check` warns about every placeholder that is left.
- A brand release has a `CHANGELOG.md` next to its version source (`design/CHANGELOG.md` when
  embedded) with a section for the version in `VERSION`: `build` fails without it, `check` warns.
- The manifest records the versions of the renderer (`renderer`: `rsvg-convert` and `cairo`) that
  wrote PNG and PDF; `build --check` names a different version as the cause of a difference.
- Identity file: required `$schema`, the `$id` of the identity schema (`const`); `check` names a file
  of another major version of the schema and points to the section Migration of the changelog.
- The release of brand-base carries its documentation: `VERSION`, `CHANGELOG.md` and `spec/`, with
  `LICENSES/CC-BY-4.0.txt` and their own entry in its `REUSE.toml`.
- Specification: a page for designers (`spec/designers.md`: what to deliver, the export, the
  treatments `color`, `black`, `white`, `mono` and `grayscale`, clear space in one unit, where the
  guidelines go); how a product adds `id`, `start_url` and `display` to the web app manifest and
  `og:image:alt` to its pages; the placement `separate` or `embedded`; terms qualified as asset
  kind and collection kind, with a link to the glossary of Open Conventions.
- README: who it is for and what one gets, the requirements (Python 3.11+, `jsonschema` 4.18+,
  librsvg and cairo for byte-identical files), a path by hand, then the agent path with the adoption
  skill; the findings format is linked, not repeated.
- Collections: icons, patterns, images, office templates and own collection kinds `x-…` under
  `collections` in the identity file (kind, source folder, allowed types, own licence or copyright),
  shipped in `<kind>/` and listed under `collections` in the manifest; SVGs pass the logo hygiene
  and ship canonical, other files are checked against their type (office files without macros) and
  ship unchanged.
- Own `licence` and `copyright` of an asset or a collection, in the release's `REUSE.toml` and its
  manifest entry; `copyright` may list several holders.
- Collection files: office containers are checked for unsafe entries (`..`, absolute paths,
  duplicates), OOXML for VBA projects, macro-enabled parts, macro sheets, ActiveX, embedded
  binaries and external targets in `*.rels`, OpenDocument for `mimetype` first, `Basic/`,
  `Scripts/`, `Dialogs/`, script event listeners and `xlink:href` with a scheme; PDFs for
  `/JavaScript`, `/JS`, `/Launch`, `/OpenAction`, `/AA`, `/EmbeddedFile` and `/SubmitForm`, also
  with `#xx` escapes. Compressed PDF object streams are not inspected.
- `brand.py build` without `--out` writes `dist/`, or the product's `dist/brand/` for an embedded
  brand.
- Own brand roles `x-<name>` per context, each with its contrast pair and minimum in
  `$extensions.io.github.openconventions.contrast` (`against` the background or another role of the
  context, `minimum` from 1 to 21), checked like the five and shipped in `tokens.json`, `brand.css`
  (`--<cssPrefix>-x-<name>`) and `contrast.json`; a role of one context is required in every context
  (decision 0027 of the project).
- The optional role `focus-on-brand`, 3:1 against `brand`, for focus shown on the brand fill;
  without it `check` warns. `brand.py init` writes it.
- A stricter contrast minimum per role pair: the same extension with only `minimum` on `text`,
  `on-brand`, `brand-text`, `focus` or `focus-on-brand` raises that pair's minimum in its context; a
  lower one is an error.
- A nested palette (`color.palette.neutral.100`): a colour's name is its path with hyphens in
  `brand.css` (`--<cssPrefix>-palette-neutral-100`) and in surfaces (`brand-neutral-100`); two paths
  with the same name are an error.
- `roles` in the release manifest: the roles of each context in the order of `brand.css`.
- `preview/index.html` in every brand release: a static page of the logos on their surfaces, the
  palette, the roles, the contrast pairs, the files per purpose, fonts and collections; it loads
  only files of the release by relative paths and escapes every value. Profiles may not write to
  `preview/`.
- `spec/README.md` of the release starts with a table of where to start, the entry point for people
  and agents who vendor brand-base.

### Changed

- Documentation: `README.md` follows the shared outline of the Open Conventions READMEs, with the
  vendoring step in the quick start and its licence section linking `REUSE.toml` and `LICENSES/`;
  the list of extensions points to `spec/README.md#extension-model`, "A brand in detail" moves to
  "Where to start" in `spec/README.md`, the content of the release of brand-base stays in
  `docs/reference-tool.md`, and the shared parts of common move to `AGENTS.md`. `spec/README.md`
  has the sections Principles, Where to start, Documents, Extension model and Reference tool, like
  the other bases, and `brand.py` is called the reference tool everywhere.

- `brand.py` uses the shared code of common, `oc_tools.py`, instead of its own copies (decision
  0031 of the project handbook): the findings model and its text and JSON output, the WCAG
  contrast ratio (the same as `ds.py` computes), the section of a version in the changelog, the
  version check, `REUSE.toml`, TOML strings and the comparison of a rebuild. `scripts/build` ships
  `tools/oc_tools.py` next to `oc_release.py` and writes `REUSE.toml` with it. Commands, findings
  and outputs are unchanged.
- The release specification says that a new field in a closed object of the manifest (`brand`,
  `usage`, the entries of `assets` and `collections`) is a breaking change for consumers.

- Office files of collections may keep ordinary hyperlinks, like `/URI` in a PDF: an external
  hyperlink relationship to `https:` or `mailto:` in OOXML, and `<text:a>` or `<draw:a>` to
  `https:` or `mailto:` in OpenDocument. Every other external relationship (attached templates,
  linked images, OLE objects, other schemes) stays refused, as do relationship files and XML
  parts that do not parse.
- The office check closes ways around it: only the un-namespaced `TargetMode` is read and any
  other spelling is refused; an external hyperlink used as anything but a click (`r:embed`,
  `r:link`, an attached template, a VML `o:relid`) is refused; so are the Word fields
  `INCLUDEPICTURE`, `INCLUDETEXT`, `IMPORT`, `LINK`, `DDE` and `DDEAUTO` (also split over runs,
  nested or in lower case), a workbook's `ddeLink` and `oleLink`, a VML `src` or `href` outside
  the file, and in OpenDocument every `xlink:href` and `xml:base` that leaves the container
  without a scheme (`//host/share`, `\\host\share`, `/…`, `../…`, also percent-encoded).
  `spec/release.md` lists precisely what is checked and what is not.
- `focus` is checked against the context's background only; the pair against `brand` moved to
  `focus-on-brand` (WCAG 2.2: contrast against the colours the indicator touches). A role that is
  neither one of the five, `focus-on-brand` nor `x-<name>` stays an error.

- Identity file: required `release`; `web` with the profile and the sources of favicons, app icons
  and the link preview; fonts with `style` `normal` or `italic`, `weight` and `fallback` (required
  when `redistribute` is false).
- Release manifest: required `brand` (slug, name, `cssPrefix`); optional `fonts` and `alt`.
- Embedded brand: its one version source is `design/VERSION`, shared with the product's design
  system; it is built into the product's `dist/brand/`.
- Versions (`VERSION`, `parent.version`) follow Semantic Versioning without leading zeros, with the
  pattern `SEMVER` of the release library of the handbook base.
- The vendored part of handbook-base (`oc_release.py`, the manifest and findings schemas) follows
  handbook-base 7ced21d: no check of the executable bit on Windows, LF line endings in the
  manifest and `SHA256SUMS`, versions without leading zeros.
- Identity file: `web.favicon` is needed only when a selected platform profile needs it; licence
  identifiers follow `^(LicenseRef-[A-Za-z0-9.-]+|[A-Za-z0-9][A-Za-z0-9.+-]*)$` and copyright lines
  are one non-blank line each (`^[^\n\r]*\S[^\n\r]*$`) in the brand, fonts, assets and
  collections.
- No shipped file states rights of its own, so the release's `REUSE.toml` (default precedence
  `closest`) stays authoritative: shipped SVGs lose SPDX tags and REUSE markers; the check refuses
  copyright notices in SVGs, tags and notices in `tokens.json`, identity strings and collection
  files that REUSE reads as text, and tags in `RIGHTS.md` and font licence texts; `build` checks
  every written file once more. Schema descriptions no longer start with "Copyright".
- Reserved release paths compare in any case (`rights.md`, `licenses/…`).
- Platform profiles: paths (also of `webmanifest`) hold no `.` or `..` segment, `//` or trailing
  `/`; a file below another profile file, `office/` and the folders of collections are refused;
  the build refuses to write any file outside its release.
- Specification: brand layout, web sources, default PNG widths, colour contexts and references,
  the outputs of tokens and fonts, the choice of `usage`, PDF dates, inheritance of a sub-brand.
- SVG hygiene is an allowlist: UTF-8 only; no processing instructions and no `<` or `>` in comments
  or CDATA sections; only SVG elements a logo uses (no `<foreignObject>`, no `<text>`, no XHTML or
  MathML, no other default namespace, no prefix on SVG elements), `<title>`, `<desc>` and `<style>`
  with text only, tag names compared as written, at most 100 nesting levels; `src`, `srcset`,
  `srcdoc`, `data`, `action`, `ping` and `xml:base` checked like `href`; no animation of reference
  or event attributes; CSS read as raw text: `url()` only for embedded data or as `url(#id)` in
  `fill`, `stroke`, `clip-path`, `mask`, `filter` and `marker*`, `<image>` only with data, no
  `@import`, `image()`, `image-set()`, `cross-fade()` or `src()`, no backslash escapes;
  `data:` URIs only for raster images and fonts.
- `build` ships every SVG as a canonical serialisation of the checked source and renders PNG and
  PDF from it: SVG elements unprefixed, sorted attributes, escaped text, no comments, CDATA,
  processing instructions or `<metadata>`; elements and attributes of other namespaces, such as
  an editor's, are dropped, so editor files need no clean-up by hand.
- A sub-brand token replaces the parent's token as a whole; only groups merge, so no parent
  components, `hex` or medium values leak into an overridden colour.
- Contrast is computed from the colour values `brand.css` and the web app manifest ship.
- PDFs always carry the fixed date 1980-01-01, whatever `SOURCE_DATE_EPOCH` is set to.
- Font `licence` is one SPDX licence identifier (`^[A-Za-z0-9.+-]+$`) in the identity file and the
  release manifest; font families are escaped in `fonts.css`.
- Profile `web-2026`: the Apple touch icon falls back to the `favicon` source.
- Specification: the link preview is recommended (SHOULD) for a brand on the web, no longer
  required.
- `build` (of a brand and of brand-base) replaces only a missing or empty folder or an earlier
  release of the same name (`oc_release.replace_problem`), never a file or symbolic link.
- `build` validates the manifest it writes; the release of brand-base ships the handbook-base
  manifest schema as `schemas/handbook-base/v1/manifest.schema.json`, so brand manifests validate
  offline.
- `check` validates a vendored parent's manifest against the schema and reports a broken one
  instead of failing; a repeated problem (for example of a shared token) is reported once; `alpha`
  must be a number from 0 to 1; rsvg-convert gets absolute paths and no standard input.
- The shared parts come from the repository `common` (decision 0026 of the project handbook) instead
  of copies of handbook-base: its release is vendored with vendir into `external/common/`
  (`vendir.yml`, `vendir.lock.yml`; a directory source `../common/dist` until common is published),
  replacing `external/handbook-base/` with `VENDORED` and `SHA256SUMS`, and `scripts/check-local`
  verifies it against its manifest and against `../common/dist`. `brand.py`, `scripts/build` and the
  tests take `oc_release.py` and the manifest and findings schemas from there; the release ships
  them as `tools/oc_release.py` and in `schemas/common/v1/` (before: `schemas/handbook-base/v1/`),
  and the specification of common in `spec/common/`, whose links to the schemas go to
  `schemas/common/v1/`, and the brand manifest schema references
  `https://openconventions.github.io/common/schemas/v1/manifest.schema.json`. Links to the release
  contract, the tooling contract, the extension model, the glossary and the conformance language
  point to common. The root `REUSE.toml` uses `precedence = "closest"`, so the `REUSE.toml` of the
  vendored release stays in charge of its files. The dev shell has vendir. Each copy in
  `spec/common/` of the release starts with a note that it is a copy of common in its version, and
  the specification of the release links the documents of common there (`external/common/spec/` in
  this repository, rewritten by `scripts/build`). The comparison of `external/common/` with
  `../common/dist` runs only while `vendir.yml` names that directory.
- `brand.py init` asks in the README to replace the licence text only when it wrote a placeholder,
  not for a licence text it kept or that the base ships; the placeholder of a `LicenseRef-…`
  licence asks for the organisation's terms without an spdx.org link, which tests now show.
- The vendored release of common has the interface of checks with its trust model,
  `oc_release.py --help`, `verify` of several folders and `verify` reporting symbolic links in a
  release.
- The specification keeps formats, meaning and interfaces; how `brand.py` behaves moves to
  `docs/reference-tool.md`, shipped in `dist/docs/` and linked from `spec/README.md` and the README
  (decision 0031 of the project handbook): the command lines, what `init` writes, the canonical
  serialisation of SVG files, the renderer and its pinned versions, the fixed date of PDFs, the
  last check of written files and the contents of the release of brand-base. `spec/release.md`
  keeps what makes a source or a collection file valid, and its section Tooling says what any
  tool for brands offers. The behaviour of the tool is unchanged.

### Fixed

- A wrong command line of `brand.py` is a finding with exit code 2, also as JSON with `--json`, as
  the tooling contract of common requires.
