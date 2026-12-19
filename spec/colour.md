# Colours and type

## Tokens

`src/tokens.json` MUST be a design-token file in the
[DTCG format 2025.10](https://www.designtokens.org/tr/2025.10/format/). Colours use the DTCG colour
object with an sRGB value.

A brand MUST provide:

- `color.palette.<name>`: the brand's named colours.
- For each background context it supports (`light`, and `dark` if it has one):
  - `color.context.<context>.background`: a reference to the palette colour that context sits on;
  - `color.role.<context>.<role>` for the five brand roles:

| Role | Meaning | Contrast (WCAG 2.2 ratio) |
| --- | --- | --- |
| `text` | Default text | ≥ 4.5 : 1 against the context's background |
| `brand` | The identity colour as a fill | – |
| `on-brand` | Text and icons on `brand` | ≥ 4.5 : 1 against `brand` |
| `brand-text` | The identity colour used as text | ≥ 4.5 : 1 against the context's background |
| `focus` | Focus indicator | ≥ 3 : 1 against the context's background and against `brand` |

The build MUST check these ratios in every context and fail if one is missed. Surfaces, borders,
states, spacing, motion and everything else belong to the design system, not to the brand.

## Values per medium

Print and signage values are siblings of the sRGB value under `$extensions`:

```json
"brand": {
  "$type": "color",
  "$value": { "colorSpace": "srgb", "components": [0.07, 0.70, 0.65], "hex": "#12b3a6" },
  "$extensions": {
    "io.github.openconventions.medium": {
      "cmyk-coated": [72, 0, 40, 0],
      "pantone-coated": "3265 C"
    }
  }
}
```

Known keys: `cmyk-coated`, `cmyk-uncoated`, `cmyk-newsprint`, `pantone-coated`,
`pantone-uncoated`, `hks`, `ral`, `ncs`, `display-p3`. A missing value stays missing; tooling MUST
NOT derive it from sRGB.

## Type

- A brand that ships fonts MUST list each file in `identity.json` with family, style, the file in
  `dist/fonts/`, upstream source, SHA-256 and licence, and ship the licence text next to the files.
- A brand whose fonts may not be redistributed sets `redistribute = false`, does not ship them and
  names the source and a fallback instead.
