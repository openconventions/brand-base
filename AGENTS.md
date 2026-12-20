# AGENTS.md – brand-base

This repository is part of Open Conventions, a public, neutral standard. It defines how a brand is
kept as versioned files and the reference tool that builds its release; organisations adopt it
by vendoring a release.

## Commands

Tools come from the Nix dev shell (`nix develop` or direnv).

- `scripts/check` – the check gate: licences (REUSE), EditorConfig, Markdown, links and anchors,
  typos, JSON Schemas. Green before every commit.
- `scripts/build` – rebuilds `dist/`, the release of brand-base. Run it after changing `schemas/`,
  `profiles/`, `spec/`, `docs/`, `tools/`, `VERSION` or `CHANGELOG.md`, and commit the result.
- `vendir sync` – vendors the release of common (`../common/dist` until it is published) into
  `external/common/`, where the tool and the build take `oc_release.py`, `oc_tools.py` and the
  manifest and findings schemas from; never edit it. `scripts/check` compares it with
  `../common/dist` only while `vendir.yml` names that directory, not once the source is a git tag.

## Shared parts

The release library `oc_release.py`, the code the tools share `oc_tools.py`, the manifest and
findings schemas and the specifications shared by every base live in
[common](https://github.com/openconventions/common). This repository vendors its release with
vendir into `external/common/` (`vendir sync`), and `scripts/check` verifies it against its
manifest and, while `vendir.yml` names the directory `../common/dist`, against that folder. After
the first release of common, the source becomes a `git` source pinned to a tag `vX.Y.Z`, and the
comparison with the folder ends. Every release of brand-base ships `tools/oc_release.py` and
`tools/oc_tools.py`, the schemas of common in `schemas/common/v1/` and its specification in
`spec/common/`, so a vendored brand-base needs nothing else.

## Hard rules

- Everything is written in English.
- Never name or show a real organisation, brand, person or customer; examples use the fictional
  "Example Co", reserved domains (`example.com`) and artwork drawn for this repository. Open
  standards, platforms and reference tools may be named.
- Normative text uses the BCP 14 key words in capitals only where they are meant normatively.
- Schemas under `schemas/v1/` are a contract: a breaking change needs `schemas/v2/` and a major
  version. `$id` URLs never change.
- Never derive print or signage colours from screen colours; missing values stay missing.
- Platform sizes belong in versioned tooling profiles, not in the specification.
- How `brand.py` behaves (its limits, mechanics and command lines) goes into
  `docs/reference-tool.md`, not into `spec/` (decision 0031 of the project handbook).
- Every change goes into `CHANGELOG.md` under "Unreleased".
- Commit, push, tag and publish only on the operator's explicit instruction.
