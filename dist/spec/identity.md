# Identity file

`src/identity.json` is the registry of a brand. It MUST validate against
[`identity.schema.json`](../schemas/v1/identity.schema.json).

## Layout of a brand

```text
<brand root>/
├── src/identity.json    the registry (this document)
├── src/tokens.json      colours, see colours and type
├── src/fonts/           shipped font files and their licence texts, if any
├── src/…                SVG sources in any folders
├── profiles/            own platform profiles x-<name>.json, if any
├── LICENSES/            the text of the brand's licence, <licence>.txt
├── VERSION              the version of the next release
├── CHANGELOG.md         a section per release, see release
└── RIGHTS.md            copied into the release
```

Paths in the identity file are relative to the brand root. A brand embedded in a product keeps
`identity.json`, `tokens.json`, its sources and its `profiles/` in `design/brand/` instead of
`src/` and takes its version from `design/VERSION`, see the
[placement](architecture.md#placement).

<!-- validate: identity.schema.json -->
```json
{
  "$schema": "https://openconventions.github.io/brand-base/schemas/v1/identity.schema.json",
  "slug": "example",
  "name": "Example Co",
  "cssPrefix": "ex",
  "release": "example-co/brand",
  "licence": "LicenseRef-Example-Co-Brand",
  "copyright": "2026 Example Co",
  "assets": [
    {
      "source": "src/logo/horizontal.svg",
      "kind": "logo",
      "layout": "horizontal",
      "treatment": "color",
      "surface": "light",
      "minWidth": { "px": 96, "mm": 25 },
      "clearSpace": 0.5
    }
  ],
  "shapes": {
    "wide": [640, 1280, 2560],
    "square": [256, 512, 1024]
  },
  "vocabulary": {
    "kind": ["x-mascot"]
  },
  "fonts": [
    {
      "family": "Example Sans",
      "style": "normal",
      "weight": 400,
      "source": "https://example.com/fonts/example-sans",
      "licence": "LicenseRef-Example-Proprietary",
      "copyright": "2026 Example Type Foundry",
      "fallback": "system-ui, sans-serif",
      "redistribute": false
    }
  ],
  "collections": [
    { "kind": "icons", "source": "src/icons", "types": ["svg"] },
    { "kind": "office", "source": "src/office", "types": ["dotx", "potx"], "licence": "CC-BY-4.0" }
  ],
  "web": {
    "profile": ["web-2026", "x-social"],
    "favicon": "src/web/favicon.svg",
    "appIcon": "src/logo/symbol.svg",
    "maskable": "src/web/maskable.svg",
    "linkPreview": { "source": "src/social/og.svg", "alt": "The Example Co logo" },
    "x-banner": "src/social/banner.svg"
  },
  "rights": {
    "src/social/banner.svg": { "copyright": "2026 Example Illustration Studio" }
  },
  "deviations": {
    "symbol-black": "The symbol is always shown in colour or white."
  }
}
```

## Fields

| Field | Required | Meaning |
| --- | --- | --- |
| `$schema` | recommended | The `$id` of the schema, `https://openconventions.github.io/brand-base/schemas/v1/identity.schema.json`, so a tool tells a file of another major version and points to its migration; a file without it follows v1. |
| `slug` | yes | Lower-case ASCII; the first part of every file name. |
| `name` | yes | Display name of the brand. |
| `cssPrefix` | yes | Prefix of the brand's CSS variables, for example `ex` for `--ex-brand`. |
| `release` | yes | Name of the release in its manifest, `<owner>/<repository>`; the version comes from `VERSION` (`design/VERSION` for an embedded brand). |
| `licence` | yes | The licence of the release: one SPDX licence identifier such as `CC-BY-4.0`, or `LicenseRef-<name>` for own terms such as "all rights reserved", without spaces or an expression; its text is `LICENSES/<licence>.txt` at the brand root. |
| `copyright` | yes | The copyright line of the release, for example `2026 Example Co`, or a list with one line per holder; each line holds text and no line break. |
| `assets[]` | yes | One entry per logo artwork: SVG source, the name parts (asset kind, layout, addition, treatment, surface), and optionally the minimum width in px, in mm or both, and the clear space as a fraction of the artwork's height ([clear space](designers.md#clear-space-and-minimum-size)). |
| `assets[].widths` | no | Extra PNG widths for this asset, added to the default series of its shape. |
| `assets[].licence`, `assets[].copyright` | no | Rights of this artwork where they differ from the brand's, for example a mascot drawn by an outside illustrator; the missing one is the brand's. They hold for [every file made from its source](release.md#rights-of-a-work). |
| `shapes` | no | Default PNG width series per shape; `wide` applies when width ÷ height ≥ 2.5, `square` to every other asset. Without it the tooling uses `wide` 640, 1280, 2560 and `square` 256, 512, 1024. |
| `vocabulary` | no | Own vocabulary values per name part; each MUST start with `x-`, and an asset MAY use an own value only if it is listed here. |
| `collections[]` | no | Sets of files beyond logos, see [collections](assets.md#collections): the collection kind `kind`, `source` folder, allowed `types`, and an own `licence` or `copyright`. |
| `fonts[]` | no | Typefaces with family, `style` (`normal` or `italic`), `weight` (default 400, a range such as `"100 900"` for a variable font), the file in `dist/fonts/`, upstream source as a URI, SHA-256, licence (one SPDX licence identifier such as `OFL-1.1` or `LicenseRef-…`, no expression; it names the licence text `fonts/<licence>.txt`, or `licenceText` names another file in `fonts/`, see [naming](naming.md#fonts)) and the font's `copyright` line; `redistribute = false` for fonts that may not be shipped (then no file, hash or copyright needed, but a `fallback`); `web = false` for a file meant for office programs, which ships without a rule in `fonts.css` and which a design system built on the brand does not take either; `unicodeRange` for a file that holds a subset, such as `U+0000-00FF`, see [type](colour.md#type). |
| `web` | no | Sources of the platform files of a brand on the web, see below. |
| `rights` | no | The own `licence`, `copyright` or both of single sources where they differ from the brand's, by the path of the source: a source of `web`, for example a banner by an outside illustrator, or one file of a collection. An artwork of `assets[]` states its rights there. See [rights of a work](release.md#rights-of-a-work). |
| `parent` | no | The parent brand, its vendored release and version, and the relation, see [brand architecture](architecture.md). |
| `deviations` | no | Recommended variants the brand does not have, each with its reason, shown as a note, see [assets](assets.md#recommended-variants). |
| `x-<name>` | no | An own addition of the organisation, here and in an entry of `assets[]`; the tooling ignores it and does not ship it. |

## Web sources

`web` names the SVG sources the tooling turns into favicons, app icons, the link preview and other
platform files. Which files and sizes come out is set by the platform profiles named in
`web.profile`, versioned files of the tooling (for example `profiles/web-2026.json`) or of the
brand; the specification names no sizes.

| Field | Required | Meaning |
| --- | --- | --- |
| `profile` | yes | The platform profile, for example `web-2026`, or several in order, for example `["web-2026", "x-social"]`. |
| `favicon` | if a profile needs it | Square, simplified small form for favicon sizes; the last fallback of a profile, for example for the Apple touch icon. `web-2026` needs it; a brand without a website, with only an own social media profile, does not. |
| `appIcon` | no | Square app icon; transparent background allowed. |
| `maskable` | no | Square, full-bleed background with the artwork inside the central circle of 80 % diameter; profiles prefer it for the Apple touch icon. |
| `monochrome` | no | Square, one colour on transparent; platforms recolour it. |
| `linkPreview` | no | `source` and `alt`, the alternative text of the link preview image; the source has the aspect ratio of the profile's link preview. |
| `shortName` | no | `short_name` of the web app manifest; defaults to `name`. |
| `themeColor`, `backgroundColor` | no | `theme_color` and `background_color` of the web app manifest, each a reference to a palette colour such as `{color.palette.white}`; default to the light context's `brand` and `background`. |
| `x-<name>` | no | An own source, square or of the aspect ratio of the file an own profile makes from it. |

A profile marks the files a brand on the web needs; the check fails if none of their sources is
declared, or if a source's aspect ratio does not fit the file made from it.

## Own platform profiles

A brand MAY add platform profiles of its own, for example for its social media accounts or an app
store, as `profiles/x-<name>.json` at the brand root (`design/brand/profiles/` for an embedded
brand). They validate against [`profile.schema.json`](../schemas/v1/profile.schema.json) like the
profiles of brand-base, whose names stay theirs: an own profile starts with `x-` and is named like
its file. `web.profile` names it next to a profile of brand-base, so the brand takes the base's
profile as it is and adds only its own files:

<!-- validate: profile.schema.json -->
```json
{
  "name": "x-social",
  "description": "The profile image and banner of the social media accounts of Example Co.",
  "outputs": [
    { "path": "social/{slug}-avatar-400.png", "source": ["appIcon", "favicon"], "format": "png",
      "width": 400, "height": 400, "usage": "avatar" },
    { "path": "social/{slug}-banner-1500.png", "source": ["x-banner"], "format": "png",
      "width": 1500, "height": 500, "usage": "x-banner" }
  ]
}
```

An own profile may name own sources (`x-<name>` in `web`) and own `usage` entries (`x-<name>`).
Paths are relative to the release, without `.` or `..` segments, `//` or a trailing `/`. The
check fails if two profiles write the same file or fill the same `usage` entry, if one writes a
file below another's file, or if a profile writes where the build writes itself (`logo/`,
`tokens/`, `fonts/`, `LICENSES/`, the folders of collections such as `icons/` and `office/`,
`manifest.json`, `SHA256SUMS`, `RIGHTS.md`, `REUSE.toml`, compared in any case). Every file in the
brand's `profiles/` is checked, used or not.

## Generators

A brand MAY produce its SVG sources with a generator instead of drawing them. The generator writes
into `src/`; the tooling treats its output like any other source. Two habits keep it reviewable:

- Keep the generator's input out of `identity.json`, for example in `src/x-construction.json` or
  next to the generator script, and commit the SVGs it writes, so reviewers and designers see the
  artwork and `brand.py` needs nothing but the sources.
- Give the generator a mode that compares instead of writing (such as `scripts/sources.py
  --check`) and run it in the check gate before `brand.py build . --check`, so stale sources fail
  the gate.
