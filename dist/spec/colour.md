# Colours and type

## Tokens

`src/tokens.json` MUST be a design-token file in the
[DTCG format 2025.10](https://www.designtokens.org/tr/2025.10/format/). Colours use the DTCG colour
object with an sRGB value.

A brand MUST provide:

- `color.palette.<name>`: the brand's named colours; names are lower-case ASCII with hyphens.
- For each context it supports (`light`, and `dark` if it has one; there are no others), the
  colours of a light or a dark page; an artwork's surface names a background instead
  ([naming](naming.md)):
  - `color.context.<context>.background`: a reference to the palette colour that context sits on;
  - `color.role.<context>.<role>` for the five brand roles, each a reference or an sRGB colour:

| Role | Meaning | Contrast (WCAG 2.2 ratio) |
| --- | --- | --- |
| `text` | Default text | ≥ 4.5 : 1 against the context's background |
| `brand` | The identity colour as a fill | – |
| `on-brand` | Text and icons on `brand` | ≥ 4.5 : 1 against `brand` |
| `brand-text` | The identity colour used as text | ≥ 4.5 : 1 against the context's background |
| `focus` | Focus indicator | ≥ 3 : 1 against the context's background and against `brand` |

The build MUST check these ratios in every context and fail if one is missed. Ratios use the
relative luminance of WCAG 2.2, so role colours MUST be opaque. Surfaces, borders, states, spacing,
motion and everything else belong to the design system, not to the brand; a role outside the five
is an error.

References use the DTCG alias syntax (`"{color.palette.teal}"`). A `hex` given next to the
components MUST match them (within one step per channel); contrast is computed from the value the
release ships, the `hex` if given. The release carries

- `tokens/tokens.json`: the token file;
- `tokens/brand.css`: `--<cssPrefix>-palette-<name>` for every palette colour, and
  `--<cssPrefix>-background` plus `--<cssPrefix>-<role>` per context: `light` on `:root` and
  `[data-theme="light"]`, `dark` on `[data-theme="dark"]` and under `prefers-color-scheme: dark`
  unless the page chose `light`;
- `tokens/contrast.json`: every checked pair per context with its ratio (rounded down to two
  decimals), the minimum and the result.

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
`pantone-uncoated`, `hks`, `ral`, `ncs`, `display-p3`. A brand MAY add own media as `x-<name>`, for
example the foil of its signage (`"x-foil": "F-12"`); any other key is an error. A missing value
stays missing; tooling MUST NOT derive it from sRGB.

## Type

- A brand that ships fonts MUST list each file in `identity.json` with family, style, the file in
  `dist/fonts/`, upstream source, SHA-256, licence and copyright line, and ship the licence text
  next to the files.
  The sources live under the same path in `src/` (`src/fonts/woff2/<name>.woff2`), the licence text
  as `src/fonts/<licence>.txt`; every font file there MUST be listed.
- A brand whose fonts may not be redistributed sets `redistribute = false`, does not ship them and
  names the source and a `fallback` instead.
- The release carries the shipped files, their licence texts (in `fonts/` and in `LICENSES/`),
  `fonts/fonts.css` with one `@font-face` rule per file, and an entry per font in its `REUSE.toml`;
  the release manifest lists all font entries under `fonts`.
