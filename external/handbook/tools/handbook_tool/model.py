"""The rules and kit components of a catalogue and a profile."""

from pathlib import Path

from .base import CANONICAL, LANG, RULE_ID
from .text import candidates


class Rule:
    def __init__(self, rule_id, origin, path, meta, sections, family):
        self.id, self.origin, self.path = rule_id, origin, path
        self.meta, self.sections, self.family = meta, sections, family
        self.lang = CANONICAL  # the language of the canonical file
        self.translations = {}  # lang -> (front matter, sections)
        self.own_translations = {}  # the organisation's translations of a catalogue rule
        self.area = None
        self.number = int(RULE_ID.match(rule_id)["n"])

    @property
    def level(self):
        return self.meta["level"]

    @property
    def revision(self):
        return self.meta["revision"]


class InRepository(str):
    """The origin of a target that links to a folder of the repository itself, not to a file of the release."""


class Component:
    """A kit component: kit/<id>/component.toml and its files."""

    def __init__(self, origin, folder, meta):
        self.id, self.origin, self.folder, self.meta = meta["id"], origin, folder, meta

    @property
    def delivery(self):
        return self.meta.get("delivery", "reference")  # a check stays in the release

    def path_targets(self):
        """The targets that deliver to a path of a repository; one of a fetched component has none."""
        return [target for target in self.meta.get("targets", []) if "path" in target]

    def sources(self):
        """The component's own files: those that targets deliver (targets with release name release
        files) and the file a check runs."""
        found = [target["source"] for target in self.meta.get("targets", []) if "source" in target]
        return list(dict.fromkeys(found + ([self.meta["run"]] if "run" in self.meta else [])))

    def variants(self, source):
        """{language: path} of the translated variants of a source: template.de.md next to template.md."""
        path = Path(source)
        if not path.suffix:
            return {}
        found = {}
        for candidate in sorted((self.folder / path.parent).glob(f"{path.stem}.*{path.suffix}")):
            lang = candidate.name[len(path.stem) + 1 : -len(path.suffix)]
            if LANG.match(lang) and lang != CANONICAL:
                found[lang] = candidate
        return found

    def variant(self, source, lang):
        """(language, path) of the file to ship for a source in the handbook's language."""
        variants = self.variants(source)
        for candidate in candidates(lang):
            if candidate in variants:
                return candidate, variants[candidate]
        return CANONICAL, self.folder / source
