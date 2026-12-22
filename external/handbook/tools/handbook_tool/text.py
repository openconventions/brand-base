"""Text and Markdown helpers: TOML dates, sentences, languages, code fences, emojis, headings and tables."""

import datetime
import re

from .base import CANONICAL, HEADING


def plain(value):
    """TOML dates become ISO strings, as in JSON."""
    if isinstance(value, (datetime.date, datetime.datetime, datetime.time)):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [plain(v) for v in value]
    return value


def as_date(value):
    return datetime.date.fromisoformat(str(value)[:10])


def is_sentence(text):
    """At least one full sentence: two words, twelve characters and a closing punctuation mark."""
    text = text.strip().rstrip(")\"'»«”“’‘")
    return len(text) >= 12 and len(text.split()) >= 2 and text[-1:] in (".", "!", "?")


def candidates(lang):
    """Languages to try in order: the tag, its primary subtag, then the canonical language."""
    return list(dict.fromkeys([lang, lang.split("-")[0], CANONICAL]))


def fenced(lines):
    """Yields (line, inside_code_fence) so that headings in code blocks are left alone."""
    fence = ""
    for line in lines:
        stripped = line.lstrip()
        if not fence and stripped[:3] in ("```", "~~~"):
            fence = stripped[:3]
            yield line, True
        elif fence and stripped.startswith(fence):
            fence = ""
            yield line, True
        else:
            yield line, bool(fence)


# Emojis as decision 0020 of the project means them: pictographs, dingbats and their variation selector.
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2300-\u23FF\u2600-\u27BF\u2B00-\u2BFF\uFE0F]")
LEGEND_PLACES = ("deviations", "exceptions", "explanations")  # legend keys besides areas, levels and rules
# One emoji as a person sees it: a keycap, a flag of two regional indicators, or a pictograph with an
# optional variation selector or skin tone, joined to more of them by zero-width joiners, with an
# optional tag sequence (subdivision flags).
_PICTOGRAPH = ("[\U0001F000-\U0001FAFF\u2300-\u23FF\u2600-\u27BF\u2B00-\u2BFF\u00A9\u00AE\u203C\u2049"
               "\u2122\u2139\u2194-\u2199\u21A9\u21AA\u3030\u303D\u3297\u3299](?:\uFE0F|[\U0001F3FB-\U0001F3FF])?")
ONE_EMOJI = re.compile(f"^(?:[0-9#*]\uFE0F?\u20E3|[\U0001F1E6-\U0001F1FF]{{2}}|{_PICTOGRAPH}(?:\u200D{_PICTOGRAPH})*"
                       "(?:[\U000E0020-\U000E007E]+\U000E007F)?)$")


# One emoji as decoration may be: a keycap, a flag, or a character that EMOJI matches or that a variation
# selector shows as an emoji (©️, ↔️, Ⓜ️), with a skin tone, joined parts and a tag sequence.
_UNIT = ("(?:[\U0001F000-\U0001FAFF\u2300-\u23FF\u2600-\u27BF\u2B00-\u2BFF](?:\uFE0F|[\U0001F3FB-\U0001F3FF])?"
         "|[^\\s\uFE0F]\uFE0F|\uFE0F)")
EMOJI_GRAPHEME = (f"(?:[0-9#*]\uFE0F?\u20E3|[\U0001F1E6-\U0001F1FF]{{2}}|{_UNIT}(?:\u200D{_UNIT})*"
                  "(?:[\U000E0020-\U000E007E]+\U000E007F)?)")
LEADING_EMOJI = re.compile(rf"^(\s*(?:[-*+]|[0-9]+[.)])\s+){EMOJI_GRAPHEME}\s*")  # of a list item
CELL_EMOJI = re.compile(rf"^\s*{EMOJI_GRAPHEME}\s*$")  # a table cell that is one emoji
TABLE_ROW = re.compile(r"^\s*\|")


def outside_code(line):
    """The parts of a line outside its code spans, whose text is content (an emoji in `…` stays)."""
    spans, parts, start = code_spans(line), [], 0
    for begin, end in spans:
        parts.append(line[start:begin])
        start = end
    return parts + [line[start:]]


def undecorated(line):
    """A line without the decoration that decision 0020 allows under guided: the emoji that leads a list
    item and a table cell that is one emoji. Every other emoji stays."""
    match = LEADING_EMOJI.match(line)
    if match:
        return match[1] + line[match.end():]
    if TABLE_ROW.match(line):
        return "|".join(" " if CELL_EMOJI.match(cell) else cell for cell in line.split("|"))
    return line


def emoji_lines(text, decorated=False):
    """The lines of a text with an emoji outside code blocks and code spans; with decorated, the
    decoration that undecorated() takes away does not count."""
    found = []
    for line, in_fence in fenced(text.split("\n")):
        rest = undecorated(line) if decorated else line
        if not in_fence and any(EMOJI.search(part) for part in outside_code(rest)):
            found.append(line)
    return found


def without_decoration(text):
    """Text without the decoration of list items and table cells, for the files for agents."""
    return "\n".join(line if in_fence else undecorated(line) for line, in_fence in fenced(text.split("\n")))


def code_spans(line):
    """[(start, end)] of the code spans of a line: a run of backticks up to the next run of the same
    length (CommonMark); a run without its partner is plain text."""
    runs, spans, k = [(m.start(), m.end()) for m in re.finditer(r"`+", line)], [], 0
    while k < len(runs):
        length = runs[k][1] - runs[k][0]
        close = next((j for j in range(k + 1, len(runs)) if runs[j][1] - runs[j][0] == length), None)
        if close is None:
            k += 1
            continue
        spans.append((runs[k][0], runs[close][1]))
        k = close + 1
    return spans


def shift_headings(text, levels):
    lines = []
    for line, in_fence in fenced(text.split("\n")):
        if not in_fence and HEADING.match(line):
            line = "#" * levels + line
        lines.append(line)
    return "\n".join(lines)


def cell(value):
    return str(value).replace("|", "\\|").replace("\n", " ")


def table(header, rows):
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    lines += ["| " + " | ".join(cell(v) for v in row) + " |" for row in rows]
    return "\n".join(lines)
