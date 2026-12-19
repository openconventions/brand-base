# Release

A brand release follows the [release contract][releases] of the handbook base. Its `dist/` has
this layout; a folder exists only if it has content.

[releases]: https://github.com/openconventions/handbook-base/blob/main/spec/releases.md

```text
dist/
├── logo/svg/  logo/png/  logo/pdf/
├── favicon/        favicon.ico, favicon.svg, favicon-<size>.png
├── app/<platform>/ web: icon.svg, icon-<size>.png, icon-maskable*, apple-touch-icon.png, site.webmanifest
├── social/         <slug>-avatar*, <slug>-og*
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

- `usage`: the recommended file per purpose: `favicon`, `appIcon`, `maskable`, `onLight`,
  `onDark`, `avatar`, `openGraph`, `print`.
- `assets`: one entry per logo artwork, keyed by its name without slug and extension, with its SVG,
  PNG widths, PDF, aspect ratio, minimum width and surface.

<!-- validate: manifest.schema.json -->
```json
{
  "name": "example-co/brand",
  "version": "1.0.0",
  "standard": { "name": "openconventions/brand-base", "version": "0.1.0" },
  "executable": [],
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
  byte-identical files.
- The release archive, if any, MUST contain exactly the files of `dist/`.
- Every SVG in `dist/` MUST contain no scripts, no event attributes and no external references,
  and carry `<title>` and `role="img"`.
