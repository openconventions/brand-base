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
├── icons/  patterns/  images/  office/  x-<kind>/
│                   collections, under the names of their sources
├── tokens/         tokens.json, brand.css, contrast.json
├── LICENSES/       <licence>.txt of the brand and of every shipped font
├── REUSE.toml      copyright and licence of every file (REUSE 3.3)
├── manifest.json
├── SHA256SUMS
└── RIGHTS.md        who holds the rights, what consumers may do, licences of fonts
```

A separate brand releases its `dist/`; an embedded brand is built into `dist/brand/` of its
product, next to `dist/design-system/` of the product's design system, and both take their version
from `design/VERSION` ([brand architecture](architecture.md#where-a-brand-lives)).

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
[`manifest.schema.json`](../schemas/v1/manifest.schema.json): the release manifest of the handbook
base plus

- `brand`: slug, name and `cssPrefix` of the brand, so a child brand can check its parent.
- `licence` and `copyright`: those of the identity file, so a consumer that copies files of the
  release, such as a design system with the shipped fonts, can annotate them in its own
  `REUSE.toml`.
- `usage`: the recommended file per purpose: `favicon`, `appIcon`, `maskable`, `onLight`,
  `onDark`, `avatar`, `openGraph`, `print`, and own purposes `x-<name>` of an
  [own platform profile](identity.md#own-platform-profiles). `onLight` and `onDark` are the SVG of
  the first asset on that surface, preferring kind `logo` and treatment `color`; `print` is the PDF
  of `onLight`; the others are set by the platform profiles.
- `assets`: one entry per logo artwork, keyed by its name without slug and extension, with its SVG,
  PNG widths, PDF, aspect ratio, minimum width and surface, and its own `licence` and `copyright`
  if it has them.
- `fonts` (if any): the font entries of the identity file, each shipped font with its
  `copyright`.
- `collections` (if any): per kind the list of its `files` in `<kind>/`, and its own `licence` and
  `copyright` if it has them.
- `alt` (if any): alternative text per image file, for example of the link preview.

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

### Collection files

Files of [collections](assets.md#collections) other than SVG ship unchanged. The check compares
their magic number and the structure of a container with their type; it does not prove that a file
is valid, and like the SVG check it is a safeguard for the owner's own files, not a sandbox. It
refuses:

- in every ZIP container: entries with `..`, an absolute path or a drive letter, and an entry
  name twice (in any case);
- in OOXML files (`docx`, `dotx`, `xlsx`, `xltx`, `pptx`, `potx`): a missing
  `[Content_Types].xml`, a content type or entry for a VBA project, a macro-enabled part, a macro
  sheet or ActiveX, binaries in `embeddings/`, and `TargetMode="External"` in any `*.rels` (a
  remote template or a linked image);
- in OpenDocument files (`odt`, `ott`, `ods`, `ots`, `odp`, `otp`): a first entry other than
  `mimetype`, the folders `Basic/`, `Scripts/` and `Dialogs/`, `script:event-listener`, and an `xlink:href`
  with a scheme (`http:`, `https:`, `file:`, `vnd.sun.star.script:` and every other) in any XML
  entry;
- in PDF files: the names `/JavaScript`, `/JS`, `/Launch`, `/OpenAction`, `/AA`, `/EmbeddedFile`
  and `/SubmitForm`, also written with `#xx` escapes. Links (`/URI`) are allowed, since a brand
  PDF may link to its website. Compressed object streams are not inspected, so a PDF SHOULD come
  from an export without scripts, actions or attachments.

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
file, tokens (`--dark` adds a dark context), placeholder SVGs of the required variants and a
favicon, `VERSION` (`design/VERSION` with `--embedded`), a `RIGHTS.md` stub, the licence text, a
`REUSE.toml` and a README naming the placeholders; it never overwrites a file and refuses a
non-empty folder unless `--force` adds the missing files. A text of a
`LicenseRef-…` licence, or of an SPDX licence that brand-base does not carry, is a placeholder too.

With `--json`, every command prints the findings format of Open Conventions (`level` `error`,
`warning` or `note`, `where`, `message`, `hint`); exit code 0 means no error, 1 errors, 2 a usage
error or a tool that could not run. Every error an adopter can fix has a hint. The output follows
`findings.schema.json` of the handbook base, which the release ships as
`schemas/handbook-base/v1/findings.schema.json`.

Run from a vendored release, `check` first verifies that release against its manifest and refuses
to check anything with a changed copy of brand-base.

The release of brand-base itself (`openconventions/brand-base`) contains `tools/brand.py`,
`tools/oc_release.py` (the release library of the handbook base), `schemas/`, `profiles/`, the
licence text `LICENSES/Apache-2.0.txt` and a `REUSE.toml`.
`schemas/handbook-base/v1/manifest.schema.json` and `findings.schema.json` are the handbook base's
schemas with their `$id` unchanged, so a brand manifest and the `--json` output validate offline
from the release; `build` validates the
manifest it writes.
