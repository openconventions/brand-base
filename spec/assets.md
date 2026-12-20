# Assets

| Area | Required (MUST) | Recommended (SHOULD) | Optional (MAY) |
| --- | --- | --- | --- |
| Logo | Primary logo and the symbol on its own, each in the treatments `color`, `black` and `white` ([required variants](#required-variants)); clear space as a fraction of the artwork's height ([one unit](designers.md#clear-space-and-minimum-size)); minimum size in px, and in mm if the brand is printed | `horizontal` and `stacked` layouts; a simplified small form for favicon sizes; `grayscale` | Lockups with tagline, sub-brand or partner; monogram, seal, badge; animation |
| Formats | SVG master; PNG for raster use | PDF for print | EPS or AI only where a printer asks for it |
| Colour | Primary and neutral colours in sRGB; contrast rules for text in brand colours | CMYK and Pantone values; tints | RAL, HKS, Display P3 |
| Type | Brand typefaces with weights, a fallback, the licence situation | Web fonts as WOFF2 | Variable fonts |
| Web (if the brand appears on the web) | `favicon.ico`, `favicon.svg`, `apple-touch-icon.png` | A link preview image with alternative text; web app manifest icons, maskable and monochrome; a profile image | Formats of single platforms |
| Apps | – | – | iOS icon with dark and tinted variants; Android adaptive icon layers; store icons |
| Other | Guidelines with logo, colours, type, misuse and a contact; the licence of the release | Imagery style, patterns, icons, office templates ([collections](#collections)) | Data colours, motion and sound, merchandise |
| Accessibility | SVG with `<title>` and `role="img"`; alternative text in the guidelines | A higher-contrast logo treatment for logos used as controls | – |

## Required variants

A variant is an asset kind in one treatment. Every brand has six: the asset kind `logo` (the
primary logo, in any layout) and the asset kind `symbol`, each in the treatments `color`, `black`
and `white` ([treatments](designers.md#treatments)). Consumers rely on them: a page on a
dark or photo background needs the white one, a fax, an engraving or a one-colour print the black
one, an app icon or an avatar the symbol.

Some brands lack one for a good reason, for example a wordmark without a symbol, or a sub-brand
that shows its parent's symbol. Such a brand names the missing variant under `deviations` in its
[identity file](identity.md) with the reason, either one variant (`symbol-black`) or an asset kind
with all its treatments (`symbol`):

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

The check fails for a missing variant without a reason, and for a deviation whose variant exists;
a stated reason is shown as a note and the brand builds.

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
- The release puts them into `<kind>/`, named after the collection kind, and lists them under
  `collections` in the manifest ([release](release.md#manifest)).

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
