# Identity file

`src/identity.json` is the registry of a brand. It MUST validate against
[`identity.schema.json`](../schemas/v1/identity.schema.json).

<!-- validate: identity.schema.json -->
```json
{
  "$schema": "https://openconventions.github.io/brand-base/schemas/v1/identity.schema.json",
  "slug": "example",
  "name": "Example Co",
  "cssPrefix": "ex",
  "assets": [
    {
      "source": "src/logo/horizontal.svg",
      "kind": "logo",
      "layout": "horizontal",
      "treatment": "color",
      "surface": "light",
      "minWidth": { "px": 96, "mm": 25 },
      "clearSpace": 0.5
    }
  ],
  "shapes": {
    "wide": [640, 1280, 2560],
    "square": [256, 512, 1024]
  },
  "vocabulary": {
    "kind": ["x-mascot"]
  }
}
```

## Fields

| Field | Required | Meaning |
| --- | --- | --- |
| `slug` | yes | Lower-case ASCII; the first part of every file name. |
| `name` | yes | Display name of the brand. |
| `cssPrefix` | yes | Prefix of the brand's CSS variables, for example `ex` for `--ex-brand`. |
| `assets[]` | yes | One entry per logo artwork: SVG source, the name parts, minimum width in px (and in mm if printed), clear space as a fraction of the mark's height. |
| `assets[].widths` | no | Extra PNG widths for this asset, added to the default series of its shape. |
| `shapes` | no | Default PNG width series per shape; `wide` applies when width ÷ height ≥ 2.5. |
| `vocabulary` | no | Own vocabulary values per name part; each MUST start with `x-`. |
| `fonts[]` | no | Typefaces with family, style, the file in `dist/fonts/`, upstream source, SHA-256 and licence; `redistribute = false` for fonts that may not be shipped (then no file and no hash). |
| `parent` | no | The parent brand, its vendored release and version, and the relation, see [brand architecture](architecture.md). |

## Generators

A brand MAY produce its SVG sources with a generator instead of drawing them. The generator writes
into `src/`; the tooling treats its output like any other source.
