# brand-base

The base for a brand kept as versioned files: SVG sources in, a release with logos, favicons, app
icons, link previews, fonts and colour tokens out, under names every consumer can rely on.

> Status: draft 0.1.0. Specification, schemas, platform profile and pipeline exist; nothing is
> released yet.

## Minimal path

1. Vendor `dist/` of a brand-base release as `external/brand-base/` (needs Python 3.11+ with
   `jsonschema` and `rsvg-convert`).
2. `python3 external/brand-base/tools/brand.py init . --licence <id> --copyright "<year> <holder>"`
   writes a brand that builds at once; the owner chooses the licence (an SPDX identifier, or
   `LicenseRef-<name>` for own terms). `--embedded` writes into `design/brand/` of a product.
3. Replace the placeholders: the SVGs, the colours in `tokens.json`, `LICENSES/`, `RIGHTS.md`.
4. `python3 external/brand-base/tools/brand.py check . --json` until it reports no error or warning.
5. `python3 external/brand-base/tools/brand.py build .` writes the release into `dist/`.

Agents adopting Open Conventions follow the skill [`adopt-open-conventions`][skill].

[skill]: https://github.com/openconventions/handbook-base/tree/main/skills/adopt-open-conventions

## Findings

`check`, `build` and `init` print text, or with `--json` one JSON object in the findings format of
Open Conventions: `tool`, `version`, `command`, `target`, `ok` and `findings`, each with `level`
(`error`, `warning`, `note`), `where`, `message` and, for an error an adopter can fix, a `hint`.
Exit codes: 0 no error, 1 errors, 2 a usage error or the tool could not run (for example without
`rsvg-convert`). A placeholder of `init` that is still there is a warning. The schema of the format
ships in the release as `schemas/handbook-base/v1/findings.schema.json`.

## Extension points (optional)

A brand declares what each artwork is (kind, layout, treatment, surface); the tooling derives the
file names, renders the formats, checks contrast and lists everything in a manifest. Anything a
brand adds beyond the standard set has a registered place, so it looks the same in every brand;
the places follow the [extension model][extension-model] of Open Conventions
([overview](spec/README.md#extension-model)):

- own vocabulary values `x-…` for kinds, layouts, additions, treatments and surfaces;
- [own platform profiles](spec/identity.md#own-platform-profiles) `profiles/x-<name>.json` with own
  web sources and `usage` entries;
- [collections](spec/assets.md#collections) of icons, patterns, images, office templates and own
  kinds;
- own `licence` and `copyright` of an asset or a collection; own media of a colour;
- `deviations` for a [required variant](spec/assets.md#required-variants) the brand does not have;
- a parent brand ([brand architecture](spec/architecture.md)).

[extension-model]: https://github.com/openconventions/handbook-base/blob/main/spec/extension-model.md

## A brand in detail

- The sources live in `src/` with `src/identity.json` ([identity file](spec/identity.md)) and
  `src/tokens.json` ([colours](spec/colour.md)); `VERSION`, `RIGHTS.md` and
  `LICENSES/<licence>.txt` sit at the brand root. Every brand has its logo and its symbol in
  colour, black and white.
- The release carries its licence texts and a `REUSE.toml`; a repository that vendors it copies
  the texts into its own `LICENSES/` (for brand-base: `LICENSES/Apache-2.0.txt`).
- `brand.py build . --check` compares `dist/` with a rebuild. Consumers vendor `dist/` of a tag and
  pick files through `usage` and `assets` in the manifest ([release](spec/release.md)).
- A brand embedded in a product keeps the same files in `design/brand/`, takes its version from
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
