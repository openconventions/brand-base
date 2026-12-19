# brand-base

The base for a brand kept as versioned files: SVG sources in, a release with logos, favicons, app
icons, link previews, fonts and colour tokens out, under names every consumer can rely on.

A brand declares what each artwork is (kind, layout, treatment, surface); the tooling derives the
file names, renders the formats, checks contrast and lists everything in a manifest. Anything a
brand adds beyond the standard set has a registered place, so it looks the same in every brand.

> Status: draft 0.1.0. Specification, schemas, platform profile and pipeline exist; nothing is
> released yet.

## Quick start for a brand

1. Vendor `dist/` of a brand-base release into the brand repository, for example as
   `external/brand-base/`. It needs Python 3.11+ with `jsonschema` and `rsvg-convert` (librsvg).
2. Put SVG sources into `src/` and describe them in `src/identity.json`, including the web sources
   and the platform profile, for example `web-2026` ([identity file](spec/identity.md)). Add
   `VERSION` and `RIGHTS.md` to the brand root.
3. Put the palette and the five brand roles into `src/tokens.json` ([colours](spec/colour.md)).
4. Check and build:

   ```sh
   python3 external/brand-base/tools/brand.py check .
   python3 external/brand-base/tools/brand.py build . --out dist
   python3 external/brand-base/tools/brand.py build . --out dist --check
   ```

   A missed contrast ratio or an unsafe SVG fails the check; the build only runs on a clean check.
5. Release `dist/`; consumers vendor `dist/` of a tag and pick files through `usage` and `assets`
   in the manifest ([release](spec/release.md)).

[`tests/fixtures/example-co/`](tests/fixtures/example-co/) is a complete example brand, with a
sub-brand in [`tests/fixtures/example-pay/`](tests/fixtures/example-pay/).

## Working on brand-base

- `scripts/check`: the check gate, including the tests in `tests/` and the freshness of `dist/`.
- `scripts/build`: builds `dist/`, the release of brand-base (`tools/brand.py`,
  `tools/oc_release.py`, `schemas/`, `profiles/`, `manifest.json`, `SHA256SUMS`).

## Documentation

| I want to … | Read |
| --- | --- |
| know which assets a brand needs | [spec/assets.md](spec/assets.md) |
| name a file or add an own kind | [spec/naming.md](spec/naming.md) |
| describe my assets | [spec/identity.md](spec/identity.md) |
| define colours, print values and fonts | [spec/colour.md](spec/colour.md) |
| understand the release and the manifest | [spec/release.md](spec/release.md) |
| model a sub-brand or a client brand | [spec/architecture.md](spec/architecture.md) |

## Licence

Code and schemas: Apache-2.0. Specification and documentation: CC BY 4.0. A brand built with this
base keeps its own rights; the base grants none for anyone's artwork.
