<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)"
    srcset="external/brand/logo/svg/open-conventions-logo-horizontal-color-on-dark.svg">
  <img alt="Open Conventions" width="340"
    src="external/brand/logo/svg/open-conventions-logo-horizontal-color-on-light.svg">
</picture>

# brand-base

**Your brand as versioned files.**<br>
For organisations whose logo or colours appear on websites, in apps, documents or print.

[Quick start](#-quick-start) ·
[Documentation](#-documentation) ·
[Example][examples] ·
[Open&nbsp;Conventions][open-conventions]

<sub>Pre-release: formats can still change before 1.0.</sub>

</div>

## 🌱 What you get

- **One place for the artwork.** SVG sources, colours and fonts with their licences, described in
  one file.
- **One release for everyone.** Logos as SVG, PNG and PDF, favicons, app icons, a link preview,
  colour tokens and a preview page.
- **Checked contrast.** The colours are tested in every context, such as light and dark.
- **Names you can rely on.** Every brand built with this base names its files the same way.

## 🚀 Quick start

Give your agent the skill [`adopt-open-conventions`][skill] and say:

> Set up our brand with the skill adopt-open-conventions.

It asks for the decisions that are yours, sets up the rest and proves the result.

You would rather do it yourself? Follow the [quick start by hand](docs/quick-start.md).

## 🧭 How it works

1. A designer delivers SVG files. [What we need from designers](spec/designers.md) fits on one page.
2. You describe the logos, colours and fonts in `src/`.
3. The tool `brand.py` checks them and builds one release.
4. Websites, apps and documents keep an unchanged, checked copy of that release.

## 🔧 Make it yours

- **Add** own kinds of artwork, layouts and brand roles, each with a name that starts with `x-`.
- **Extend** the release with platform profiles, icons, patterns, images and office templates.
- **Derive** a sub-brand from a parent brand.
- **Tighten** the contrast minimums.

The [extension model](spec/README.md#extension-model) names the place for each.

## 📖 Documentation

| I want to … | Read |
| --- | --- |
| find every document | [Specification](spec/README.md) |
| deliver artwork as a designer | [For designers](spec/designers.md) |
| know which assets a brand needs | [Assets](spec/assets.md) |
| name a file | [Naming](spec/naming.md) |
| describe assets and platforms | [Identity file](spec/identity.md) |
| define colours and fonts | [Colours and type](spec/colour.md) |
| use a brand, for example on a website | [Release](spec/release.md) |
| model a sub-brand | [Brand architecture](spec/architecture.md) |
| look up a command | [`brand.py`](docs/reference-tool.md) |
| look up a term | [Glossary][glossary] |

The tests contain a complete [example brand](tests/fixtures/example-co/) and a
[sub-brand](tests/fixtures/example-pay/).

## 🤝 Contribute

`scripts/check` is the gate and `scripts/build` rebuilds `dist/`, both in the Nix dev shell. Start
with [how to contribute][contributing] and [AGENTS.md](AGENTS.md).

`scripts/release` makes the release of the version in `VERSION`: `--dry-run` tries it, and only
`--publish` pushes the tag and publishes.

## 📜 Licence

Code and schemas: Apache-2.0. Specification and documentation: CC BY 4.0. Your brand keeps its own
rights; this base grants none for anyone's artwork. The Open Conventions logo keeps
[its own terms](LICENSES/LicenseRef-OpenConventions-Brand.txt). Details: [`REUSE.toml`](REUSE.toml).

[open-conventions]: https://github.com/openconventions
[examples]: https://github.com/openconventions/examples
[contributing]: https://github.com/openconventions/.github/blob/main/CONTRIBUTING.md
[skill]: https://github.com/openconventions/handbook-base/tree/main/skills/adopt-open-conventions
[glossary]: external/common/spec/glossary.md
