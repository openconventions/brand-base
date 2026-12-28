"""The handbook release: its files, rendered from a loaded profile, and the command build."""

import json
import os
import re
import shutil
import tempfile
from pathlib import Path

import oc_release
from oc_tools import compare_trees, reuse_annotation, reuse_toml, toml_string

from .base import (
    CANONICAL, CATALOGUE_LICENCE, KIT_FILE, PACKAGE, SECTIONS, STANDARD, STANDARD_URL, TOOL, TOOL_ROOT,
    TOOLS_LICENCE, Findings, common_part,
)
from .labels import one_full_stop
from .model import InRepository
from .text import emoji_lines, shift_headings, table, without_decoration


class Rendering:
    """The files of the handbook release that Handbook builds; a part of Handbook."""

    def document(self, blocks, audience):
        """A generated Markdown file for agents or for people (docs)."""
        header = self.text(
            "managed",
            organisation=self.organisation,
            release=self.release["name"],
            version=self.release["version"],
        )
        text = "\n\n".join([f"<!-- {header} -->", *blocks])
        if audience == "agents":
            text = without_decoration(text)
        text = "\n".join(line.rstrip() for line in text.split("\n"))
        return re.sub(r"\n{3,}", "\n\n", text).strip("\n") + "\n"

    def amendment_label(self, amendment, key, **values):
        """The label of an amendment (key amendment, or amendment_short with its short), naming the kinds and
        visibility its text is for when it says so."""
        scope = amendment.get("applies_to") or {"kind": ["all"], "visibility": ["all"]}
        kinds, visibility = (", ".join(scope[key]) if scope[key] != ["all"] else None for key in ("kind", "visibility"))
        if kinds or visibility:  # "for repositories of kind infra", never mistaken for a repository's name
            which = ("amendment_scope_both" if kinds and visibility else
                     "amendment_scope_kind" if kinds else "amendment_scope_visibility")
            return self.text(f"{key}_for", organisation=self.organisation,
                             scope=self.text(which, kinds=kinds or "", visibility=visibility or ""), **values)
        return self.text(key, organisation=self.organisation, **values)

    def render_additions(self, rule, depth):
        """The blocks below the Rule section of a rule: the catalogue's texts of the adopted packs, then the
        organisation's amendment."""
        blocks = []
        for pack, _, text in self.pack_texts_of(rule):
            blocks += self.labelled(self.text("pack_text", pack=pack), text, depth)
        amendment = self.amendments.get(rule.id)
        if amendment and (amendment["text"] or amendment.get("short")):
            blocks += self.labelled(self.amendment_label(amendment, "amendment"),
                                    amendment["text"] or amendment["short"], depth)
        return blocks

    @staticmethod
    def labelled(label, text, depth):
        """The blocks of a text added to a rule, starting with its label."""
        label, text = f"**{label}:**", shift_headings(text, depth - 1)
        if re.match(r"^(\s|[-*+>|#]|[0-9]+[.)]\s|```|~~~|<)", text):  # not a paragraph: the label stands alone
            return [label, text]
        return [f"{label} {text}"]

    def render_rule(self, rule, depth, audience):
        """The blocks of one rule; pages for people (docs) carry the Why sections, a stable anchor and
        the emoji of the legend in a second-level heading."""
        _, title, short, sections = self.localised(rule)
        t, mark, docs = self.text, "#" * depth, audience == "docs"
        emoji = self.emoji(rule.id, rule.level) if docs and depth == 2 else ""
        blocks = [f'<a id="{rule.id.lower()}"></a>'] if docs else []
        blocks += [f"{mark} {emoji}{rule.id} ({rule.level}): {title}", f"**{t('short')}:** {short}"]
        applies = rule.meta["applies_to"]
        limits = [values for values in (applies["kind"], applies["visibility"]) if values != ["all"]]
        if limits:
            blocks.append(f"**{t('applies_to')}:** " + "; ".join(", ".join(v) for v in limits))
        if rule.meta["status"] == "deprecated":
            blocks.append("*" + t("deprecated", replaced_by=", ".join(rule.meta["replaced_by"])) + "*")
        for entry in self.explanations_for(rule.id):
            blocks.append("*" + t("explained", scope=self.scope_text(entry["scope"]), reason=entry["reason"].strip())
                          + "*")
        for entry in self.exceptions_for(rule.id):
            blocks.append("*" + t("excepted", scope=self.period_text(entry), reason=entry["reason"].strip())
                          + "*")
        for name in SECTIONS:
            if name not in sections or (name == "Why" and not docs):
                continue
            blocks += [f"{mark}# {t(name.lower())}", shift_headings(sections[name], depth - 1)]
            if name == "Rule":
                blocks += self.render_additions(rule, depth)
        return blocks

    def render_handbook(self, rules):
        """The agents' core, which every session loads: when to read which area file, then one line for
        every core rule (in_core). Only a level other than SHOULD is marked."""
        t, base = self.text, self.handbook_dir()
        blocks = [
            f"# {t('handbook', organisation=self.organisation)}",
            t("handbook_intro", deviations=f"{base}docs/deviations.md"),
        ]

        def reading(area):
            when, path = self.area_when(area), f"{base}agents/{area}.md"
            families = dict.fromkeys(rule.id.rsplit("-", 1)[0] for rule in rules if rule.area == area)
            values = {"path": path, "families": ", ".join(families)}
            return "- " + (t("read_when", when=when, **values) if when else
                           t("read_area", area=self.area_title(area), **values))

        def line(rule):
            scopes, excepted = self.scopes_of(self.explanations_for(rule.id)), self.scopes_of(self.exceptions_for(rule.id))
            marks = [*([rule.level] if rule.level != "SHOULD" else []),
                     *([t("explained_mark", scope=scopes)] if scopes else []),
                     *([t("excepted_mark", scope=excepted)] if excepted else [])]
            amendment = self.amendments.get(rule.id) or {}
            added = (" " + self.amendment_label(amendment, "amendment_short", short=amendment["short"])
                     if amendment.get("short") else "")
            mark = f" ({', '.join(marks)})" if marks else ""
            return f"- **{rule.id}**{mark}: {self.localised(rule)[2]}{added}"

        if rules:
            blocks += [f"## {t('read_first')}", "\n".join(reading(area) for area in self.area_keys(rules))]
        if self.pages:
            blocks.append(t("handbook_pages", pages=", ".join(f"`{base}agents/{key}.md`" for key in self.pages)))
        if rules:
            blocks += [f"## {t('core_rules')}", "\n".join(line(rule) for rule in rules if self.in_core(rule))]
        return self.document(blocks, "agents")

    def render_deviations(self):
        t = self.text
        blocks = [f"# {self.emoji('deviations')}{t('deviations', organisation=self.organisation)}",
                  t("deviations_intro")]
        order = {rule.id: i for i, rule in enumerate(self.handbook_rules())}

        def entries(kind):  # an entry about a rule outside the handbook, such as a retired one, does nothing
            items = [e for e in self.deviations.get(kind, []) if e["rule"] in order]
            return sorted(items, key=lambda e: order[e["rule"]])

        fields = ("reason", "risk", "mitigation", "approver", "granted", "expires", "target", "revision")
        for kind, title in (("exception", "exceptions"), ("explanation", "explanations")):
            blocks.append(f"## {self.emoji(title)}{t(title)}")
            items = entries(kind)
            for entry in items:
                rule = self.rules[entry["rule"]]
                lines = [f"- {t('scope')}: {self.scope_text(entry['scope'])}"]
                lines += [f"- {t('given_for' if key == 'revision' and kind == 'explanation' else key)}: {entry[key]}"
                          for key in fields if key in entry]
                if entry.get("revision", rule.revision) < rule.revision:
                    lines.append("- **" + t("review_revision", granted=entry["revision"], current=rule.revision) + "**")
                blocks += [f"### {rule.id}: {self.localised(rule)[1]}", "\n".join(lines)]
            if not items:
                blocks.append(t("none"))
        return self.document(blocks, "docs")

    def render_overview(self, rules):
        """docs/handbook.md, the overview for people: the areas with their rules, the deviations, the own
        pages and, with emoji_style guided, the legend of the emojis."""
        t, organisation = self.text, self.organisation
        blocks = [f"# {self.emoji('handbook')}{t('handbook', organisation=organisation)}", t("overview_intro"),
                  t("overview_levels")]
        areas = [f"- [{self.area_title(area)}]({area}.md): "
                 + t("overview_rules", count=sum(1 for rule in rules if rule.area == area))
                 for area in self.area_keys(rules)]
        areas.append(f"- [{t('deviations', organisation=organisation)}](deviations.md)")
        blocks += [f"## {t('overview_areas')}", "\n".join(areas)]
        if self.pages:
            blocks += [f"## {t('overview_pages')}",
                       "\n".join(f"- [{title}]({key}.md)" for key, (title, _) in self.pages.items())]
        legend = self.legend()
        if self.docs_emoji_style() == "guided" and legend:
            titles = {rule.id: f"{rule.id}: {self.localised(rule)[1]}" for rule in rules}
            names = {"handbook": t("handbook", organisation=organisation),
                     "deviations": t("deviations", organisation=organisation), "exceptions": t("exceptions"),
                     "explanations": t("explanations"),
                     **{key: title for key, (title, _) in self.pages.items()}}
            rows = [[emoji, names.get(key) or titles.get(key) or (key if key in ("MUST", "SHOULD", "MAY")
                                                                    else self.area_title(key))]
                    for key, emoji in legend.items()]
            blocks += [f"## {t('overview_legend')}", table([t("overview_emoji"), t("overview_meaning")], rows)]
        return self.document(blocks, "docs")

    def render_rules_json(self, rules):
        entries = []
        for rule in rules:
            lang, title, short, _ = self.localised(rule)
            deviations = [{"type": "explanation", **e} for e in self.explanations_for(rule.id)]
            for entry in self.exceptions_for(rule.id):
                current = entry.get("revision", rule.revision) == rule.revision
                deviations.append({"type": "exception", **entry, "for_current_revision": current})
            entries.append({
                "id": rule.id,
                "origin": rule.origin,
                "catalogue_version": self.catalogue_version if rule.origin == "catalogue" else None,
                "pack": rule.meta["pack"],
                "area": rule.area,
                "level": rule.level,
                "revision": rule.revision,
                "status": rule.meta["status"],
                "applies_to": rule.meta["applies_to"],
                "title": title,
                "short": short,
                "core": self.in_core(rule),
                "language": lang,
                "params": self.param_values(rule),
                "amendments": [{key: value for key, value in self.amendments[rule.id].items() if key != "file"}]
                if self.amendments.get(rule.id, {}).get("text") or self.amendments.get(rule.id, {}).get("short")
                else [],
                "pack_texts": [{"pack": pack, "language": used, "text": text}
                               for pack, used, text in self.pack_texts_of(rule)],
                "deviations": deviations,
            })
        data = {
            "organisation": self.organisation,
            "release": {"name": self.release["name"], "version": self.release["version"]},
            "standard": {"name": STANDARD, "version": self.catalogue_version},
            "language": self.profile["standard"]["language"],
            "packs": self.packs,
            "parameters": self.parameter_table(),
            "rules": entries,
            "retired": self.retired_ids(),
        }
        return json.dumps(data, indent=2, ensure_ascii=False) + "\n"

    def render_kit(self):
        """The files of the kit components ({path: bytes}) and kit.json."""
        files, entries, lang = {}, [], self.profile["standard"]["language"]
        for component in self.kit_components():
            meta = component.meta
            for source in component.sources():
                used, path = component.variant(source, lang)
                if path.is_symlink() or not path.resolve().is_relative_to(component.folder.resolve()):
                    raise RuntimeError(f"{self.rel(path)}: a file of a kit component is a symbolic link or "
                                       "lies outside it; the build reads no link")
                if used != lang and component.variants(source):
                    self.findings.note(self.rel(path), f"no '{lang}' variant, using '{used}'")
                data = path.read_bytes()
                if source in meta.get("templated", []):
                    data = self.fill(data.decode("utf-8"), json_text=source.endswith(".json")).encode("utf-8")
                files[f"kit/{component.id}/{source}"] = data
                if source in meta.get("executable", []):
                    self.executable.add(f"kit/{component.id}/{source}")
            entry = {
                "id": component.id,
                "origin": component.origin,
                "kind": meta["kind"],
                "pack": meta["pack"],
                "description": meta["description"],
                "licence": meta.get("licence") if component.sources() else None,  # else the release's
                "applies_to": meta["applies_to"],
                "implements": meta.get("implements", []),
                "delivery": component.delivery,
                "options": {name: self.param(name, self.declared.get(name, spec)["default"])  # with default_when
                            for name, spec in meta.get("options", {}).items()},
                "targets": [{"link" if isinstance(source, InRepository) else "source": source, "path": path,
                             **{key: target[key] for key in ("visibility", "kind") if key in target}}
                            for (source, path), target in zip(self.targets(component), component.path_targets())],
            }
            if "replaces" in meta:
                entry["replaces"] = meta["replaces"]
            if "run" in meta:
                entry["run"] = f"kit/{component.id}/{meta['run']}"
            entry.update({key: meta[key] for key in ("requirements", "network", "level", "aspects") if key in meta})
            entries.append(entry)
        data = {
            "release": self.release,
            "standard": {"name": STANDARD, "version": self.catalogue_version},
            "handbook_dir": self.handbook_dir(),
            "components": entries,
        }
        if not self.validate("kit.schema.json", data, KIT_FILE):
            raise RuntimeError(f"the written {KIT_FILE} does not match kit.schema.json")
        files[KIT_FILE] = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        return files

    def render_licences(self):
        """The licence texts and a REUSE.toml, so the release is REUSE-compliant on its own."""
        licence = self.profile["organisation"]["licence"]
        texts = {CATALOGUE_LICENCE: self.licence_text(CATALOGUE_LICENCE, own=False),
                 licence: self.licence_text(licence, own=True)}
        attribution = (f"Open Conventions contributors: catalogue {STANDARD} {self.catalogue_version}, "
                       f"{STANDARD_URL}, {CATALOGUE_LICENCE}, adapted by {self.organisation}")
        mixed = CATALOGUE_LICENCE if licence == CATALOGUE_LICENCE else f"{CATALOGUE_LICENCE} AND {licence}"

        groups = {}  # (holder, licence) -> paths of the components with files
        base = f"Open Conventions contributors: catalogue {STANDARD} {self.catalogue_version}, {STANDARD_URL}"
        texts.setdefault(TOOLS_LICENCE, self.licence_text(TOOLS_LICENCE, own=False))
        groups[((base,), TOOLS_LICENCE)] = ["tools/**", "schemas/**"]
        for component in self.kit_components():
            if not component.sources():
                continue
            own, spdx = component.origin == "own", component.meta["licence"]
            texts.setdefault(spdx, self.licence_text(spdx, own=own))
            holders = tuple(self.copyright) if own else (base,)
            groups.setdefault((holders, spdx), []).append(f"kit/{component.id}/**")
        comment = (f"Licence information of the release {self.release['name']} {self.release['version']} "
                   "(https://reuse.software),\nwritten by the handbook build. It is based on the catalogue "
                   f"of Open Conventions, {STANDARD} {self.catalogue_version}\n({STANDARD_URL}), "
                   + one_full_stop(f"licensed {CATALOGUE_LICENCE}, and adapted by {self.organisation}.", self.organisation))
        annotations = [reuse_annotation("**", mixed, [attribution, *self.copyright])]
        annotations += [reuse_annotation(paths, spdx, list(holders)) for (holders, spdx), paths in groups.items()]
        files = {f"LICENSES/{spdx}.txt": path.read_bytes() for spdx, path in texts.items()}
        files["REUSE.toml"] = reuse_toml(annotations, comment)
        return files

    def render(self):
        """Every file of the release except manifest.json and SHA256SUMS: {path: text or bytes}."""
        self.text = self.locale(self.findings)
        self.executable = set()
        rules = self.handbook_rules()
        files = {"agents/handbook.md": self.render_handbook(rules)}
        for area in self.area_keys(rules):
            in_area = [rule for rule in rules if rule.area == area]
            for folder in ("agents", "docs"):
                blocks = [f"# {self.emoji(area) if folder == 'docs' else ''}{self.area_title(area)}"]
                for rule in in_area:
                    blocks += self.render_rule(rule, 2, folder)
                files[f"{folder}/{area}.md"] = self.document(blocks, folder)
        files["docs/deviations.md"] = self.render_deviations()
        files["docs/handbook.md"] = self.render_overview(rules)
        for key, (_, text) in self.pages.items():
            for folder in ("agents", "docs"):
                page = text
                if folder == "docs" and self.emoji(key):  # the title of an own page takes its emoji, as an area's
                    page = f"# {self.emoji(key)}{text[2:]}"
                files[f"{folder}/{key}.md"] = self.document([page], folder)
        files["rules.json"] = self.render_rules_json(rules)
        for rel, text in files.items():  # whatever reached them, the files for agents should carry no emoji
            if rel.startswith("agents/") and emoji_lines(text):
                self.findings.warning(rel, "holds an emoji outside code, which the files for agents should not "
                                      "carry", "Remove the emoji from the own text that the line comes from (an own "
                                      "rule, translation, page, amendment, explanation or label) in the handbook "
                                      "repository.")
        files.update(self.render_kit())
        files.update(self.render_tools())
        files.update(self.render_licences())
        return dict(sorted(files.items()))

    def render_tools(self):
        """handbook.py with its package, oc_release.py and oc_tools.py of common, the schemas and the
        resolved labels, so that every repository can run apply and audit with the tool of its vendored
        handbook release. They come from the catalogue release when it ships the tool, else from the
        handbook-base this tool belongs to; a release of handbook-base before the package shipped
        handbook.py alone."""
        root = self.source if (self.source / "tools" / TOOL).is_file() else TOOL_ROOT
        files = {f"tools/{TOOL}": (root / "tools" / TOOL).read_bytes()}
        for path in sorted((root / "tools" / PACKAGE).glob("*.py")):
            files[f"tools/{PACKAGE}/{path.name}"] = path.read_bytes()
        for name in ("oc_release.py", "oc_tools.py"):
            path = common_part(root, "tools") / name
            if name == "oc_release.py" or path.is_file():
                files[f"tools/{name}"] = path.read_bytes()
        for path in sorted((root / "schemas" / "v1").glob("*.schema.json")):
            files[f"schemas/v1/{path.name}"] = path.read_bytes()
        for path in sorted(common_part(root, "schemas").glob("*.schema.json")):
            files[f"schemas/common/v1/{path.name}"] = path.read_bytes()
        self.executable.add(f"tools/{TOOL}")
        for lang in dict.fromkeys([CANONICAL, self.text.lang]):
            labels = self.text if lang == self.text.lang else self.locale(Findings(), CANONICAL)
            lines = [f"# The labels of this handbook release in '{lang}', resolved by the build for {TOOL}."]
            lines += [f"{key} = {toml_string(value)}" for key, value in labels.resolved().items()]
            files[f"locales/{lang}.toml"] = "\n".join(lines) + "\n"
        return files

    def write(self, folder):
        """Writes the release into an empty folder, with manifest.json and SHA256SUMS."""
        for rel, content in self.render().items():
            path = folder / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, bytes):
                path.write_bytes(content)
            else:
                path.write_text(content, encoding="utf-8", newline="\n")
            path.chmod(0o755 if rel in self.executable else 0o644)
        oc_release.write_manifest(
            folder,
            self.release["name"],
            self.release["version"],
            standard={"name": STANDARD, "version": self.catalogue_version},
            executable=sorted(self.executable),
            extra={"language": self.profile["standard"]["language"]},
        )
        if not self.validate("manifest.schema.json", json.loads((folder / oc_release.MANIFEST).read_text(
                encoding="utf-8")), oc_release.MANIFEST):
            raise RuntimeError("the written manifest does not match manifest.schema.json")
        oc_release.write_sha256sums(folder)


def compare(expected, actual):
    """Differences between two release folders, byte for byte: [(file, problem)]."""
    found = compare_trees(expected, actual)
    return ([(rel, "missing") for rel in found.missing] + [(rel, "not part of the build") for rel in found.stray]
            + [(rel, "differs") for rel in found.differing])


def command_build(hb, folder, check, out, err, notes=True):
    where = hb.rel(Path(os.path.abspath(folder)))  # findings name paths relative to the profile
    if check:
        with tempfile.TemporaryDirectory() as tmp:
            hb.write(Path(tmp))
            hb.findings.print(err, notes)
            problems = compare(Path(tmp), folder)
        if not problems:  # the same bytes, but perhaps behind a link or without an executable bit
            problems = [(rel, problem) for rel, _, problem in
                        (text.partition(": ") for text in oc_release.verify(folder))]
        for rel, problem in problems:
            print(f"{folder}/{rel}: {problem}", file=err)
            hb.findings.error(f"{where}/{rel}", problem, f"Build again with handbook.py build into {where} "
                              "and commit the result.")
        print(f"build --check: {folder}: {'up to date' if not problems else 'out of date, rebuild it'}", file=out)
        return 1 if problems or hb.findings.count("error") else 0
    folder = Path(os.path.abspath(folder))
    problem = oc_release.replace_problem(folder, hb.release["name"])
    if problem:
        print(f"error: {problem}", file=err)
        hb.findings.error(where, problem, "Pass another folder with --out, or move that folder away if it is "
                          "not needed.")
        return 1
    folder.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=f".{folder.name}-", dir=folder.parent))
    try:
        tmp.chmod(0o755)
        hb.write(tmp)
        if hb.findings.count("error"):
            hb.findings.print(err, notes)
            return 1
        if folder.exists():
            shutil.rmtree(folder)
        tmp.rename(folder)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    hb.findings.print(err, notes)
    print(f"build: {folder}: {len(hb.handbook_rules())} rules, {len(hb.kit_components())} kit components", file=out)
    return 0
