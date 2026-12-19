# Assets

| Area | Required (MUST) | Recommended (SHOULD) | Optional (MAY) |
| --- | --- | --- | --- |
| Logo | Primary logo and the symbol on its own; treatments `color`, `black`, `white`; clear space in units of the mark; minimum size in px, and in mm if the brand is printed | `horizontal` and `stacked` layouts; a simplified small form for favicon sizes; `grayscale` | Lockups with tagline, sub-brand or partner; monogram, seal, badge; animation |
| Formats | SVG master; PNG for raster use | PDF for print | EPS or AI only where a printer asks for it |
| Colour | Primary and neutral colours in sRGB; contrast rules for text in brand colours | CMYK and Pantone values; tints | RAL, HKS, Display P3 |
| Type | Brand typefaces with weights, a fallback, the licence situation | Web fonts as WOFF2 | Variable fonts |
| Web (if the brand appears on the web) | `favicon.ico`, `favicon.svg`, `apple-touch-icon.png` | A link preview image with alternative text; web app manifest icons, maskable and monochrome; a profile image | Formats of single platforms |
| Apps | – | – | iOS icon with dark and tinted variants; Android adaptive icon layers; store icons |
| Other | Guidelines with logo, colours, type, misuse and a contact | Imagery style, patterns, icons, office templates | Data colours, motion and sound, merchandise |
| Accessibility | SVG with `<title>` and `role="img"`; alternative text in the guidelines | A higher-contrast logo treatment for logos used as controls | – |

## Notes

- A brand without an app has no app icons; a brand without a stacked logo has none. Required is
  only what every brand needs.
- The link preview is recommended, not required: without it, platforms show a text card and
  nothing breaks, while a missing favicon or touch icon leaves a blank or broken icon.
- Sizes (favicons, app icons, link previews) live in versioned platform profiles of the tooling
  ([`profiles/`](../profiles/), validated by
  [`profile.schema.json`](../schemas/v1/profile.schema.json)), not in this specification, because
  platforms change them almost every year. A brand names its profile and its sources in the
  [identity file](identity.md#web-sources).
- Tone of voice, writing style and campaigns are documentation, not assets; a brand repository MAY
  link to them.
