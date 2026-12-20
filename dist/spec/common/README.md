# Shared specification

> Copy of `spec/README.md` of the release openconventions/common 0.1.0, shipped with this release; do not edit it. The source is the repository openconventions/common.

Version 0.1.0 (draft). This specification holds what every base of Open Conventions shares: how a
release looks, how tools report their results, how a base is extended and what the shared terms
mean. The specification of each base builds on it.

## Conformance language

The key words "MUST", "MUST NOT", "REQUIRED", "SHALL", "SHALL NOT", "SHOULD", "SHOULD NOT",
"RECOMMENDED", "NOT RECOMMENDED", "MAY", and "OPTIONAL" in this specification and in the
specifications of the bases are to be interpreted as described in BCP 14
([RFC 2119](https://www.rfc-editor.org/rfc/rfc2119),
[RFC 8174](https://www.rfc-editor.org/rfc/rfc8174)) when, and only when, they appear in all
capitals, as shown here.

## Documents

1. [Releases](releases.md): the release contract shared by every base repository, licences and
   versioning.
2. [Tooling](tooling.md): the exit codes and the machine-readable findings (`--json`) shared by
   the tools of every base, and the interface of checks that a tool runs.
3. [Extension model](extension-model.md): the six steps in which every base of Open Conventions
   is specialised.
4. [Glossary](glossary.md): the terms of every base, one meaning per word.

Machine-readable schemas live in [`schemas/common/v1/`](../../schemas/common/v1/).

## Reference implementation

The release library `oc_release.py` writes and verifies releases as this specification describes;
how it behaves is in [its documentation][reference-tool], `docs/reference-tool.md` of every
release of common.

[reference-tool]: https://github.com/openconventions/common/blob/main/docs/reference-tool.md
