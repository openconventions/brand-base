# Colours and type

## Tokens

`src/tokens.json` MUST be a design-token file in the
[DTCG format 2025.10](https://www.designtokens.org/tr/2025.10/format/). Colours use the DTCG colour
object with an sRGB value.

A brand MUST provide:

- `color.palette`: the brand's named colours, as tokens or in groups of tokens
  (`color.palette.teal`, `color.palette.neutral.100`); every name is lower-case ASCII with hyphens
  or digits. A colour's name is its path with hyphens (`neutral-100`): brand.css and the surface
  `brand-<name>` ([naming](naming.md)) use it, so two paths MUST NOT give the same name.
- For each context it supports (`light`, and `dark` if it has one; there are no others), the
  colours of a light or a dark page; an artwork's surface names a background instead
  ([naming](naming.md)):
  - `color.context.<context>.background`: a reference to the palette colour that context sits on;
  - `color.role.<context>.<role>` for the five brand roles, each a reference or an sRGB colour, and
    MAY add the optional role `focus-on-brand` and own roles `x-<name>`:

| Role | Meaning | Contrast (WCAG 2.2 ratio) |
| --- | --- | --- |
| `text` | Default text | ≥ 4.5 : 1 against the context's background |
| `brand` | The identity colour as a fill | – |
| `on-brand` | Text and icons on `brand` | ≥ 4.5 : 1 against `brand` |
| `brand-text` | The identity colour used as text | ≥ 4.5 : 1 against the context's background |
| `focus` | Focus indicator | ≥ 3 : 1 against the context's background |
| `focus-on-brand` (optional) | Focus indicator shown on the `brand` fill | ≥ 3 : 1 against `brand` |
| `x-<name>` (own) | What the brand says, such as `x-link` | The pair and minimum the role declares |

The build MUST check these ratios in every context and fail if one is missed. Ratios use the
relative luminance of WCAG 2.2, so role colours MUST be opaque. Without `focus-on-brand`, focus
shown on the brand fill is unchecked and `check` warns; it may reference the same colour as `focus`
when that reaches 3 : 1 against `brand`. Surfaces, borders, states, spacing, motion and everything
else belong to the design system, not to the brand; any other role name is an error. `tokens.json`
ships as it is, so `check` warns about groups other than `color.palette`, `color.context` and
`color.role`, such as `font`, `space`, `radius` or `color.status`: they belong to the design system
(the brand's fonts are files listed in the [identity file](identity.md)).

### Own roles and stricter minimums

A brand without a design system may need a few more colours, such as a link colour. An own role
`x-<name>` that is text, or must stand out from what it sits on, SHOULD carry its contrast pair on
its token, in every context of the brand, and is then checked like the five; an own role without a
pair is not checked, and `check` warns about it:

```json
"x-link": {
  "$value": "{color.palette.teal}",
  "$extensions": {
    "io.github.openconventions.contrast": { "against": "background", "minimum": 4.5 }
  }
}
```

- `against` names what the role is shown on or next to: `background` or another role of the same
  context, own roles included (`"against": "x-highlight"` for text on an own fill).
- `minimum` is the ratio the pair MUST reach, from 1 to 21; WCAG 2.2 asks 4.5 for text and 3 for
  non-text such as icons, borders and focus.
- `focus-on-brand` and an own role that exists in one context MUST exist in every context, so
  `brand.css` never leaves the light value in the dark context.

The same extension with only `minimum` on `text`, `on-brand`, `brand-text`, `focus` or
`focus-on-brand` raises the minimum of that role's pair in that context, for example 7 for body text
(WCAG 2.2 level AAA). A minimum MUST NOT be lower than the table's; the pair of these roles is
fixed, and `brand` has no pair of its own.

### In the release

References use the DTCG alias syntax (`"{color.palette.teal}"`). A `hex` given next to the
components MUST match them (within one step per channel); contrast is computed from the value the
release ships, the `hex` if given. The release carries

- `tokens/tokens.json`: the token file, own roles and their `$extensions` included;
- `tokens/brand.css`: `--<cssPrefix>-palette-<name>` for every palette colour (a nested name with
  hyphens, `--ex-palette-neutral-100`), and `--<cssPrefix>-background` plus `--<cssPrefix>-<role>`
  per context, for the five roles, `focus-on-brand` and own roles (`--ex-x-link`): `light` on
  `:root` and `[data-theme="light"]`, `dark` on `[data-theme="dark"]` and under
  `prefers-color-scheme: dark` unless the page chose `light`;
- `tokens/contrast.json`: every checked pair per context with its ratio (rounded down to two
  decimals), the minimum and the result;
- `roles` in the manifest: the roles of each context in the order of `brand.css`, so a consumer such
  as a design system sees which own roles a brand has without reading the tokens
  ([release](release.md#manifest)).

A consumer refers to a role by its token (`{color.role.light.x-link}`) or its custom property
(`var(--ex-x-link)`); an own role means what the brand's documentation says, nothing more.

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
  as `src/fonts/<licence>.txt`; every font file there MUST be listed. A file is what its ending says,
  WOFF2 or TrueType, not for example a Git LFS pointer.
- A brand whose fonts may not be redistributed sets `redistribute = false`, does not ship them and
  names the source and a `fallback` instead.
- The release carries the shipped files, their licence texts (in `fonts/` and in `LICENSES/`),
  `fonts/fonts.css` with one `@font-face` rule per file for the web, and an entry per font in its
  `REUSE.toml`; the release manifest lists all font entries under `fonts`.
- A file for office programs, such as a static TTF next to a WOFF2, says `web = false` and gets no
  rule; a file with a subset says its `unicodeRange`, which its rule repeats. Of two files for the same
  face, a browser takes a character from the last one that has it.
- An own `@font-face` names the file by a relative path, not by an import alias such as
  `url("#brand/…")`, which Vite leaves as it is: the font is then missing without an error. Look
  whether the output of the build holds the font files.
