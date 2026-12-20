# AGENTS.md – brand-base

This repository is part of Open Conventions, a public, neutral standard. It defines how a brand is
kept as versioned files and the pipeline that builds its release.

## Commands

Tools come from the Nix dev shell (`nix develop` or direnv).

- `scripts/check` – the check gate: licences (REUSE), EditorConfig, Markdown, links and anchors,
  typos, JSON Schemas. Green before every commit.
- `vendir sync` – vendors the release of common (`../common/dist` until it is published) into
  `external/common/`, where the tool and the build take `oc_release.py`, `oc_tools.py` and the
  manifest and findings schemas from; never edit it. `scripts/check` compares it with
  `../common/dist` only while `vendir.yml` names that directory, not once the source is a git tag.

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
