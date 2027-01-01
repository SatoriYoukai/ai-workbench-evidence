"""Static argument checks for Python brace-format translations."""

from __future__ import annotations

from _string import formatter_field_name_split
from string import Formatter

from babel.messages.catalog import PYTHON_FORMAT, Catalog, Message, TranslationError


def _brace_arguments(text: str) -> set[int | str]:
    arguments: set[int | str] = set()
    automatic = 0
    manual = False

    def collect(pattern: str, depth: int) -> None:
        nonlocal automatic, manual
        if depth > 1 and '{' in pattern:
            raise ValueError("replacement fields nested too deeply")
        for _, field, spec, conversion in Formatter().parse(pattern):
            if field is None:
                continue
            if conversion not in (None, 's', 'r', 'a'):
                raise ValueError(f"invalid conversion {conversion!r}")

            # Parse the access path without looking up an attribute or item.
            name, path = formatter_field_name_split(field)
            for _ in path:
                pass
            if name == '':
                name = automatic
                automatic += 1
            elif isinstance(name, int):
                manual = True
            if automatic and manual:
                raise ValueError("cannot mix automatic and manual field numbering")
            arguments.add(name)
            if spec:
                collect(spec, depth + 1)

    collect(text, 0)
    return arguments


def _source_arguments(message: Message) -> set[int | str]:
    if 'python-brace-format' not in message.flags or 'no-python-brace-format' in message.flags:
        return set()

    # A translation can share a form for counts covered by different source strings.
    ids = (message.id,) if isinstance(message.id, str) else message.id
    arguments: set[int | str] = set()
    for source in ids:
        try:
            arguments.update(_brace_arguments(source))
        except ValueError:
            # The flag is inferred by Babel, even for other template languages.
            return set()
    if any(isinstance(name, str) and not name.isidentifier() for name in arguments):
        return set()
    return arguments


def _ambiguous_format(message: Message) -> bool:
    ids = (message.id,) if isinstance(message.id, str) else message.id
    if any('${' in source for source in ids):
        return True
    # A date specification like {date:%Y-%m-%d} can also trigger the percent flag.
    if 'python-format' in message.flags and 'no-python-format' not in message.flags:
        if any(PYTHON_FORMAT.search(literal) for source in ids for literal, *_ in Formatter().parse(source)):
            return True
    return bool(message.locations) and all(
        str(path).lower().endswith(('.js', '.jsx', '.ts', '.tsx', '.mjs', '.cjs'))
        for path, _ in message.locations
    )


def _validate_brace_format(message: Message, allowed: set[int | str]) -> None:
    # An explicit index implies that preceding positional arguments exist too.
    last = max((name for name in allowed if isinstance(name, int)), default=-1)
    translations = (message.string,) if isinstance(message.string, str) else message.string
    for idx, translation in enumerate(translations):
        if not translation:
            continue
        label = f'msgstr[{idx}]' if message.pluralizable else 'msgstr'
        try:
            requested = _brace_arguments(translation)
        except ValueError as error:
            raise TranslationError(f'invalid brace format in {label}: {error}') from error
        unknown = {
            name for name in requested - allowed
            if not isinstance(name, int) or name > last
        }
        if unknown:
            names = ', '.join(sorted(map(repr, unknown)))
            raise TranslationError(f'unknown brace-format arguments in {label}: {names}')


def python_brace_format(catalog: Catalog | None, message: Message) -> None:
    """Check for invalid syntax and unknown arguments in brace-format translations.

    >>> python_brace_format(None, Message('{} and {}', '{1} und {0}'))

    :param catalog: the optional message catalog
    :param message: the message to check
    :raises TranslationError: if a translation uses invalid brace syntax or
                              requests an argument unknown to the source
    """
    if not message.string or message.fuzzy:
        return
    allowed = _source_arguments(message)
    if allowed and not _ambiguous_format(message):
        _validate_brace_format(message, allowed)
