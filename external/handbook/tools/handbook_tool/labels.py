"""The labels of the handbook's language and the localised findings of the audit."""

import tomllib

from .base import CANONICAL, TOOL_ROOT, Findings
from .text import candidates


def one_full_stop(text, name):
    """The text without a second full stop after a name that ends with one, such as "Chess Club Inc."."""
    return text.replace(f"{name}.", name) if name and name.endswith(".") else text


class Locale:
    """Labels of the built handbook from locales/<lang>.toml, falling back to English.

    folders are tried in order for each language: the organisation's locales/ first, then the
    catalogue's, so an organisation can override labels or add a language.
    """

    def __init__(self, folders, lang, findings):
        folders = [folder for folder in folders if folder is not None]
        self.base = tomllib.loads((folders[-1] / f"{CANONICAL}.toml").read_text(encoding="utf-8"))
        self.chain, self.lang = [], CANONICAL
        for candidate in candidates(lang):
            found = [
                tomllib.loads(path.read_text(encoding="utf-8"))
                for path in (folder / f"{candidate}.toml" for folder in folders)
                if path.is_file()
            ]
            if found and not self.chain and candidate != CANONICAL:
                self.lang = candidate
                missing = sorted(set(self.base) - {key for labels in found for key in labels})
                if missing:
                    findings.note("locales", f"labels missing in '{candidate}', using a fallback for: "
                                  + ", ".join(missing))
            self.chain += found
        if self.lang != lang:
            findings.note("locales", f"no labels for '{lang}', using '{self.lang}'")

    def __call__(self, key, /, **values):
        label = next((labels[key] for labels in self.chain if key in labels), self.base[key])
        return one_full_stop(label.format(**values), values.get("organisation"))

    def resolved(self):
        """Every label with its value in this language, falling back like __call__."""
        return {key: next((labels[key] for labels in self.chain if key in labels), self.base[key])
                for key in self.base}

    def has(self, key):
        return key in self.base


_ENGLISH = []


def english():
    """The English labels of the release this tool belongs to, which hold the findings of the audit."""
    if not _ENGLISH:
        _ENGLISH.append(Locale([TOOL_ROOT / "locales"], CANONICAL, Findings()))
    return _ENGLISH[0]


def say(f, level, where, key, /, **values):
    """A finding of the audit whose message is the label audit_<key> and whose hint is audit_<key>_hint, if
    there is one: in English in the findings, in the handbook's language in the conformance report."""
    en = english()
    hint = en(f"audit_{key}_hint", **values) if en.has(f"audit_{key}_hint") else None
    f.add(level, where, en(f"audit_{key}", **values), hint, label=(key, values))


def localised_finding(item, t):
    """(message, hint) of a finding in the language of the labels t."""
    if item.label is None:
        return item.message, item.hint
    key, values = item.label
    hint, en = item.hint, english()
    if hint and en.has(f"audit_{key}_hint") and hint == en(f"audit_{key}_hint", **values):
        hint = t(f"audit_{key}_hint", **values)  # not a hint of the check's own
    return t(f"audit_{key}", **values), hint


def advice(hb):
    """The level of a finding that only advises: a warning, or an error under audit --strict, which restores
    the errors of the audit before it became advisory; findings that were always warnings stay so. The audit
    fails by default only where a MUST rule is left unmet (also by a check), a vendored release does
    not verify, or a repository sets a parameter looser than the handbook's without a deviation."""
    return "error" if getattr(hb, "strict", False) else "warning"
