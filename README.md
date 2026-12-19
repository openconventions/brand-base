# brand-base

The base for a brand kept as versioned files: SVG sources in, a release with logos, favicons, app
icons, link previews, fonts and colour tokens out, under names every consumer can rely on.

A brand declares what each artwork is (kind, layout, treatment, surface); the tooling derives the
file names, renders the formats, checks contrast and lists everything in a manifest. Anything a
brand adds beyond the standard set has a registered place, so it looks the same in every brand.

> Status: draft 0.1.0. The specification and schemas exist; the pipeline follows.

## Quick start for a brand

1. Put SVG sources into `src/` and describe them in `src/identity.json`
   ([identity file](spec/identity.md)).
2. Put the palette and the five brand roles into `src/tokens.json` ([colours](spec/colour.md)).
3. Build and release; consumers vendor `dist/` of a tag and pick files through `usage` in the
   manifest ([release](spec/release.md)).

## Documentation

| I want to … | Read |
| --- | --- |
| know which assets a brand needs | [spec/assets.md](spec/assets.md) |
| name a file or add an own kind | [spec/naming.md](spec/naming.md) |
| describe my assets | [spec/identity.md](spec/identity.md) |
| define colours, print values and fonts | [spec/colour.md](spec/colour.md) |
| understand the release and the manifest | [spec/release.md](spec/release.md) |
| model a sub-brand or a client brand | [spec/architecture.md](spec/architecture.md) |

## Licence

Code and schemas: Apache-2.0. Specification and documentation: CC BY 4.0. A brand built with this
base keeps its own rights; the base grants none for anyone's artwork.
