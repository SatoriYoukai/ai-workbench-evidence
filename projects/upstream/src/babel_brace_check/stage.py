"""Check one PO, stage and read back its MO, then replace the named output."""
from __future__ import annotations

import argparse
import gettext
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from babel import Locale, UnknownLocaleError
from babel.messages.mofile import write_mo
from babel.messages.pofile import PoFileError

from .cli import Finding, inspect_catalog, load_catalog, print_finding


def compile_one(source: Path, output: Path, locale: str, include_fuzzy: bool, strict: bool) -> int:
    if output.suffix.lower() != ".mo" or output.resolve() == source.resolve():
        raise ValueError("choose a separate .mo output path")
    if output.exists() and output.samefile(source):
        raise ValueError("input and output refer to the same file")
    requested = Locale.parse(locale)
    catalog, recovered, explicit = load_catalog(source, locale)
    if catalog.locale is None:
        raise ValueError("empty or unrecognized Language header")
    if catalog.locale != requested:
        raise ValueError(f"catalog locale {catalog.locale} differs from {requested}")

    findings = list(inspect_catalog(catalog, source, recovered, include_fuzzy, explicit))
    for finding in findings:
        print_finding(finding)
    if any(f.level == "error" or f.code == "fuzzy-catalog" for f in findings):
        return 1
    if strict and findings:
        return 1

    # Keep Babel's other registered checkers, including plural and %-format checks.
    failed = False
    for message, errors in catalog.check():
        if message.fuzzy and not include_fuzzy:
            continue
        for error in errors:
            print_finding(Finding(str(source), message.lineno, "error", "babel-check", str(error)))
            failed = True
    if failed:
        return 1
    has_translation = any(
        message.id and (include_fuzzy or not message.fuzzy)
        and (message.string if isinstance(message.string, str) else any(message.string or ()))
        for message in catalog
    )
    if not has_translation:
        print_finding(Finding(str(source), None, "error", "no-translations",
                              "No active translations to publish."))
        return 1

    # The existing destination stays in place until the new file is complete.
    with TemporaryDirectory(dir=output.parent) as tmp:
        staged = Path(tmp) / "staged.mo"
        with staged.open("wb") as stream:
            write_mo(stream, catalog, use_fuzzy=include_fuzzy)
        with staged.open("rb") as stream:
            gettext.GNUTranslations(stream)
        os.replace(staged, output)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, metavar="FILE.po")
    parser.add_argument("-o", "--output", required=True, type=Path, metavar="FILE.mo")
    parser.add_argument("-l", "--locale", required=True, help="locale, for example zh_CN")
    parser.add_argument("--include-fuzzy", action="store_true", help="check and compile provisional translations")
    parser.add_argument("--warnings-as-errors", action="store_true", help="refuse all advisory findings")
    args = parser.parse_args()
    try:
        return compile_one(args.source, args.output, args.locale, args.include_fuzzy, args.warnings_as_errors)
    except (OSError, PoFileError, UnicodeError, ValueError, LookupError, UnknownLocaleError) as error:
        print_finding(Finding(str(args.source), None, "error", "compile-error", str(error)))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
