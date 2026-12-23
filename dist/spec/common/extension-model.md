# Extension model

> Copy of `spec/extension-model.md` of the release openconventions/common 0.5.1, shipped with this release; do not edit it. The source is the repository openconventions/common.

Every base of Open Conventions lets an organisation specialise it in the same six steps, so that
someone who knows one base finds the same places in the others. This document is normative for
every base; each base names its own files for the steps.

## The six steps

1. **Vocabulary and schema.** The base defines its terms and a versioned schema for everything an
   organisation writes. A file that does not validate is an error, so that a typing mistake never
   passes as an own field.
2. **Selection.** An organisation chooses what applies to it from the base, by packs, profiles or
   modifiers, instead of deleting what it does not need.
3. **Parameters with defaults.** Values that differ between organisations are declared parameters
   with a default. Setting one is configuration, never a deviation.
4. **Own additions.** An organisation adds its own items only in places the base registers for
   them, with names that start with `X-` or `x-`, so that they never collide with a later version
   of the base.
5. **Deviation with a reason.** Not following something the base requires is visible and carries
   a reason; how strict that is depends on the level of the requirement.
6. **A built release.** The result is a release whose `dist/` consumers reference and verify
   instead of copying files by hand ([releases](releases.md)).

## How the bases implement the steps

One line per base and step; each base's own table is the authority and has the details:
`spec/README.md` of handbook-base and brand-base (extension model) and of design-system-base
(extension points), in their releases.

| Step | handbook-base | brand-base | design-system-base |
| --- | --- | --- | --- |
| Vocabulary and schema | Rules, packs, areas, kit components and their schemas | Name parts, brand roles and contexts, schemas | The role vocabulary and the configuration schema |
| Selection | Packs; `applies_to` against the repository declaration; deselected kit components | Platform profiles in `web.profile`; the placement; a parent brand | Roles, modifiers and contexts, outputs, the placement `separate` or `embedded` |
| Parameters with defaults | Rule parameters and component options in `[params]` | PNG width series, `shortName`, `redistribute` of a font | Contrast level, a pair's `kind` and `over`, `cssPrefix` |
| Own additions | `X-` rules and families, own areas, labels, translations, `x-` components | `x-` vocabulary values, own platform profiles, `x-` fields | `x-` categories, roles, scale steps and modifiers, listed in `extensions.md` |
| Deviation with a reason | Explanations and exceptions | `deviations` for a recommended variant the brand does not have, optional | None: a missing name is an own name, not a deviation |
| A built release | The handbook release with its kit, linked by `apply` | The brand's `dist/` with `usage` and `assets` | `dist/` with manifest, licences and `REUSE.toml` |

## Names of the configuration

The same thing has the same name in the configuration of every base: `release` is the name of the
release, `<owner>/<repository>`; `name` is the display name; `cssPrefix` is the prefix of CSS
variables. `manifest.json` calls the name of the release `name`, since a manifest describes nothing
else.

## Versions of the schemas

A schema lives in `schemas/v<n>/`. A file that names no schema follows `v1`. A change that makes
valid files invalid gets a new folder, `schemas/v2/`; everything else is added to the current one.

## Prefixes

Own names carry `X-` or `x-` wherever they could collide with a later version of a base and mean
something else: rule IDs, families, kit components and kinds, vocabulary values, roles,
modifiers. Where a later name of the same spelling means the same thing, no prefix is needed; an
own area of the handbook whose key a later catalogue adds simply joins that area.

## Extension points need a use

A base adds an extension point only where an organisation plausibly needs it, not merely where
one would be possible. Each new point is recorded with that use; a point nobody needs yet is
left out and can be added later without changing existing names. For example, own packs are not
part of the handbook, because an organisation's own rules always apply and own families and areas
already group them; packs shared by several organisations of one field can come later in a
publisher namespace.
