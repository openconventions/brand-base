# Brand specification

Version 0.1.0 (draft). This specification defines how a brand is kept as versioned files: its
sources, the names and formats of its exports, its colours and the release that websites, apps,
documents and print use.

The conformance language of the [handbook specification][handbook-spec] applies: BCP 14 key words
in capitals are normative. Terms such as placement, asset kind, collection kind, surface, context
and variant have one meaning across Open Conventions, defined in the [glossary][glossary].

[handbook-spec]: https://github.com/openconventions/handbook-base/blob/main/spec/README.md
[glossary]: https://github.com/openconventions/handbook-base/blob/main/spec/glossary.md
[extension-model]: https://github.com/openconventions/handbook-base/blob/main/spec/extension-model.md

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

## Extension model

A brand specialises this base along the six steps of the [extension model][extension-model] of
Open Conventions, each in one registered place:

| Step | In brand-base |
| --- | --- |
| Vocabulary and schema | The name parts ([naming](naming.md)), the brand roles and contexts ([colours](colour.md)), the [schemas](../schemas/v1/) |
| Selection | The platform profiles in `web.profile`; the placement `separate` or `embedded` and the `relation` of a parent ([architecture](architecture.md)) |
| Parameters with defaults | `shapes` and `widths` of PNG series; `shortName`; `redistribute` of a font; `licence` and `copyright` of an asset or a collection, defaulting to the brand's ([identity file](identity.md)) |
| Own additions with `x-` | `vocabulary` values, [collections](assets.md#collections) of own collection kinds, own web sources, [own platform profiles](identity.md#own-platform-profiles) and their `usage` entries, own media of a colour, `x-` fields in the identity file |
| Deviation with a reason | `deviations` for a [required variant](assets.md#required-variants) the brand does not have |
| A built release, referenced | The brand's `dist/` with `usage` and `assets` ([release](release.md)); a child brand vendors its parent's release, and `check` verifies the vendored brand-base |

Deliberately not extensible: the five brand roles and the contexts `light` and `dark` (everything
else belongs to the design system), the contrast minimums of WCAG 2.2, and the SVG hygiene.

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
