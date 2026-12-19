# Brand architecture

Brands rarely stand alone: a company has product brands, a product has a sub-brand, an agency
shows a client's brand next to its own.

## Parent and child

- A child brand MAY name a parent in `identity.json`, pinned like any other release:

  <!-- validate: identity.schema.json -->
  ```json
  {
    "slug": "example-pay",
    "name": "Example Pay",
    "cssPrefix": "exp",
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
  - `endorsed`: an own look backed by the parent; it MAY inherit the fonts;
  - `co-brand`: two equal brands shown together; nothing is inherited;
  - `independent`: no shared look; nothing is inherited.
- A child always keeps its own slug and `cssPrefix`, so two brands on one page never collide.

## Where a brand lives

- **Separate:** a repository `brand` of its own, consumed through its releases. Right for a brand
  used by more than one product.
- **Embedded:** `design/brand/identity.json`, `design/brand/tokens.json` and the SVG sources in
  `design/brand/` inside the one product that uses it, built with the same tooling and the same
  checks. Right for a client website or a single product.

A brand moves from embedded to separate when a second product needs it.
