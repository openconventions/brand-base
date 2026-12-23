# Glossary

> Copy of `spec/glossary.md` of the release openconventions/common 0.5.1, shipped with this release; do not edit it. The source is the repository openconventions/common.

The terms of every base of Open Conventions, one meaning per word. handbook-base, brand-base and
design-system-base link here instead of defining the terms again; each entry names the document
that has the details. A word that two bases use for different things is qualified (repository
kind, asset kind) and listed under [words with more than one meaning](#words-with-more-than-one-meaning).

## Shared by every base

| Term | Meaning | Details |
| --- | --- | --- |
| Base | One of the repositories `handbook-base`, `brand-base` and `design-system-base`, from which an organisation builds its own releases. | [Extension model](extension-model.md) |
| Release | A tagged version of a repository whose contract is its `dist/` folder with `manifest.json`, `SHA256SUMS`, licence texts and `REUSE.toml`. | [Releases](releases.md) |
| Manifest | `dist/manifest.json`: every file of a release with its SHA-256 and size, and the files that must be executable. | [Releases](releases.md#the-dist-contract) |
| Vendor | To copy a release unchanged into a repository (by default below `external/`) and check it against its manifest, instead of copying single files by hand. | [Releases](releases.md#the-dist-contract) |
| Version source | The one file `VERSION` next to the sources of a release; no other file repeats the version. | [Releases](releases.md#version-source) |
| Placement | Where a brand or a design system lives: **separate**, in a repository of its own, or **embedded**, in `design/` of the one product that uses it. Separate always means a repository of its own. | brand-base `spec/architecture.md`, design-system-base `spec/outputs.md` |
| Own name | A name an organisation adds in a registered place; it starts with `X-` (rule IDs and families) or `x-` (everything else). | [Extension model](extension-model.md#prefixes) |
| Extension point | A registered place where an organisation adds its own items. | [Extension model](extension-model.md) |
| Findings | The results of a tool: one per line for people, or one JSON object with `--json`; each has a level, where, a message and a hint. | [Tooling](tooling.md#findings) |
| Check | A small program that a tool runs for one repository and whose findings join the tool's own, such as a kit component of kind `check` in the handbook's audit. | [Tooling](tooling.md#checks) |
| Operator | The person who instructs an agent or does the work in a repository. | [Profiles](https://github.com/openconventions/handbook-base/blob/main/spec/profiles.md#precedence) |

## Handbook (handbook-base)

| Term | Meaning | Details |
| --- | --- | --- |
| Catalogue | The versioned set of general rules that handbook-base publishes, grouped into packs. | [Rules](https://github.com/openconventions/handbook-base/blob/main/spec/rules.md) |
| Rule | One requirement with a stable ID, a level, a revision and a reason. | [Rules](https://github.com/openconventions/handbook-base/blob/main/spec/rules.md) |
| Level | `MUST`, `SHOULD` or `MAY`, with the meaning of BCP 14. | [Rules](https://github.com/openconventions/handbook-base/blob/main/spec/rules.md#fields) |
| Revision | The number of a rule's meaning; it rises when the rule is refined, tightened, loosened or changes level, not for wording. | [Rules](https://github.com/openconventions/handbook-base/blob/main/spec/rules.md#fields) |
| Pack | A named group of rule families that an organisation adopts as a whole, such as `core` or `software`. | [Profiles](https://github.com/openconventions/handbook-base/blob/main/spec/profiles.md#packs-and-new-rules) |
| Family | The upper-case part of a rule ID (`SEC` in `SEC-4`); every family belongs to one pack and one area. | [Rules](https://github.com/openconventions/handbook-base/blob/main/spec/rules.md#ids) |
| Area | A subject of the built handbook with one file for agents and one for people, such as `security`. | [Profiles](https://github.com/openconventions/handbook-base/blob/main/spec/profiles.md#build-output) |
| Parameter | A declared variable of a rule or kit component with a default, set in `[params]` of `handbook.toml`. Setting one is never a deviation. | [Rules](https://github.com/openconventions/handbook-base/blob/main/spec/rules.md#parameters) |
| Profile | The organisation's selection of packs, parameter values, own rules and deviations, kept in `handbook.toml` of its handbook repository; the same idea as an OSCAL profile. | [Profiles](https://github.com/openconventions/handbook-base/blob/main/spec/profiles.md) |
| Own rule | A rule an organisation adds; its ID starts with `X-`, and it is canonical in the handbook's language. | [Profiles](https://github.com/openconventions/handbook-base/blob/main/spec/profiles.md#own-rules) |
| Amendment | A file `amend/<ID>.<lang>.md` of a handbook profile that adds the organisation's details to a catalogue rule; on a `MUST` rule it may only add obligations. Its one-line `short` appears after the rule's own where the rule is in the agents' core. | [Profiles](https://github.com/openconventions/handbook-base/blob/main/spec/profiles.md#amendments) |
| Canonical file | The one file of a rule with the full front matter: English for the catalogue, the handbook's language for own rules; translations carry only `id`, `revision`, `title` and `short`. | [Rules](https://github.com/openconventions/handbook-base/blob/main/spec/rules.md#file-format) |
| Deviation | Not following a rule: an explanation for a `SHOULD` rule or an exception for a `MUST` rule. | [Deviations](https://github.com/openconventions/handbook-base/blob/main/spec/deviations.md) |
| Explanation | The reason why an organisation or a repository does not follow a `SHOULD` rule ("comply or explain"). | [Deviations](https://github.com/openconventions/handbook-base/blob/main/spec/deviations.md#explanations) |
| Exception | A registered permission not to follow a `MUST` rule, with its reason; an end date, the risk and who approved it are optional. | [Deviations](https://github.com/openconventions/handbook-base/blob/main/spec/deviations.md#exceptions) |
| Repository declaration | `repository.toml` of a repository: its name, repository kinds, visibility and deselected kit components. | [Profiles](https://github.com/openconventions/handbook-base/blob/main/spec/profiles.md#repository-declaration) |
| Repository kind | What a repository holds: `code`, `docs`, `assets`, `data` or `infra`; rules and kit components name the kinds they apply to. | [Profiles](https://github.com/openconventions/handbook-base/blob/main/spec/profiles.md#repository-declaration) |
| Kit | The files besides rules that a handbook release carries, one kit component per folder. | [Kit](https://github.com/openconventions/handbook-base/blob/main/spec/kit.md) |
| Kit component | One part of the kit, such as an agent skill, a hook or a template; never a part of a user interface. | [Kit](https://github.com/openconventions/handbook-base/blob/main/spec/kit.md#components) |
| Component kind | What a kit component is: `skill`, `hook`, `config`, `template`, `workflow`, `script`, `check` or an own `x-` kind. | [Kit](https://github.com/openconventions/handbook-base/blob/main/spec/kit.md#components) |
| Delivery | How a kit component reaches a repository: **reference**, a link into the vendored release, **scaffold**, a copy that then belongs to the repository, or **fetched**, read from the handbook's repository by a tool such as an update service. | [Kit](https://github.com/openconventions/handbook-base/blob/main/spec/kit.md#delivery) |
| Agents' core | `agents/handbook.md` of a handbook release, linked to `.agents/handbook.md` in every repository. | [Profiles](https://github.com/openconventions/handbook-base/blob/main/spec/profiles.md#build-output) |
| Audit | The check of the organisation's deviations and of its repositories against the handbook, with the conformance report. | [Deviations](https://github.com/openconventions/handbook-base/blob/main/spec/deviations.md#audit-and-conformance-report) |

## Brand (brand-base)

| Term | Meaning | Details |
| --- | --- | --- |
| Identity file | `identity.json`: the registry of a brand's assets, colours, fonts and web sources. | brand-base, `spec/identity.md` |
| Slug | The lower-case name of a brand at the start of every file name, such as `example`. | brand-base, `spec/naming.md` |
| Asset | One artwork of the brand from one SVG source, exported in the formats the release needs. | brand-base, `spec/assets.md` |
| Asset kind | What an artwork is: `logo`, `symbol`, `wordmark`, `monogram`, `badge` or `seal`. | brand-base, `spec/naming.md` |
| Layout | How an artwork is arranged: `horizontal`, `stacked` or `compact`. | brand-base, `spec/naming.md` |
| Treatment | How an artwork is coloured: `color`, `mono` (one single colour other than black or white), `black`, `white` or `grayscale` (shades of grey). | brand-base, `spec/designers.md` |
| Surface (brand) | The background an asset is made for, in its file name: `on-light`, `on-dark`, `on-brand-<palette>`, `on-photo`, `on-any`. | brand-base, `spec/naming.md` |
| Logo variant | One combination of asset kind and treatment; `logo` and `symbol` in `color`, `black` and `white` are the six recommended variants, of which a brand needs only its primary logo. | brand-base, `spec/assets.md` |
| Collection | A set of files of one collection kind (`icons`, `patterns`, `images`, `office` or an own `x-` kind) that the release ships below `<kind>/`. | brand-base, `spec/assets.md` |
| Brand role | One of the five colours `text`, `brand`, `on-brand`, `brand-text` and `focus`, per context, with checked contrast. | brand-base, `spec/colour.md` |
| Context (brand) | A background the brand supports for its roles: `light`, and `dark` if it has one. | brand-base, `spec/colour.md` |
| Platform profile | A versioned list of the files a brand needs on a platform, such as `web-2026`, named in `web.profile`; own ones start with `x-`. | brand-base, `spec/identity.md` |
| Parent and child brand | A brand that names another brand's release as its `parent`, with the `relation` between them, such as `sub`. | brand-base, `spec/architecture.md` |

## Design system (design-system-base)

| Term | Meaning | Details |
| --- | --- | --- |
| Token | A named design value in the DTCG format, such as a colour or a spacing step. | design-system-base, `spec/vocabulary.md` |
| Tier | `primitive` tokens (brand colours, raw scales) feed references only; `semantic` tokens are what products use; an optional `component` tier names values of UI components. | design-system-base, `spec/modes.md` |
| Vocabulary | The shared names of semantic tokens: categories, roles, intents, emphases, variants and states. | design-system-base, `spec/vocabulary.md` |
| Category | The first part of a semantic token path, such as `surface`, `content` or `border`. | design-system-base, `spec/vocabulary.md` |
| Role (design system) | A name of the vocabulary within a category, such as `surface.raised`; brand roles feed them. | design-system-base, `spec/vocabulary.md` |
| Intent | A meaning of colour, such as `action`, `danger` or `success`, combined with emphasis, variant and state. | design-system-base, `spec/vocabulary.md` |
| Emphasis | How strong an intent appears: `subtle`, `default` or `strong`. | design-system-base, `spec/vocabulary.md` |
| Token variant | A form of a role or intent for another use, such as `text` in `danger.text`. | design-system-base, `spec/vocabulary.md` |
| State | The interaction state at the end of a token path: `rest`, `hover`, `pressed`, `selected`, `disabled` or `focus`. | design-system-base, `spec/vocabulary.md` |
| Mode | A way the design system can look, such as dark or high contrast; it is set by a modifier. | design-system-base, `spec/modes.md` |
| Modifier | A dimension of modes in the DTCG resolver, such as `colorScheme` or `contrast`, with a default context. | design-system-base, `spec/modes.md` |
| Context (design system) | One value of a modifier, such as `dark` of `colorScheme` or `high` of `contrast`. | design-system-base, `spec/modes.md` |
| Permutation | One combination of a context of every modifier; checks run in every permutation. | design-system-base, `spec/modes.md` |
| Contrast pair | A foreground and a background token whose contrast ratio the build checks in every permutation. | design-system-base, `spec/checks.md` |
| UI component | A building block of a user interface, such as a button or a dialog; the design system documents its interaction contract, and products build it. Not a kit component. | design-system-base, `spec/contents.md` |

## Words with more than one meaning

| Word | Say instead | Because |
| --- | --- | --- |
| kind | repository kind, component kind, asset kind, collection kind | Each base classifies something else. |
| component | kit component (handbook) or UI component (design system) | A kit component is a file of the handbook release, a UI component a part of a product. |
| profile | profile (the handbook's `handbook.toml`), platform profile (brand); never for separate or embedded | Separate and embedded are a placement. |
| surface | surface (brand: the background in an asset's file name); `surface.*` tokens (design system: the role group of backgrounds) | The brand names what an artwork sits on, the design system what a product paints. |
| context | brand context (`light`, `dark` of the brand roles); modifier context (design system) | A brand has at most two contexts; a design system has one per modifier value. |
| variant | logo variant (brand), token variant (design system); for building blocks, the variants of a UI component | Three different things share the word. |
| mode, modifier, context, permutation | as defined above | A mode is what people see; the modifier and its contexts are how it is declared; a permutation is one combination. |
| role | brand role (five colours), design-system role (a vocabulary name) | Brand roles feed design-system roles. |
