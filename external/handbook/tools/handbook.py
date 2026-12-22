#!/usr/bin/env python3
"""Checks, builds, updates, audits and applies an organisation's handbook (spec/profiles.md, spec/kit.md).

    handbook.py init <dir> --name <organisation> --licence <SPDX> --copyright <line> [options]
    handbook.py init-repository <repo-dir> --kind <kinds> --visibility private|public [options]
    handbook.py check <profile-dir> [--since <previous dist or a file of old IDs>] [--verbose]
    handbook.py build <profile-dir> [--out <dist>] [--check] [--since <previous dist or a file of old IDs>] [--verbose]
    handbook.py update <profile-dir> [<version of handbook-base>]
    handbook.py audit <profile-dir or release-dir> [<repo-dir> ...] [--report <file.json>]
                      [--markdown <file.md>] [--verbose] [--today YYYY-MM-DD] [--no-checks] [--network] [--strict] [--all]
    handbook.py apply <repo-dir> [--check]

Every command takes --json: it then prints one findings object (findings.schema.json of common)
to stdout instead of its text output. Exit codes: 0 no errors, 1 errors found, 2 usage error or the
tool could not run (spec/tooling.md of common).

The profile directory holds handbook.toml and VERSION, optionally exceptions.toml, own rules under
rules/, own labels under locales/, translations under translations/ and own kit components under
kit/. The catalogue comes from [standard].source, relative to the profile directory: a vendored
release of handbook-base, or the root of handbook-base itself; both hold catalog/, locales/, kit/,
schemas/ and LICENSES/. apply needs no profile: it reads repository.toml of the repository and the
handbook release vendored there. audit also takes a built handbook release instead of the profile,
so that a repository can audit itself with the tool its vendored handbook release ships; it runs the
checks of the release vendored in each repository (kit components of kind check).

Python 3.11 or later with jsonschema 4.18 or later. This file is the entry point; the code is in the
package handbook_tool/ next to it. Both ship next to oc_release.py and oc_tools.py of common in every
release of handbook-base and in every handbook release built from it; in the repository of
handbook-base they come from the vendored release of common in external/common/. Text files are
written with \n line endings and output is UTF-8 on every system.
"""

import sys
from pathlib import Path

sys.dont_write_bytecode = True  # running from a vendored release must not add __pycache__ to it
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    from handbook_tool.cli import main  # noqa: E402
    import oc_tools  # noqa: E402  (handbook_tool puts it on the path)
except ModuleNotFoundError as missing:
    if missing.name not in ("handbook_tool", "handbook_tool.cli"):
        raise  # handbook_tool reports its own missing modules
    # an incomplete copy of a release: exit code 2 with a finding, as tooling.md of common says
    import json

    MESSAGE = f"cannot run: the package handbook_tool/ is missing next to {Path(__file__).name}"
    HINT = ("Vendor the release again unchanged; a handbook release built by a handbook tool before the "
            "package must be rebuilt with the current handbook-base.")
    if "--json" in sys.argv:
        print(json.dumps({"tool": "handbook.py", "version": "0.0.0-unknown", "command": "", "target": "",
                          "ok": False, "findings": [{"level": "error", "where": "handbook.py",
                                                     "message": MESSAGE, "hint": HINT}]}))
    print(f"error: handbook.py: {MESSAGE}\n  hint: {HINT}", file=sys.stderr)
    sys.exit(2)

if __name__ == "__main__":
    oc_tools.utf8_output()  # also on Windows, whose console may use another code page
    sys.exit(main())
