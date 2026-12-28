# 🧰 The reference tool: brand.py

`tools/brand.py` is the reference tool of the brand specification, shipped in every release of
brand-base. This document describes how it behaves. What a brand, its release and a conforming
tool must do is in the [specification](../spec/README.md); another implementation may differ
wherever this document goes beyond it.

It needs Python 3.11 or later with `jsonschema` 4.18 or later, and `rsvg-convert` of librsvg for
PNG and PDF files; without them it names the packages to install. Findings, `--json` and the exit
codes follow the [tooling contract](../external/common/spec/tooling.md) of common.

## 💻 Command lines

```sh
python3 tools/brand.py init <brand root> --licence <id> --copyright "<holder line>"
python3 tools/brand.py check <brand root> --json    # findings as one JSON object
python3 tools/brand.py build <brand root>           # into dist/, or dist/brand/ when embedded
python3 tools/brand.py build <brand root> --check   # the release is up to date
python3 tools/brand.py build <brand root> --out <folder>
```

- `where` is relative to the brand root where possible, and hints point into the vendored
  release, such as `external/brand-base/spec/assets.md`.
- A file it cannot read, a full disk or a fault of its own is a finding too, with exit code 2; for a
  fault the traceback goes to stderr.
- `brand.py` tells the [placement](../spec/architecture.md#placement) by where the identity file
  is.

## 🚀 init

`init` makes no licence choice: `--licence` and `--copyright` are required. It writes the identity
file (`--release` names the release, `--layout stacked` or `none` gives a primary logo that is no
horizontal logo, such as a crest), tokens (`--dark` adds a dark context), placeholder SVGs of the
logo and the symbol in colour and a favicon, `VERSION` and `CHANGELOG.md` (in `design/` with
`--embedded`), a `RIGHTS.md` stub, the licence text, a `REUSE.toml` for the files it writes, a
`.gitattributes` with LF line endings that leaves releases and licence texts as they are, an
`AGENTS.md` with a section Commands, a README naming the placeholders and, for a separate brand,
`scripts/release`, which [makes a release](#-scriptsrelease).

- It never overwrites a file and refuses a folder with files other than `external/`, `vendir.yml`,
  `vendir.lock.yml` and `.git`, unless `--force` adds the missing ones; to an `AGENTS.md` that does
  not name `brand.py` yet it adds the brand's commands, at the end of its section Commands or as a
  new one.
- It writes nothing through a symbolic link and nothing at all where a file is in the way of a
  folder it needs.
- A text of a `LicenseRef-…` licence, or of an SPDX licence that brand-base does not carry, is a
  placeholder too; the placeholder of own terms says that the text travels into every consumer's
  `LICENSES/` and so names the holder and the terms in full.
- Every text file it writes is UTF-8 with LF line endings, on every platform.

## 📦 build

- A logo or platform file whose source has no `<title>` with text gets the brand's `name` as its
  title, as the first child of `<svg>`, and every SVG with a title gets `role="img"`. A collection
  SVG without a title keeps what its source has.
- The new release is written next to the old one and takes its place at the end, so a build that
  breaks off leaves the old one. `build` refuses a `dist/` that a symbolic link in the brand leads
  elsewhere, and `build --check` reports every link in the release.
- An artwork that `rsvg-convert` refuses, for example because an extreme aspect ratio gives an image
  that is too large, is an error that names the source; `check` does not render and cannot see it.
- The build checks every file it wrote once more for tags and notices of rights
  ([licences](../spec/release.md#licences)).
- PNG and PDF files are rendered by `rsvg-convert` from the canonical serialisation of each SVG.
  Their bytes are the same only with the same librsvg and cairo; the dev shell of brand-base pins
  librsvg 2.63.4 with cairo 1.18.6, and `build --check` names a different renderer version as the
  cause of a difference.
- PDFs carry the fixed date 1980-01-01, the date of the release archive, whatever
  `SOURCE_DATE_EPOCH` the environment sets, so a CI that sets it to the commit date still matches
  `dist/`.

### SVG files

After the [check](../spec/release.md#build) passes, the tool writes every SVG it ships as a
canonical serialisation of the checked tree and renders PNG and PDF from that serialisation. It
holds only the SVG elements and attributes the check allows, SVG elements unprefixed in the default
namespace, `xlink:` declared only where used, all text escaped, attributes in a fixed order; no
comments, CDATA sections, processing instructions, DOCTYPE or `<metadata>`. Elements and attributes
of other namespaces, such as an editor's, are dropped, and so are SPDX tags and REUSE's
`REUSE-Ignore…` markers in text and attributes. The result passes the check once more, since a tag
that is gone joins the text around it.

### Size of an artwork

The aspect ratio in the manifest comes from the `viewBox`. `check` warns when `width` and `height`
in the same unit give another one: a browser then reserves a box of that shape and leaves empty
space in it.

### Colours of an artwork

`check` compares the colours that an SVG states in attributes and CSS with the treatment of its
asset and warns when another one appears: anything but white in `white`, anything but black in
`black`, a second colour in `mono`, a colour that is no grey in `grayscale`. A shape without a
`fill`, own, inherited or from CSS, counts as black, because a browser draws it so; one that is
hidden (`display: none`, an opacity of 0, a size of 0) or a single straight line does not. In a
`<style>` element the check reads selectors of a type, classes and an ID, such as `path.a`; where
another selector or a rule in `@media` might give the shape its fill, the warning says that it is
unclear. It does not see the colours of embedded raster images, `currentColor`, a gradient stop
without a colour, and a notation other than hexadecimal, `rgb()` or a name, such as `hsl()`.

### Fonts and texts

`check` compares the first bytes of a brand's font files with their type, and warns about a file in
`fonts/` that looks like a font (also `.otf`, `.woff` or an ending in capitals) and is not listed.
An empty `RIGHTS.md` or licence text is an error, and a placeholder of `init` a warning, for every
text the release takes, also those of single artworks, collections and fonts.

## 📦 scripts/release

A brand in a repository of its own makes its releases with `oc_publish.py` of common, which this
release ships in `tools/`:

```sh
scripts/release --dry-run    # check everything, write the notes and the ZIP; no tag
scripts/release              # also create the signed tag; nothing is pushed
scripts/release --publish    # also push the tag and create the GitHub release
```

It wants a clean tree, runs the check gate `scripts/check`, takes the notes from `CHANGELOG.md` and
packs `dist/`; run again after a broken run, it does only what is missing. An existing brand copies
these lines to `scripts/release`:

```sh
#!/bin/sh
cd "$(dirname "$0")/.." || exit 1
exec python3 -B external/brand-base/tools/oc_publish.py . --title "Example Co" "$@"
```

Another check gate goes behind `--gate`, such as `--gate "nix flake check"`.

## 📱 The profile web-2026

`profiles/web-2026.json` writes the favicons, the Apple touch icon, the icons of the web app
manifest and the link preview. Two of its choices stay as they are for the brands built with it,
and a later profile is the place to change them:

- The Apple touch icon comes from `maskable`, else `appIcon`, else `favicon`. A brand that wants
  another plate for Apple than for the maskable icon has no source for it in this profile, and an
  own profile cannot write the same file.
- `app/web/icon.svg` is written from `appIcon` but not listed in the web app manifest, which names
  only PNG icons; there is no maskable SVG.

The web app manifest takes `theme_color` and `background_color` from `web.themeColor` and
`web.backgroundColor` where the identity file sets them, else from the light context's `brand`
and `background`.

## 📦 The release of brand-base

The release of brand-base itself (`openconventions/brand-base`) contains `tools/brand.py`,
`tools/oc_release.py` (the release library of common), `tools/oc_tools.py` (the code the tools
of the bases share: findings and their output, `REUSE.toml`, versions and changelogs, contrast),
`tools/oc_publish.py` (the release tool of common),
`schemas/`, `profiles/`, its
documentation (`VERSION`, `CHANGELOG.md`, `spec/` and this document), the licence texts
`LICENSES/Apache-2.0.txt` (code) and `LICENSES/CC-BY-4.0.txt` (documentation) and a `REUSE.toml`.
`schemas/common/v1/manifest.schema.json` and `findings.schema.json` are the schemas of common
with their `$id` unchanged, so a brand manifest and the `--json` output validate offline from the
release; `build` validates the manifest it writes.
