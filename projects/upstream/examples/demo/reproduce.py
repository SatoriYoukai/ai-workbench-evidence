"""End-to-end check. Run with the interpreter belonging to pybabel."""
from __future__ import annotations

import argparse
import gettext
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import babel
from babel.messages.catalog import Message, TranslationError
from babel.messages.checkers import checkers

SOURCE = "Your order {order_id} is ready, {name}."
CASES = [
    ("unchanged", "{name}，你的订单 {order_id} 已备好。"),
    ("typo", "{姓名}，你的订单 {order_id} 已备好。"),
    ("bad-brace", "{name，订单已备好。"),
    ("legal-omission", "订单 {order_id} 已备好。"),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expect", choices=("baseline", "fixed"), required=True)
    args = parser.parse_args()
    fixed = args.expect == "fixed"
    pybabel = Path(sys.executable).with_name("pybabel.exe" if os.name == "nt" else "pybabel")
    print(json.dumps({"Babel": babel.__version__, "Python": sys.version.split()[0],
                      "checkers": [f"{c.__module__}.{c.__name__}" for c in checkers],
                      "expect": args.expect}))
    assert {"num_plurals", "python_format"} <= {c.__name__ for c in checkers}
    with tempfile.TemporaryDirectory() as tmp:
        for label, translated in CASES:
            po = Path(tmp, label + ".po")
            mo = po.with_suffix(".mo")
            intro = 'msgid ""\nmsgstr ""\n"Language: zh_CN\\n"\n'
            intro += '"Content-Type: text/plain; charset=UTF-8\\n"\n\n'
            intro += '#, python-brace-format\n'
            intro += f'msgid "{SOURCE}"\nmsgstr "{translated}"\n'
            po.write_text(intro, encoding="utf-8")
            env = {**os.environ, "PYTHONUTF8": "1", "BABEL_PYPROJECT_TOML": "none"}
            cmd = [str(pybabel), "compile", "-l", "zh_CN", "-i", po.name, "-o", mo.name]
            compiled = subprocess.run(cmd, cwd=tmp, capture_output=True, env=env,
                                      encoding="utf-8", check=False)
            msg = Message(SOURCE, translated)
            errors = msg.check()
            assert "python-brace-format" in msg.flags
            assert all(isinstance(e, TranslationError) for e in errors)
            catalog = gettext.GNUTranslations(io.BytesIO(mo.read_bytes()))
            value = catalog.gettext(SOURCE)
            assert value == translated
            try:
                output = value.format(name="小林", order_id=125)
                runtime_error = None
            except (KeyError, ValueError) as e:
                output = None
                runtime_error = type(e).__name__
            print(json.dumps({
                "case": label, "compile_exit": compiled.returncode,
                "diagnostics": [s for s in compiled.stderr.splitlines() if "error:" in s],
                "message_errors": [str(e) for e in errors], "mo_written": mo.exists(),
                "if_mo_used_anyway": runtime_error or output,
            }, ensure_ascii=False))
            expected = {"typo": "KeyError", "bad-brace": "ValueError"}.get(label)
            assert runtime_error == expected
            assert bool(errors) == (fixed and expected is not None)
            assert compiled.returncode == int(bool(errors))
            if errors:
                assert str(errors[0]) in compiled.stderr


if __name__ == "__main__":
    main()
