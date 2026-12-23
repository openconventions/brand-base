"""The paths, the version, the constants and the findings of the handbook tool.

The tool lies in tools/ of a release of handbook-base, or of a handbook release built from it, next to
oc_release.py and oc_tools.py of common; in the repository of handbook-base they come from the
vendored release of common in external/common/. Importing this module puts them on the path, and it
stops the tool with exit code 2 when Python lacks jsonschema (tooling.md of common).
"""

import json
import os
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # running from a vendored release must not add __pycache__ to it
TOOL = "handbook.py"
PACKAGE = "handbook_tool"  # the modules of the tool, in tools/ next to handbook.py
TOOL_ROOT = Path(__file__).resolve().parent.parent.parent  # holds schemas/ and VERSION next to tools/
COMMON = "external/common"  # the vendored release of common in the repository of handbook-base


def common_part(root, kind):
    """Where a part of common is below root: kind "tools" (oc_release.py and oc_tools.py) or "schemas"
    (the manifest and findings schemas). A release ships them in tools/ and schemas/common/v1/; the
    repository of handbook-base has them in its vendored external/common/."""
    root = Path(root)
    if kind == "tools":
        shipped, vendored = root / "tools", root / COMMON / "tools"
        return shipped if (shipped / "oc_release.py").is_file() else vendored
    shipped, vendored = root / "schemas" / "common" / "v1", root / COMMON / "schemas" / "v1"
    return shipped if shipped.is_dir() else vendored


sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(common_part(TOOL_ROOT, "tools"))]


def base_version():
    """The version of the handbook-base release this tool belongs to.

    In a release of handbook-base it is VERSION; in a handbook release built from it, the version of
    the base that its manifest names.
    """
    try:
        return (TOOL_ROOT / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        pass
    try:
        manifest = json.loads((TOOL_ROOT / "manifest.json").read_text(encoding="utf-8"))
        return str(manifest["standard"]["version"])
    except (OSError, ValueError, KeyError, TypeError):
        return "0.0.0-unknown"


try:
    from jsonschema import Draft202012Validator, FormatChecker  # noqa: E402, F401
    from referencing import Registry, Resource  # noqa: E402, F401
    import oc_release  # noqa: E402
    import oc_tools  # noqa: E402
except ImportError as missing:  # the tool cannot run: exit code 2, as tooling.md of common says
    message = f"cannot run: {missing}"
    if getattr(missing, "name", None) in ("oc_release", "oc_tools"):
        hint = (f"{missing.name}.py of common is missing next to {TOOL}: vendor the release again unchanged, "
                "or run vendir sync in handbook-base.")
    else:
        hint = ("The tool needs Python 3.11 or later and jsonschema 4.18 or later: pip install \"jsonschema>=4.18\" "
                "\"pyyaml>=6\" (in a virtual environment), or the dev shell of the repository.")
    if "--json" in sys.argv:
        print(json.dumps({"tool": TOOL, "version": base_version(), "command": "", "target": "", "ok": False,
                          "findings": [{"level": "error", "where": TOOL, "message": message, "hint": hint}]}))
    print(f"error: {TOOL}: {message}\n  hint: {hint}", file=sys.stderr)
    sys.exit(2)

STANDARD = "openconventions/handbook-base"
STANDARD_URL = "https://github.com/openconventions/handbook-base"
CANONICAL = "en"
APPLIES = ("active", "deprecated")  # statuses whose rules are part of a handbook
SECTIONS = ("Rule", "Why", "Example")
TITLE_LENGTH, SHORT_LENGTH = 80, 120  # recommended lengths of a title and a short text: advice, not a limit
REQUIRED_SECTIONS = ("Rule",)  # "Why" is recommended: a warning without it
TRANSLATION_KEYS = {"id", "revision", "title", "short"}
# the environment variables a check and a Git call inherit (spec/tooling.md of common)
CHECK_ENVIRONMENT = ("HOME", "TMPDIR", "TMP", "TEMP", "LANG", "LC_ALL", "LC_CTYPE", "SYSTEMROOT")
RESERVED_AREAS = {"handbook", "deviations"}  # agents/handbook.md and docs/deviations.md
REPOSITORY_FILE = "repository.toml"
DEFAULT_HANDBOOK_DIR = "external/handbook/"  # the default of the parameter handbook_dir (AGT-3)
KIT_FILE = "kit.json"
CATALOGUE_LICENCE = "CC-BY-4.0"
TOOLS_LICENCE = "Apache-2.0"  # the tools and schemas that a handbook release ships


RULE_ID = re.compile(r"^(?P<own>X-)?(?P<family>[A-Z]{2,6})-(?P<n>[1-9][0-9]*)$")
RULE_FILE = re.compile(r"^(?P<id>[^.]+)\.(?P<lang>[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*)\.md$")
# filled in by the build; nothing declares them
BUILTIN_PARAMS = ("release_version", "release_name", "organisation", "repositories", "licence", "copyright")
PARAM = re.compile(r"(?<!\$)\{\{\s*([a-z_][a-z0-9_]*)\s*\}\}")  # other {{…}} and ${{…}} stay text
QUOTED_PARAM = re.compile(r"\"\{\{\s*([a-z_][a-z0-9_]*)\s*\}\}\"")  # "{{name}}": a JSON value in a template
DEFAULT_REFERENCE = re.compile(r"^\{\{\s*([a-z_][a-z0-9_]*)\s*\}\}$")  # a default that is another parameter's value
VERSION = oc_release.SEMVER  # Semantic Versioning without leading zeros, shared by every base
LANG = re.compile(r"^[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*$")

# label: (key, values) of a finding whose message and hint are labels audit_<key> and audit_<key>_hint,
# so that the conformance report shows them in the handbook's language; code marks a finding that a
# later step of the audit may take back.
class Finding(oc_tools.Finding):
    """A finding of the shared model of common, with the code and label of the handbook tool."""

    def __new__(cls, where, message, hint=None, level="error", code=None, label=None):
        self = super().__new__(cls, where, message, hint, level)
        self.code, self.label = code, label
        return self


PLACEHOLDER = "PLACEHOLDER written by handbook.py init"  # first line of a licence text to replace
PLACEHOLDERS = (PLACEHOLDER, "Placeholder of brand.py init", "Placeholder written by ds.py init")
CATALOGUE_HINT = ("The catalogue release in standard.source is broken: vendor an unchanged release of "
                  "handbook-base again (vendir sync --lazy=false).")
VENDOR_HINT = "Vendor the release into {folder} again unchanged (vendir sync --lazy=false); never edit vendored files."


COMMON_DOCS = {"releases.md", "tooling.md", "extension-model.md", "glossary.md"}


def spec_doc(document, section=None):
    """Where a document of the specification is: in the release of handbook-base this tool belongs to,
    relative to the current folder, so that hints point into the vendored release. A document of
    common is in spec/common/ of the release, or in external/common/spec/ of the repository of
    handbook-base."""
    if document in COMMON_DOCS:
        shipped, vendored = TOOL_ROOT / "spec" / "common" / document, TOOL_ROOT / COMMON / "spec" / document
        path = shipped if shipped.is_file() else vendored
        origin = "common"
    else:
        path, origin = TOOL_ROOT / "spec" / document, "handbook-base"
    if path.is_file():
        try:
            where = Path(os.path.relpath(path)).as_posix()
        except ValueError:  # another drive on Windows
            where = path.as_posix()
    else:
        where = f"spec/{document} of {origin}"
    return f"{where} ({section})" if section else where


AMENDMENT_HINT = ("Write {where} as amend/<ID>.<lang>.md: a +++ front matter block with rule = \"<ID>\" "
                  "(and optionally short and applies_to), then the text in Markdown without first- or "
                  "second-level headings ({spec}).")
RULE_FORMAT_HINT = ("Write the file in the rule format: a +++ front matter block, then the sections "
                    "## Rule, ## Why and optionally ## Example ({spec}).")


class Findings(oc_tools.Findings):
    """Errors, warnings and notes, in the order they were found; each may carry a hint how to fix it.

    An adapter of the shared findings of common that keeps the interface of the handbook tool: add()
    takes the level first, and count(level), print(stream) and items (the findings themselves)."""

    @property
    def items(self):
        return self

    @items.setter
    def items(self, found):
        self[:] = found

    def add(self, level, where, message, hint=None, code=None, label=None):
        self.append(Finding(where, message, hint, level, code, label))

    def error(self, where, message, hint=None, code=None):
        self.add("error", where, message, hint, code)

    def warning(self, where, message, hint=None, code=None):
        self.add("warning", where, message, hint, code)

    def note(self, where, message, hint=None):
        self.add("note", where, message, hint)

    def count(self, level):
        return self.count_of(level)

    def print(self, stream, notes=True):
        """Every finding, or errors and warnings with the number of notes."""
        if notes:
            self.print_text(stream)
            return
        Findings(item for item in self if item.level != "note").print_text(stream)
        if self.count("note"):
            print(f"{self.count('note')} note(s); --verbose shows them", file=stream)


UsageError = oc_tools.UsageError  # a wrong command line, or a target the command cannot work on: exit code 2
