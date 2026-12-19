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

### Changed

- Identity file: required `release`; `web` with the profile and the sources of favicons, app icons
  and the link preview; fonts with `style` `normal` or `italic`, `weight` and `fallback` (required
  when `redistribute` is false).
- Release manifest: required `brand` (slug, name, `cssPrefix`); optional `fonts` and `alt`.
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
