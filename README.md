# brand-base

The base for a brand kept as versioned files: SVG sources in, a release with logos, favicons, app
icons, link previews, fonts and colour tokens out, under names every consumer can rely on.

A brand declares what each artwork is (kind, layout, treatment, surface); the tooling derives the
file names, renders the formats, checks contrast and lists everything in a manifest. Anything a
brand adds beyond the standard set has a registered place, so it looks the same in every brand;
the places follow the [extension model][extension-model] of Open Conventions
([overview](spec/README.md#extension-model)).

[extension-model]: https://github.com/openconventions/handbook-base/blob/main/spec/extension-model.md

> Status: draft 0.1.0. Specification, schemas, platform profile and pipeline exist; nothing is
> released yet.

## Quick start for a brand

1. Vendor `dist/` of a brand-base release into the brand repository, for example as
   `external/brand-base/`. It needs Python 3.11+ with `jsonschema` and `rsvg-convert` (librsvg).
   The release carries its licence texts and a `REUSE.toml`; copy `LICENSES/Apache-2.0.txt` into
   the brand's own `LICENSES/`.
2. Put SVG sources into `src/` and describe them in `src/identity.json`
   ([identity file](spec/identity.md)): the logo and the symbol, each in colour, black and white
   ([required variants](spec/assets.md#required-variants); `deviations` names the reason for one
   the brand does not have), the web sources and the platform profiles, for example `web-2026`
   and an own `profiles/x-<name>.json`. Icons, patterns, images and office templates go into
   `collections` ([assets](spec/assets.md#collections)).
3. Name the licence and copyright of the release in `identity.json` (`licence`, an SPDX identifier
   or `LicenseRef-<name>` for own terms; `copyright`), put its text into
   `LICENSES/<licence>.txt`, and add `VERSION` and `RIGHTS.md` to the brand root.
4. Put the palette and the five brand roles into `src/tokens.json` ([colours](spec/colour.md)).
5. Check and build:

   ```sh
   python3 external/brand-base/tools/brand.py check .
   python3 external/brand-base/tools/brand.py build .           # into dist/
   python3 external/brand-base/tools/brand.py build . --check   # dist/ is up to date
   ```

   A missed contrast ratio, an unsafe SVG, a missing variant without a reason or a changed copy of
   brand-base fails the check; the build only runs on a clean check.
6. Release `dist/`; consumers vendor `dist/` of a tag and pick files through `usage` and `assets`
   in the manifest ([release](spec/release.md)).

A brand embedded in a product keeps the same files in `design/brand/`, takes its version from
`design/VERSION` and is built into the product's `dist/brand/`
([brand architecture](spec/architecture.md#where-a-brand-lives)).

[`tests/fixtures/example-co/`](tests/fixtures/example-co/) is a complete example brand, with a
sub-brand in [`tests/fixtures/example-pay/`](tests/fixtures/example-pay/).

## Working on brand-base

- `scripts/check`: the check gate, including the tests in `tests/` and the freshness of `dist/`.
- `scripts/build`: builds `dist/`, the release of brand-base (`tools/brand.py`,
  `tools/oc_release.py`, `schemas/`, `profiles/`, `LICENSES/`, `REUSE.toml`, `manifest.json`,
  `SHA256SUMS`).

## Documentation

| I want to … | Read |
| --- | --- |
| know which assets a brand needs | [spec/assets.md](spec/assets.md) |
| name a file or add an own kind | [spec/naming.md](spec/naming.md) |
| describe my assets | [spec/identity.md](spec/identity.md) |
| define colours, print values and fonts | [spec/colour.md](spec/colour.md) |
| understand the release and the manifest | [spec/release.md](spec/release.md) |
| model a sub-brand or a client brand | [spec/architecture.md](spec/architecture.md) |
| add an own platform profile | [spec/identity.md](spec/identity.md#own-platform-profiles) |
| see where a brand extends the base | [spec/README.md](spec/README.md#extension-model) |

## Licence

Code and schemas: Apache-2.0. Specification and documentation: CC BY 4.0. A brand built with this
base keeps its own rights; the base grants none for anyone's artwork.
