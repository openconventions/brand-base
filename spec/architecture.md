# Brand architecture

Brands rarely stand alone: a company has product brands, a product has a sub-brand, an agency
shows a client's brand next to its own.

## Parent and child

- A child brand MAY name a parent in `identity.json`, pinned like any other release:

  <!-- validate: identity.schema.json -->
  ```json
  {
    "$schema": "https://openconventions.github.io/brand-base/schemas/v1/identity.schema.json",
    "slug": "example-pay",
    "name": "Example Pay",
    "cssPrefix": "exp",
    "release": "example-co/brand-pay",
    "licence": "LicenseRef-Example-Co-Brand",
    "copyright": "2026 Example Co",
    "assets": [
      {
        "source": "src/logo/horizontal.svg",
        "kind": "logo",
        "layout": "horizontal",
        "treatment": "color",
        "surface": "light",
        "minWidth": { "px": 96 },
        "clearSpace": 0.5
      }
    ],
    "parent": {
      "brand": "example",
      "source": "external/brand-example",
      "version": "2.1.0",
      "relation": "sub"
    }
  }
  ```

- `relation` is one of:
  - `sub`: a part of the parent that shares its look; it inherits palette, fonts and roles and
    overrides only what differs;
  - `endorsed`: an own look backed by the parent; it MAY inherit the fonts.

  A brand that inherits nothing, such as a partner shown next to this one, names no parent.
- A child always keeps its own slug and `cssPrefix`, so two brands on one page never collide.
- The check verifies the vendored parent offline against its manifest and compares its version
  and `brand.slug` with `parent`. It ignores fields of the parent's manifest that it does not know,
  warns about a parent built with a newer brand-base and refuses one built with a newer major
  version.
- A `sub` brand's tokens are the parent's `tokens/tokens.json` merged with its own `tokens.json`,
  which holds only what differs and MAY be absent. Groups merge; a token replaces the parent's
  token as a whole, so none of its parent's values (such as CMYK or Pantone) carry over. A `sub`
  or `endorsed` brand without own `fonts` takes the parent's fonts and font files.
- A child MAY use a file of the vendored parent as a source, such as its symbol as the favicon; the
  files made from it keep [the parent's rights](release.md#rights-of-a-work).

## Placement

The placement says where a brand lives; it is no platform profile:

- **`separate`:** a repository of its own, such as `brand`, consumed through its releases. Right
  for a brand used by more than one product.
- **`embedded`:** `design/brand/identity.json`, `design/brand/tokens.json`, the SVG sources and own
  platform profiles in `design/brand/` inside the one product that uses it, built with the same
  tooling and the same checks. Right for a client website or a single product.

| | Separate | Embedded |
| --- | --- | --- |
| Identity file, tokens, sources | `src/` | `design/brand/` |
| Own platform profiles | `profiles/` | `design/brand/profiles/` |
| Version | `VERSION` | `design/VERSION`, shared with the product's design system |
| Changelog | `CHANGELOG.md` | `design/CHANGELOG.md`, shared with the product's design system |
| `RIGHTS.md`, `LICENSES/` | the brand root | the product's root |
| Release (the default of `build`) | `dist/` | `dist/brand/` of the product, next to `dist/design-system/` |

An embedded brand has one version source: `design/VERSION`, with its changelog next to it; a
`VERSION` or `CHANGELOG.md` at the product's root is the product's own and is not read for the
brand. A tool tells the placement by where the identity file is.

A brand moves from embedded to separate when a second product needs it.
