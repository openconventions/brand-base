---
name: review-deviations
description: Checks which rules of the organisation's handbook a planned change touches and whether the repository deviates from them, before the change is made. Use before changes to structure, tooling, permissions, data or anything the handbook regulates.
---

# Review deviations before a change

The handbook of this repository lives in `external/handbook/`; its core for agents is
`external/handbook/agents/handbook.md`.

1. Read the planned change and name the areas of the handbook it touches. Read the full text of
   each area in `external/handbook/agents/<area>.md`.
2. Read the repository's deviations, the `[[explanation]]` entries of `repository.toml`, and the
   organisation's deviations in `external/handbook/docs/deviations.md`.
3. For every rule the change touches, decide:
   - the change follows the rule: go on;
   - the repository already deviates with a reason that still holds: go on and say so;
   - the change would break a `MUST` rule: stop, tell the operator and name the rule. Only a
     registered exception in the organisation's handbook allows it;
   - the change would leave a `SHOULD` rule: tell the operator and propose an `[[explanation]]`
     with `rule` and `reason` for `repository.toml`.
4. If a listed deviation no longer applies after the change, propose to remove it.

Precedence decides where rules leave room: the operator, then `AGENTS.md`, then the handbook,
then the catalogue. Precedence never replaces a deviation.
