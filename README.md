# brand-base

The base for a brand kept as versioned files: SVG sources in, a release with logos, favicons, app
icons, link previews, fonts and colour tokens out, under names every consumer can rely on.

> Status: draft 0.1.0. Specification, schemas, platform profile and pipeline exist; nothing is
> released yet.

## Who it is for

Any organisation whose logo or colours appear on websites, in apps, documents or print, and whose
work lives in at least one repository: a company, a club, an agency for its clients. What you get
is one place for the artwork and one release built from it: logos in SVG, PNG and PDF, favicons,
app icons, the link preview, colour tokens with checked contrast, fonts and licences, under names
that websites, apps and documents can rely on. The designer's part is on
[a page of its own](spec/designers.md).

## Requirements

Python 3.11 or later with `jsonschema` 4.18 or later, and `rsvg-convert` of librsvg. PNG and PDF
files are byte-identical only with the same librsvg and cairo: the dev shell of this repository
pins librsvg 2.63.4 with cairo 1.18.6, and every release records the versions it was rendered with.

## By hand

1. Copy `dist/` of a brand-base release (a tag) into your repository as `external/brand-base/`.
2. `python3 external/brand-base/tools/brand.py init . --licence <id> --copyright "<year> <holder>"`
   writes a brand that builds at once. The owner chooses the licence: an SPDX identifier, or
   `LicenseRef-<name>` for own terms. `--embedded` writes into `design/brand/` of a product.
3. Replace the placeholders: the SVGs from the designer, the colours in `tokens.json`, the terms in
   `LICENSES/` and `RIGHTS.md`; describe the release in `CHANGELOG.md`.
4. `python3 external/brand-base/tools/brand.py check .` until it reports no error or warning; each
   finding says what to change.
5. `python3 external/brand-base/tools/brand.py build .` writes the release into `dist/`.

## With an agent

Agents adopting Open Conventions follow the skill [`adopt-open-conventions`][skill]; it vendors
brand-base and runs the same commands with `--json`:

```sh
python3 external/brand-base/tools/brand.py init . --licence <id> --copyright "<holder line>"
python3 external/brand-base/tools/brand.py check . --json
python3 external/brand-base/tools/brand.py build .
```

Findings, `--json` and exit codes follow the [tooling contract][tooling] of Open Conventions.

[skill]: https://github.com/openconventions/handbook-base/tree/main/skills/adopt-open-conventions
[tooling]: https://github.com/openconventions/common/blob/main/spec/tooling.md

## Extension points (optional)

A brand declares what each artwork is (asset kind, layout, treatment, surface); the tooling derives
the file names, renders the formats, checks contrast and lists everything in a manifest. Anything a
brand adds beyond the standard set has a registered place, so it looks the same in every brand; the
places follow the [extension model][extension-model] of Open Conventions
([overview](spec/README.md#extension-model)):

- own vocabulary values `x-…` for asset kinds, layouts, additions, treatments and surfaces;
- [own brand roles](spec/colour.md#own-roles-and-stricter-minimums) `x-<name>` with their contrast
  pair, and stricter contrast minimums per role pair;
- [own platform profiles](spec/identity.md#own-platform-profiles) `profiles/x-<name>.json` with own
  web sources and `usage` entries;
- [collections](spec/assets.md#collections) of icons, patterns, images, office templates and own
  collection kinds;
- own `licence` and `copyright` of an asset or a collection; own media of a colour;
- `deviations` for a [required variant](spec/assets.md#required-variants) the brand does not have;
- a parent brand ([brand architecture](spec/architecture.md)).

[extension-model]: https://github.com/openconventions/common/blob/main/spec/extension-model.md

## A brand in detail

- The sources live in `src/` with `src/identity.json` ([identity file](spec/identity.md)) and
  `src/tokens.json` ([colours](spec/colour.md)); `VERSION`, `CHANGELOG.md`, `RIGHTS.md` and
  `LICENSES/<licence>.txt` sit at the brand root. Every brand has its logo and its symbol in
  colour, black and white.
- The release carries its licence texts and a `REUSE.toml`; a repository that vendors it copies
  the texts into its own `LICENSES/` (for brand-base: `LICENSES/Apache-2.0.txt`).
- `brand.py build . --check` compares `dist/` with a rebuild; `dist/preview/index.html` shows the
  release to people. Consumers vendor `dist/` of a tag and
  pick files through `usage` and `assets` in the manifest ([release](spec/release.md)).
- The placement of a brand is `separate` (a repository of its own) or `embedded`: a brand embedded
  in a product keeps the same files in `design/brand/`, takes its version from `design/VERSION`
  and is built into the product's `dist/brand/` ([placement](spec/architecture.md#placement)).

[`tests/fixtures/example-co/`](tests/fixtures/example-co/) is a complete example brand, with a
sub-brand in [`tests/fixtures/example-pay/`](tests/fixtures/example-pay/).

## Working on brand-base

- `scripts/check`: the check gate, including the tests in `tests/` and the freshness of `dist/`.
- `scripts/build`: builds `dist/`, the release of brand-base (`tools/brand.py`,
  `tools/oc_release.py`, `tools/oc_tools.py`, `schemas/`, `profiles/`, `VERSION`, `CHANGELOG.md`, `spec/`,
  `docs/reference-tool.md`, `LICENSES/`, `REUSE.toml`, `manifest.json`, `SHA256SUMS`).

## Documentation

| I want to … | Read |
| --- | --- |
| deliver the artwork as a designer | [spec/designers.md](spec/designers.md) |
| know which assets a brand needs | [spec/assets.md](spec/assets.md) |
| name a file or add an own asset kind | [spec/naming.md](spec/naming.md) |
| describe my assets | [spec/identity.md](spec/identity.md) |
| define colours, own roles, print values and fonts | [spec/colour.md](spec/colour.md) |
| understand the release and the manifest | [spec/release.md](spec/release.md) |
| look up the commands, options and mechanics of `brand.py` | [docs/reference-tool.md](docs/reference-tool.md) |
| model a sub-brand or a client brand | [spec/architecture.md](spec/architecture.md) |
| add an own platform profile | [spec/identity.md](spec/identity.md#own-platform-profiles) |
| see where a brand extends the base | [spec/README.md](spec/README.md#extension-model) |
| put the brand on a website | [spec/release.md](spec/release.md#on-the-web) |
| look up a term | the [glossary][glossary] of Open Conventions |

[glossary]: https://github.com/openconventions/common/blob/main/spec/glossary.md

## Shared parts

The release library `oc_release.py`, the code the tools share `oc_tools.py`, the manifest and
findings schemas and the specifications shared by every base live in
[common](https://github.com/openconventions/common). This repository vendors its release with vendir
into `external/common/` (`vendir sync`), and `scripts/check` verifies it against its manifest and,
while `vendir.yml` names the directory `../common/dist`, against that folder; the comparison ends
when the source becomes a git tag. Until common is published, `vendir.yml` names the directory
`../common/dist`; after its first release the source becomes a `git` source pinned to a tag
`vX.Y.Z`. Every release of brand-base ships `tools/oc_release.py` and `tools/oc_tools.py`, the
schemas of common in `schemas/common/v1/` and its specification in `spec/common/`, so a vendored
brand-base needs nothing else.

## Licence

Code and schemas: Apache-2.0. Specification and documentation: CC BY 4.0. A brand built with this
base keeps its own rights; the base grants none for anyone's artwork.
