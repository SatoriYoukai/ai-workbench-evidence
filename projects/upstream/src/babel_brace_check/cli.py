"""Check one or more gettext catalogs and keep non-blocking advice separate."""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path

from babel.messages.catalog import Catalog, Message, TranslationError
from babel.messages.pofile import PoFileError, read_po

from .core import (
    _ambiguous_format,
    _brace_arguments,
    _source_arguments,
    _validate_brace_format,
)


@dataclass(frozen=True)
class Finding:
    path: str
    line: int | None
    level: str
    code: str
    detail: str


def inspect_message(message: Message, path: str) -> Finding | None:
    """Check a single active message. Skip incomplete plural sets for omissions."""
    if not message.string:
        return None
    allowed = _source_arguments(message)
    if not allowed:
        return None
    mixed = _ambiguous_format(message)
    try:
        _validate_brace_format(message, allowed)
    except TranslationError as error:
        if mixed:
            return Finding(path, message.lineno, "warning", "ambiguous-template", str(error))
        return Finding(path, message.lineno, "error", "invalid-format", str(error))
    translations = (message.string,) if isinstance(message.string, str) else message.string
    if mixed or not all(translations):
        return None

    # An argument used only by one source plural form may legitimately disappear.
    ids = (message.id,) if isinstance(message.id, str) else message.id
    common = set.intersection(*(_brace_arguments(text) for text in ids))
    for text in translations:
        common.difference_update(_brace_arguments(text))
    if not common:
        return None
    missing = ", ".join(repr(name) for name in sorted(common, key=str))
    return Finding(path, message.lineno, "warning", "omitted-argument",
                   f"Review whether the translation still needs {missing}")


def _explicit_lines(raw: bytes) -> set[int]:
    """Locate PO entries explicitly marked as brace format, including literal sources."""
    lines = set()
    marked = False
    for index, raw_line in enumerate(raw.split(b"\n"), 1):
        line = raw_line.strip()
        if line.startswith(b"#,"):
            marked |= any(flag.strip() == b"python-brace-format" for flag in line[2:].split(b","))
        elif re.match(br"^msgid(?:\s|$)", line):
            if marked:
                lines.add(index)
            marked = False
        elif not line or line.startswith((b"msgstr", b"#~")):
            marked = False
    return lines


def _literal_source_advice(message: Message, path: str) -> Finding | None:
    """Babel drops the positive flag when the source has no real fields."""
    if "no-python-brace-format" in message.flags or "python-brace-format" in message.flags:
        return None
    ids = (message.id,) if isinstance(message.id, str) else message.id
    try:
        if any(_brace_arguments(source) for source in ids):
            return None
    except ValueError:
        return None
    try:
        _validate_brace_format(message, set())
    except TranslationError as error:
        return Finding(path, message.lineno, "warning", "literal-source", str(error))
    return None


def load_catalog(path: Path, locale: str | None = None) -> tuple[Catalog, bool, set[int]]:
    raw = path.read_bytes()
    explicit = _explicit_lines(raw)
    try:
        return read_po(io.BytesIO(raw), locale, abort_invalid=True, ignore_obsolete=True), False, explicit
    except PoFileError:
        # Babel #1560. Don't let obsolete editor history hide live messages.
        without_history = re.sub(br"(?m)^#~\|[^\r\n]*", b"#", raw)
        if without_history == raw:
            raise
        catalog = read_po(io.BytesIO(without_history), locale, abort_invalid=True, ignore_obsolete=True)
        return catalog, True, explicit


def inspect_file(path: Path, include_fuzzy: bool) -> Iterator[Finding]:
    try:
        catalog, recovered, explicit = load_catalog(path)
    except (OSError, PoFileError, UnicodeError, ValueError, LookupError) as error:
        yield Finding(str(path), None, "error", "catalog-error", str(error))
        return
    yield from inspect_catalog(catalog, path, recovered, include_fuzzy, explicit)


def inspect_catalog(
    catalog: Catalog, path: Path, recovered: bool, include_fuzzy: bool, explicit: set[int],
) -> Iterator[Finding]:
    if recovered:
        yield Finding(str(path), None, "warning", "obsolete-history",
                      "Ignored obsolete #~| comments in memory after Babel's first parse failed.")
    if catalog.fuzzy and not include_fuzzy:
        yield Finding(str(path), None, "warning", "fuzzy-catalog",
                      "Skipped a fuzzy catalog. Use --include-fuzzy to inspect it.")
        return
    for message in catalog:
        if not message.id or (message.fuzzy and not include_fuzzy):
            continue
        issue = inspect_message(message, str(path))
        if issue is None and message.lineno in explicit and message.string:
            issue = _literal_source_advice(message, str(path))
        if issue:
            yield issue


def print_finding(finding: Finding) -> None:
    where = f"{finding.path}:{finding.line}" if finding.line else finding.path
    line = f"{where}: {finding.level} [{finding.code}] {finding.detail}"
    try:
        print(line)
    except UnicodeEncodeError:
        # A redirected legacy Windows stream may not encode the translated key.
        encoding = sys.stdout.encoding or "ascii"
        print(line.encode(encoding, "backslashreplace").decode(encoding))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="+", metavar="FILE.po")
    parser.add_argument("--include-fuzzy", action="store_true", help="also check provisional translations")
    parser.add_argument("--json", action="store_true", help="write a JSON array")
    options = parser.parse_args()
    findings = [
        finding
        for path in options.files
        for finding in inspect_file(path, options.include_fuzzy)
    ]
    if options.json:
        print(json.dumps([asdict(f) for f in findings], ensure_ascii=True))
    else:
        for finding in findings:
            print_finding(finding)
    if any(f.code == "catalog-error" for f in findings):
        return 2
    return int(any(f.level == "error" for f in findings))


if __name__ == "__main__":
    raise SystemExit(main())
