import json
import os
import subprocess
import sys

import pytest
from babel.messages.catalog import Catalog, Message, TranslationError
from babel.messages.checkers import checkers

from babel_brace_check.core import python_brace_format


def test_entrypoint_preserves_other_checkers():
    assert checkers.count(python_brace_format) == 1
    assert Message("Invoice %(id)s", "Facture %(x)s").check()
    assert Message(("one", "{n} items"), ("one",)).check(Catalog(locale="en"))


@pytest.mark.parametrize(
    "source,translated",
    [
        ("{a:{b}}", "{a:{c}}"),
        ("{0:{1}}", "{0:{1:{{}}}}"),
        ("{amount}", "{amount:{width}}"),
        ("{x}", "{x!z}"),
        ("{}", "{1}"),
        ("{} {}", "{0} {}"),
        ("{0}", "{0[name]tail}"),
        ("{0}", "{0[]}"),
        ("{} {}", "{:{0}}"),
        ("{quantity:>8}", "{quantity:>{width}}"),
        ("{0}", "{0:{0:{0}}}"),
        ("{a}", "{a"),
        ("{name}", "{姓名}"),
        ("{w}", "{ｗ}"),
        ("Published {date:%Y-%m-%d}", "Gebucht {dat:%Y-%m-%d}"),
        (("One", "{n} apples"), ("Jedno", "{n}", "{qty}")),
    ],
)
def test_bad_translation(source, translated):
    errors = Message(source, translated).check()
    assert len(errors) == 1
    assert isinstance(errors[0], TranslationError)


@pytest.mark.parametrize(
    "source,translated",
    [
        ("{0:{1}}", "{0:{1:>1}}"),
        ("{1}", "{}"),
        ("{} {}", "{1} {0} {1}"),
        ("{0}", "{٠} {00}"),
        ("{city}", "Done"),
        ("{a}", "{{value}} {a!a}"),
        ("{name} {quantity}", "{quantity} {name}"),
        ("{month}", "{month.forms[X]}"),
        ("{0.amount}", "{.amount}"),
        ("{[k]}", "{0[k]}"),
        ("{房间}", "{房间}"),
        ("{} {}", "{:{}}"),
        ("{value:>{width}.{p}f}", "{value:.{p}f}"),
        ("{price:.2f}", "{price!s}"),
        ("Only literal {{braces}}", "{{translated}}"),
        (("Move {file}", "Move {count} files"), ("移动 {count} 项",)),
        (("{file}", "{count} files"), ("{count}", "{file}", "{count}")),
    ],
)
def test_valid_translation(source, translated):
    assert Message(source, translated).check() == []


@pytest.mark.parametrize("kwargs", [
    {"flags": ["no-python-brace-format"]},
    {"flags": ["fuzzy"]},
    {"locations": [("src/file.js", 3)]},
])
def test_skip_nonblocking_inputs(kwargs):
    assert Message("{name}", "{other}", **kwargs).check() == []


def test_dont_block_other_template_languages():
    assert Message('{"a": 1}', '{"b": 1}').check() == []
    assert Message("${title}", "${titre}").check() == []
    assert Message("%(n)s {label}", "%(n)s {autre}").check() == []
    assert Message("{$ x + y $}", "{$ x + z $}").check() == []


def test_percent_opt_out_does_not_disable_brace_checks():
    message = Message("Discount 20% for {name}", "Rabatt 20% für {nam}", flags=["no-python-format"])
    with pytest.raises(TranslationError):
        python_brace_format(None, message)


def invoke(po, *options):
    return subprocess.run(
        [sys.executable, "-m", "babel_brace_check.cli", "--json", str(po), *options],
        text=True, capture_output=True, timeout=30, check=False,
    )


def test_cli_fuzzy_and_advice(tmp_path):
    po = tmp_path / "messages.po"
    po.write_text(
        'msgid ""\nmsgstr ""\n"Content-Type: text/plain; charset=UTF-8\\n"\n\n'
        '#, fuzzy\nmsgid "{name}"\nmsgstr "{bad}"\n\n'
        'msgid "Undo {}"\nmsgstr "Undo"\n\n'
        'msgid "Hi ${name}"\nmsgstr "Hi ${other}"\n\n'
        'msgid "Move {filename}"\nmsgid_plural "Move {count} files"\n'
        'msgstr[0] "Move"\nmsgstr[1] "Move {count}"\n',
        encoding="utf-8",
    )
    result = invoke(po)
    assert result.returncode == 0
    assert [f["code"] for f in json.loads(result.stdout)] == [
        "omitted-argument", "ambiguous-template",
    ]
    with_fuzzy = invoke(po, "--include-fuzzy")
    assert with_fuzzy.returncode == 1
    diagnostics = json.loads(with_fuzzy.stdout)
    assert diagnostics[0]["line"] == 6
    assert diagnostics[0]["code"] == "invalid-format"


def test_cli_reports_bad_input(tmp_path):
    bad = tmp_path / "bad.po"
    bad.write_text('msgid "{"\nother "not a PO keyword"\n', encoding="utf-8")
    for target in (bad, tmp_path / "missing.po"):
        result = invoke(target)
        assert result.returncode == 2
        assert json.loads(result.stdout)[0]["code"] == "catalog-error"


def test_printing_to_legacy_pipe_does_not_make_advice_fatal(tmp_path):
    po = tmp_path / "messages.po"
    po.write_text(
        'msgid ""\nmsgstr ""\n"Content-Type: text/plain; charset=UTF-8\\n"\n\n'
        'msgid "{a} and {名}"\nmsgstr "{a}"\n',
        encoding="utf-8",
    )
    result = subprocess.run(
        [sys.executable, "-m", "babel_brace_check.cli", str(po)],
        check=False, capture_output=True, timeout=60, env={**os.environ, "PYTHONIOENCODING": "cp1252"},
    )
    assert result.returncode == 0, result.stderr
    assert b"warning [omitted-argument]" in result.stdout
    assert b"\\u540d" in result.stdout


def test_cli_ignores_obsolete_history_without_mutating_the_po(tmp_path):
    po = tmp_path / "messages.po"
    data = (
        b'msgid ""\nmsgstr ""\n"Content-Type: text/plain; charset=UTF-8\\n"\n\n'
        b'msgid "Hello {name}"\nmsgstr "Hello {typo}"\n\n'
        b'#, fuzzy\n#~| msgid "Old"\n#~ msgid "Obsolete"\n#~ msgstr "Unused"\n'
    )
    po.write_bytes(data)
    result = invoke(po)
    assert result.returncode == 1
    findings = json.loads(result.stdout)
    assert findings[-1]["line"] == 5
    assert findings[-1]["code"] == "invalid-format"
    assert po.read_bytes() == data
