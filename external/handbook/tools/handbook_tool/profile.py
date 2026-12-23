"""A profile with its catalogue, loaded and checked (Handbook), and a built handbook release in its
place (ReleaseHandbook)."""

import json
import os
import re
from pathlib import Path

import oc_release

from .base import (
    AMENDMENT_HINT, APPLIES, BUILTIN_PARAMS, CANONICAL, CATALOGUE_HINT, DEFAULT_HANDBOOK_DIR, DEFAULT_REFERENCE,
    KIT_FILE, PARAM, QUOTED_PARAM, RESERVED_AREAS, RULE_FILE, RULE_FORMAT_HINT, RULE_ID, SHORT_LENGTH, TOOL_ROOT,
    TRANSLATION_KEYS, VENDOR_HINT, VERSION, Findings, spec_doc,
)
from .build import Rendering
from .check import ProfileChecks, order_matches
from .files import front_matter, load_schemas, parse_amendment_file, parse_rule_file, read_toml, safe_path, validate
from .labels import Locale, one_full_stop
from .model import Component, InRepository, Rule
from .text import LEGEND_PLACES, candidates, is_sentence


class Handbook(ProfileChecks, Rendering):
    """A profile with its catalogue, loaded and checked against the schemas and the spec."""

    def __init__(self, profile_dir):
        self.dir = Path(profile_dir).resolve()
        self.source = None
        self.findings = Findings()
        self.profile, self.deviations, self.catalog = {}, {}, {}
        self.rules, self.components = {}, {}
        self.version = self.catalogue_version = None
        self.declared = {}  # parameter name -> declaration, from rules and kit components
        self.rule_params = set()  # names declared by rules
        self.own_area_titles = {}
        self.pages = {}  # key -> (title, text), of the catalogue and of pages/<key>.md
        self.amendments = {}  # rule ID -> the amendment of amend/<ID>.<lang>.md in the handbook's language
        self.pack_texts = {}  # rule ID -> {(pack, language): text} of the catalogue's texts of adopted packs
        self.amendment_texts = []  # (file, text) of every file in amend/, for the check of emojis
        self.retitled = []  # catalogue areas with a title of the organisation
        self.executable = set()
        self._localised = {}
        self.loaded = self._load()

    def rel(self, path):
        """A path as findings show it: relative to the profile folder, also for the catalogue."""
        try:
            return Path(os.path.relpath(path, self.dir)).as_posix()
        except ValueError:  # another drive on Windows
            return Path(path).as_posix()

    @property
    def packs(self):
        return self.profile.get("packs", [])

    @property
    def organisation(self):
        return self.profile["organisation"]["name"]

    @property
    def copyright(self):
        """The organisation's copyright lines, for its part of the release."""
        lines = self.profile["organisation"]["copyright"]
        return [lines] if isinstance(lines, str) else list(lines)

    @property
    def release(self):
        return {"name": self.profile["release"], "version": self.version}

    def in_handbook(self, rule):
        return rule.meta["pack"] in self.packs and rule.meta["status"] in APPLIES

    def in_core(self, rule):
        """Whether the agents' core has the rule's line (spec/profiles.md, two audiences): every MUST rule,
        the rules the catalogue marks, and what settings.core of handbook.toml adds or removes."""
        if rule.level == "MUST" or self.setting("core", "rules", "marked") == "all":
            return True
        return (rule.id in self.setting("core", "add", [])
                or (rule.meta.get("core", False) and rule.id not in self.setting("core", "remove", [])))

    def retired_ids(self):
        """{ID: reason} of every retired ID: those of catalog.toml and of retired in handbook.toml, and the
        rules whose status is retired (their reason is empty), so that an entry about one is a note."""
        found = {rule.id: "" for rule in self.rules.values() if rule.meta["status"] == "retired"}
        found.update(self.retired)
        return dict(sorted(found.items()))

    def handbook_rule(self, rule_id, where, entry="the entry"):
        """The rule if it is part of this handbook; reports an error for an unknown ID, a note for a retired
        rule, whose entry an update leaves behind and which breaks nothing, and a warning for another rule
        outside the handbook, such as one of a pack it does not adopt."""
        rule = self.rules.get(rule_id)
        file = where.split(":")[0]
        retired = rule_id in self.retired or (rule is not None and rule.meta["status"] == "retired")
        if retired:
            successors = (rule.meta.get("replaced_by", []) if rule is not None else [])
            reason = f" ({self.retired[rule_id]})" if self.retired.get(rule_id) else ""
            self.findings.note(where, f"{rule_id} is retired{reason}, so the entry does nothing and the build leaves "
                               "it out", f"Remove {entry} from {file}"
                               + (f", or move what it says to {', '.join(successors)}, which replace "
                                  f"{rule_id}." if successors else "."))
            return None
        if rule is None:
            self.findings.error(where, f"{rule_id} is not a rule of the catalogue or of the profile",
                                f"Correct the rule ID {rule_id} in {file}, or remove {entry}.")
        elif not self.in_handbook(rule):
            adopted = rule.meta["pack"] in self.packs
            reason = (
                f"its pack '{rule.meta['pack']}' is not adopted"
                if not adopted
                else f"its status is '{rule.meta['status']}'"
            )
            hint = (f"Add '{rule.meta['pack']}' to packs in handbook.toml, or remove {entry} from {file}."
                    if not adopted else f"Remove {entry} from {file}; the rule is no longer part of a handbook.")
            self.findings.warning(where, f"{rule_id} is not part of this handbook: {reason}, so the entry does "
                                  "nothing", hint)
            rule = None
        return rule

    def param(self, name, default, seen=()):
        """The profile's value of a parameter, else its default; a default `{{other}}` is the value of the
        parameter other (spec/rules.md), such as commit_language, which follows prose_language."""
        params = self.profile.get("params", {})
        if name in params:
            return params[name]
        match = DEFAULT_REFERENCE.match(default) if isinstance(default, str) else None
        other = match[1] if match else None
        if other in self.declared and other not in seen and other != name:
            return self.param(other, self.declared[other]["default"], (*seen, name))
        return default

    def param_values(self, rule):
        return {
            name: self.param(name, spec["default"]) for name, spec in rule.meta.get("params", {}).items()
        }

    def fill(self, text, json_text=False):
        """Fills in {{parameters}} of rules and kit components with the profile's values. A value that is no
        text, such as a list, is written as JSON, and in quotes, "{{name}}", together with them, so that a
        JSON template stays valid JSON (spec/kit.md); with json_text, the template is JSON, so a text value
        is escaped as a JSON string."""
        def value(match, quoted=False):
            name = match[1].strip()
            if name in BUILTIN_PARAMS:
                found = self.builtin(name)
            elif name not in self.declared:
                return match[0]
            else:
                found = self.param(name, self.declared[name]["default"])
            if not isinstance(found, str):
                return json.dumps(found, ensure_ascii=False)
            if json_text:
                found = json.dumps(found, ensure_ascii=False)[1:-1]
            return f'"{found}"' if quoted else found

        filled = PARAM.sub(value, QUOTED_PARAM.sub(lambda match: value(match, quoted=True), text))
        return one_full_stop(filled, self.organisation)

    def builtin(self, name):
        """The value of a built-in parameter: release_version from VERSION, the others from handbook.toml."""
        organisation = self.profile["organisation"]
        return {"release_version": self.version, "release_name": self.profile["release"],
                "organisation": organisation["name"], "licence": organisation["licence"],
                "copyright": self.copyright[0],
                "repositories": organisation.get("repositories", "https://git.example.com/<organisation>").rstrip("/"),
                }[name]

    def handbook_dir(self):
        value = str(self.param("handbook_dir", DEFAULT_HANDBOOK_DIR))
        return value if value.endswith("/") else value + "/"

    def parameter_table(self):
        """{name: {value, enum, order, per_repository, rules}} of the parameters that the rules of the
        handbook declare, with the handbook's value; enum, order and per_repository only where declared."""
        table = {}
        for rule in self.handbook_rules():
            for name, spec in rule.meta.get("params", {}).items():
                entry = table.setdefault(name, {"value": self.param(name, spec["default"]),
                                                **{key: spec[key] for key in ("enum", "order") if key in spec},
                                                "rules": []})
                if spec.get("per_repository") or self.declared.get(name, {}).get("per_repository"):
                    entry["per_repository"] = True
                entry["rules"].append(rule.id)
        return table

    def validate(self, name, data, where):
        return validate(self.schemas, self.registry, name, data, where, self.findings)

    def locale(self, findings, lang=None):
        own = self.dir / "locales"
        return Locale([own if own.is_dir() else None, self.source / "locales"],
                      lang or self.profile["standard"]["language"], findings)

    def kit_components(self):
        """The components of this handbook: those of the adopted packs, catalogue first, without
        the catalogue components that an own component replaces."""
        chosen = [c for c in self.components.values() if c.meta["pack"] in self.packs]
        left_out = {c.meta["replaces"] for c in chosen if "replaces" in c.meta} | self.kit_deselected()
        chosen = [c for c in chosen if c.id not in left_out]
        return sorted(chosen, key=lambda c: (c.origin != "catalogue", c.id))

    def kit_deselected(self):
        """Catalogue components that the organisation leaves out of its handbook (kit.deselect)."""
        return set(self.profile.get("kit", {}).get("deselect", []))

    def targets(self, component):
        """[(file in the release, path in the repository)] with parameters filled in; the first is
        InRepository for a target that links to a folder of the repository."""
        return [
            (f"kit/{component.id}/{target['source']}" if "source" in target else
             InRepository(safe_path(self.fill(target["link"])) or target["path"]) if "link" in target else target["release"],
             safe_path(self.fill(target["path"])))
            for target in component.path_targets()
        ]

    def generated_paths(self):
        """The files of the release that the build writes for rules, which targets may link to."""
        areas = [*self.area_keys(self.handbook_rules()), *getattr(self, "pages", {})]
        return {"agents/handbook.md", "docs/handbook.md", "docs/deviations.md", "rules.json",
                *(f"{folder}/{area}.md" for folder in ("agents", "docs") for area in areas)}

    def _load(self):
        f = self.findings
        self.profile = read_toml(self.dir / "handbook.toml", f, "handbook.toml")
        if self.profile is None:
            return False
        source = self.profile.get("standard", {}).get("source")
        if not isinstance(source, str):
            f.error("handbook.toml", "standard.source is missing",
                    'Add source = "external/handbook-base" under [standard] in handbook.toml.')
            return False
        self.source = (self.dir / source).resolve()
        if not (self.source / "catalog" / "catalog.toml").is_file():
            f.error("handbook.toml", f"standard.source: no catalog/catalog.toml in {self.rel(self.source)}",
                    f"Vendor handbook-base into {source} (vendir sync with vendir.yml, or a copy of the "
                    "dist/ folder of a release), or correct standard.source in handbook.toml.")
            return False
        self.schemas, self.registry = load_schemas(self.source)
        if self._old_forms():
            return False
        if not self.validate("handbook.schema.json", self.profile, "handbook.toml"):
            return False
        version = self.dir / "VERSION"
        if not version.is_file():
            f.error("VERSION", "is missing; it holds the version of the handbook release",
                    "Create VERSION next to handbook.toml with the version of the next release, such as 0.1.0.")
            return False
        self.version = version.read_bytes().decode("utf-8", "replace").strip()
        if not VERSION.match(self.version):
            f.error("VERSION", f"'{self.version}' is not a version X.Y.Z without leading zeros",
                    "Write the version of the next release, such as 1.0.0, as the only line of VERSION.")
            return False
        self._check_changelog()
        if (self.dir / "exceptions.toml").exists():
            self.deviations = read_toml(self.dir / "exceptions.toml", f, "exceptions.toml")
            if self.deviations is None or not self.validate(
                "exceptions.schema.json", self.deviations, "exceptions.toml"
            ):
                return False
        self.catalog = read_toml(self.source / "catalog" / "catalog.toml", f, "catalog/catalog.toml")
        if self.catalog is None:
            return False
        catalogue_version = self.source / "VERSION"
        if not catalogue_version.is_file():
            f.error("handbook.toml", f"standard.source: no VERSION in {self.rel(self.source)}, the catalogue's "
                    "version",
                    CATALOGUE_HINT)
            return False
        self.catalogue_version = catalogue_version.read_text(encoding="utf-8").strip()
        self._check_source()
        self._load_structure()
        self._load_rules(self.source / "catalog" / "rules", "catalogue")
        self._load_pack_texts(self.source / "catalog" / "packs")
        self._load_rules(self.dir / "rules", "own")
        self._load_own_translations()
        self._load_components(self.source / "kit", "catalogue")
        self._load_components(self.dir / "kit", "own")
        self._assign_areas()
        self._check_profile()
        self._load_pages()
        self._load_amendments()
        self._check_kit()
        self._check_locales()
        self._check_licences()
        self._check_deviations()
        self._check_audiences()
        self._check_core_choice()
        self._check_core_size()
        return True

    def _old_forms(self):
        """Whether handbook.toml has a form of before 0.7.0; an error says what replaces it."""
        release, kit = self.profile.get("release"), self.profile.get("kit")
        found = []
        if isinstance(release, dict):
            found.append(("[release] is now one line", f'Remove [release] and write release = "{release.get("name", "")}" '
                          "above the first table of handbook.toml, next to packs."))
        if isinstance(kit, dict) and "strict" in kit:
            found.append(("kit.strict no longer exists: a check says itself whether its errors count",
                          "Remove strict from [kit] in handbook.toml; update-gate and workflow-pins report errors now."))
        if "max_words" in self.setting_table("core"):
            found.append(("settings.core.max_words no longer exists", "Remove max_words from [settings.core] in handbook.toml."))
        if "markdown_max_line_length" in self.profile.get("params", {}):
            found.append(("params.markdown_max_line_length no longer exists: .editorconfig belongs to each repository",
                          "Remove it from [params] in handbook.toml and set the length in .editorconfig."))
        for pack in {"data", "research-data"} & set(self.profile.get("packs", [])):
            found.append((f"the pack {pack} no longer exists: its rules are retired",
                          f'Remove "{pack}" from packs, and write what you still need of it as own rules.'))
        for message, hint in found:
            self.findings.error("handbook.toml", message, hint)
        return bool(found)

    def setting_table(self, name):
        table = self.profile.get("settings", {})
        table = table.get(name, {}) if isinstance(table, dict) else {}
        return table if isinstance(table, dict) else {}

    def _choose_defaults(self):
        """default_when of a component's option: another default where a parameter has a certain value, such as
        the triggers of the check workflow, which follow from ci_runs."""
        for spec in self.declared.values():
            for case in spec.get("default_when", []):
                other = self.declared.get(case["param"])
                if other and self.param(case["param"], other["default"]) == case["value"]:
                    spec["default"] = case["default"]
                    break

    def _load_structure(self):
        """Packs, families and areas of catalog.toml."""
        f = self.findings
        self.family_pack, self.family_area = {}, {}
        for pack, info in self.catalog.get("packs", {}).items():
            for family in info.get("families", []):
                if family in self.family_pack:
                    f.error("catalog/catalog.toml", f"family {family} belongs to two packs", CATALOGUE_HINT)
                self.family_pack[family] = pack
        for area, info in self.catalog.get("areas", {}).items():
            for family in info.get("families", []):
                if family in self.family_area:
                    f.error("catalog/catalog.toml", f"family {family} belongs to two areas", CATALOGUE_HINT)
                self.family_area[family] = area
        for family in self.family_pack:
            if family not in self.family_area:
                f.error("catalog/catalog.toml", f"family {family} has no area", CATALOGUE_HINT)
        self.families = list(self.family_pack)
        self.retired = {}  # rule ID -> reason: IDs that are never assigned again
        retired = self.catalog.get("retired", [])
        for entry in retired if isinstance(retired, list) else [retired]:
            if not (isinstance(entry, dict) and isinstance(entry.get("id"), str) and RULE_ID.match(entry["id"])
                    and not entry["id"].startswith("X-") and isinstance(entry.get("reason"), str)
                    and is_sentence(entry["reason"])):
                f.error("catalog/catalog.toml", f"retired: {entry!r} is not {{ id = \"<ID>\", reason = \"…\" }} "
                        "with a reason of one full sentence", CATALOGUE_HINT)
                continue
            self.retired[entry["id"]] = entry["reason"]
        for entry in self.profile.get("retired", []):
            where = f"handbook.toml: retired {entry['id']}"
            if not entry["reason"].strip():
                f.error(where, "the reason is empty",
                        f"Write in reason of the retired ID {entry['id']} in handbook.toml why the rule is given up.")
            if entry["id"] in self.retired:
                f.error(where, f"{entry['id']} is retired twice",
                        f"Keep one entry of {entry['id']} in retired of handbook.toml.")
            self.retired[entry["id"]] = entry["reason"]

    def _load_rules(self, root, origin):
        f = self.findings
        if not root.is_dir():
            return
        found = {}
        for path in sorted(root.rglob("*.md")):
            match = RULE_FILE.match(path.name)
            if not match or path.parent.parent != root:
                f.error(self.rel(path), "rule files are named <family>/<ID>.<lang>.md",
                        "Move the file to rules/<family>/<ID>.<lang>.md, for example rules/hw/X-HW-1.en.md.")
                continue
            try:
                meta, sections = parse_rule_file(path)
            except ValueError as error:
                f.error(self.rel(path), str(error), RULE_FORMAT_HINT.format(spec=spec_doc("rules.md")))
                continue
            found.setdefault(match["id"], {})[match["lang"]] = (path, meta, sections)
        language = self.profile["standard"]["language"]
        for rule_id, files in found.items():
            # The catalogue is canonical in English. An organisation writes its own rules in the
            # language of its handbook: the one file with the full front matter is the canonical one.
            if origin == "catalogue":
                lang = CANONICAL if CANONICAL in files else None
            else:
                full = sorted(lang for lang, (_, meta, _) in files.items() if set(meta) - TRANSLATION_KEYS)
                if len(full) > 1:
                    for lang in full:
                        f.error(self.rel(files[lang][0]), f"{rule_id} has a full front matter in "
                                f"{', '.join(full)}; only its canonical file has one",
                                f"Keep the full front matter in the file in the handbook's language "
                                f"({rule_id}.{language}.md) and only id, revision, title and short in the others.")
                    continue
                lang = full[0] if full else None
            if lang is None:
                for path, _, _ in files.values():
                    if origin == "catalogue":
                        f.error(self.rel(path), f"translation without a canonical {rule_id}.{CANONICAL}.md",
                                CATALOGUE_HINT)
                    else:
                        f.error(self.rel(path), f"translation without a canonical file of {rule_id}",
                                f"Write {rule_id} with its full front matter (pack, level, applies_to, revision, "
                                f"status, title, short) in the handbook's language, as {rule_id}.{language}.md "
                                f"({spec_doc('rules.md', 'own rules')}).")
                continue
            rule = self._check_canonical(rule_id, origin, *files.pop(lang))
            if rule is None:
                continue
            rule.lang = lang
            for lang, (path, meta, sections) in sorted(files.items()):
                if self._check_translation(rule, path, meta, sections):
                    rule.translations[lang] = (meta, sections)

    def _load_pack_texts(self, root):
        """catalog/packs/<pack>/<ID>.<lang>.md: what an adopted pack adds to a rule of any pack, such as how
        the reference kit follows it (spec/rules.md, texts of packs)."""
        for path in sorted(path for pack in self.packs for path in (root / pack).glob("*.md")):
            match = RULE_FILE.match(path.name)
            try:
                meta, body = parse_amendment_file(path)
            except (OSError, ValueError) as error:
                self.findings.error(self.rel(path), str(error), CATALOGUE_HINT)
                continue
            if not match or meta != {"rule": match["id"]} or match["id"] not in self.rules or not body:
                self.findings.error(self.rel(path), "is not a text <ID>.<lang>.md of a rule of the catalogue with "
                                    'only rule = "<ID>" in its front matter', CATALOGUE_HINT)
                continue
            self.pack_texts.setdefault(match["id"], {})[path.parent.name, match["lang"]] = body

    def pack_texts_of(self, rule):
        """[(pack, language, text)] of the catalogue's texts for a rule, in the handbook's language or the
        fallback, parameters filled in."""
        found, texts = [], self.pack_texts.get(rule.id, {})
        for pack in dict.fromkeys(pack for pack, _ in texts):
            lang = next(lang for lang in [*candidates(self.profile["standard"]["language"]), CANONICAL]
                        if (pack, lang) in texts)
            found.append((pack, lang, self.fill(texts[pack, lang])))
        return found

    def _load_own_translations(self):
        """translations/<lang>/<family>/<ID>.<lang>.md: the organisation's translations of catalogue rules."""
        f, root = self.findings, self.dir / "translations"
        if not root.is_dir():
            return
        for path in sorted(p for p in root.rglob("*") if p.is_file()):
            where, parts = self.rel(path), path.relative_to(root).parts
            match = RULE_FILE.match(path.name)
            if not match or len(parts) != 3 or parts[0] != match["lang"] or match["lang"] == CANONICAL:
                f.error(where, "translations are named translations/<lang>/<family>/<ID>.<lang>.md, "
                        f"in a language other than {CANONICAL}",
                        "Move the file to translations/<lang>/<family>/<ID>.<lang>.md, for example "
                        "translations/fr/doc/DOC-7.fr.md.")
                continue
            rule = self.rules.get(match["id"])
            if rule is None or rule.origin != "catalogue":
                f.error(where, f"{match['id']} is not a rule of the catalogue; translations of own rules "
                        "live next to them in rules/",
                        "Correct the rule ID in the file name, or move the translation of an own rule next "
                        "to it in rules/<family>/.")
                continue
            if parts[1] != rule.family.lower():
                f.error(where, f"belongs in the folder translations/{parts[0]}/{rule.family.lower()}/",
                        f"Move {where} into translations/{parts[0]}/{rule.family.lower()}/.")
                continue
            try:
                meta, sections = parse_rule_file(path)
            except ValueError as error:
                f.error(where, str(error), RULE_FORMAT_HINT.format(spec=spec_doc("rules.md")))
                continue
            revision = meta.get("revision")
            if isinstance(revision, int) and revision < rule.revision:
                f.warning(where, f"revision {revision} is older than revision {rule.revision} of the "
                          "catalogue rule; the build skips it and falls back, in the end to English",
                          f"Translate the changes of the catalogue rule into {where} and set "
                          f"revision = {rule.revision}.")
                continue
            if self._check_translation(rule, path, meta, sections):
                rule.own_translations[match["lang"]] = (meta, sections)

    def _load_components(self, root, origin):
        f = self.findings
        if not root.is_dir():
            return
        for folder in sorted(root.iterdir()):
            where = self.rel(folder / "component.toml")
            if not folder.is_dir() or not (folder / "component.toml").is_file():
                f.error(self.rel(folder), "the kit holds one folder per component with a component.toml",
                        f"Add a component.toml to {self.rel(folder)} ({spec_doc('kit.md')}), or move it out of kit/.")
                continue
            meta = read_toml(folder / "component.toml", f, where)
            if meta is None or not self.validate("component.schema.json", meta, where):
                continue
            cid, own = meta["id"], meta["id"].startswith("x-")
            if cid != folder.name:
                f.error(where, f"id {cid} does not match the folder name",
                        f'Set id = "{folder.name}" in {where}, or rename the folder.')
                continue
            if origin == "catalogue" and (own or meta["kind"].startswith("x-")):
                f.error(where, "catalogue components and their kinds never start with x-", CATALOGUE_HINT)
            if origin == "own":
                if not own:
                    f.error(where, "own components start with x- (for example x-device-register)",
                            f"Rename the folder and the id in {where} with the prefix x-, for example x-{cid}.")
                if meta["pack"] not in self.packs:
                    f.error(where, f"pack '{meta['pack']}' is not one of the adopted packs",
                            f"Set pack in {where} to one of {', '.join(self.packs)}, or add '{meta['pack']}' "
                            "to packs in handbook.toml.")
            elif meta["pack"] not in self.catalog.get("packs", {}):
                f.error(where, f"pack '{meta['pack']}' is not in the catalogue", CATALOGUE_HINT)
            sources = set(Component(origin, folder, meta).sources())
            run = meta.get("run")
            if run and not run.endswith(".py") and run not in meta.get("executable", []):
                f.error(where, f"run: {run} is neither a Python file nor listed in executable",
                        f'Add "{run}" to executable in {where}, or make the check a Python file (.py).')
            if origin == "catalogue" and "replaces" in meta:
                f.error(where, "only own components replace a catalogue component", CATALOGUE_HINT)
            for key in ("templated", "executable"):
                for source in meta.get(key, []):
                    if source not in sources:
                        f.error(where, f"{key}: {source} is not the source of a target",
                                f'Remove {source} from {key} in {where}, or add a target with source = "{source}".')
            for source in sorted(sources):
                path = folder / source
                if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(folder.resolve()):
                    f.error(where, f"source {source} is not a file of the component",
                            f"Add the file {source} to {self.rel(folder)}/ (a link does not count), or correct "
                            f"source in {where}.")
            for name, spec in meta.get("options", {}).items():
                if ("enum" in spec and spec["default"] not in spec["enum"]
                        and not (isinstance(spec["default"], str) and DEFAULT_REFERENCE.match(spec["default"]))):
                    f.error(where, f"default of option {name} is not one of its allowed values",
                            f"Set options.{name}.default in {where} to one of its enum values.")
                if not order_matches(spec):
                    f.error(where, f"order of option {name} does not list exactly its allowed values",
                            f"List every value of options.{name}.enum once in options.{name}.order in {where}, "
                            "from the loosest to the strictest.")
            check_only = [key for key in ("requirements", "network", "level", "aspects") if key in meta]
            if check_only and meta["kind"] != "check":
                f.error(where, f"{', '.join(check_only)}: only a component of kind check has them",
                        f"Remove {', '.join(check_only)} from {where}.")
            elif meta.get("requirements") and not (run or "").endswith(".py"):
                f.error(where, "requirements: only a Python check declares Python packages it needs",
                        f"Remove requirements from {where}, or make the check a Python file (.py).")
            self.components[cid] = Component(origin, folder, meta)

    def _assign_areas(self):
        """Own families to areas, and the organisation's titles of areas, which come before the
        catalogue's: areas.<X-FAMILY> = { key, title } or areas.<area key> = { title }."""
        own_areas, retitled, self.own_area_when = {}, [], {}
        for family, value in self.profile.get("areas", {}).items():
            if isinstance(value, dict) and "when" in value:
                self.own_area_when.setdefault(value.get("key", family), value["when"])
            if not family.startswith("X-"):
                if "title" in value:
                    self.own_area_titles[family] = value["title"]
                retitled.append(family)
                continue
            key, titles = (value, {}) if isinstance(value, str) else (value["key"], value["title"])
            own_areas[family] = key
            if titles:
                self.own_area_titles.setdefault(key, titles)
        self.own_areas = own_areas
        self.retitled = retitled
        for rule in self.rules.values():
            if rule.family in self.family_area:
                rule.area = self.family_area[rule.family]
            else:
                rule.area = own_areas.get(rule.family, "own")

    def _load_pages(self):
        """Text that is no rule, such as how a repository is created: catalog/pages/<key>.<lang>.md of the
        adopted packs and pages/<key>.md of the organisation, which replaces a page of the catalogue with the
        same key. The build writes each into agents/<key>.md and docs/<key>.md and lists it."""
        f, root, self.pages = self.findings, self.dir / "pages", {}
        self._load_catalogue_pages(self.source / "catalog" / "pages")
        areas = set(self.catalog.get("areas", {})) | set(self.own_areas.values()) | {"own"}
        for path in sorted(root.iterdir()) if root.is_dir() else []:
            where, key = self.rel(path), path.stem
            if path.suffix != ".md" or not re.match(r"^[a-z][a-z0-9-]*$", key) or not path.is_file():
                f.error(where, "pages are Markdown files pages/<key>.md with a key of lower-case letters, digits "
                        "and hyphens", "Rename the file to pages/<key>.md, such as pages/new-repository.md, or "
                        "move it out of pages/.")
                continue
            if key in RESERVED_AREAS or key in areas or key in LEGEND_PLACES or key in ("MUST", "SHOULD", "MAY"):
                reserved = sorted({*RESERVED_AREAS, *LEGEND_PLACES})
                f.error(where, f"'{key}' is the key of an area, of a generated file or of a place of the legend",
                        f"Rename {where} to a key other than an area key and {', '.join(reserved)}.")
                continue
            try:
                text = self.fill(path.read_text(encoding="utf-8").strip("\n"))
            except (OSError, UnicodeDecodeError):
                f.error(where, "is not a readable UTF-8 text", f"Save {where} as UTF-8 text.")
                continue
            if not text.startswith("# "):
                f.error(where, "does not start with its title, a heading '# …'",
                        f"Start {where} with a line '# <title>'.")
                continue
            unknown = sorted({name.strip() for name in PARAM.findall(text)})  # fill has replaced the known ones
            if unknown:
                f.warning(where, f"no parameter is named {', '.join(unknown)}; the page keeps the braces",
                          f"Correct the name in {where}, or leave it if the page shows such braces on purpose.")
            self.pages[key] = (text.split("\n", 1)[0][2:].strip(), text)

    def _load_catalogue_pages(self, root):
        """The catalogue's pages: front matter pack and, optionally, param = { <name> = <value> } for a page
        that only a value of a parameter needs, then the text with {{parameters}}."""
        texts = {}
        for path in sorted(root.glob("*.md")):
            match = re.match(r"^([a-z][a-z0-9-]*)\.([A-Za-z0-9-]+)\.md$", path.name)
            try:
                meta, lines = front_matter(path)
            except (OSError, ValueError) as error:
                self.findings.error(self.rel(path), str(error), CATALOGUE_HINT)
                continue
            text = "\n".join(lines).strip("\n")
            if not match or "pack" not in meta or set(meta) - {"pack", "param"} or not text.startswith("# "):
                self.findings.error(self.rel(path), "is not a page <key>.<lang>.md with pack, optionally param, and a "
                                    "title", CATALOGUE_HINT)
                continue
            wanted = all(name in self.declared and self.param(name, self.declared[name]["default"]) == value
                         for name, value in meta.get("param", {}).items())
            if meta["pack"] in self.packs and wanted:
                texts.setdefault(match[1], {})[match[2]] = text
        for key, found in texts.items():
            lang = next((lang for lang in [*candidates(self.profile["standard"]["language"]), CANONICAL] if lang in found),
                        None)
            if lang:
                text = self.fill(found[lang])
                self.pages[key] = (text.split("\n", 1)[0][2:].strip(), text)

    def _load_amendments(self):
        """amend/<ID>.<lang>.md: the organisation's additions to catalogue rules, one file per rule and
        language, canonical in the handbook's language and falling back like own rules
        (spec/profiles.md, amendments)."""
        f, root = self.findings, self.dir / "amend"
        if not root.is_dir():
            return
        found, language = {}, self.profile["standard"]["language"]
        spec = spec_doc("profiles.md", "amendments")
        for path in sorted(path for path in root.iterdir() if not path.name.startswith(".")):
            where, match = self.rel(path), RULE_FILE.match(path.name)  # hidden files, such as a lint setting, stay
            if not path.is_file() or not match or not RULE_ID.match(match["id"]):
                f.error(where, "amendments are files amend/<ID>.<lang>.md",
                        f"Rename it to amend/<ID>.<lang>.md, such as amend/DEP-1.{language}.md in the handbook's "
                        "language, or move it out of amend/.")
                continue
            try:
                meta, body = parse_amendment_file(path)
            except (OSError, UnicodeDecodeError):
                f.error(where, "is not a readable UTF-8 text", f"Save {where} as UTF-8 text.")
                continue
            except ValueError as error:
                f.error(where, str(error), AMENDMENT_HINT.format(where=where, spec=spec))
                continue
            if not self.validate("amendment.schema.json", meta, where):
                continue
            if meta["rule"] != match["id"]:
                f.error(where, f"rule {meta['rule']} does not match the file name",
                        f'Set rule = "{match["id"]}" in the front matter of {where}, or rename the file.')
                continue
            found.setdefault(match["id"], {})[match["lang"]] = (where, meta, body)
            self.amendment_texts.append((where, "\n".join([str(meta.get("short", "")), body])))
        for rule_id, files in found.items():
            first = next(iter(files.values()))[0]
            rule = self.rules.get(rule_id)
            if rule is not None and rule.origin == "own":
                f.error(first, f"{rule_id} is an own rule of the organisation, which changes its text in the rule "
                        "itself", f"Write the addition into {self.rel(rule.path)} and remove "
                        f"{', '.join(where for where, _, _ in files.values())}.")
                continue
            rule = self.handbook_rule(rule_id, first, entry="the file")
            if rule is None:
                continue
            lang = next((lang for lang in candidates(language) if lang in files),
                        next(iter(files)) if len(files) == 1 else None)
            if lang is None:
                f.error(first, f"the amendment of {rule_id} has files in {', '.join(files)}, but none in the "
                        f"handbook's language {language} or in {CANONICAL}",
                        f"Write the amendment in the handbook's language as amend/{rule_id}.{language}.md, with "
                        "applies_to if it has one.")
                continue
            where, meta, body = files[lang]
            if lang != language:
                f.note(where, f"no '{language}' text of the amendment of {rule_id}, using '{lang}'")
            for other, (path, other_meta, other_body) in files.items():
                extra = sorted(set(other_meta) - {"rule", "short"})
                if other != lang and extra:
                    f.error(path, f"{', '.join(extra)}: only the canonical file of an amendment, {where}, says where "
                            "it applies", f"Remove {', '.join(extra)} from the front matter of {path}; the file in the "
                            "handbook's language carries them.")
                if not other_body and not other_meta.get("short"):
                    f.error(path, "has no text below its front matter",
                            f"Write the addition to {rule_id} below the front matter of {path}, or remove the file.")
            scope = meta.get("applies_to")
            if scope and (body or meta.get("short")):
                own = rule.meta["applies_to"]
                outside = {key: [value for value in scope[key] if "all" not in own[key] and value not in own[key]]
                           for key in ("kind", "visibility")}
                if any(outside.values()):
                    named = "; ".join(", ".join(values) for values in outside.values() if values)
                    f.error(where, f"applies_to names {named}, where {rule_id} does not apply; the text of an "
                            "amendment applies only where its rule does",
                            f"Name in applies_to of {where} only kinds and visibility the rule applies to "
                            f"({'; '.join(', '.join(own[key]) for key in ('kind', 'visibility'))}); a rule for others is "
                            "an own rule.")
                    continue
            short = (meta.get("short") or "").strip()
            if "short" in meta and not short:
                f.error(where, "short is empty", f"Write in short of {where} the addition in one line, or leave it out.")
            elif len(short) > SHORT_LENGTH:
                f.warning(where, f"short has {len(short)} characters, more than the recommended {SHORT_LENGTH}",
                          f"Shorten short in the front matter of {where}.")
            if (body or short) and rule.level == "MUST":
                f.note(where, f"{rule_id} is a MUST rule: its amendment may only add obligations; loosening the "
                       "rule needs an exception in exceptions.toml")
            if body and not short and rule.level == "MUST":
                f.warning(where, f"adds to the MUST rule {rule_id} without a short, so the agents' core, which every "
                          "session loads, does not show it", f"Add short with the addition in one line to the front "
                          f"matter of {where}.")
            self.amendments[rule_id] = {"file": where, "language": lang, "text": body,
                                        **({"short": short} if short else {}),
                                        **({"applies_to": scope} if scope and (body or short) else {})}

    def licence_text(self, licence, own):
        """The text of a licence: from the organisation's LICENSES/ for own texts, else the catalogue's."""
        for folder in [*([self.dir / "LICENSES"] if own else []), self.source / "LICENSES"]:
            path = folder / f"{licence}.txt"
            if path.is_file() and path.resolve().is_relative_to(folder.parent.resolve()):  # no link out of it
                return path
        return None

    def area_keys(self, rules):
        used = {rule.area for rule in rules}
        catalogue = [key for key in self.catalog.get("areas", {}) if key in used]
        others = sorted(used - set(catalogue) - {"own"})
        return catalogue + others + (["own"] if "own" in used else [])

    def sort_key(self, rule):
        family = (0, self.families.index(rule.family), "") if rule.family in self.families else (1, 0, rule.family)
        return (family, rule.id.startswith("X-"), rule.number)

    def handbook_rules(self):
        rules = [rule for rule in self.rules.values() if self.in_handbook(rule)]
        order = {key: i for i, key in enumerate(self.area_keys(rules))}
        return sorted(rules, key=lambda rule: (order[rule.area], self.sort_key(rule)))

    def exceptions_for(self, rule_id):
        return [e for e in self.deviations.get("exception", []) if e["rule"] == rule_id]

    def explanations_for(self, rule_id):
        return [e for e in self.deviations.get("explanation", []) if e["rule"] == rule_id]

    def localised(self, rule):
        """(language, title, short, sections) in the profile's language, parameters filled in."""
        if rule.id not in self._localised:
            lang = self.profile["standard"]["language"]
            used, meta, sections = rule.lang, rule.meta, rule.sections
            for candidate in [*candidates(lang), rule.lang]:
                if candidate == rule.lang:
                    break
                found = rule.own_translations.get(candidate) or rule.translations.get(candidate)
                if found:
                    translated, sections = found
                    used, meta = candidate, {**rule.meta, **translated}
                    break
            if used != lang:
                self.findings.note(self.rel(rule.path), f"no '{lang}' translation, using '{used}'")
            values = {**self.param_values(rule), **{name: self.builtin(name) for name in BUILTIN_PARAMS}}

            def fill(text):
                return PARAM.sub(lambda m: str(values[m[1].strip()]), text)

            self._localised[rule.id] = (
                used,
                fill(meta["title"]),
                fill(meta["short"]),
                {name: fill(text) for name, text in sections.items()},
            )
        return self._localised[rule.id]

    def area_title(self, area):
        """The title of an area in the handbook's language: the organisation's, else the catalogue's."""
        own, catalogue = self.own_area_titles.get(area, {}), self.catalog.get("areas", {}).get(area, {}).get("title", {})
        for lang in candidates(self.profile["standard"]["language"]):
            for titles in (own, catalogue):
                if lang in titles:
                    return titles[lang]
        return self.text("own_area") if area == "own" else area.replace("-", " ").capitalize()

    def area_when(self, area):
        """When agents read the file of an area, in the handbook's language: the organisation's text, else
        the catalogue's, else None."""
        own, catalogue = self.own_area_when.get(area, {}), self.catalog.get("areas", {}).get(area, {}).get("when", {})
        return next((texts[lang] for lang in candidates(self.profile["standard"]["language"])
                     for texts in (own, catalogue) if lang in texts), None)

    def scope_text(self, scope):
        return self.text("scope_all") if "*" in scope else ", ".join(f"`{s}`" for s in scope)

    def setting(self, group, key, default):
        """A value of [settings.<group>] in handbook.toml, such as settings.core.form."""
        return self.profile.get("settings", {}).get(group, {}).get(key, default)

    def docs_emoji_style(self):
        """settings.docs.emoji_style, by default the organisation's parameter emoji_style (rule DOC-3), so
        that one value governs the pages people write and the pages the build writes."""
        return self.setting("docs", "emoji_style", self.param("emoji_style", "none"))

    def legend(self):
        """{place: emoji} of the pages for people: the catalogue's [legend] for the places this handbook has,
        with the entries of settings.docs.emoji before it."""
        own = self.setting("docs", "emoji", {})
        places = {"handbook", *LEGEND_PLACES, "MUST", "SHOULD", "MAY", *self.area_keys(self.handbook_rules()), *self.pages}
        return {**{key: emoji for key, emoji in self.catalog.get("legend", {}).items() if key in places}, **own}

    def emoji(self, *keys):
        """The emoji of the legend for the first of keys that has one, followed by a space, on a page
        for people with emoji_style guided; otherwise nothing."""
        if self.docs_emoji_style() != "guided":
            return ""
        legend = self.legend()
        return next((f"{legend[key]} " for key in keys if key in legend), "")

    def period_text(self, entry):
        """The scope of an entry and, as a built page cannot know today's date, when it counts."""
        scope, granted, expires = self.scope_text(entry["scope"]), entry.get("granted"), entry.get("expires")
        label = "period" if granted and expires else "period_from" if granted else "period_until" if expires else None
        return self.text(label, scope=scope, granted=granted, expires=expires) if label else scope

    def scopes_of(self, entries):
        return ", ".join(self.period_text(entry) for entry in entries)


class ReleaseHandbook:
    """A built handbook release in place of its profile: what the audit needs, read from manifest.json,
    rules.json and kit.json, so that a repository can audit itself with its vendored release."""

    def __init__(self, folder):
        self.dir = Path(folder).resolve()
        self.findings = Findings()
        self.schemas, self.registry = load_schemas(TOOL_ROOT)
        self.rules, self.deviations, self.components, self.retired = {}, {}, [], {}
        self.loaded = self._load(str(folder))

    def _load(self, where):
        f = self.findings
        hint = VENDOR_HINT.format(folder=where)
        problems = oc_release.verify(self.dir)
        for problem in problems:
            f.error(where, problem, hint)
        if problems:
            return False
        try:
            manifest = json.loads((self.dir / oc_release.MANIFEST).read_text(encoding="utf-8"))
            rules = json.loads((self.dir / "rules.json").read_text(encoding="utf-8"))
            kit = json.loads((self.dir / KIT_FILE).read_text(encoding="utf-8"))
            if not (self.validate("manifest.schema.json", manifest, f"{where}/{oc_release.MANIFEST}")
                    and self.validate("kit.schema.json", kit, f"{where}/{KIT_FILE}")):
                return False
            self.release = {"name": manifest["name"], "version": manifest["version"]}
            self.catalogue_version = rules["standard"]["version"]
            self.organisation, self.packs, self.language = rules["organisation"], rules["packs"], rules["language"]
            for entry in rules["rules"]:
                meta = {key: entry[key] for key in ("pack", "level", "applies_to", "revision", "status")}
                rule = Rule(entry["id"], entry["origin"], None, meta, {}, None)
                rule.area = entry["area"]
                self.rules[rule.id] = rule
                for deviation in entry["deviations"]:
                    item = {k: v for k, v in deviation.items() if k not in ("type", "for_current_revision")}
                    self.deviations.setdefault(deviation["type"], []).append(item)
        except (OSError, ValueError, KeyError, TypeError) as error:
            f.error(where, f"is no handbook release: {type(error).__name__}: {error}",
                    "Pass the profile folder with handbook.toml, or a handbook release built by handbook.py build.")
            return False
        self.components = [Component(entry["origin"], None, entry) for entry in kit["components"]]
        self._handbook_dir = kit["handbook_dir"]
        self._parameters = rules.get("parameters", {})
        self.retired = dict(rules.get("retired", {}))  # a release before 0.4.0 lists none
        return True

    def retired_ids(self):
        return self.retired

    def parameter_table(self):
        return self._parameters

    def validate(self, name, data, where):
        return validate(self.schemas, self.registry, name, data, where, self.findings)

    def locale(self, findings):
        folders = [folder for folder in (self.dir / "locales", TOOL_ROOT / "locales")
                   if (folder / f"{CANONICAL}.toml").is_file()]
        return Locale(folders, self.language, findings)

    def in_handbook(self, rule):
        return True  # a release holds only the rules of its handbook

    def handbook_rules(self):
        return list(self.rules.values())

    def kit_components(self):
        return self.components

    def targets(self, component):
        return [(InRepository(target["link"]) if "link" in target else target["source"], safe_path(target["path"]))
                for target in component.path_targets()]

    def handbook_dir(self):
        return self._handbook_dir

    def explanations_for(self, rule_id):
        return [e for e in self.deviations.get("explanation", []) if e["rule"] == rule_id]
