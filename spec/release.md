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

- `LICENSES/<licence>.txt` is the text of the licence the identity file names, copied from the brand
  root's `LICENSES/`, plus the text of the licence of every shipped font: the general one from the
  brand root's `LICENSES/` where it is there, else the font's own. The texts with the notices of the
  single fonts are in `fonts/`. No text is empty. The text of an own licence `LicenseRef-…` travels
  into `LICENSES/` of every repository that vendors the release, so it SHOULD stand on its own: name
  the holder of the rights and the terms in full, and refer to no path such as "`RIGHTS.md` at its
  root", which is not there in a consumer;
- `REUSE.toml` gives every file the brand's `copyright` and `licence`, then every file made from a
  work with [rights of its own](#rights-of-a-work) and each shipped font with its licence text their
  own copyright and licence; the last matching entry wins. The entries keep REUSE's default
  precedence `closest`, so a consuming repository's own `REUSE.toml` does not add its rights to the
  files of a vendored release.

The release stays the authority for its rights because no shipped file states rights of its own
that REUSE would read: the canonical serialisation removes SPDX tags (such as
`SPDX-License-Identifier` and `SPDX-FileCopyrightText`) and REUSE's `REUSE-Ignore…` markers from
the text and attributes of every SVG, and the check refuses what it cannot remove: a copyright
notice (the word `Copyright` or the copyright sign before a holder) in an SVG, and a tag or notice
in `tokens.json`, in the strings of the identity file (so a `copyright` line names only the holder,
`2026 Example Co`), and in a collection file that REUSE reads as text, such as a PDF, outside its
compressed streams.
`RIGHTS.md` and the licence texts of fonts may carry notices, which is what they are for, but no
tags.

`RIGHTS.md` stays the summary for people: who holds the rights, what consumers may do, whom to ask.
REUSE looks for licence texts only in the `LICENSES/` folder at the root of a repository, so a
repository that vendors a release keeps a copy of the release's licence texts there.

### Rights of a work

Rights belong to a work, not to one use of it. What the identity file says about the `licence` or
`copyright` of a source holds for every file made from that source: the logo files, the platform
files such as an app icon or a banner, and its copy in a collection. `REUSE.toml` and the manifest
MUST name them for each of these files. They come, in this order, from

1. the entry of the source in `assets[]` or in `rights` of the [identity file](identity.md#fields);
2. the innermost collection whose folder holds the source;
3. the release of the vendored parent, for a file of the parent;
4. the brand.

Two entries that name different rights for one source are an error, and so is an entry of `rights`
whose path is no source of the release.

A release has one text per licence name. A child brand that uses files of its parent under own terms
`LicenseRef-…` therefore MUST NOT have another text of the same name; for a listed licence, whose
texts differ in form only, a tool SHOULD warn.

### A part of the release

A consumer that uses only some files vendors them together with `manifest.json` and verifies them
as that selection. A public repository that shows a few files of a private brand, such as two
logos in an organisation's profile, MAY vendor them without `manifest.json`, which would publish
the list of every file of the release; it then pins the copy only by its lock file (such as
`vendir.lock.yml`), annotates the files with the brand's licence in its own `REUSE.toml` and keeps
the brand's licence text in its `LICENSES/`. Such a copy finds no file through `usage`, so a
renamed file in a major version of the brand needs a change by hand there.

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
  `onLight`; the others are set by the platform profiles. A brand without an asset on the surface
  `dark` has no `onDark`: a consumer falls back to `onLight`, or to an entry of `assets` whose
  surface fits.
- `assets`: one entry per logo artwork, keyed by its name without slug and extension, with its SVG,
  PNG widths, PDF, aspect ratio, surface, its minimum width in px if the brand gives one, and its own
  `licence` and `copyright` if it has them.
- `fonts` (if any): the font entries of the identity file, each shipped font with its
  `copyright`.
- `collections` (if any): per collection kind the list of its `files` in `<kind>/`, and its own
  `licence` and `copyright` if it has them.
- `alt` (if any): alternative text per image file, for example of the link preview.
- `rights` (if any): `licence` and `copyright` per file made from a work with [rights of its
  own](#rights-of-a-work), for files without an entry of their own above: platform files, and single
  files of a collection whose rights differ from it; the entry then comes before the collection's. A
  file that is not listed has the rights of its entry in `assets`, `collections` or `fonts`, else
  those of the release.
- `renderer`: the versions of the renderer that wrote the PNG and PDF files, such as
  `{"rsvg-convert": "2.63.4", "cairo": "1.18.6"}`.
- `roles`: per context the brand roles in the order of `tokens/brand.css`: the five,
  `focus-on-brand` if the brand has it, and own roles `x-<name>` ([colours](colour.md#in-the-release)).

A consumer ignores the fields it does not know ([releases][releases]), although the schema closes
some objects: only the tool that writes the manifest holds itself to that.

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
- **Colour scheme.** `tokens/brand.css` sets the light context on `:root` and
  `[data-theme="light"]` and the dark one on `[data-theme="dark"]` and under
  `prefers-color-scheme: dark` unless the page chose `light`. A page that lets people choose the
  scheme SHOULD set `data-theme` on the element it switches. A page that switches with a class,
  such as `.dark` on `<html>`, sets the attribute next to it, otherwise a page chosen light under a
  dark system setting shows the dark roles:

  ```js
  const scheme = dark ? "dark" : "light";
  document.documentElement.classList.toggle("dark", dark);
  document.documentElement.dataset.theme = scheme;
  ```

  A page with only a light design sets `data-theme="light"` on `<html>`, or a dark system setting gives
  it the dark roles. The CSS property `color-scheme` switches no role: a print style that sets only
  `color-scheme: light` prints the light text of the dark scheme on white paper, so such a page sets
  `data-theme="light"` while it prints (`beforeprint`, `afterprint`).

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
version after an earlier release. `build` fails if the version in `VERSION` has no section; `check`
warns.

[releases-changelog]: ../external/common/spec/releases.md#changelog

## Build

- A release SHOULD be reproducible: building the same tag again with the pinned tools gives the same
  files. The bytes of PNG and PDF files depend on the renderer, so the manifest
  records its versions under `renderer`.
- A build MUST take no source through a symbolic link, also not to a file inside the brand: whoever
  builds would publish what the link points to, such as an untracked `.env`, and nobody sees it in
  the sources. This covers every file named here: the identity file, tokens, SVGs, fonts,
  collections, `RIGHTS.md`, licence texts, `VERSION`, `CHANGELOG.md`, own platform profiles and the
  vendored parent.
- The release archive, if any, MUST contain exactly the files of `dist/`.
- Every SVG in `dist/` MUST contain no scripts, no event attributes, no external references and no
  editor metadata, and MUST stay safe when a page inlines it as HTML. Logos and platform files MUST
  carry `<title>` and `role="img"`; the reference tool adds the brand's name as the title of a logo
  or platform file whose source has none, and `role="img"` to every SVG with a title, and `check`
  warns about such a source. An SVG of a collection SHOULD carry its own `<title>`, unless a page
  shows it as decoration; without one it ships without `role="img"`. Tooling MAY re-serialise a
  source to get there, so a shipped SVG need not match its source byte for byte. A `<style>` element
  of an inlined SVG applies to the whole page: logos that use class rules SHOULD give their classes
  a prefix of the brand (`.<cssPrefix>-…`), and pages that show several logos inline or need full
  isolation use `<img>`.
- The sources of a brand come from its owner. The check and the canonical serialisation keep a
  careless export or a copied snippet from shipping scripts or external references; they are a
  safeguard, not a sandbox for SVGs from strangers, which a page shows through `<img>`.
- The check fails on anything dangerous in a source; elements and attributes of other namespaces,
  such as an editor's, are not shipped. The reference tool ships every SVG as a
  [canonical serialisation](../docs/reference-tool.md#svg-files) of the checked tree. A tool that changes
  an SVG after the check MUST check the result too. The check allows only what a logo needs:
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
  - a `[Content_Types].xml` that is missing or does not parse, a content type or entry for a VBA
    project, a macro-enabled part, a macro sheet or ActiveX, and binaries in `embeddings/`;
  - a `*.rels` that does not parse; a `TargetMode` attribute in a namespace or spelt in another
    case (only the un-namespaced `TargetMode` is read); and `TargetMode="External"` (in any case,
    with spaces) except on a `Relationship` of the hyperlink type whose `Target` starts with
    `https:` or `mailto:`, so an external template, image, OLE object or any other target is
    refused;
  - in every part that is XML by its name (`.xml`, `.vml`) or its declared content type (`…/xml`,
    `…+xml` except an SVG image, a VML drawing), which must parse, and in every other part that
    parses as XML: an external hyperlink of the part referenced by anything but the elements a
    reader clicks (`w:hyperlink`, `a:hlinkClick`, `a:hlinkHover`, `a:hlinkMouseOver` and a sheet's
    `hyperlink`, by `r:id`), such as `r:embed` or `r:link` of an image, `w:attachedTemplate` or a
    VML `o:relid`; the Word fields `INCLUDEPICTURE`, `INCLUDETEXT`, `IMPORT`, `LINK`, `DDE`,
    `DDEAUTO`, `DATABASE` and `RD` in `w:instrText` (also split over runs, nested or in lower case)
    and in `w:fldSimple`'s `w:instr`; a workbook's `ddeLink` or `oleLink` and its data connections
    (`dbPr`, `webPr`, `textPr`, `olapPr`); the data source of a mail merge (`w:connectString`), an
    imported part (`w:altChunk`) and an Office add-in (`webextension`); and a VML `src` or `href`
    that leaves the file (as below), except an un-namespaced `href` of a shape to `https:` or
    `mailto:`;
- in OpenDocument files (`odt`, `ott`, `ods`, `ots`, `odp`, `otp`): a first entry other than
  `mimetype`, the folders `Basic/`, `Scripts/` and `Dialogs/`, an `event-listener` of the script
  namespace, whatever its prefix, a DDE link (`office:dde-source`, `text:dde-connection-decl`), an
  XML entry that is not empty and does not parse, an `xml:base` that leaves the file, and an
  `xlink:href` (on any element, such as an image, an object, a section source or a template) that
  has a scheme or leaves the file, except on a hyperlink (`<text:a>`, `<draw:a>`) to `https:` or
  `mailto:`;
- in PDF files: nothing but a wrong magic number. Their objects are often compressed, so a search
  for scripts, actions or attachments would miss many of them; a PDF SHOULD come from an export
  without any.

A reference leaves the file when, after percent-decoding, it has a scheme or a drive letter, starts
with `/` or `\`, contains `//` or `\`, or climbs out of the container with `..`; a `#fragment` and
a path inside the container, such as `Pictures/a.png`, stay.

Ordinary hyperlinks in office files are followed only when a reader clicks them, so a letterhead or
a slide master may link to the website or a mail address. Everything that an office application
loads by itself on opening or updating, such as an attached template, a linked image, an OLE object,
a field that includes a file, a data connection or a DDE link, stays refused, whatever its target.
Not inspected are formulas in cells, such as a DDE formula `=cmd|…`, which the application asks
about before it runs.

## Tooling

A tool for brands offers the commands of the [tooling contract][tooling] of common: `init` writes
a brand that checks and builds at once, `check` runs every check of this specification, and
`build` runs them and writes the release. Run from a vendored release, it first verifies that
release against its manifest and refuses to check anything with a changed copy of brand-base.

The reference tool is `tools/brand.py` of this repository, vendored from its release; its
command lines, options and behaviour are in [its documentation](../docs/reference-tool.md).

[tooling]: ../external/common/spec/tooling.md
