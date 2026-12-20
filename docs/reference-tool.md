# The reference tool: brand.py

`tools/brand.py` is the reference tooling of the brand specification, shipped in every release of
brand-base. This document describes how it behaves. What a brand, its release and a conforming
tool must do is in the [specification](../spec/README.md); another implementation may differ
wherever this document goes beyond it.

It needs Python 3.11 or later with `jsonschema` 4.18 or later, and `rsvg-convert` of librsvg for
PNG and PDF files. Findings, `--json` and the exit codes follow the
[tooling contract](../external/common/spec/tooling.md) of common.

## Command lines

```sh
python3 tools/brand.py init <brand root> --licence <id> --copyright "<holder line>"
python3 tools/brand.py check <brand root> --json    # findings as one JSON object
python3 tools/brand.py build <brand root>           # into dist/, or dist/brand/ when embedded
python3 tools/brand.py build <brand root> --check   # the release is up to date
python3 tools/brand.py build <brand root> --out <folder>
```

- `where` is relative to the brand root where possible, and hints point into the vendored
  release, such as `external/brand-base/spec/assets.md`.
- `brand.py` tells the [placement](../spec/architecture.md#placement) by where the identity file
  is.

## init

`init` makes no licence choice: `--licence` and `--copyright` are required. It writes the identity
file (`--release` names the release, `--layout stacked` or `none` gives a primary logo that is no
horizontal logo, such as a crest), tokens (`--dark` adds a dark context), placeholder SVGs of the
required variants and a favicon, `VERSION` and `CHANGELOG.md` (in `design/` with `--embedded`), a
`RIGHTS.md` stub, the licence text, a `REUSE.toml` for the files it writes, a `.gitattributes`
with LF line endings, an `AGENTS.md` with a section Commands and a README naming the placeholders.

- It never overwrites a file and refuses a non-empty folder unless `--force` adds the missing
  files; to an `AGENTS.md` that does not name `brand.py` yet it adds the brand's commands, at the
  end of its section Commands or as a new one.
- A text of a `LicenseRef-…` licence, or of an SPDX licence that brand-base does not carry, is a
  placeholder too.
- Every text file it writes is UTF-8 with LF line endings, on every platform.

## build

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
`REUSE-Ignore…` markers in text and attributes.

## The release of brand-base

The release of brand-base itself (`openconventions/brand-base`) contains `tools/brand.py`,
`tools/oc_release.py` (the release library of common), `tools/oc_tools.py` (the code the tools
of the bases share: findings and their output, `REUSE.toml`, versions and changelogs, contrast),
`schemas/`, `profiles/`, its
documentation (`VERSION`, `CHANGELOG.md`, `spec/` and this document), the licence texts
`LICENSES/Apache-2.0.txt` (code) and `LICENSES/CC-BY-4.0.txt` (documentation) and a `REUSE.toml`.
`schemas/common/v1/manifest.schema.json` and `findings.schema.json` are the schemas of common
with their `$id` unchanged, so a brand manifest and the `--json` output validate offline from the
release; `build` validates the manifest it writes.
