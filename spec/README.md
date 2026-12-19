# Brand specification

Version 0.1.0 (draft). This specification defines how a brand is kept as versioned files: its
sources, the names and formats of its exports, its colours and the release that websites, apps,
documents and print use.

The conformance language of the [handbook specification][handbook-spec] applies: BCP 14 key words
in capitals are normative.

[handbook-spec]: https://github.com/openconventions/handbook-base/blob/main/spec/README.md

## Principles

- **Sources are SVG.** Drawn by hand, by a designer, or produced by a generator; the pipeline does
  not care.
- **Names are built, not chosen.** A brand declares what an asset is (kind, layout, treatment,
  surface); the tooling derives its file name, renders its formats and lists it in the manifest.
- **Required, recommended, optional.** Every brand ships a small required set; everything else
  has a registered place, so an addition looks the same in every brand.
- **Nothing is guessed.** Colour values for print or signage are given by the brand or left empty;
  they are never converted from screen colours.

## Documents

1. [Assets](assets.md): the required, recommended and optional assets.
2. [Naming](naming.md): the file name grammar and its vocabularies.
3. [Identity file](identity.md): the registry in `identity.json`.
4. [Colours and type](colour.md): palette, brand roles, values per medium, fonts.
5. [Release](release.md): the `dist/` layout and the manifest.
6. [Brand architecture](architecture.md): parent brands, sub-brands and co-branding.

Schemas live in [`schemas/v1/`](../schemas/v1/).
