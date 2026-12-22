# Tooling

> Copy of `spec/tooling.md` of the release openconventions/common 0.5.0, shipped with this release; do not edit it. The source is the repository openconventions/common.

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
      "message": "params.git_autonomy: 'everything' is not one of propose, edit, local, branch, merge",
      "hint": "Set params.git_autonomy in handbook.toml to one of propose, edit, local, branch, merge."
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
| `rule` | Optional: the ID of the rule the finding is about, such as a rule that a check implements. |
| `aspect` | Optional: the part of a check's subject the finding is about, such as `gate` or `safety`, one of the aspects the check declares where the runner reads it. |

Reports beyond the findings, such as the conformance report of the handbook's audit, go to files
named by options, never into stdout next to the findings object. The schema is a versioned
contract: the bases vendor it from `common` with the release library, and a new optional field is
a minor change.

## Checks

A check is a small program that another tool, the runner, starts for one repository and whose
findings join the runner's own, such as the kit components of kind `check` that the handbook's
audit runs. Organisations write them for what the bases do not check themselves, in any field: the
shape of a workflow file, a required section of a minutes template, the settings of a repository.

- A check MUST be an executable file, or a Python file (`.py`) that the runner starts with its own
  Python interpreter. A Python check SHOULD need only the standard library; one that needs more
  MUST declare its requirements where the runner reads them (for the handbook's audit,
  `requirements` of its kit component). The runner provides them in its own environment, never
  from a repository it examines, and reports a check whose requirements are missing as one that
  could not run.
- The runner starts it as `<check> <repository> --options <JSON object>`, with the absolute path of
  the repository as the only argument before the options, and with the repository as the working
  directory. The JSON object holds the check's options with the values the organisation set in its
  release; only where the release declares an option as a description of the repository, such as
  the name of its check gate (for the handbook's audit, a parameter declared per repository), the
  runner takes the repository's value instead. A check treats every option as untrusted text and
  MUST accept a missing `--options`, which stands for `{}`, so that people can run it by hand.
- A check MUST print exactly one findings object to stdout, valid against
  [`findings.schema.json`](../../schemas/common/v1/findings.schema.json), and nothing else: `tool` is its
  ID, `version` its own version or that of the release it ships with (`0.0.0` if it has none),
  `command` is `check`, `target` the repository as given, and `where` is relative to the
  repository. Diagnostics MAY go to stderr. A finding about one rule SHOULD name it in `rule`, so
  that the runner can leave out findings of rules from which the repository deviates. A check whose
  findings fall into parts that a repository may want to leave separately, such as whether a
  workflow runs the whole gate and whether it holds secrets, MAY mark each finding with one of the
  aspects it declares in `aspect`; a deviation that names the check with one aspect then leaves out
  only the findings of that aspect, and a finding without `aspect` only for a deviation that names
  the whole check.
- It MUST use the exit codes above: 0 for no errors, 1 for errors found, 2 when it could not run.
- It MUST NOT write anything, neither into the repository nor into the release it ships with;
  temporary files go to the system's temporary folder and are removed. It MUST NOT use the
  network unless it declares that it needs it where the runner reads it (for the handbook's audit,
  `network = true` of its kit component); the runner runs such a check only when the person
  running it asks for it (`audit --network`) and skips it otherwise. It SHOULD finish within
  seconds; the runner MAY stop it after a time limit.

The findings object of a check that found an error:

<!-- validate: findings.schema.json -->
```json
{
  "tool": "x-minutes-template",
  "version": "1.2.0",
  "command": "check",
  "target": "/srv/example-co/club-board",
  "ok": false,
  "findings": [
    {
      "level": "error",
      "where": "templates/minutes.md",
      "message": "has no section 'Decisions'",
      "hint": "Add a section '## Decisions' to templates/minutes.md."
    }
  ]
}
```

A check is code of the organisation that runs on the runner's machine, so the runner trusts only
its own copy: it runs checks from its own release, such as the organisation's handbook release,
never from files of a repository it examines, also not from a release that lies inside such a
repository, since whoever can change those files can also rewrite their manifest. The examined
repository is input that the check reads; it only selects which checks apply to it, and the
options come from the release, except the values that the release declares as describing the
repository, which are text and never code. The runner starts a check with a small environment,
not with its own secrets, and with a search path of only absolute folders outside the repository;
it starts a Python check isolated from the repository's and the user's modules, bounds the
output it reads and the time a check runs, and ends the check together with the processes it
started. A check MUST NOT run commands by a relative path or look for them in its working
directory: that directory is the repository, untrusted input. The limits and the environment of a
runner are its own; those of the handbook's audit are in the documentation of its tool.

The runner MUST NOT fail because of a check. It names the check in each of its findings and puts the
repository in front of `where`, so that findings of several repositories stay apart. A check that
exits with 2, runs out of time, cannot be started, prints anything other than one valid findings
object (with its ID as `tool`, `check` as `command` and the repository as `target`), or whose exit
code disagrees with `ok`, becomes one error of the runner that says so, next to the findings it
printed, if any.
