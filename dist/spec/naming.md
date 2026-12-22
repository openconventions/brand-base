# Naming

## Grammar

Every logo file in `dist/logo/` MUST be named

```text
<slug>-<kind>[-<layout>][-<addition>]-<treatment>-on-<surface>[-<width>].<ext>
```

| Part | Vocabulary | Meaning |
| --- | --- | --- |
| `slug` | lower-case brand slug | Same for every file of the brand. |
| `kind` | `logo`, `symbol`, `wordmark`, `monogram`, `badge`, `seal` | The asset kind: what the artwork is. |
| `layout` | `horizontal`, `stacked`, `compact` | How it is arranged; omitted where an asset kind has only one form, such as a crest. |
| `addition` | `tagline`, `sub-<id>`, `partner-<id>`, `endorsed` | What is added to it. |
| `treatment` | `color`, `mono`, `black`, `white`, `grayscale` | How it is coloured: `black` and `white` use only that colour, `mono` one other single colour, `grayscale` shades of grey ([treatments](designers.md#treatments)). |
| `surface` | `light`, `dark`, `brand-<palette>`, `photo`, `any` | The background an artwork is made for; `brand-<palette>` names a colour of `color.palette` by its name, a nested one with hyphens (`brand-neutral-900`). A surface is no colour context, which sets the colours of text and fills ([colours](colour.md)). |
| `width` | integer | Raster width in px, only for PNG. |

Examples:

```text
example-logo-horizontal-color-on-light.svg
example-logo-horizontal-white-on-brand-teal-1280.png
example-symbol-mono-on-dark.pdf
```

## Rules

- `surface` names the background, never the colour of the artwork, and it refers to a palette
  name (`on-brand-teal`), not to a colour value, so a new value keeps the name.
- An artwork that carries its own background (a badge on a plate) uses `on-any`.
- Every part has a registered vocabulary. A brand MAY add its own values under `vocabulary` in
  its [identity file](identity.md); they MUST start with `x-` (`example-x-mascot-color-on-light.svg`).
- Two assets MUST NOT give the same file name.
- File names whose form a platform prescribes (`favicon.ico`, `apple-touch-icon.png`, Android
  resources, the web app manifest) do not follow the grammar; they live in `favicon/` and
  `app/<platform>/`.
- Files in `social/` start with the slug and name their purpose:
  `<slug>-avatar[-<size>]`, `<slug>-og[-<width>]` (the link preview), plus the files of
  [own platform profiles](identity.md#own-platform-profiles), whose names SHOULD start with the slug
  too.
- All names are lower-case ASCII with hyphens.

## Fonts

Font files are no logos and keep a short name of their own in `fonts/woff2/` or `fonts/ttf/`:
lower-case ASCII with hyphens, which the schema requires, and SHOULD follow

```text
<family>-<style>[-<weight>].<ext>
```

such as `example-sans-normal.woff2` for a variable font or `example-sans-italic-700.woff2` for one
weight. The licence text of a font is `fonts/<licence>.txt`, one per licence. Two fonts under the
same licence whose texts differ, such as two OFL fonts with their own copyright headers, name their
own text with `licenceText` (`fonts/ofl-example-mono.txt`), and the brand keeps the general text in
its `LICENSES/`, which the release ships there.

## Collections

Files of a [collection](assets.md#collections) keep their names and subfolders below `<kind>/`, the
folder of their collection kind (`icons/arrow-right.svg`, `office/letter.en.dotx`): each part is
lower-case ASCII with hyphens, dots separate the extension and qualifiers such as a language.
Consumers find them through `collections` in the manifest.
