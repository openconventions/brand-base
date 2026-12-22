"""The modules of the handbook tool; tools/handbook.py next to this folder is its entry point.

- base: the paths, the version, the constants and the findings (the shared model of oc_tools)
- text: text and Markdown helpers; files: the files of profiles, catalogues and releases
- labels: the labels of the handbook's language; model: rules and kit components
- profile: Handbook (a profile with its catalogue) and ReleaseHandbook (a built release in its place)
- check: the checks of a profile and of the changes since a release; build: the release and build
- repository: what a repository declares, holds and is called; runner: the checks of the kit
- audit, report, apply, init: the other commands; cli: the command line

The names below are the ones the tests and other tools use; everything else is reached through its
module, such as handbook_tool.runner.CHECK_SECONDS.
"""

from .base import PLACEHOLDER, Findings, UsageError
from .build import compare
from .cli import main
from .files import create_file, placeholders, reserved_target
from .init import licence_text_id, placeholder_licence, third_party_folders
from .profile import Handbook, ReleaseHandbook
from .text import EMOJI, ONE_EMOJI, emoji_lines, is_sentence

__all__ = [
    "EMOJI", "ONE_EMOJI", "PLACEHOLDER", "Findings", "Handbook", "ReleaseHandbook", "UsageError", "compare",
    "create_file", "emoji_lines", "is_sentence", "licence_text_id", "main", "placeholder_licence", "placeholders",
    "reserved_target", "third_party_folders",
]
