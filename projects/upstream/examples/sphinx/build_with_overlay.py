"""Run Sphinx 9.2.0 with a process-local guard for three damaged warnings."""
from __future__ import annotations

import gettext
import hashlib
import json
from pathlib import Path
import sys

import sphinx
from sphinx.cmd.build import main as sphinx_build
from sphinx.locale import translators


def fingerprint(source: str, selected: str) -> str:
    return hashlib.sha256((source + "\0" + selected).encode("utf-8")).hexdigest()


class ConsoleGuard(gettext.NullTranslations):
    """Let gettext resolve the user's full preference list before checking a string."""

    def __init__(self, damaged: set[str]):
        super().__init__()
        self.damaged = damaged

    def gettext(self, message: str) -> str:
        selected = super().gettext(message)
        if selected != message and fingerprint(message, selected) in self.damaged:
            return message
        return selected


def main():
    if sphinx.__version__ != "9.2.0":
        raise SystemExit("This workaround is for Sphinx 9.2.0 only. Check your installed release.")
    manifest = json.loads(Path(__file__).with_name("guards.json").read_text(encoding="utf-8"))
    damaged = {row["sha256"] for row in manifest}
    if len(damaged) != 3:
        raise SystemExit("Expected exactly three reviewed source and translation pairs.")
    # Sphinx 9.2.0 looks up this registry for every console message and appends
    # its standard translator as a fallback during CLI initialization. Keep this
    # version-specific change confined to a new command-line process.
    key = ("console", "sphinx")
    guard = ConsoleGuard(damaged)
    if key in translators:
        guard.add_fallback(translators[key])
    translators[key] = guard
    return sphinx_build(sys.argv[1:])


if __name__ == "__main__":
    raise SystemExit(main())
