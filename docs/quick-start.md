# 🚀 Quick start by hand

This page sets up a brand without an agent. With an agent, use the skill
[`adopt-open-conventions`][skill] of handbook-base instead; it runs the same commands.

## 📥 What you need

- Python 3.11 or later with `jsonschema` 4.18 or later.
- `rsvg-convert` of librsvg. PNG and PDF files come out byte for byte the same only with the same
  librsvg and cairo ([build](reference-tool.md#-build)).
- [vendir](https://carvel.dev/vendir/), which vendors releases: it keeps an unchanged copy in your
  repository.

## 🎨 Your brand

1. Vendor the `dist/` folder of a brand-base tag into your brand repository as
   `external/brand-base/`: an entry in `vendir.yml`, then `vendir sync`. The skill's
   [brand reference][skill-brand] has the entry.
2. Write a brand that builds at once. The owner of the brand chooses the licence: an SPDX
   identifier, or `LicenseRef-<name>` for own terms. `--embedded` writes into `design/brand/` of a
   product instead.

   ```sh
   python3 external/brand-base/tools/brand.py init . --licence <id> --copyright "<year> <holder>"
   ```

3. Replace the placeholders: the SVGs from the designer, the colours in `src/tokens.json`, the terms
   in `LICENSES/` and `RIGHTS.md`. Describe the release in `CHANGELOG.md`.
4. Check until it reports no error or warning; each finding says what to change. Then build the
   release into `dist/`:

   ```sh
   python3 external/brand-base/tools/brand.py check .
   python3 external/brand-base/tools/brand.py build .
   ```

## 📖 Read on

- [For designers](../spec/designers.md): what to deliver and how to export it.
- [Release](../spec/release.md): how websites, apps and documents use your brand.
- [`brand.py`](reference-tool.md): every command and option.

[skill]: https://github.com/openconventions/handbook-base/tree/main/skills/adopt-open-conventions
[skill-brand]: https://github.com/openconventions/handbook-base/blob/main/skills/adopt-open-conventions/references/brand.md
