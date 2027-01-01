"""The output must survive a failed check, a skipped catalog or an I/O failure."""
import gettext
import io
import subprocess
import sys

import pytest

from babel_brace_check.stage import compile_one

HEADER = (
    'msgid ""\nmsgstr ""\n"Language: zh_CN\\n"\n'
    '"Content-Type: text/plain; charset=UTF-8\\n"\n\n'
)
GOOD = 'msgid "Hi {name}"\nmsgstr "你好 {name}"\n'
BAD = 'msgid "Hi {name}"\nmsgstr "你好 {nam}"\n'
OLD = b"previous artifact"


def inputs(tmp_path, content):
    source = tmp_path / "messages.po"
    output = tmp_path / "out.mo"
    source.write_text(content, encoding="utf-8")
    output.write_bytes(OLD)
    return source, output


@pytest.mark.parametrize("source_text,include_fuzzy,strict", [
    (HEADER + BAD, False, False),
    (HEADER + '#, fuzzy\n' + BAD, True, False),
    (HEADER + '#, fuzzy\n' + GOOD, False, False),
    ('#, fuzzy\n' + HEADER + GOOD, False, False),
    (HEADER, False, False),
    (HEADER + 'msgid "Hi {name}"\nmsgstr "你好"\n', False, True),
    (HEADER + 'msgid "Hi %(name)s"\nmsgstr "你好 %(nam)s"\n', False, False),
    (HEADER + 'msgid "Hi ${name}"\nmsgstr "你好 ${nam}"\n', False, True),
])
def test_failed_stage_keeps_previous_data(tmp_path, source_text, include_fuzzy, strict):
    source, output = inputs(tmp_path, source_text)
    before = source.read_bytes()
    assert compile_one(source, output, "zh_CN", include_fuzzy, strict) == 1
    assert source.read_bytes() == before
    assert output.read_bytes() == OLD


@pytest.mark.parametrize("prefix", ["", "#, fuzzy\n"])
def test_publish_and_readback(tmp_path, prefix):
    source, output = inputs(tmp_path, HEADER + prefix + GOOD)
    assert compile_one(source, output, "zh_CN", bool(prefix), False) == 0
    catalog = gettext.GNUTranslations(io.BytesIO(output.read_bytes()))
    assert catalog.gettext("Hi {name}").format(name="李") == "你好 李"


def test_does_not_publish_after_reader_error(tmp_path, monkeypatch):
    source, output = inputs(tmp_path, HEADER + GOOD)

    def fail(_):
        raise OSError("readback failed")

    monkeypatch.setattr(gettext, "GNUTranslations", fail)
    with pytest.raises(OSError, match="readback"):
        compile_one(source, output, "zh_CN", False, False)
    assert output.read_bytes() == OLD
    assert sorted(tmp_path.iterdir()) == [source, output]


def test_no_overwriting_input_or_wrong_extension(tmp_path):
    source, _ = inputs(tmp_path, HEADER + GOOD)
    for path in (source, tmp_path / "wrong.txt"):
        with pytest.raises(ValueError):
            compile_one(source, path, "zh_CN", False, False)


def test_reject_wrong_locale(tmp_path):
    source, output = inputs(tmp_path, HEADER + GOOD)
    with pytest.raises(ValueError, match="differs"):
        compile_one(source, output, "fr", False, False)
    assert output.read_bytes() == OLD


@pytest.mark.parametrize("invalid", ["", "xx_XX"])
def test_reject_invalid_language_header(tmp_path, invalid):
    source, output = inputs(tmp_path, HEADER.replace("zh_CN", invalid) + GOOD)
    with pytest.raises(ValueError):
        compile_one(source, output, "zh_CN", False, False)
    assert output.read_bytes() == OLD


def test_no_language_header_keeps_explicit_locale(tmp_path):
    source, output = inputs(tmp_path, HEADER.replace('"Language: zh_CN\\n"\n', '') + GOOD)
    assert compile_one(source, output, "zh_CN", False, False) == 0
    catalog = gettext.GNUTranslations(io.BytesIO(output.read_bytes()))
    assert catalog.info()["language"].startswith("zh")


def test_fuzzy_percent_error_only_blocks_fuzzy_builds(tmp_path):
    source, output = inputs(
        tmp_path, HEADER + GOOD + '\n#, fuzzy\nmsgid "Hi %(name)s"\nmsgstr "你好 %(nam)s"\n'
    )
    assert compile_one(source, output, "zh_CN", True, False) == 1
    assert output.read_bytes() == OLD
    assert compile_one(source, output, "zh_CN", False, False) == 0
    catalog = gettext.GNUTranslations(io.BytesIO(output.read_bytes()))
    assert catalog.gettext("Hi {name}") == "你好 {name}"
    assert catalog.gettext("Hi %(name)s") == "Hi %(name)s"


def test_legacy_obsolete_history_recovery(tmp_path):
    source, output = inputs(tmp_path, HEADER + GOOD + '\n#~| msgid "Old"\n#~ msgid "Retired"\n#~ msgstr "No"\n')
    before = source.read_bytes()
    assert compile_one(source, output, "zh_CN", False, False) == 0
    assert source.read_bytes() == before
    catalog = gettext.GNUTranslations(io.BytesIO(output.read_bytes()))
    assert catalog.gettext("Hi {name}") == "你好 {name}"
    assert catalog.gettext("Retired") == "Retired"


@pytest.mark.parametrize("source_text,target", [
    ("Hi {{name}}", "Hi {name}"),
    ("Hi there", "Hi {name"),
])
def test_explicit_literal_source_strict_mode(tmp_path, source_text, target, capsys):
    message = f'msgctxt "button"\nmsgid "{source_text}"\nmsgstr "{target}"\n'
    marked = '#, python-brace-format\n' + message
    source, output = inputs(tmp_path, HEADER + marked)
    assert compile_one(source, output, "zh_CN", False, True) == 1
    assert "warning [literal-source]" in capsys.readouterr().out
    assert output.read_bytes() == OLD
    source.write_text(HEADER + message, encoding="utf-8")
    assert compile_one(source, output, "zh_CN", False, True) == 0


def test_literal_marker_does_not_leak_to_next_entry(tmp_path):
    data = (
        '#, python-brace-format\nmsgid "Hi {{name}}"\nmsgstr "Hallo {{name}}"\n\n'
        'msgid "Code"\nmsgstr "Value {other}"\n'
    )
    source, output = inputs(tmp_path, HEADER + data)
    assert compile_one(source, output, "zh_CN", False, True) == 0


def test_cli_failure_then_recovery(tmp_path):
    source, output = inputs(tmp_path, "\ufeff" + HEADER + BAD)
    cmd = [sys.executable, "-m", "babel_brace_check.stage", "-l", "zh_CN", "-o", str(output), str(source)]
    assert subprocess.run(cmd, check=False, capture_output=True, timeout=60).returncode != 0
    assert output.read_bytes() == OLD
    source.write_text(HEADER + GOOD, encoding="utf-8")
    assert subprocess.run(cmd, check=False, capture_output=True, timeout=60).returncode == 0
    assert output.read_bytes() != OLD
