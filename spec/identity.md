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
├── VERSION              the version of the next release
└── RIGHTS.md            copied into the release
```

Paths in the identity file are relative to the brand root. A brand embedded in a product keeps
`identity.json`, `tokens.json` and its sources in `design/brand/` instead of `src/`, see
[brand architecture](architecture.md#where-a-brand-lives).

<!-- validate: identity.schema.json -->
```json
{
  "$schema": "https://openconventions.github.io/brand-base/schemas/v1/identity.schema.json",
  "slug": "example",
  "name": "Example Co",
  "cssPrefix": "ex",
  "release": "example-co/brand",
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
      "fallback": "system-ui, sans-serif",
      "redistribute": false
    }
  ],
  "web": {
    "profile": "web-2026",
    "favicon": "src/web/favicon.svg",
    "appIcon": "src/logo/symbol.svg",
    "maskable": "src/web/maskable.svg",
    "linkPreview": { "source": "src/social/og.svg", "alt": "The Example Co logo" }
  }
}
```

## Fields

| Field | Required | Meaning |
| --- | --- | --- |
| `slug` | yes | Lower-case ASCII; the first part of every file name. |
| `name` | yes | Display name of the brand. |
| `cssPrefix` | yes | Prefix of the brand's CSS variables, for example `ex` for `--ex-brand`. |
| `release` | yes | Name of the release in its manifest, `<owner>/<repository>`; the version comes from `VERSION`. |
| `assets[]` | yes | One entry per logo artwork: SVG source, the name parts, minimum width in px (and in mm if printed), clear space as a fraction of the mark's height. |
| `assets[].widths` | no | Extra PNG widths for this asset, added to the default series of its shape. |
| `shapes` | no | Default PNG width series per shape; `wide` applies when width ÷ height ≥ 2.5, `square` to every other asset. Without it the tooling uses `wide` 640, 1280, 2560 and `square` 256, 512, 1024. |
| `vocabulary` | no | Own vocabulary values per name part; each MUST start with `x-`, and an asset MAY use an own value only if it is listed here. |
| `fonts[]` | no | Typefaces with family, `style` (`normal` or `italic`), `weight` (default 400, a range such as `"100 900"` for a variable font), the file in `dist/fonts/`, upstream source, SHA-256 and licence (one SPDX licence identifier such as `OFL-1.1` or `LicenseRef-…`, no expression; it names the licence text `fonts/<licence>.txt`); `redistribute = false` for fonts that may not be shipped (then no file and no hash, but a `fallback`), see [type](colour.md#type). |
| `web` | no | Sources of the platform files of a brand on the web, see below. |
| `parent` | no | The parent brand, its vendored release and version, and the relation, see [brand architecture](architecture.md). |

## Web sources

`web` names the SVG sources the tooling turns into favicons, app icons and the link preview. Which
files and sizes come out is set by the platform profile named in `web.profile`, a versioned file
of the tooling (for example `profiles/web-2026.json`); the specification names no sizes.

| Field | Required | Meaning |
| --- | --- | --- |
| `profile` | yes | The platform profile, for example `web-2026`. |
| `favicon` | yes | Square, simplified small form for favicon sizes; the last fallback of a profile, for example for the Apple touch icon. |
| `appIcon` | no | Square app icon; transparent background allowed. |
| `maskable` | no | Square, full-bleed background with the artwork inside the central circle of 80 % diameter; profiles prefer it for the Apple touch icon. |
| `monochrome` | no | Square, one colour on transparent; platforms recolour it. |
| `linkPreview` | no | `source` and `alt`, the alternative text of the link preview image; the source has the aspect ratio of the profile's link preview. |
| `shortName` | no | `short_name` of the web app manifest; defaults to `name`. |

A profile marks the files a brand on the web needs; the check fails if none of their sources is
declared, or if a source's aspect ratio does not fit the file made from it.

## Generators

A brand MAY produce its SVG sources with a generator instead of drawing them. The generator writes
into `src/`; the tooling treats its output like any other source.
