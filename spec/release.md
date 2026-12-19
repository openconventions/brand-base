# Release

A brand release follows the [release contract][releases] of the handbook base. Its `dist/` has
this layout; a folder exists only if it has content.

[releases]: https://github.com/openconventions/handbook-base/blob/main/spec/releases.md

```text
dist/
├── logo/svg/  logo/png/  logo/pdf/
├── favicon/        favicon.ico, favicon.svg, favicon-<size>.png
├── app/<platform>/ web: icon.svg, icon-<size>.png, icon-maskable-<size>.png,
│                   icon-monochrome-<size>.png, apple-touch-icon.png, site.webmanifest
├── social/         <slug>-avatar*, <slug>-og-<width>.png
├── fonts/          fonts.css, woff2/, ttf/ with licence texts
├── office/         <name>.<lang>.<ext>
├── tokens/         tokens.json, brand.css, contrast.json
├── manifest.json
├── SHA256SUMS
└── RIGHTS.md        who holds the rights, what consumers may do, licences of fonts
```

## Manifest

`dist/manifest.json` MUST validate against
[`manifest.schema.json`](../schemas/v1/manifest.schema.json): the release manifest of the handbook
base plus

- `brand`: slug, name and `cssPrefix` of the brand, so a child brand can check its parent.
- `usage`: the recommended file per purpose: `favicon`, `appIcon`, `maskable`, `onLight`,
  `onDark`, `avatar`, `openGraph`, `print`. `onLight` and `onDark` are the SVG of the first asset
  on that surface, preferring kind `logo` and treatment `color`; `print` is the PDF of `onLight`;
  the others are set by the platform profile.
- `assets`: one entry per logo artwork, keyed by its name without slug and extension, with its SVG,
  PNG widths, PDF, aspect ratio, minimum width and surface.
- `fonts` (if any): the font entries of the identity file.
- `alt` (if any): alternative text per image file, for example of the link preview.

<!-- validate: manifest.schema.json -->
```json
{
  "name": "example-co/brand",
  "version": "1.0.0",
  "standard": { "name": "openconventions/brand-base", "version": "0.1.0" },
  "executable": [],
  "brand": { "slug": "example", "name": "Example Co", "cssPrefix": "ex" },
  "files": {
    "logo/svg/example-logo-horizontal-color-on-light.svg": { "sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bytes": 2048 },
    "logo/png/example-logo-horizontal-color-on-light-640.png": {
      "sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", "bytes": 9120, "width": 640, "height": 160
    }
  },
  "usage": { "onLight": "logo/svg/example-logo-horizontal-color-on-light.svg" },
  "assets": {
    "logo-horizontal-color-on-light": {
      "svg": "logo/svg/example-logo-horizontal-color-on-light.svg",
      "png": { "640": "logo/png/example-logo-horizontal-color-on-light-640.png" },
      "aspect": 4,
      "minWidth": 96,
      "surface": "light"
    }
  }
}
```

Consumers SHOULD take the whole `dist/` and find files through `usage` and `assets`, so a renamed
file never breaks them silently.

## Build

- A release MUST be reproducible: building the same tag twice with the pinned toolchain gives
  byte-identical files. PDFs carry the fixed date 1980-01-01, the date of the release archive,
  whatever `SOURCE_DATE_EPOCH` the environment sets, so a CI that sets it to the commit date
  still matches `dist/`.
- The release archive, if any, MUST contain exactly the files of `dist/`.
- Every SVG in `dist/` MUST contain no scripts, no event attributes, no external references and
  no editor metadata, MUST carry `<title>` and `role="img"`, and MUST stay safe when a page inlines
  it as HTML. Tooling MAY re-serialise a source to get there, so a shipped SVG need not match its
  source byte for byte. A `<style>` element of an inlined SVG applies to the whole page: logos that
  use class rules SHOULD give their classes a prefix of the brand (`.<cssPrefix>-…`), and pages
  that show several logos inline or need full isolation use `<img>`.
- The sources of a brand come from its owner. The check and the canonical serialisation keep a
  careless export or a copied snippet from shipping scripts or external references; they are a
  safeguard, not a sandbox for SVGs from strangers, which a page shows through `<img>`.
- The reference tooling fails the check on anything dangerous in a source, then writes every SVG
  it ships as a canonical serialisation of the checked tree and renders PNG and PDF from that
  serialisation. It holds only the SVG
  elements and attributes the check allows, SVG elements unprefixed in the default namespace,
  `xlink:` declared only where used, all text escaped, attributes in a fixed order; no comments,
  CDATA sections, processing instructions, DOCTYPE or `<metadata>`. Elements and attributes of
  other namespaces, such as an editor's, are dropped. The check allows only what a logo needs:
  - UTF-8 only; no DOCTYPE or ENTITY declarations, no processing instructions (such as
    `xml-stylesheet`) and no `<` or `>` in comments or CDATA sections;
  - only SVG elements a logo uses: no `<script>` or `<foreignObject>`, no XHTML or MathML
    element, no default namespace other than SVG, SVG elements without a prefix; `<title>`,
    `<desc>` and `<style>` hold only text; tag names compare as written, so `<SCRIPT>` fails too;
  - references in `href`, `src`, `srcset`, `srcdoc`, `data`, `action`, `ping` and `xml:base` only
    as `#fragment` or as `data:` URI of a raster image (`image/png`, `jpeg`, `gif`, `webp`,
    `avif`) or a font (`font/*`); in CSS, read as raw text including comments and strings,
    `url()` only with such a `data:` URI or as `url(#id)` in `fill`, `stroke`, `clip-path`,
    `mask`, `filter` and `marker*` (elsewhere a page's `<base href>` turns it into a request),
    `<image>` only with a `data:` image, and no `@import`, `image()`,
    `image-set()`, `cross-fade()` or `src()`; no animation of a reference attribute; no
    backslash escapes in CSS; at most 100 levels of nesting.
- Logo sources MUST NOT contain `<text>`: the font that renders it differs from host to host, so
  text is converted to paths.

## Tooling

The reference tooling is `tools/brand.py` of this repository, vendored from its release:

```sh
python3 tools/brand.py check <brand root>
python3 tools/brand.py build <brand root> --out dist
python3 tools/brand.py build <brand root> --out dist --check   # dist/ is up to date
```

The release of brand-base itself (`openconventions/brand-base`) contains `tools/brand.py`,
`tools/oc_release.py` (the release library of the handbook base), `schemas/` and `profiles/`.
`schemas/handbook-base/v1/manifest.schema.json` is the handbook base's manifest schema with its
`$id` unchanged, so a brand manifest validates offline from the release; `build` validates the
manifest it writes.
