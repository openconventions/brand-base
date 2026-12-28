"""Validates the examples of the specification against their schemas, offline.

- Every fenced block in spec/*.md that follows a line `<!-- validate: <schema file> -->` is parsed
  (TOML or JSON; a rule file's front matter between `+++` lines) and validated.
- Schemas are loaded from schemas/ and from external/*/schemas/ and resolved by their `$id`, so
  references to other base repositories work without network access.
- Every other *.toml and *.json file of the repository must at least parse.

The same file lives in every base repository.
"""

import datetime
import json
import re
import sys
import tomllib
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parent.parent
MARKER = re.compile(r"^<!-- validate: (?P<schema>[\w.-]+\.schema\.json) -->$")
FENCE = re.compile(r"^```(?P<lang>\w*)$")
SKIP = {".git", "node_modules", "dist", ".direnv", "LICENSES"}


def plain(value):
    """TOML dates become ISO strings, as in JSON."""
    if isinstance(value, (datetime.date, datetime.datetime, datetime.time)):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [plain(v) for v in value]
    return value


def files(pattern):
    for path in sorted(ROOT.rglob(pattern)):
        if not SKIP.intersection(path.relative_to(ROOT).parts):
            yield path


def load_schemas():
    schemas, resources = {}, []
    for base in [ROOT / "schemas", *sorted((ROOT / "external").glob("*/schemas"))]:
        for path in sorted(base.rglob("*.schema.json")):
            schema = json.loads(path.read_text(encoding="utf-8"))
            Draft202012Validator.check_schema(schema)
            resources.append((schema["$id"], Resource.from_contents(schema)))
            if base == ROOT / "schemas":
                schemas[path.name] = schema
    return schemas, Registry().with_resources(resources)


def examples(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines):
        match = MARKER.match(line.strip())
        if not match:
            if re.match(r"<!--\s*validate\b", line.strip()):
                raise SystemExit(f"{path}:{i + 1}: not a marker of the form <!-- validate: <name>.schema.json -->")
            continue
        fence = FENCE.match(lines[i + 1].strip()) if i + 1 < len(lines) else None
        if not fence:
            raise SystemExit(f"{path}:{i + 1}: marker not followed by a fenced block")
        body = []
        for line in lines[i + 2 :]:
            if line.strip() == "```":
                break
            body.append(line)
        yield i + 1, match["schema"], fence["lang"], "\n".join(body)


def parse(lang, text):
    if text.lstrip().startswith("+++"):
        text = text.split("+++")[1]
    if lang == "toml":
        return plain(tomllib.loads(text))
    if lang == "json":
        return json.loads(text)
    raise ValueError(f"unsupported example language {lang!r}")


def main():
    schemas, registry = load_schemas()
    failures, checked = 0, 0
    for path in files("*.md"):
        if path.parts[len(ROOT.parts)] != "spec":
            continue
        for line, name, lang, text in examples(path):
            checked += 1
            where = f"{path.relative_to(ROOT)}:{line}"
            if name not in schemas:
                print(f"{where}: unknown schema {name}")
                failures += 1
                continue
            validator = Draft202012Validator(
                schemas[name], registry=registry, format_checker=FormatChecker()
            )
            for error in validator.iter_errors(parse(lang, text)):
                path_text = "/".join(map(str, error.absolute_path)) or "(root)"
                print(f"{where}: {path_text}: {error.message}")
                failures += 1
    for path in [*files("*.toml"), *files("*.json")]:
        if path.name == "flake.lock":
            continue
        try:
            if path.suffix == ".toml":
                tomllib.loads(path.read_text(encoding="utf-8"))
            else:
                json.loads(path.read_text(encoding="utf-8"))
        except (tomllib.TOMLDecodeError, json.JSONDecodeError) as error:
            print(f"{path.relative_to(ROOT)}: does not parse: {error}")
            failures += 1
    if not checked:
        print("spec/: no example is marked with <!-- validate: <name>.schema.json -->")
        failures += 1
    print(f"examples: {checked} validated, {failures} problem(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
