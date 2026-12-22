# 🚀 Quick start by hand

This page sets up a brand without an agent. With an agent, use the skill
[`adopt-open-conventions`][skill] of handbook-base instead; it runs the same commands.

## 📥 What you need

- Python 3.11 or later with `jsonschema` 4.18 or later, and `rsvg-convert` of librsvg. The Nix dev
  shell of brand-base has both. Without Nix, for example on Debian or Ubuntu:

  ```sh
  sudo apt install librsvg2-bin python3-venv    # Fedora: librsvg2-tools, macOS: brew install librsvg
  python3 -m venv ~/.venvs/brand && . ~/.venvs/brand/bin/activate
  pip install 'jsonschema>=4.18'
  ```

  PNG and PDF files come out byte for byte the same only with the same librsvg and cairo
  ([build](reference-tool.md#-build)).
- Optionally [vendir](https://carvel.dev/vendir/), which keeps an unchanged copy of a release in your
  repository. Step 1 also shows the way without it.

## 🎨 Your brand

Run every command in the folder of your brand's repository. `vX.Y.Z` stands for the
[release of brand-base](https://github.com/openconventions/brand-base/releases) you take.

1. Vendor the release into `external/brand-base/`. With vendir, write `vendir.yml` and run `vendir sync`:

   ```yaml
   apiVersion: vendir.k14s.io/v1alpha1
   kind: Config
   directories:
     - path: external
       contents:
         - path: brand-base
           git:
             url: https://github.com/openconventions/brand-base.git
             ref: vX.Y.Z
           includePaths:
             - dist/**/*
           newRootPath: dist
   ```

   Without vendir, copy the folder `dist/` of the tag:

   ```sh
   git clone --depth 1 --branch vX.Y.Z https://github.com/openconventions/brand-base.git ../brand-base
   mkdir -p external && cp -R ../brand-base/dist external/brand-base
   ```

   Either way, check the copy:

   ```sh
   python3 external/brand-base/tools/oc_release.py verify external/brand-base
   ```

2. Write a brand that builds at once. The slug starts every file name. The owner of the brand chooses
   the licence: an SPDX identifier, or `LicenseRef-<name>` for own terms. `--embedded` writes into
   `design/brand/` of a product instead.

   ```sh
   python3 external/brand-base/tools/brand.py init . --name "Example Co" --slug example-co \
     --licence LicenseRef-Example-Co-Brand --copyright "2026 Example Co"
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
