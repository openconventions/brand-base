"""The checks of a profile while it loads (check, and build before it writes) and of the changes
since a previous release (--since)."""

import json
import re
import tomllib
from pathlib import Path

import oc_release
from oc_tools import breaking, changelog_section, next_breaking, version_tuple

from .base import (
    BUILTIN_PARAMS, DEFAULT_REFERENCE, CANONICAL, CATALOGUE_HINT, CATALOGUE_LICENCE, KIT_FILE, LANG, PARAM, PLACEHOLDER,
    REQUIRED_SECTIONS, RESERVED_AREAS, RULE_ID, SHORT_LENGTH, STANDARD, TITLE_LENGTH, TRANSLATION_KEYS, VENDOR_HINT,
    Findings, UsageError, spec_doc,
)
from .files import placeholders, read_toml, reserved_target
from .model import Rule
from .text import LEGEND_PLACES, ONE_EMOJI, as_date, emoji_lines


class ProfileChecks:
    """The checks of a profile while Handbook loads it; a part of Handbook."""

    def _check_source(self):
        """The catalogue release in standard.source; its VERSION is the catalogue's version, which the
        profile does not repeat."""
        where = self.rel(self.source)
        if (self.source / oc_release.MANIFEST).exists():
            for problem in oc_release.verify(self.source):
                self.findings.error(where, problem, VENDOR_HINT.format(folder=where))
        elif self.source.is_relative_to(self.dir):
            # A release vendored into the handbook repository always carries its manifest.
            self.findings.error(where, f"has no {oc_release.MANIFEST}, so the vendored catalogue cannot be "
                                "verified", VENDOR_HINT.format(folder=where))
        else:
            self.findings.note(where, f"has no {oc_release.MANIFEST}: a working copy of handbook-base outside "
                               "the handbook repository, used as it is")

    def _check_changelog(self):
        """CHANGELOG.md next to handbook.toml has a section for VERSION (releases.md of common); a missing
        one is advice, because no tool reads more of it than the migration notes of --since."""
        path, version = self.dir / "CHANGELOG.md", self.version
        hint = (f"Add a section '## [{version}]' with what changed (such as Added, Changed, Deprecated, Removed, "
                "Fixed, Security, or category names of your own) to CHANGELOG.md next to handbook.toml; a major "
                "version also needs a section '### Migration'.")
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            self.findings.warning("CHANGELOG.md", "is missing; the release notes of a version are its section in it",
                                  hint)
            return
        if changelog_section(text, version) is None:
            self.findings.warning("CHANGELOG.md", f"has no section for version {version} of VERSION", hint)

    def _check_texts(self, where, meta, sections, declared, why=True):
        for name in REQUIRED_SECTIONS:
            if name not in sections:
                self.findings.error(where, f"section '## {name}' is missing", f"Add a section '## {name}' to {where}.")
        if why and "Why" not in sections:
            self.findings.warning(where, "section '## Why' is missing, so the pages for people give no reason",
                                  f"Add a section '## Why' to {where} with the reason of the rule.")
        texts = [meta.get("title", ""), meta.get("short", ""), *sections.values()]
        for name in sorted({n.strip() for text in texts for n in PARAM.findall(text)}):
            if name not in declared and name not in BUILTIN_PARAMS:
                self.findings.error(where, f"unknown parameter {{{{{name}}}}}; declare it in [params]",
                                    f"Declare [params.{name}] with description and default in the front "
                                    f"matter of the canonical file, or remove {{{{{name}}}}} from {where}.")

    def _check_canonical(self, rule_id, origin, path, meta, sections):
        f, where = self.findings, self.rel(path)
        if not self.validate("rule.schema.json", meta, where):
            return None
        # Optional fields with their defaults (spec/rules.md): everywhere, and in force.
        meta.setdefault("applies_to", {"kind": ["all"], "visibility": ["all"]})
        meta.setdefault("status", "active")
        self._check_lengths(where, meta)
        if meta["id"] != rule_id:
            f.error(where, f"id {meta['id']} does not match the file name",
                    f'Set id = "{rule_id}" in the front matter of {where}, or rename the file.')
            return None
        if rule_id in self.rules:
            f.error(where, f"{rule_id} is defined twice", "Give one of the two rules a new ID; IDs are never reused.")
            return None
        if rule_id in self.retired and meta["status"] != "retired":
            f.error(where, f"{rule_id} is retired ({self.retired[rule_id]}) and never assigned again",
                    CATALOGUE_HINT if origin == "catalogue" else
                    f"Give the rule in {where} a new ID; IDs in retired of handbook.toml are never assigned again.")
            return None
        match = RULE_ID.match(rule_id)
        family = match["family"]
        if path.parent.name != family.lower():
            f.error(where, f"belongs in the folder {family.lower()}/", f"Move {where} into the folder {family.lower()}/.")
        if origin == "catalogue":
            if match["own"]:
                f.error(where, "catalogue IDs never start with X-", CATALOGUE_HINT)
            elif family not in self.family_pack:
                f.error(where, f"family {family} is not listed in catalog/catalog.toml", CATALOGUE_HINT)
            elif meta["pack"] != self.family_pack[family]:
                f.error(where, f"pack is '{meta['pack']}', but family {family} belongs to pack "
                        f"'{self.family_pack[family]}'", CATALOGUE_HINT)
        else:
            if not match["own"]:
                f.error(where, "own rules start with X- (for example X-HW-1)",
                        f"Rename the rule and its file with the prefix X-, for example X-{rule_id}.")
            if meta["pack"] not in self.packs:
                f.error(where, f"pack '{meta['pack']}' is not one of the adopted packs",
                        f"Set pack in the front matter of {where} to one of {', '.join(self.packs)}, or add "
                        f"'{meta['pack']}' to packs in handbook.toml.")
            elif family in self.family_pack and meta["pack"] != self.family_pack[family]:
                f.error(where, f"pack is '{meta['pack']}', but family {family} belongs to pack "
                        f"'{self.family_pack[family]}'",
                        f"Set pack = \"{self.family_pack[family]}\" in the front matter of {where}, or use "
                        "an own family such as X-HW.")
        params = meta.get("params", {})
        self._check_texts(where, meta, sections, params)
        for name, spec in params.items():
            if "enum" in spec and spec["default"] not in spec["enum"] and not is_reference(spec["default"]):
                f.error(where, f"default of parameter {name} is not one of its allowed values",
                        f"Set params.{name}.default in the front matter of {where} to one of its enum values.")
            if not order_matches(spec):
                f.error(where, f"order of parameter {name} does not list exactly its allowed values",
                        f"List every value of params.{name}.enum once in params.{name}.order in the front matter "
                        f"of {where}, from the loosest to the strictest.")
        if meta["status"] == "deprecated" and not meta.get("replaced_by"):
            f.error(where, "a deprecated rule names its successor in replaced_by",
                    f'Add replaced_by = ["<ID>"] to the front matter of {where}.')
        if "must_from" in meta and meta["level"] != "SHOULD":
            f.error(where, f"must_from announces a rise to MUST, but the rule is a {meta['level']} rule",
                    CATALOGUE_HINT if origin == "catalogue" else
                    f"Remove must_from from {where}, or set level = \"SHOULD\" until that version.")
        own_family = origin == "own" and family not in self.family_pack
        rule = Rule(rule_id, origin, path, meta, sections, f"X-{family}" if own_family else family)
        self.rules[rule_id] = rule
        return rule

    def _check_lengths(self, where, meta):
        """Title and short text past their recommended length are advice: the agents' core reads best
        with short lines, and nothing breaks with a longer one."""
        for key, limit in (("title", TITLE_LENGTH), ("short", SHORT_LENGTH)):
            if isinstance(meta.get(key), str) and len(meta[key]) > limit:
                self.findings.warning(where, f"{key} has {len(meta[key])} characters, more than the recommended "
                                      f"{limit}", f"Shorten {key} in the front matter of {where}.")

    def _check_translation(self, rule, path, meta, sections):
        f, where = self.findings, self.rel(path)
        before = f.count("error")
        extra = sorted(set(meta) - TRANSLATION_KEYS)
        if extra:
            f.error(where, f"a translation carries only id, revision, title and short, not {', '.join(extra)}",
                    f"Remove {', '.join(extra)} from the front matter of {where}; they come from the canonical file.")
        if meta.get("id") != rule.id:
            f.error(where, f"id {meta.get('id')} does not match the file name",
                    f'Set id = "{rule.id}" in the front matter of {where}.')
        if meta.get("revision") != rule.revision and rule.origin == "own" and f.count("error") == before:
            # An own rule's outdated translation falls back to its canonical file, as an own translation of
            # a catalogue rule does; the catalogue's own translations keep failing its build.
            f.warning(where, f"revision {meta.get('revision')} differs from revision {rule.revision} of the "
                      f"canonical file; the build uses {rule.id}.{rule.lang}.md instead",
                      f"Translate the changes of {rule.id}.{rule.lang}.md into {where} and set revision = {rule.revision}.")
            return False
        if meta.get("revision") != rule.revision:
            f.error(where, f"revision {meta.get('revision')} differs from revision {rule.revision} of "
                    "the canonical file; update the translation",
                    f"Translate the changes of {rule.id}.{rule.lang}.md into {where} and set revision = {rule.revision}.")
        for key in ("title", "short"):
            if key in meta and not (isinstance(meta[key], str) and meta[key].strip()):
                f.error(where, f"{key} must be a text that is not empty",
                        f"Write {key} in the front matter of {where} as a text, or leave it out.")
        self._check_lengths(where, meta)
        self._check_texts(where, meta, sections, rule.meta.get("params", {}), why="Why" in rule.sections)
        return f.count("error") == before

    def _check_profile(self):
        f = self.findings

        def differs(spec, known):
            """Whether two declarations of one name differ; per_repository counts where both state it."""
            return (any(spec.get(key) != known.get(key) for key in ("default", "enum", "order"))
                    or ("per_repository" in spec and "per_repository" in known
                        and spec["per_repository"] != known["per_repository"]))

        for pack in self.packs:
            if pack not in self.catalog.get("packs", {}):
                f.error("handbook.toml", f"pack '{pack}' is not in the catalogue",
                        f"Remove '{pack}' from packs in handbook.toml; the catalogue's packs are "
                        f"{', '.join(self.catalog.get('packs', {}))}.")
        declared, first = {}, {}
        self.rule_params = {name for rule in self.rules.values() for name in rule.meta.get("params", {})}
        for rule in self.rules.values():
            for name, spec in rule.meta.get("params", {}).items():
                if name not in declared:
                    declared[name], first[name] = dict(spec), rule.id
                elif differs(spec, declared[name]):
                    f.error(self.rel(rule.path), f"parameter {name} is declared differently by "
                            f"{first[name]}; parameters share one namespace, so use another name",
                            f"Rename params.{name} in the front matter of {self.rel(rule.path)}, or declare it "
                            f"with the default, enum, order and per_repository of {first[name]}.")
                else:
                    declared[name].update({"per_repository": spec["per_repository"]} if "per_repository" in spec else {})
        for component in self.components.values():
            for name, spec in component.meta.get("options", {}).items():
                if name not in declared:
                    declared[name], first[name] = dict(spec), component.id
                elif differs(spec, declared[name]):
                    where = self.rel(component.folder / "component.toml")
                    f.error(where, f"option {name} is declared "
                            f"differently by {first[name]}; options share one namespace with parameters, "
                            "so use another name",
                            f"Rename options.{name} in {where}, or declare it with the default, enum, order and "
                            f"per_repository of {first[name]}.")
                else:
                    declared[name].update({"per_repository": spec["per_repository"]} if "per_repository" in spec else {})
        for name in sorted(set(declared) & set(BUILTIN_PARAMS)):
            owner = self.rules.get(first[name]) or self.components.get(first[name])
            where = self.rel(owner.path if isinstance(owner, Rule) else owner.folder / "component.toml")
            f.error(where, f"{name} is a built-in parameter; the build fills it in, so nothing declares it",
                    f"Remove the declaration of {name} from {where} and use {{{{{name}}}}} as it is.")
            del declared[name]
        self.declared = declared
        for name, spec in sorted(declared.items()):
            owner = self.rules.get(first[name]) or self.components.get(first[name])
            where = self.rel(owner.path if isinstance(owner, Rule) else owner.folder / "component.toml")
            chain, problem = default_chain(name, declared)
            if problem == "undeclared":
                f.error(where, f"the default of {chain[-2]} names the parameter {chain[-1]}, which nothing declares",
                        f"Set the default of {chain[-2]} to a value, or to {{{{<parameter>}}}} of a declared "
                        "parameter.")
            elif problem == "cycle" and name == min(chain[chain.index(chain[-1]):]):  # reported once per cycle
                cycle = chain[chain.index(chain[-1]):]
                f.error(where, f"the defaults of {', '.join(cycle[:-1])} name each other in a cycle, so none has a "
                        "value", f"Give one of {', '.join(sorted(set(cycle)))} a default that is a value.")
            elif len(chain) > 1 and "enum" in spec and name not in self.profile.get("params", {}):
                value = self.param(name, spec["default"])
                if value not in spec["enum"]:
                    allowed = ", ".join(map(str, spec["enum"]))
                    f.error("handbook.toml", f"params.{name} follows {chain[1]}, whose value '{value}' is not one of "
                            f"{allowed}", f"Set params.{name} in handbook.toml to one of {allowed}.")
            if spec.get("per_repository") and "order" in spec:
                f.error(where, f"{name} declares per_repository and order; a parameter with an order is a scale "
                        "of strictness, which a repository only tightens without a deviation",
                        f"Remove per_repository from the declaration of {name} in {where}.")
        for name, value in self.profile.get("params", {}).items():
            if name in BUILTIN_PARAMS:
                f.error("handbook.toml", f"params.{name}: a built-in parameter, which the build fills in",
                        f"Remove params.{name} from handbook.toml; {{{{{name}}}}} takes its value from "
                        + ("VERSION." if name == "release_version" else "[release] name."))
            elif name not in declared:
                f.error("handbook.toml", f"params.{name}: no rule or kit component declares this parameter",
                        f"Remove params.{name} from handbook.toml or correct its spelling; declared are "
                        f"{', '.join(sorted(declared)) or 'none'}.")
            elif "enum" in declared[name] and value not in declared[name]["enum"]:
                allowed = ", ".join(map(str, declared[name]["enum"]))
                f.error("handbook.toml", f"params.{name}: '{value}' is not one of {allowed}",
                        f"Set params.{name} in handbook.toml to one of {allowed}.")
        own_families = {rule.family for rule in self.rules.values() if rule.origin == "own"}
        used = {rule.area for rule in self.handbook_rules()}
        for area in self.retitled:
            if area not in used:
                f.warning("handbook.toml", f"areas.{area}: not an area with rules of this handbook, so the entry "
                          "is not used",
                        f"Correct areas.{area} in handbook.toml to the key of an area with rules, such as "
                          f"{', '.join(sorted(used))}, or remove it.")
        for family, area in self.own_areas.items():
            if area in RESERVED_AREAS:
                f.error("handbook.toml", f"areas.{family}: '{area}' is reserved for a generated file",
                        f"Choose another key than {', '.join(sorted(RESERVED_AREAS))} for areas.{family} "
                        "in handbook.toml.")
            if family not in own_families:
                f.warning("handbook.toml", f"areas.{family}: no own rule belongs to this family",
                          f"Remove areas.{family} from handbook.toml, or add a rule of that family in rules/.")

    def _check_kit(self):
        """Parameters, implemented and replaced components, licences and target paths of the kit."""
        f = self.findings
        for cid in sorted(self.kit_deselected()):
            component = self.components.get(cid)
            if component is None or component.origin != "catalogue":
                f.warning("handbook.toml", f"kit.deselect: {cid} is not a component of the catalogue, so it "
                          "leaves nothing out", f"Correct or remove {cid} in kit.deselect of handbook.toml; an own "
                          "component is left out by removing its folder from kit/.")
            else:
                f.note("handbook.toml", f"kit.deselect: the catalogue component {cid} is left out of the handbook")
                must = [rule for rule in component.meta.get("implements", []) if rule in self.rules
                        and self.in_handbook(self.rules[rule]) and self.rules[rule].level == "MUST"]
                if component.meta["kind"] == "check" and must and component.meta["pack"] in self.packs:
                    f.warning("handbook.toml", f"kit.deselect: without the check {cid}, nothing checks the MUST "
                              f"rule {', '.join(must)}; deselecting is no deviation, but the rule still holds",
                              f"Keep {cid}, or check {', '.join(must)} another way, such as an own check in kit/.")
        chosen = {component.id for component in self.kit_components()}
        for component in self.kit_components():  # a JSON template stays JSON with the handbook's values
            for source in component.meta.get("templated", []):
                path = component.variant(source, self.profile["standard"]["language"])[1]
                if not source.endswith(".json") or not path.is_file() or path.is_symlink():
                    continue
                try:
                    json.loads(self.fill(path.read_text(encoding="utf-8"), json_text=True))
                except (UnicodeDecodeError, ValueError) as error:
                    f.error(self.rel(path), f"filled with the handbook's parameters, it is no valid JSON: {error}",
                            f"Set the parameters that {self.rel(path)} uses in [params] of handbook.toml to values "
                            "that fit there, such as a list where the template takes one.")
        for cid in self.kit_strict():
            component = self.components.get(cid)
            if component is None:
                # A misspelt entry would silently switch off a gate the organisation configured.
                f.error("handbook.toml", f"kit.strict: {cid} is not a component of the catalogue or of the "
                        "profile", f"Correct or remove {cid} in kit.strict of handbook.toml.")
            elif component.meta["kind"] != "check":
                f.warning("handbook.toml", f"kit.strict: {cid} is a component of kind {component.meta['kind']}, not "
                          "a check, so it changes nothing",
                          f"Remove {cid} from kit.strict of handbook.toml; only checks report findings.")
            elif cid not in chosen:
                f.warning("handbook.toml", f"kit.strict: the check {cid} is not part of this handbook (its pack "
                          f"'{component.meta['pack']}' is not adopted, or kit.deselect leaves it out), so it changes "
                          f"nothing", f"Remove {cid} from kit.strict of handbook.toml, or adopt the pack "
                          f"'{component.meta['pack']}' and keep the check.")
            else:
                f.note("handbook.toml", f'kit.strict: the errors of the check {cid} count like level = "error", '
                       "also about SHOULD rules")
        replacing = {}
        for component in self.components.values():
            where = self.rel(component.folder / "component.toml")
            allowed = self.rule_params | set(component.meta.get("options", {})) | set(BUILTIN_PARAMS)
            texts = [target[key] for target in component.meta.get("targets", []) for key in ("path", "link")
                     if key in target]
            for source in component.meta.get("templated", []):
                for path in [component.folder / source, *component.variants(source).values()]:
                    try:
                        texts.append(path.read_text(encoding="utf-8"))
                    except (OSError, UnicodeDecodeError):
                        f.error(where, f"templated file {self.rel(path)} is not UTF-8 text",
                                f"Save {self.rel(path)} as UTF-8, or remove it from templated in {where}.")
            for name in sorted({n for text in texts for n in PARAM.findall(text)} - allowed):
                if name in self.declared:
                    f.error(where, f"{{{{{name}}}}} is an option of another component; a component uses "
                            "only parameters of rules and its own options",
                            f"Declare [options.{name}] in {where} with the same default and enum, or remove "
                            f"{{{{{name}}}}}.")
                else:
                    f.error(where, f"unknown parameter {{{{{name}}}}}; declare it under [options]",
                            f"Declare [options.{name}] with description and default in {where}, or remove "
                            f"{{{{{name}}}}}.")
            for rule_id in component.meta.get("implements", []):
                if rule_id not in self.rules:
                    f.error(where, f"implements {rule_id}, which is not a rule of the catalogue or of the profile",
                            f"Correct or remove {rule_id} in implements of {where}.")
            if component.delivery == "fetched" and any("path" in t for t in component.meta.get("targets", [])):
                f.error(where, "delivery fetched: a target names only its source, because the file stays in the "
                        "release for tools that fetch it from there",
                        f"Remove path from the targets in {where}, or choose the delivery reference or scaffold.")
            replaced = component.meta.get("replaces")
            if replaced and component.origin == "own":
                other = self.components.get(replaced)
                if other is not None and other.delivery == "fetched":
                    f.error(where, f"replaces {replaced}, whose delivery is fetched: tools find its file under the "
                            "catalogue component's ID in the release, so it cannot be replaced",
                            f"Remove replaces from {where}; to use an own file, deselect {replaced} in [kit] of "
                            "handbook.toml together with the components that point to it, and ship your own.")
                elif other is not None and component.delivery == "fetched":
                    f.error(where, f"replaces {replaced}, but its own delivery is fetched, which delivers nothing into "
                            "repositories, so it cannot take the place of another component",
                            f"Give {where} the delivery of {replaced} ({other.delivery}), or remove replaces.")
                elif other is None or other.origin != "catalogue":
                    f.error(where, f"replaces {replaced}, which is not a component of the catalogue",
                            f"Set replaces in {where} to the ID of a catalogue component, or remove it.")
                elif other.meta["pack"] not in self.packs:
                    f.error(where, f"replaces {replaced}, which is not part of this handbook: its pack "
                            f"'{other.meta['pack']}' is not adopted",
                            f"Add '{other.meta['pack']}' to packs in handbook.toml, or remove replaces from {where}.")
                elif replaced in self.kit_deselected():
                    f.error(where, f"replaces {replaced}, which kit.deselect in handbook.toml leaves out",
                            f"Remove {replaced} from kit.deselect in handbook.toml, or remove replaces from {where}.")
                elif replaced in replacing:
                    f.error(where, f"replaces {replaced}, which {replacing[replaced]} replaces already",
                            f"Keep one replacement of {replaced}; remove replaces from the other component.")
                else:
                    replacing[replaced] = component.id
                    mine = sorted({str(path) for _, path in self.targets(component)})
                    theirs = sorted({str(path) for _, path in self.targets(other)})
                    if mine != theirs:
                        f.error(where, f"replaces {replaced}, so it delivers the same targets: "
                                + ", ".join(map(str, theirs)),
                                f"Give the targets in {where} exactly these paths.")
                    else:
                        f.note(where, f"replaces the catalogue component {replaced}")
        paths, generated = {}, self.generated_paths()
        base = self.handbook_dir().rstrip("/")
        for component in self.kit_components():
            where = self.rel(component.folder / "component.toml")
            allowed = self.rule_params | set(component.meta.get("options", {})) | set(BUILTIN_PARAMS)
            for (_, path), target in zip(self.targets(component), component.path_targets()):
                visibility = target.get("visibility", "all")
                if set(PARAM.findall(target["path"])) - allowed:
                    continue  # reported above
                if "release" in target and target["release"] not in generated:
                    f.error(where, f"release {target['release']} is not a file the build writes for this "
                            "handbook, such as agents/handbook.md",
                            f"Set release in the target of {where} to a file the build writes, such as "
                            "agents/handbook.md or agents/<area>.md of an area with rules.")
                if path is None:
                    f.error(where, f"target {target['path']} becomes {self.fill(target['path'])}, which "
                            "leaves the repository",
                            f"Change the path of the target in {where}, or the parameter it uses in [params] "
                            "of handbook.toml, so that it stays inside the repository.")
                elif reserved_target(path, base):
                    f.error(where, f"target {path} lies in .git/ or in the handbook folder {base}/",
                            f"Choose a target path in {where} outside .git/ and {base}/.")
                elif path in paths and not (paths[path][0] == component.id
                                            and {visibility, paths[path][1]} == {"private", "public"}):
                    f.error(where, f"target {path} is also a target of {paths[path][0]}",
                            f"Give the target in {where} another path, or replace {paths[path][0]} instead.")
                else:
                    paths[path] = component.id, visibility if path not in paths else "all"

    def _check_locales(self):
        """The organisation's locales/<lang>.toml: known keys and the same placeholders as English."""
        f, root = self.findings, self.dir / "locales"
        if not root.is_dir():
            return
        base = tomllib.loads((self.source / "locales" / f"{CANONICAL}.toml").read_text(encoding="utf-8"))
        for path in sorted(root.iterdir()):
            where = self.rel(path)
            if path.suffix != ".toml" or not LANG.match(path.stem):
                f.error(where, "own labels are named locales/<lang>.toml with a BCP 47 language tag",
                        "Rename the file to locales/<lang>.toml, for example locales/fr.toml, or move it out "
                        "of locales/.")
                continue
            labels = read_toml(path, f, where)
            for key, value in (labels or {}).items():
                if key not in base:
                    f.warning(where, f"{key}: not a label of the catalogue; it is never used",
                              f"Remove {key} from {where}, or correct it to a key of the catalogue's "
                              "locales/en.toml.")
                elif not isinstance(value, str):
                    f.error(where, f"{key}: a label is a text", f"Write {key} in {where} as a quoted text.")
                elif not placeholders(value) <= placeholders(base[key]):
                    unknown = ", ".join(sorted(placeholders(value) - placeholders(base[key])))
                    f.error(where, f"{key}: unknown placeholder {unknown}",
                            f"Use only the placeholders of {key} in the catalogue's locales/en.toml in {where}.")

    def _check_licences(self):
        f = self.findings
        if not self.licence_text(CATALOGUE_LICENCE, own=False):
            f.error("handbook.toml", f"standard.source: no LICENSES/{CATALOGUE_LICENCE}.txt, the "
                    "licence text of the catalogue", CATALOGUE_HINT)
        licence = self.profile["organisation"]["licence"]
        text = self.licence_text(licence, own=True)
        if not text:
            f.error("handbook.toml", f"organisation.licence: LICENSES/{licence}.txt is missing",
                    f"Add the text of {licence} as LICENSES/{licence}.txt next to handbook.toml (an SPDX "
                    "licence's text is at https://spdx.org/licenses/), or correct organisation.licence.")
        elif text.read_bytes().startswith(PLACEHOLDER.encode()):
            f.warning(self.rel(text), "is the placeholder that handbook.py init wrote, not a licence text",
                      f"Replace LICENSES/{licence}.txt with the terms of {licence} that the organisation chose.")
        for component in self.components.values():
            where, licence = self.rel(component.folder / "component.toml"), component.meta.get("licence")
            if not component.sources():
                if licence:
                    f.warning(where, "licence: the component has no files of its own; the release files it "
                              "links carry the release's licence, so its licence is not used",
                              f"Remove licence from {where}.")
            elif not licence:
                f.error(where, "licence: a component with files of its own names their licence",
                        f'Add licence = "<SPDX identifier>" to {where}, such as "CC0-1.0" for a scaffold template.')
            elif component in self.kit_components() and not self.licence_text(licence, own=component.origin == "own"):
                f.error(where, f"licence: LICENSES/{licence}.txt is missing",
                        f"Add the text of {licence} as LICENSES/{licence}.txt next to handbook.toml.")

    def _check_deviations(self):
        """exceptions.toml: explanations for SHOULD rules and light exceptions for MUST rules, whose
        reasons are not empty; a newer revision of the rule asks for a review, and both still count."""
        f = self.findings
        for kind in ("explanation", "exception"):
            for index, entry in enumerate(self.deviations.get(kind, [])):
                where = f"exceptions.toml: {kind} {entry['rule']}"
                rule = self.handbook_rule(entry["rule"], where)
                if entry["rule"] in self.retired_ids():
                    continue  # noted: the entry of a retired rule does nothing
                if rule and kind == "explanation" and rule.level == "MUST":  # the MUST rule would stay unmet
                    f.error(where, f"{rule.id} is a MUST rule, explanations are for SHOULD rules; a MUST rule needs "
                            "an exception",
                            "Record it as an [[exception]] with rule, scope and reason in exceptions.toml instead.")
                elif rule and rule.level == "MAY":
                    f.warning(where, f"{rule.id} is a MAY rule, which needs no {kind}",
                              f"Remove the {kind} of {rule.id} from exceptions.toml.")
                elif rule and kind == "exception" and rule.level == "SHOULD":  # more than it needs, and it counts
                    f.note(where, f"{rule.id} is a SHOULD rule; its exception counts, an explanation would be enough")
                checks = {c.id: c.meta for c in self.kit_components()}
                for named in entry.get("checks", []):
                    cid, _, aspect = named.partition(":")
                    meta = checks.get(cid, {})
                    if (meta.get("kind") != "check" or entry["rule"] not in meta.get("implements", [])
                            or (aspect and aspect not in meta.get("aspects", []))):
                        f.error(where, f"checks names {named}, which is no check of this handbook that implements "
                                f"{entry['rule']}", f"Name in checks of the explanation of {entry['rule']} in "
                                "exceptions.toml only checks whose implements lists the rule, each optionally with "
                                ":<aspect> of an aspect the check declares, or remove checks.")
                if not entry["reason"].strip():
                    f.error(where, "the reason is empty",
                            f"Write in reason of the {kind} of {entry['rule']} in exceptions.toml why the "
                            "organisation departs from the rule.")
                if "granted" in entry and "expires" in entry and as_date(entry["expires"]) <= as_date(entry["granted"]):
                    f.error(where, "expires must be later than granted",
                            f"Set expires of the exception of {entry['rule']} in exceptions.toml to a date after "
                            f"granted ({entry['granted']}), or leave expires out.")
                revision = entry.get("revision")
                if rule and revision is not None and revision > rule.revision:
                    f.error(where, f"revision {revision} does not exist; the rule is at revision {rule.revision}",
                            f"Set revision = {rule.revision} for the {kind} of {rule.id} in exceptions.toml, or "
                            "leave revision out.")
                elif rule and revision is not None and revision < rule.revision:
                    f.warning(where, f"given for revision {revision}; review it against revision {rule.revision}",
                              f"Review the {kind} against revision {rule.revision} of {rule.id} and set "
                              f"revision = {rule.revision} in exceptions.toml; until then it still counts.",
                              code=f"review:{kind}:{index}")
        for rule in self.handbook_rules():
            if "must_from" not in rule.meta:
                continue
            of = "the catalogue" if rule.origin == "catalogue" else "the handbook"
            message = f"{rule.id} becomes a MUST rule in version {rule.meta['must_from']} of {of}"
            if self.explanations_for(rule.id):
                f.warning(f"exceptions.toml: explanation {rule.id}", f"{message}; then an explanation is no "
                          "longer enough", f"Follow {rule.id} before updating to {rule.meta['must_from']}, or "
                          "prepare an [[exception]] with approver and expiry in exceptions.toml.")
            else:
                f.note(self.rel(rule.path), message)

    def _check_audiences(self):
        """The emoji legend of the pages for people, and own texts without emojis, which the files for
        agents never carry."""
        f, legend = self.findings, self.setting("docs", "emoji", {})
        rules = self.handbook_rules()
        areas = self.area_keys(rules)
        known = {*areas, *LEGEND_PLACES, *self.pages, "handbook", "MUST", "SHOULD", "MAY", *(rule.id for rule in rules)}
        for key, value in legend.items():
            if key not in known:
                f.warning("handbook.toml", f"settings.docs.emoji.{key}: not an area with rules, an own page, a rule "
                          "of the handbook, a level, handbook, deviations, exceptions or explanations, so it is not used",
                          f"Correct or remove settings.docs.emoji.{key} in handbook.toml; the areas are "
                          f"{', '.join(areas)}.")
            elif not ONE_EMOJI.match(value):
                f.warning("handbook.toml", f"settings.docs.emoji.{key}: '{value}' is not one emoji",
                          f'Write one emoji as settings.docs.emoji.{key} in handbook.toml, such as "🔒".')
        source = ("settings.docs.emoji_style" if "emoji_style" in self.profile.get("settings", {}).get("docs", {})
                  else "params.emoji_style")
        if self.docs_emoji_style() == "guided":
            places = [key for key in [*areas, *LEGEND_PLACES] if key not in legend]
            places += sorted({rule.level for rule in rules if rule.id not in legend and rule.level not in legend})
            if places:
                f.warning("handbook.toml", f"{source} is guided, but the legend has no emoji for "
                          + ", ".join(places),
                          "Add an emoji for each of them to settings.docs.emoji in handbook.toml (a rule takes "
                          "the emoji of its ID, else of its level).")
        elif legend:
            f.warning("handbook.toml", f"settings.docs.emoji is not used, because {source} is none",
                      'Set emoji_style = "guided" in [params] of handbook.toml (rule DOC-3) or under '
                      "[settings.docs] for the generated pages only, or remove the legend.")
        # Files for agents never carry emojis: every own text that reaches agents/ is free of them.
        # Why sections reach only the pages for people, which take emojis from the legend, not from
        # running text.
        hint = ("Remove the emoji from {where}: the files for agents carry none, and the pages for people take "
                "theirs from settings.docs.emoji in handbook.toml; with emoji_style guided, an emoji may lead a "
                "list item or stand in a table cell, and one in a code span is text.")
        guided = self.docs_emoji_style() == "guided"

        def running(text):
            """The lines with an emoji in running text: not in code, and under guided not the emoji that
            leads a list item or fills a table cell, which the pages for people keep and the files for
            agents drop."""
            return emoji_lines(text, decorated=guided)

        def report(where, texts, why=""):
            if any(running(text) for text in texts):
                f.warning(where, "holds an emoji, which the files for agents should not carry",
                          hint.format(where=where))
            elif running(why):
                f.warning(where, "holds an emoji in its Why section, running text of the pages for people",
                          hint.format(where=where))

        for rule in self.rules.values():
            variants = []
            if rule.origin == "own":
                variants = [(rule.path, rule.meta, rule.sections)]
                variants += [(rule.path.with_name(f"{rule.id}.{lang}.md"), meta, sections)
                             for lang, (meta, sections) in rule.translations.items()]
            variants += [(self.dir / "translations" / lang / rule.family.lower() / f"{rule.id}.{lang}.md", meta,
                          sections) for lang, (meta, sections) in rule.own_translations.items()]
            for path, meta, sections in variants:
                report(self.rel(path), [meta.get("title", ""), meta.get("short", ""),
                                        *(text for name, text in sections.items() if name != "Why")],
                       sections.get("Why", ""))
        for where, text in self.amendment_texts:
            report(where, [text])
        for entry in self.deviations.get("explanation", []):
            report(f"exceptions.toml: explanation {entry['rule']}", [entry["reason"]])
        for family, value in self.profile.get("areas", {}).items():
            report(f"handbook.toml: areas.{family}", list(value.get("title", {}).values()) if isinstance(value, dict)
                   else [])
        for key, (_, text) in self.pages.items():
            report(f"pages/{key}.md", [text])
        own = self.dir / "locales"
        for path in sorted(own.glob("*.toml")) if own.is_dir() else []:
            try:
                labels = tomllib.loads(path.read_text(encoding="utf-8"))
            except (OSError, tomllib.TOMLDecodeError):
                continue  # reported by the check of the labels
            report(self.rel(path), [value for value in labels.values() if isinstance(value, str)])

    def _check_core_choice(self):
        """settings.core.add and remove of handbook.toml: entries that change nothing."""
        f, core = self.findings, self.setting("core", "add", []) + self.setting("core", "remove", [])
        for key, ids in (("settings.core.add", self.setting("core", "add", [])),
                         ("settings.core.remove", self.setting("core", "remove", []))):
            for rule_id in ids:
                rule = self.rules.get(rule_id)
                if rule is None or not self.in_handbook(rule):
                    f.warning("handbook.toml", f"{key}: {rule_id} is not a rule of this handbook, so it changes "
                              "nothing", f"Correct or remove {rule_id} in {key} of handbook.toml.")
                elif key.endswith("remove") and rule.level == "MUST":
                    f.warning("handbook.toml", f"{key}: {rule_id} is a MUST rule, which the agents' core always has",
                              f"Remove {rule_id} from {key} of handbook.toml.")
        for rule_id, amendment in self.amendments.items():
            if amendment.get("short") and rule_id not in core and not self.in_core(self.rules[rule_id]):
                f.note(amendment["file"], f"{rule_id} is not in the agents' core, so the core does not show its "
                       f"short; add {rule_id} to settings.core.add of handbook.toml to load it in every session")

    def _check_core_size(self):
        """The optional budget of the agents' core (settings.core.max_lines and max_words)."""
        limits = {unit: self.setting("core", f"max_{unit}", None) for unit in ("lines", "words")}
        if not any(limits.values()) or self.findings.count("error"):
            return
        saved, self.findings = self.findings, Findings()  # fallbacks are reported by the build
        try:
            self.text = self.locale(self.findings)
            core = self.render_handbook(self.handbook_rules())
        finally:
            self.findings, self._localised = saved, {}
        size = {"lines": core.count("\n"), "words": len(core.split())}
        self.findings.note("agents/handbook.md", f"the agents' core has {size['lines']} lines and {size['words']} words")
        for unit, limit in limits.items():
            if limit and size[unit] > limit:
                self.findings.warning("agents/handbook.md", f"the agents' core has {size[unit]} {unit}, more than "
                                      f"settings.core.max_{unit} ({limit})",
                                    "Shorten the core: remove rules with settings.core.remove, shorten the "
                                    "short texts of own rules and amendments, or raise "
                                    f"settings.core.max_{unit} in handbook.toml.")


def order_matches(spec):
    """Whether the order of a parameter, if it declares one, lists each of its enum values once."""
    if "order" not in spec:
        return True
    order, allowed = spec["order"], spec.get("enum")
    return allowed is not None and len(order) == len(allowed) and all(value in order for value in allowed)


def compare_releases(hb, previous):
    """Reports what changed since a previous release of the handbook: rules, areas and kit components
    that are gone without a major version, new rules, and a major version without migration notes."""
    f, folder = hb.findings, Path(previous)
    try:
        manifest = json.loads((folder / oc_release.MANIFEST).read_text(encoding="utf-8"))
        old_rules = {entry["id"]: entry for entry in
                     json.loads((folder / "rules.json").read_text(encoding="utf-8"))["rules"]}
        old_components = {entry["id"] for entry in
                          json.loads((folder / KIT_FILE).read_text(encoding="utf-8"))["components"]}
        old_version = manifest["version"]
    except (OSError, ValueError, KeyError, TypeError):
        raise UsageError(f"--since {previous} holds no handbook release",
                         "Pass the dist/ folder of the previous release, with manifest.json, rules.json and "
                         "kit.json, for example a checkout of its tag.") from None
    if manifest.get("name") != hb.release["name"]:
        f.warning(str(previous), f"is the release {manifest.get('name')}, not {hb.release['name']}",
                  "Pass the previous release of this handbook with --since.")
    new, old = version_tuple(hb.version), version_tuple(old_version)
    if old is None:
        raise UsageError(f"--since {previous}: its version {old_version} is not X.Y.Z",
                         "Pass the dist/ folder of a release built by handbook.py build.")
    if new <= old:
        f.warning("VERSION", f"{hb.version} is not later than the previous release {old_version}",
                  f"Raise VERSION above {old_version} by the rules of {spec_doc('releases.md', 'versioning')} "
                  "before building the next release.")
    major = breaking(old_version, hb.version)  # in 0.x a minor version may break
    next_major = next_breaking(old_version)
    rules = {rule.id: rule for rule in hb.handbook_rules()}
    gone = [("rule", rule_id) for rule_id in sorted(set(old_rules) - set(rules))]
    gone += [("area", area) for area in sorted({e["area"] for e in old_rules.values()} - set(hb.area_keys(rules.values())))]
    gone += [("kit component", cid) for cid in sorted(old_components - {c.id for c in hb.kit_components()})]
    for kind, name in gone:
        retired = f" (retired: {hb.retired[name]})" if kind == "rule" and name in hb.retired else ""
        if kind == "rule" and not retired and name in hb.rules and hb.rules[name].meta["status"] == "retired":
            retired = " (retired)"
        if major or retired:  # a retired rule asks nothing of anyone any more, so its going breaks nothing
            f.note("VERSION", f"{kind} {name} of {old_version} is gone{retired}")
        else:
            f.error("VERSION", f"{kind} {name} of {old_version} is gone{retired}: removed or renumbered without "
                    "a major version",
                    f"Raise VERSION to {next_major} and describe the migration under '### Migration' in "
                    f"CHANGELOG.md, or keep {name} and deprecate it first.")
    for rule_id in sorted(set(rules) - set(old_rules), key=lambda i: hb.sort_key(rules[i])):
        f.note("rules", f"new rule {rule_id} ({rules[rule_id].level}) since {old_version}: "
               f"{hb.localised(rules[rule_id])[1]}")
    if new[0] > old[0]:
        try:
            section = changelog_section((hb.dir / "CHANGELOG.md").read_text(encoding="utf-8"), hb.version)
        except OSError:
            section = None  # reported by check
        if section is not None and not has_migration(hb, section):
            f.warning("CHANGELOG.md", f"the major version {hb.version} has no section '### Migration'",
                      f"Add '### Migration' to the section of {hb.version} in CHANGELOG.md: what organisations "
                      "and repositories change when they update.")


def is_reference(default):
    """Whether a default is another parameter in braces, such as "{{prose_language}}"."""
    return isinstance(default, str) and DEFAULT_REFERENCE.match(default) is not None


def default_chain(name, declared):
    """([name, the parameter its default names, …], problem): the parameters whose defaults a default
    follows; problem is "undeclared" when the last names no declared parameter, "cycle" when it names one
    of the chain again, else None."""
    chain = [name]
    while True:
        default = declared[chain[-1]]["default"]
        if not is_reference(default):
            return chain, None
        other = DEFAULT_REFERENCE.match(default)[1]
        chain.append(other)
        if other not in declared:
            return chain, "undeclared"
        if other in chain[:-1]:
            return chain, "cycle"


def has_migration(hb, section):
    """Whether a section of the changelog has the subsection of migration notes: `### Migration`, or its
    label changelog_migration in the handbook's language, each optionally after one emoji, such as
    `### 🧭 Migration` (releases.md of common)."""
    names = {"Migration", hb.locale(Findings())("changelog_migration")}
    heading = "|".join(re.escape(name) for name in sorted(names))
    return re.search(rf"^###[ \t]+(?:[^\w\s]\S*[ \t]+)?(?:{heading})(?![\w-])", section, re.M) is not None


def released_on_the_bases(hb):
    """Whether the handbook repository vendors a release of its own that was built from handbook-base, so
    that the next one is not the first on the bases, even when check still gets the file of old IDs."""
    try:
        manifest = json.loads((hb.dir / hb.handbook_dir() / oc_release.MANIFEST).read_text(encoding="utf-8"))
        return manifest["name"] == hb.release["name"] and manifest["standard"]["name"] == STANDARD
    except (OSError, ValueError, KeyError, TypeError):
        return False


def compare_ids(hb, listing):
    """Reports what became of the IDs of an organisation's own handbook before it moved onto the bases:
    each old ID is kept (as itself or as X-<old ID>), mapped to new IDs, or retired; the first release
    is a major version with migration notes for the repositories."""
    f, where = hb.findings, str(listing)
    try:
        text = Path(listing).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise UsageError(f"--since {listing} cannot be read: {error}",
                         "Pass the dist/ folder of the previous release, or a text file with one old ID per line.") from None
    rules = {rule.id: rule for rule in hb.handbook_rules()}
    retired_ids = hb.retired_ids()  # known IDs that a later catalogue retired: a mapping to one still holds
    seen, covered, counts = {}, set(), {"kept": 0, "mapped": 0, "retired": 0}
    major, minor, patch = version_tuple(hb.version)
    first = not released_on_the_bases(hb)
    if first and (major == 0 or minor or patch):
        f.warning("VERSION", f"{hb.version} is no major version; the first release on the bases changes the IDs "
                  "for every repository", f"Raise VERSION to a major version above the old handbook's, such as "
                  f"{max(major + (1 if minor or patch else 0), 1)}.0.0, and describe the migration under "
                  "'### Migration'.")
    for number, line in enumerate(text.split("\n"), 1):
        tokens = [token for token in re.split(r"[\s,]+", line.split("#", 1)[0]) if token and token != "->"]
        if not tokens:
            continue
        old, new, at = tokens[0], tokens[1:], f"{where}:{number}"
        if old in seen:
            f.warning(at, f"{old} is listed twice (first on line {seen[old]})", f"Remove the second line of {old} from {where}.")
            continue
        seen[old] = number
        if new == ["retired"]:  # the old rule is given up on purpose; the changelog says why
            counts["retired"] += 1
            continue
        if new:
            missing = [rule_id for rule_id in new if rule_id not in rules and rule_id not in retired_ids]
            gone = [rule_id for rule_id in new if rule_id in retired_ids]
            if gone and not missing:
                successors = sorted({s for rule_id in gone if rule_id in hb.rules
                                     for s in hb.rules[rule_id].meta.get("replaced_by", [])})
                f.note(at, f"{old} is mapped to {', '.join(gone)}, which {'is' if len(gone) == 1 else 'are'} retired now"
                       + (f"; {', '.join(successors)} replace {'it' if len(gone) == 1 else 'them'}" if successors
                          else ""))
            if missing:
                f.error(at, f"{old} is mapped to {', '.join(missing)}, which {'is' if len(missing) == 1 else 'are'} "
                        "not a rule of this handbook",
                        f"Correct the new IDs of {old} in {where}, or add the rules they name.")
            else:
                covered |= set(new)
                counts["mapped"] += 1
            continue
        kept = {rule_id for rule_id in (old, f"X-{old}") if rule_id in rules}  # X-DOC-7 beside DOC-7 too
        retired = next((rule_id for rule_id in (old, f"X-{old}") if rule_id in retired_ids), None)
        if kept:
            covered |= kept
            counts["kept"] += 1
            if old in kept and rules[old].origin == "catalogue":
                f.note(at, f"{old} counts as kept, because the catalogue has a rule {old}: "
                       f"\"{hb.localised(rules[old])[1]}\"; if the old rule was about something else, map it "
                       f"to its new IDs on this line")
        elif retired:
            counts["retired"] += 1
        else:
            f.error(at, f"the old ID {old} is neither a rule of the handbook (as {old} or X-{old}), nor mapped, nor "
                    "retired", f"Write the rule as X-{old}, map {old} to its new IDs on its line in {where} "
                    f"({old} X-…), write '{old} -> retired' when it is given up, or retire X-{old} in retired of "
                    "handbook.toml with a reason.")
    f.note(where, f"{len(seen)} old ID(s): {counts['kept']} kept, {counts['mapped']} mapped, {counts['retired']} "
           "retired")
    for rule_id in sorted(set(rules) - covered, key=lambda i: hb.sort_key(rules[i])):
        f.note("rules", f"new rule {rule_id} ({rules[rule_id].level}) since the own handbook: "
               f"{hb.localised(rules[rule_id])[1]}")
    try:
        section = changelog_section((hb.dir / "CHANGELOG.md").read_text(encoding="utf-8"), hb.version)
    except OSError:
        section = None  # reported by check
    if first and section is not None and not has_migration(hb, section):
        f.warning("CHANGELOG.md", f"the first release on the bases, {hb.version}, has no section '### Migration'",
                  f"Add '### Migration' to the section of {hb.version} in CHANGELOG.md: the old and new IDs, and "
                  "what every repository changes when it moves to the new release.")
