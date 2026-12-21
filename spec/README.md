# Brand specification

Version 0.1.0 (draft). This specification defines how a brand is kept as versioned files: its
sources, the names and formats of its exports, its colours and the release that websites, apps,
documents and print use.

The conformance language of the [shared specification][common-spec] applies: BCP 14 key words
in capitals are normative. Terms such as placement, asset kind, collection kind, surface, context
and variant have one meaning across Open Conventions, defined in the [glossary][glossary].

[common-spec]: ../external/common/spec/README.md
[glossary]: ../external/common/spec/glossary.md
[extension-model]: ../external/common/spec/extension-model.md

## Principles

- **Sources are SVG.** Drawn by hand, by a designer, or produced by a generator; the pipeline does
  not care.
- **Names are built, not chosen.** A brand declares what an asset is (asset kind, layout,
  treatment, surface); the tooling derives its file name, renders its formats and lists it in the
  manifest.
- **Required, recommended, optional.** Every brand ships a small required set; everything else
  has a registered place, so an addition looks the same in every brand.
- **Nothing is guessed.** Colour values for print or signage are given by the brand or left empty;
  they are never converted from screen colours.

## Where to start

This folder travels with every release of brand-base (`external/brand-base/spec/` once vendored),
so it is the entry point for people and agents who adopt it:

| I want to … | Read |
| --- | --- |
| set up a brand and build its release | [release](release.md#tooling), and [the reference tool](../docs/reference-tool.md): `brand.py init`, `check`, `build` |
| deliver the artwork as a designer | [for designers](designers.md) |
| know which assets a brand needs | [assets](assets.md) |
| name a file or add an own asset kind | [naming](naming.md) |
| describe my assets | [identity file](identity.md) |
| define colours, own roles, print values and fonts | [colours and type](colour.md) |
| understand the release, the manifest and the preview page | [release](release.md) |
| model a sub-brand or a client brand | [brand architecture](architecture.md) |
| add an own platform profile | [identity file](identity.md#own-platform-profiles) |
| put the brand on a website | [release](release.md#on-the-web) |
| look up a term | the [glossary][glossary] |

A brand at a glance:

- The sources live in `src/`: the [identity file](identity.md) `src/identity.json` and the
  [colours](colour.md) in `src/tokens.json`. `VERSION`, `CHANGELOG.md`, `RIGHTS.md` and
  `LICENSES/<licence>.txt` sit at the brand root. A brand needs only its primary logo; the logo
  and the symbol in colour, black and white are recommended ([variants](assets.md#recommended-variants)).
- The [release](release.md) carries its licence texts and a `REUSE.toml`. A repository that vendors
  it copies the texts into its own `LICENSES/` (for a vendored brand-base:
  `LICENSES/Apache-2.0.txt`).
- `brand.py build . --check` compares `dist/` with a rebuild, and `dist/preview/index.html` shows
  the release to people. Consumers vendor `dist/` of a tag and pick files through `usage` and
  `assets` in the manifest.
- The [placement](architecture.md#placement) of a brand is `separate` (a repository of its own) or
  `embedded`: a brand embedded in a product keeps the same files in `design/brand/`, takes its
  version from `design/VERSION` and is built into the product's `dist/brand/`.

## Documents

1. [Assets](assets.md): the required, recommended and optional assets.
2. [Naming](naming.md): the file name grammar and its vocabularies.
3. [Identity file](identity.md): the registry in `identity.json`.
4. [Colours and type](colour.md): palette, brand roles, values per medium, fonts.
5. [Release](release.md): the `dist/` layout and the manifest.
6. [Brand architecture](architecture.md): parent brands, sub-brands, co-branding and the
   placement of a brand.
7. [For designers](designers.md): what a designer delivers, the export, treatments, clear space
   and guidelines.

Schemas live in [`schemas/v1/`](../schemas/v1/).

## Extension model

A brand specialises this base along the six steps of the [extension model][extension-model] of
Open Conventions, each in one registered place:

| Step | In brand-base |
| --- | --- |
| Vocabulary and schema | The name parts ([naming](naming.md)), the brand roles and contexts ([colours](colour.md)), the [schemas](../schemas/v1/) |
| Selection | The platform profiles in `web.profile`; the placement `separate` or `embedded` and the `relation` of a parent ([architecture](architecture.md)) |
| Parameters with defaults | A stricter contrast minimum per role pair ([colours](colour.md#own-roles-and-stricter-minimums)); `shapes` and `widths` of PNG series; `shortName`; `redistribute` of a font; `licence` and `copyright` of an asset or a collection, defaulting to the brand's ([identity file](identity.md)) |
| Own additions with `x-` | Own brand roles `x-<name>` with their contrast pair ([colours](colour.md#own-roles-and-stricter-minimums)), `vocabulary` values, [collections](assets.md#collections) of own collection kinds, own web sources, [own platform profiles](identity.md#own-platform-profiles) and their `usage` entries, own media of a colour, `x-` fields in the identity file |
| Deviation with a reason | `deviations` for a [recommended variant](assets.md#recommended-variants) the brand does not have, shown as a note; optional |
| A built release, referenced | The brand's `dist/` with `usage` and `assets` ([release](release.md)); a child brand vendors its parent's release, and `check` verifies the vendored brand-base |

Deliberately not extensible: the five brand roles (a brand adds own roles `x-<name>` with their
contrast pair beside them, everything else belongs to the design system), the contexts `light` and
`dark`, the contrast minimums of WCAG 2.2 (a brand may only raise them), and the SVG hygiene.

## Reference tool

The reference tool is `tools/brand.py`; how it behaves, with its command lines, limits and
mechanics, is in [its documentation](../docs/reference-tool.md), shipped with every release.
