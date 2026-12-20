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
- Adoption by agents: `--json` for `check` and `build` (also `--check`) with the findings format of
  Open Conventions (`tool`, `version`, `command`, `target`, `ok`, `findings` with `level`, `where`,
  `message`, `hint`) and exit codes 0, 1 and 2 (usage error, or the tool could not run, such as
  without `rsvg-convert` or `jsonschema`); a hint for every error an adopter can fix, naming the
  file and the field, for contrast the pair with its ratio and the minimum, for SVG hygiene what to
  remove and how to export.
- The release of brand-base ships `schemas/handbook-base/v1/findings.schema.json`, the findings
  format of the handbook base, so the `--json` output validates offline; the tests validate against
  the vendored schema.
- `brand.py init --licence <id> --copyright <holder>` (both required, so no tool chooses a licence)
  writes a minimal brand that checks and builds at once (identity file, tokens with
  an optional dark context, placeholder SVGs of the required variants and a favicon, `VERSION`,
  `RIGHTS.md`, the licence text, `REUSE.toml`, a README); `--embedded` writes into
  `design/brand/` with `design/VERSION`; it never overwrites and needs `--force` for a non-empty
  folder. `check` warns about every placeholder that is left.
- README: the minimal path first, then the extension points as optional; a link to the adoption
  skill `adopt-open-conventions`.
- Collections: icons, patterns, images, office templates and own kinds `x-…` under `collections`
  in the identity file (kind, source folder, allowed types, own licence or copyright), shipped in
  `<kind>/` and listed under `collections` in the manifest; SVGs pass the logo hygiene and ship
  canonical, other files are checked against their type (office files without macros) and ship
  unchanged.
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

### Changed

- Identity file: required `release`; `web` with the profile and the sources of favicons, app icons
  and the link preview; fonts with `style` `normal` or `italic`, `weight` and `fallback` (required
  when `redistribute` is false).
- Release manifest: required `brand` (slug, name, `cssPrefix`); optional `fonts` and `alt`.
- Embedded brand: its one version source is `design/VERSION`, shared with the product's design
  system; it is built into the product's `dist/brand/`.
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
