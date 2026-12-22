# For designers

This page is for the designer who draws a brand, in house, at an agency or as a volunteer: what to
deliver, how to export it and where the guidelines go. Whoever keeps the brand's files puts the
delivery into the brand and runs the check, which names anything that is missing. The safety rules
for SVG files are in [release](release.md#build); a plain export from a design tool passes them.

## What to deliver

| What | Files | Example source names | Notes |
| --- | --- | --- | --- |
| Primary logo | SVG in colour; black and white where it is printed in one colour or shown on dark backgrounds | `src/logo/horizontal.svg`, `horizontal-black.svg`, `horizontal-white.svg` | Any layout: horizontal, stacked, or one form only, such as a crest. Only the colour version is needed. |
| Symbol (recommended) | SVG in colour, black and white | `src/logo/symbol.svg`, `symbol-black.svg`, `symbol-white.svg` | The mark without the name, for app icons and avatars ([recommended variants](assets.md#recommended-variants)). |
| Further logos (optional) | SVG | `src/logo/stacked.svg`, `src/logo/tagline.svg` | Other layouts, a tagline, a `mono` or `grayscale` treatment. |
| Favicon | square SVG | `src/web/favicon.svg` | A simplified small form that still reads at 16 px. |
| App icon (optional) | square SVG | `src/web/maskable.svg`, `src/web/monochrome.svg` | Maskable: full-bleed background, the artwork inside the central circle of 80 % diameter. Monochrome: one colour on transparent. |
| Link preview (optional) | SVG of 1200 × 630 | `src/social/og.svg` | The image a shared link shows, with one sentence of alternative text. |
| Colours | a list | `teal #0f766e`, `paper #fafaf7` | Names in lower case with hyphens and sRGB hex values; print values (CMYK, Pantone, HKS, RAL) where a printer gave them, never converted from the screen values ([colours](colour.md)). |
| Fonts | font files and their licence | `ExampleSans-Regular.woff2`, the licence text | Family, styles and weights, the source, the licence and whether it allows shipping the files in the release; otherwise a fallback such as `system-ui, sans-serif` ([type](colour.md#type)). |
| Rules per logo (optional) | a list | `horizontal: 96 px, 25 mm, clear space 0.5` | Minimum width in px, in mm if the brand is printed, and the clear space (below), where the brand has decided them. |
| Guidelines | Markdown, optionally a PDF | `docs/guidelines.md` | See [guidelines](#guidelines). |

Source names are free; the identity file lists each source with what it is. The release builds the
names consumers use from that, such as `example-logo-horizontal-color-on-light.svg` and
`example-logo-horizontal-white-on-dark-1280.png` ([naming](naming.md)).

## Export

- One artwork per file, preferably with the artboard cropped to the artwork. A file that keeps a
  margin on purpose, such as a mark on a fixed grid, may keep it: clear space is measured from the
  edge of the file, so the margin counts towards it ([clear space](#clear-space-and-minimum-size)).
- SVG as UTF-8, with every text converted to outlines (paths).
- Nothing linked: no external images or fonts. A raster image inside a logo is embedded.
- Colours as sRGB values of the palette.
- A `<title>` naming the brand and `role="img"` on the `<svg>` element, where the design tool writes
  them; otherwise the reference tool adds `role="img"` and the brand's name as the title of logos.
- Editor data such as layers, guides and metadata may stay in the file; the build drops it.

## Treatments

| Treatment | Colours | Use |
| --- | --- | --- |
| `color` | the brand's colours | the default |
| `black` | black only | one-colour print, stamps, engraving, fax (recommended) |
| `white` | white only | dark backgrounds and photos (recommended) |
| `mono` | one single colour other than pure black or white, such as the brand colour or a near-black ink like `#1f2328` | one-colour print in a spot colour, embroidery, a wordmark in the text colour |
| `grayscale` | shades of grey that keep the tonal steps of the colour version | black-and-white print of a colour design, such as a newspaper |

## Clear space and minimum size

Clear space has one unit: the height of the artwork's file. `clearSpace` 0.5 keeps free space of
half that height on every side, measured from the edge of the file; a margin inside the file counts
towards it. A mark drawn with a margin of 7 units in a file 64 units high that wants 12 units of
free space around the drawing gives `clearSpace` (12 − 7) ÷ 64 ≈ 0.08; 12 ÷ 64 ≈ 0.19 ignores the
margin and keeps more space. `clearSpace` is recommended, not required. A clear space defined by
an element, such as "the height of the symbol", is measured and divided by the artwork's height:
an element 16 px high in an artwork 64 px high gives 0.25. The minimum width is the smallest width
at which the artwork still reads: in px for screens, in mm for print. It is optional; a number that
nobody tried helps nobody.

## Guidelines

A brand SHOULD have guidelines with the logo and its clear space, the colours, the type and misuse,
the alternative text of the logos, and whom to ask, for example the issues of the brand's repository
([assets](assets.md)). They live as Markdown
in the brand's repository, for example `docs/guidelines.md`, versioned and reviewed with the
artwork, and name files by their names in the release. A designed PDF of the guidelines MAY ship
with the release as a [collection](assets.md#collections) of an own collection kind, exported
without scripts, actions or attachments:

```json
{ "kind": "x-guidelines", "source": "src/guidelines", "types": ["pdf"] }
```
