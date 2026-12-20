# brand-base

A brand kept as versioned files, for organisations whose logo or colours appear on websites, in
apps, documents or print. Part of [Open Conventions][open-conventions]: shared, versioned
conventions for handbooks, brands and design systems.

> [!NOTE]
> Pre-release, draft 0.1.0. Nothing is published yet; links to other Open Conventions
> repositories work once they are.

For any organisation whose work lives in at least one repository: a company, a club, an agency for
its clients. The designer delivers SVG sources ([a page of its own](spec/designers.md)); the
reference tool `brand.py` builds one release from them, which websites, apps and documents vendor
(keep an unchanged, checked copy of).

You get:

- **One place for the artwork**: SVG sources, colours and fonts with their licences, described in
  one identity file.
- **One release**: logos in SVG, PNG and PDF, favicons, app icons, the link preview, colour tokens
  with checked contrast and a preview page.
- **Names you can rely on**: every file name is built from what the artwork is, so every brand
  looks the same to its consumers.

## Quick start

You need: Python 3.11 or later with `jsonschema` 4.18 or later, `rsvg-convert` of librsvg, and
[vendir](https://carvel.dev/vendir/) to vendor releases. Byte-identical PNG and PDF files need the
same librsvg and cairo ([renderer](docs/reference-tool.md#build)).

### With an agent

Give your agent the skill [`adopt-open-conventions`][skill] of handbook-base, for example: "Set up
our brand with the skill adopt-open-conventions." It asks you the decisions that are yours, then
runs the commands below with `--json` ([findings][tooling]) and proves the result.

### By hand

1. Get a release: the `dist/` folder of a brand-base tag, vendored into your brand repository as
   `external/brand-base/` (an entry in `vendir.yml`, then `vendir sync`; the skill's
   [brand reference][skill-brand] has the entry).
2. Write a brand that builds at once. The owner of the brand chooses the licence: an SPDX
   identifier, or `LicenseRef-<name>` for own terms. `--embedded` writes into `design/brand/` of a
   product instead.

   ```sh
   python3 external/brand-base/tools/brand.py init . --licence <id> --copyright "<year> <holder>"
   ```

3. Replace the placeholders: the SVGs from the designer, the colours in `src/tokens.json`, the terms
   in `LICENSES/` and `RIGHTS.md`; describe the release in `CHANGELOG.md`.
4. Check until it reports no error or warning (each finding says what to change), then build the
   release into `dist/`:

   ```sh
   python3 external/brand-base/tools/brand.py check .
   python3 external/brand-base/tools/brand.py build .
   ```

## What you can adapt

- Own vocabulary values `x-…` for asset kinds, layouts, treatments and surfaces.
- Own brand roles `x-<name>` with their contrast pair, and stricter contrast minimums.
- Own platform profiles, collections of icons, patterns, images and office templates.
- A parent brand for a sub-brand or a client brand, and `deviations` for a missing required
  variant.

Each place with its document: [extension model](spec/README.md#extension-model).

## Documentation

| I want to … | Read |
| --- | --- |
| find every document, and where to start | [spec/README.md](spec/README.md) |
| deliver the artwork as a designer | [spec/designers.md](spec/designers.md) |
| know which assets a brand needs, and name them | [spec/assets.md](spec/assets.md), [spec/naming.md](spec/naming.md) |
| describe my assets and platform profiles | [spec/identity.md](spec/identity.md) |
| define colours, own roles, print values and fonts | [spec/colour.md](spec/colour.md) |
| use the release, for example on a website | [spec/release.md](spec/release.md) |
| model a sub-brand, a client brand or an embedded brand | [spec/architecture.md](spec/architecture.md) |
| look up the commands, options and mechanics of `brand.py`, or a term | [docs/reference-tool.md](docs/reference-tool.md), the [glossary][glossary] |

## Example

[`tests/fixtures/example-co/`](tests/fixtures/example-co/) is a complete example brand, with a
sub-brand in [`tests/fixtures/example-pay/`](tests/fixtures/example-pay/); the fictional Example
Co uses every base in [examples][examples].

## Working on this repository

Inside the dev shell (`nix develop` or direnv), `scripts/check` is the gate, with the tests in
`tests/` and the freshness of `dist/`, and `scripts/build` rebuilds `dist/`, the release of
brand-base. The rules for people and agents are in [AGENTS.md](AGENTS.md); how to contribute is
in [CONTRIBUTING][contributing].

## Licence

Code and schemas: Apache-2.0. Specification and documentation: CC BY 4.0. A brand built with this
base keeps its own rights; the base grants none for anyone's artwork. See
[`REUSE.toml`](REUSE.toml) and [`LICENSES/`](LICENSES/); every release carries its licence texts
and a `REUSE.toml` of its own.

[open-conventions]: https://github.com/openconventions
[examples]: https://github.com/openconventions/examples
[contributing]: https://github.com/openconventions/.github/blob/main/CONTRIBUTING.md
[skill]: https://github.com/openconventions/handbook-base/tree/main/skills/adopt-open-conventions
[skill-brand]: https://github.com/openconventions/handbook-base/blob/main/skills/adopt-open-conventions/references/brand.md
[tooling]: external/common/spec/tooling.md
[glossary]: external/common/spec/glossary.md
