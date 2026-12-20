# Tooling

> Copy of `spec/tooling.md` of the release openconventions/common 0.1.0, shipped with this release; do not edit it. The source is the repository openconventions/common.

This contract is shared by the tools of every base repository of Open Conventions (`handbook.py`,
`brand.py`, `ds.py`) and by tools that organisations build on them, so that people and agents read
the results of all of them the same way.

## Commands

- A tool SHOULD offer `init <dir>`, which writes a minimal skeleton that passes `check` and
  `build` as soon as the base is vendored, and never replaces an existing file.
- `check` validates, `build` writes the release into `dist/` after the same checks, and
  `build --check` compares a fresh build with an existing one. Further commands, such as `apply`
  and `audit` of the handbook, follow the same rules.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | The command ran and found no errors; warnings and notes may exist. |
| 1 | The command ran and found at least one error. |
| 2 | Usage error (unknown command or option, missing argument, a target that is not a folder), or the tool could not run (missing dependency, unreadable files, an internal fault). |

## Findings

Without options a tool writes text for people: one line per finding,
`<level>: <where>: <message>`, followed by an indented line `hint: <how to fix it>` when the
finding has a hint. Findings go to stderr and a closing summary to stdout, as command-line
tools usually do. Output is UTF-8 on every system, and a hint that points to the specification
names the file in the vendored release of the base, so it matches the version in use.

With `--json`, every command MUST print exactly one JSON object to stdout, valid against
[`findings.schema.json`](../../schemas/common/v1/findings.schema.json), and nothing else; diagnostics such
as a traceback MAY go to stderr. Its exit code is the same as without `--json`, and `ok` is `true`
exactly when no finding is an error. A usage error is reported in the same object, with the
command line as `where`.

<!-- validate: findings.schema.json -->
```json
{
  "tool": "handbook.py",
  "version": "0.1.0",
  "command": "check",
  "target": ".",
  "ok": false,
  "findings": [
    {
      "level": "error",
      "where": "handbook.toml",
      "message": "params.git_autonomy: 'everything' is not one of propose, local, branch, merge",
      "hint": "Set params.git_autonomy in handbook.toml to one of propose, local, branch, merge."
    },
    {
      "level": "note",
      "where": "locales",
      "message": "no labels for 'fr', using 'en'"
    }
  ]
}
```

| Field | Meaning |
| --- | --- |
| `tool`, `version` | The tool's file name and the version of the base release it belongs to. |
| `command`, `target` | The command and the folder it worked on, as given. |
| `level` | `error`: must be fixed, the command fails; `warning`: should be looked at; `note`: information, such as a fallback or a file written. |
| `where` | The file, relative to the target where possible (never an absolute path when a relative one exists) and optionally with `:<line>`, or the area the finding is about. |
| `message` | What is wrong or what happened. |
| `hint` | How to fix it: one sentence that names the file and the field. Every error that an adopter can fix SHOULD carry one. |

Reports beyond the findings, such as the conformance report of the handbook's audit, go to files
named by options, never into stdout next to the findings object. The schema is a versioned
contract: the bases vendor it from `common` with the release library, and a new optional field is
a minor change.
