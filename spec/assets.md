# Assets

| Area | Required (MUST) | Recommended (SHOULD) | Optional (MAY) |
| --- | --- | --- | --- |
| Logo | A primary logo for light backgrounds | The symbol on its own, and both in the treatments `color`, `black` and `white` ([recommended variants](#recommended-variants)); clear space as a fraction of the artwork's height ([one unit](designers.md#clear-space-and-minimum-size)); the minimum width in px, and in mm if the brand is printed; `horizontal` and `stacked` layouts; a simplified small form for favicon sizes; `grayscale` | Lockups with tagline, sub-brand or partner; monogram, seal, badge; animation ([motion](#motion)) |
| Formats | SVG master; PNG for raster use | PDF for print | EPS or AI only where a printer asks for it |
| Colour | Primary and neutral colours in sRGB; contrast rules for text in brand colours | CMYK and Pantone values; tints | RAL, HKS, Display P3 |
| Type | Brand typefaces with weights, a fallback, the licence situation | Web fonts as WOFF2 | Variable fonts |
| Web (if the brand appears on the web) | `favicon.ico`, `favicon.svg`, `apple-touch-icon.png` | A link preview image with alternative text; web app manifest icons, maskable and monochrome; a profile image | Formats of single platforms |
| Apps | – | – | iOS icon with dark and tinted variants; Android adaptive icon layers; store icons |
| Other | The licence of the release | Guidelines with logo, colours, type and misuse, and whom to ask; imagery style, patterns, icons, office templates ([collections](#collections)) | Data colours, motion and sound, merchandise |
| Accessibility | Logo files of the release with `<title>` and `role="img"` (the reference tool adds them where a source lacks them) | Alternative text of the logos in the guidelines; a higher-contrast logo treatment for logos used as controls | – |

## Recommended variants

A variant is an asset kind in one treatment. Six are recommended: the asset kind `logo` (the
primary logo, in any layout) and the asset kind `symbol`, each in the treatments `color`, `black`
and `white` ([treatments](designers.md#treatments)). Consumers use them where they exist: a page
on a dark or photo background takes the white one, a fax, an engraving or a one-colour print the
black one, an app icon or an avatar the symbol. A brand needs only its primary logo for light
backgrounds; it adds the others where it is shown in those places.

The check lists the recommended variants a brand does not have in one note. A brand MAY record why
it lacks one under `deviations` in its [identity file](identity.md), for example a wordmark
without a symbol, or a sub-brand that shows its parent's symbol, either for one variant
(`symbol-black`) or for an asset kind with all its treatments (`symbol`); the reason is shown as a
note instead:

<!-- validate: identity.schema.json -->
```json
{
  "$schema": "https://openconventions.github.io/brand-base/schemas/v1/identity.schema.json",
  "slug": "example-pay",
  "name": "Example Pay",
  "cssPrefix": "exp",
  "release": "example-co/brand-pay",
  "licence": "LicenseRef-Example-Co-Brand",
  "copyright": "2026 Example Co",
  "assets": [
    {
      "source": "src/logo/horizontal.svg",
      "kind": "logo",
      "layout": "horizontal",
      "treatment": "color",
      "surface": "light",
      "minWidth": { "px": 96 },
      "clearSpace": 0.5
    }
  ],
  "deviations": {
    "logo-black": "Example Pay is printed in colour only.",
    "logo-white": "Example Pay appears on light backgrounds only.",
    "symbol": "Example Pay shows the symbol of its parent brand Example Co."
  }
}
```

A deviation whose variant exists is a warning. Every brand builds with or without them.

## Collections

Icons, patterns, images, office templates and other sets of files are no logos: they need no minimum
width, clear space or treatments. A brand lists each set under `collections` in its [identity
file](identity.md) with its collection kind `kind` (`icons`, `patterns`, `images`, `office`, or an
own `x-<name>`), its `source` folder and the file `types` it may hold (`svg`, `png`, `jpg`, `webp`,
`avif`, `gif`, `pdf`, and the office formats `docx`, `dotx`, `xlsx`, `xltx`, `pptx`, `potx`, `odt`,
`ott`, `ods`, `ots`, `odp`, `otp`), plus an own `licence` or `copyright` where they differ from the
brand's, such as icons under an open licence.

- Each collection kind has one collection; subfolders of the source folder are kept.
- The check fails for a file of another type, a name that is not lower-case ASCII with hyphens
  ([naming](naming.md#collections)), content that does not match its type, active content or an
  external reference in an office or PDF file ([release](release.md#collection-files)), or a link
  out of the brand. SVGs pass the same check as logos and ship in the same canonical
  serialisation; other files ship unchanged, listed with their hash in the manifest.
- HTML is no type: a template that people fill in and print, such as a letterhead or a mail
  signature, stays in the brand's repository (`templates/`) or in the product that serves it.
- The release puts them into `<kind>/`, named after the collection kind, and lists them under
  `collections` in the manifest ([release](release.md#manifest)).

## Motion

An animated logo has no place of its own among the logos, whose formats are rendered from one
still SVG. A brand that ships one keeps it as a collection of an own collection kind, such as
`x-motion`, with the types it uses: an SVG animated with SMIL or CSS passes the same safety check
as a logo, a GIF or WebP ships unchanged.

```json
{ "kind": "x-motion", "source": "src/motion", "types": ["svg", "webp"] }
```

A product MAY draw an animated form of the logo in its own code, such as a splash animation, when
it takes the geometry from the brand's SVG and every colour from the brand's tokens, so that it
follows the next release; the brand's guidelines say whether such a copy is allowed.

## Notes

- A brand without an app has no app icons; a brand without a stacked logo has none. Required is
  only what every brand needs.
- The link preview is recommended, not required: without it, platforms show a text card and
  nothing breaks, while a missing favicon or touch icon leaves a blank or broken icon.
- Sizes (favicons, app icons, link previews) live in versioned platform profiles of the tooling
  ([`profiles/`](../profiles/), validated by
  [`profile.schema.json`](../schemas/v1/profile.schema.json)), not in this specification, because
  platforms change them almost every year. A brand names its profiles and its sources in the
  [identity file](identity.md#web-sources), and MAY add [own profiles](identity.md#own-platform-profiles)
  for platforms brand-base has no profile for, such as social media or app stores. Print and
  signage need no profile: they use the logo PDFs, the minimum size in mm and the
  [values per medium](colour.md#values-per-medium), and their sizes depend on the job, not on a
  platform.
- Tone of voice, writing style and campaigns are documentation, not assets; a brand repository MAY
  link to them.
