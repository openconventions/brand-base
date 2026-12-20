# Release

A brand release follows the [release contract][releases] of common. Its `dist/` has
this layout; a folder exists only if it has content.

[releases]: ../external/common/spec/releases.md

```text
dist/
├── logo/svg/  logo/png/  logo/pdf/
├── favicon/        favicon.ico, favicon.svg, favicon-<size>.png
├── app/<platform>/ web: icon.svg, icon-<size>.png, icon-maskable-<size>.png,
│                   icon-monochrome-<size>.png, apple-touch-icon.png, site.webmanifest
├── social/         <slug>-avatar*, <slug>-og-<width>.png
├── fonts/          fonts.css, woff2/, ttf/ with licence texts
├── icons/  patterns/  images/  office/  x-<kind>/
│                   collections, under the names of their sources
├── tokens/         tokens.json, brand.css, contrast.json
├── preview/        index.html, a page of the release for people
├── LICENSES/       <licence>.txt of the brand and of every shipped font
├── REUSE.toml      copyright and licence of every file (REUSE 3.3)
├── manifest.json
├── SHA256SUMS
└── RIGHTS.md        who holds the rights, what consumers may do, licences of fonts
```

A separate brand releases its `dist/`; an embedded brand is built into `dist/brand/` of its
product, next to `dist/design-system/` of the product's design system, and both take their version
from `design/VERSION` ([placement](architecture.md#placement)).

## Licences

Licences travel with the release, so a vendored release is REUSE-compliant on its own:

- `LICENSES/<licence>.txt` is the text of the licence the identity file names, copied from the
  brand root's `LICENSES/`, plus the licence text of every shipped font;
- `REUSE.toml` gives every file the brand's `copyright` and `licence`, then the files of each
  asset and collection with rights of their own and each shipped font with its licence text their
  own copyright and licence; the last matching entry wins. The entries keep REUSE's default
  precedence `closest`, so a consuming repository's own `REUSE.toml` does not add its rights to the
  files of a vendored release.

The release stays the authority for its rights because no shipped file states rights of its own
that REUSE would read: the canonical serialisation removes SPDX tags (such as
`SPDX-License-Identifier` and `SPDX-FileCopyrightText`) and REUSE's `REUSE-Ignore…` markers from
the text and attributes of every SVG, and the check refuses what it cannot remove: a copyright
notice (the word `Copyright` or the copyright sign before a holder) in an SVG, and a tag or notice
in `tokens.json`, in the strings of the identity file (so a `copyright` line names only the holder,
`2026 Example Co`), and in a collection file that REUSE reads as text, such as a PDF without binary
data at its start.
`RIGHTS.md` and the licence texts of fonts may carry notices, which is what they are for, but no
tags. The build checks every file it wrote once more.

`RIGHTS.md` stays the summary for people: who holds the rights, what consumers may do, whom to ask.
REUSE looks for licence texts only in the `LICENSES/` folder at the root of a repository, so a
repository that vendors a release keeps a copy of the release's licence texts there.

## Manifest

`dist/manifest.json` MUST validate against
[`manifest.schema.json`](../schemas/v1/manifest.schema.json): the release manifest of common
plus

- `brand`: slug, name and `cssPrefix` of the brand, so a child brand can check its parent.
- `licence` and `copyright`: those of the identity file, so a consumer that copies files of the
  release, such as a design system with the shipped fonts, can annotate them in its own
  `REUSE.toml`.
- `usage`: the recommended file per purpose: `favicon`, `appIcon`, `maskable`, `onLight`, `onDark`,
  `avatar`, `openGraph`, `print`, and own purposes `x-<name>` of an [own platform
  profile](identity.md#own-platform-profiles). `onLight` and `onDark` are the SVG of the first asset
  on that surface, preferring the asset kind `logo` and the treatment `color`; `print` is the PDF of
  `onLight`; the others are set by the platform profiles.
- `assets`: one entry per logo artwork, keyed by its name without slug and extension, with its SVG,
  PNG widths, PDF, aspect ratio, minimum width and surface, and its own `licence` and `copyright`
  if it has them.
- `fonts` (if any): the font entries of the identity file, each shipped font with its
  `copyright`.
- `collections` (if any): per collection kind the list of its `files` in `<kind>/`, and its own
  `licence` and `copyright` if it has them.
- `alt` (if any): alternative text per image file, for example of the link preview.
- `renderer`: the versions of the renderer that wrote the PNG and PDF files, such as
  `{"rsvg-convert": "2.63.4", "cairo": "1.18.6"}`.
- `roles`: per context the brand roles in the order of `tokens/brand.css`: the five,
  `focus-on-brand` if the brand has it, and own roles `x-<name>` ([colours](colour.md#in-the-release)).

The objects `brand`, `usage`, the entries of `assets` and the entries of `collections` are closed:
a consumer such as design-system-base validates a brand release against the schema of the
brand-base version it supports, so a new field in one of them is a breaking change for consumers
and needs the next minor version before 1.0 (the next major version after it), whatever it would
count as for the release itself.

<!-- validate: manifest.schema.json -->
```json
{
  "name": "example-co/brand",
  "version": "1.0.0",
  "standard": { "name": "openconventions/brand-base", "version": "0.1.0" },
  "executable": [],
  "brand": { "slug": "example", "name": "Example Co", "cssPrefix": "ex" },
  "licence": "LicenseRef-Example-Co-Brand",
  "copyright": "2026 Example Co",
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

## Preview

`preview/index.html` shows the release to people, such as a designer or a reviewer who checks it
before a tag: every logo on its surface, the palette, the roles of each context with their custom
properties, every contrast pair with its ratio, minimum and result, the files per purpose, the
fonts and the collections. It is a static page that loads only files of the release by relative
paths (no script, nothing from outside) and escapes every value it shows, so it opens from the
folder or wherever the release is served. It is no interface for tools, which read the manifest.

## On the web

The release carries what belongs to the brand; a product adds what belongs to the product.

- **Web app manifest.** `app/web/site.webmanifest` holds `name`, `short_name`, `icons`,
  `theme_color` and `background_color`. A product SHOULD add `id`, `start_url` and `display`,
  which depend on the product, when it copies the file into its site, and keep the icons next to
  it (their `src` is relative to the manifest), for example:

  ```sh
  mkdir -p public/app && cp -R external/brand/app/web public/app/
  jq '. + {id: "/", start_url: "/", display: "standalone"}' external/brand/app/web/site.webmanifest \
    > public/app/web/site.webmanifest
  ```

  and links it with `<link rel="manifest" href="/app/web/site.webmanifest">`.
- **Link preview.** `usage.openGraph` names the image, `files` its width and height, and `alt` its
  alternative text. A page SHOULD give all four, with the image as an absolute URL:

  ```html
  <meta property="og:image" content="https://example.com/brand/social/example-og-1200.png">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta property="og:image:alt" content="The Example Co logo">
  ```

## Changelog

A brand release has a `CHANGELOG.md` next to its version source (`design/CHANGELOG.md` for an
embedded brand) that follows the [changelog rules][releases-changelog] of common: a
section per version such as `## [1.2.0] - 2026-05-01`, and a section Migration for every major
version. `build` fails if the version in `VERSION` has no section; `check` warns.

[releases-changelog]: ../external/common/spec/releases.md#changelog

## Build

- A release MUST be reproducible: building the same tag twice with the pinned toolchain gives
  byte-identical files. The bytes of PNG and PDF files depend on the renderer, so the manifest
  records its versions under `renderer`, and `build --check` names a different version as the
  cause of a difference. PDFs carry the fixed date 1980-01-01, the date of the release archive,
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

### Collection files

Files of [collections](assets.md#collections) other than SVG ship unchanged. The check compares
their magic number and the structure of a container with their type; it does not prove that a file
is valid, and like the SVG check it is a safeguard for the owner's own files, not a sandbox. It
refuses:

- in every ZIP container: entries with `..`, an absolute path or a drive letter, and an entry
  name twice (in any case);
- in OOXML files (`docx`, `dotx`, `xlsx`, `xltx`, `pptx`, `potx`):
  - a missing `[Content_Types].xml`, a content type or entry for a VBA project, a macro-enabled
    part, a macro sheet or ActiveX, and binaries in `embeddings/`;
  - a `*.rels` that does not parse; a `TargetMode` attribute in a namespace or spelt in another
    case (only the un-namespaced `TargetMode` is read); and `TargetMode="External"` (in any case,
    with spaces) except on a `Relationship` of the hyperlink type whose `Target` starts with
    `https:` or `mailto:`, so an external template, image, OLE object or any other target is
    refused;
  - in every `.xml` and `.vml` part, which must parse: an external hyperlink of the part referenced
    by anything but the elements a reader clicks (`w:hyperlink`, `a:hlinkClick`, `a:hlinkHover`,
    `a:hlinkMouseOver` and a sheet's `hyperlink`, by `r:id`), such as `r:embed` or `r:link` of an
    image, `w:attachedTemplate` or a VML `o:relid`; the Word fields `INCLUDEPICTURE`,
    `INCLUDETEXT`, `IMPORT`, `LINK`, `DDE` and `DDEAUTO` in `w:instrText` (also split over runs,
    nested or in lower case) and in `w:fldSimple`'s `w:instr`; a workbook's `ddeLink` or
    `oleLink`; and a VML `src` or `href` that leaves the file (as below), except an un-namespaced
    `href` of a shape to `https:` or `mailto:`;
- in OpenDocument files (`odt`, `ott`, `ods`, `ots`, `odp`, `otp`): a first entry other than
  `mimetype`, the folders `Basic/`, `Scripts/` and `Dialogs/`, `script:event-listener`, an XML
  entry that does not parse, an `xml:base` that leaves the file, and an `xlink:href` (on any
  element, such as an image, an object, a section source or a template) that has a scheme or leaves
  the file, except on a hyperlink (`<text:a>`, `<draw:a>`) to `https:` or `mailto:`;
- in PDF files: the names `/JavaScript`, `/JS`, `/Launch`, `/OpenAction`, `/AA`, `/EmbeddedFile`
  and `/SubmitForm`, also written with `#xx` escapes. Links (`/URI`) are allowed, since a brand
  PDF may link to its website. Compressed object streams are not inspected, so a PDF SHOULD come
  from an export without scripts, actions or attachments.

A reference leaves the file when, after percent-decoding, it has a scheme or a drive letter, starts
with `/` or `\`, contains `//` or `\`, or climbs out of the container with `..`; a `#fragment` and
a path inside the container, such as `Pictures/a.png`, stay.

Ordinary hyperlinks in office files, like `/URI` in a PDF, are followed only when a reader clicks
them, so a letterhead or a slide master may link to the website or a mail address. Everything that
an office application loads by itself on opening or updating, such as an attached template, a
linked image, an OLE object, a field that includes a file or a DDE link, stays refused, whatever its
target. Not inspected are formulas in cells, such as a DDE formula `=cmd|…`, which the application
asks about before it runs.

## Tooling

The reference tooling is `tools/brand.py` of this repository, vendored from its release:

```sh
python3 tools/brand.py init <brand root> --licence <id> --copyright "<holder line>"
python3 tools/brand.py check <brand root> --json    # findings as one JSON object
python3 tools/brand.py build <brand root>           # into dist/, or dist/brand/ when embedded
python3 tools/brand.py build <brand root> --check   # the release is up to date
python3 tools/brand.py build <brand root> --out <folder>
```

`init` makes no licence choice: `--licence` and `--copyright` are required. It writes the identity
file (`--release` names the release, `--layout stacked` or `none` gives a primary logo that is no
horizontal logo, such as a crest), tokens (`--dark` adds a dark context), placeholder SVGs of the
required variants and a favicon, `VERSION` and `CHANGELOG.md` (in `design/` with `--embedded`), a
`RIGHTS.md` stub, the licence text, a `REUSE.toml` for the files it writes, a `.gitattributes`
with LF line endings, an `AGENTS.md` with a section Commands and a README naming the placeholders.
It never overwrites a file and refuses a non-empty folder unless `--force` adds the missing files;
to an `AGENTS.md` that does not name `brand.py` yet it adds the brand's commands, at the end of its
section Commands or as a new one. A text of a `LicenseRef-…` licence, or of an SPDX licence that
brand-base does not carry, is a placeholder too. Every text file it writes is UTF-8 with LF line
endings, on every platform.

Findings, `--json` and exit codes follow the [tooling contract][tooling] of common;
`where` is relative to the brand root where possible, and hints point into the vendored release,
such as `external/brand-base/spec/assets.md`. The release ships the schema of the findings as
`schemas/common/v1/findings.schema.json`.

[tooling]: ../external/common/spec/tooling.md

Run from a vendored release, `check` first verifies that release against its manifest and refuses
to check anything with a changed copy of brand-base.

The release of brand-base itself (`openconventions/brand-base`) contains `tools/brand.py`,
`tools/oc_release.py` (the release library of common), `schemas/`, `profiles/`, its
documentation (`VERSION`, `CHANGELOG.md` and `spec/`), the licence texts `LICENSES/Apache-2.0.txt`
(code) and `LICENSES/CC-BY-4.0.txt` (documentation) and a `REUSE.toml`.
`schemas/common/v1/manifest.schema.json` and `findings.schema.json` are the schemas of common
with their `$id` unchanged, so a brand manifest and the `--json` output validate offline from the
release; `build` validates the manifest it writes.
