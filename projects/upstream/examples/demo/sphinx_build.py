"""Reproduce Sphinx #14664 from distributed wheels in a private temporary tree."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import sphinx


def build(root: Path, language: str, trigger: str, overlay=False, strict=False, builder="dummy"):
    child = root / f"{language.replace(':', '-')}-{trigger}"
    document_language = language.split(":")[0]
    source = child / "src"
    source.mkdir(parents=True)
    (source / "index.rst").write_text("Example\n=======\n", encoding="utf-8")
    types = ", types=(str,)" if trigger == "explicit" else ""
    override = (
        "example_label = 23\n\ndef setup(app):\n"
        f"    app.add_config_value('example_label', 'Caption', 'env'{types})"
    )
    (source / "conf.py").write_text(
        f"project = 'Example'\nlanguage = '{document_language}'\n{override}\n", encoding="utf-8",
    )
    env = {**os.environ, "PYTHONUTF8": "1", "LANGUAGE": language, "NO_COLOR": "1",
           "TMP": str(child), "TEMP": str(child), "TMPDIR": str(child)}
    command = [sys.executable, "-m", "sphinx"]
    if overlay:
        wrapper = Path(__file__).resolve().parents[1] / "sphinx" / "build_with_overlay.py"
        command = [sys.executable, str(wrapper)]
    if strict:
        command.append("-W")
    process = subprocess.run(
        [*command, "-N", "-T", "-b", builder, "src", "out"],
        cwd=child, env=env, capture_output=True, encoding="utf-8", timeout=120,
    )
    output = process.stdout + "\n" + process.stderr
    diagnostic = [line.strip() for line in output.splitlines()
                  if "KeyError:" in line or "ValueError:" in line or "example_label" in line]
    print(json.dumps({"language": language, "trigger": trigger, "build_exit": process.returncode,
                      "config_handler_error": "check_confval_types" in output,
                      "diagnostic": diagnostic[:3]}, ensure_ascii=False), flush=True)
    if builder == "html" and process.returncode == 0:
        markup = (child / "out" / "index.html").read_text(encoding="utf-8")
        assert f'lang="{document_language}"' in markup
    return process.returncode, output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--overlay", action="store_true")
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--builder", choices=["dummy", "html"], default="dummy")
    parser.add_argument("--preferences", action="store_true", help="also check mixed LANGUAGE lists")
    args = parser.parse_args()
    print(sphinx.__version__, sys.version.split()[0], flush=True)
    with tempfile.TemporaryDirectory() as temp:
        languages = ["en", "el", "fa"]
        if args.preferences:
            languages += ["fa:el", "el:fa"]
        for language in languages:
            for trigger in ["explicit", "inferred"]:
                status, output = build(Path(temp), language, trigger, args.overlay, args.strict, args.builder)
                primary = language.split(":")[0]
                failure = primary == "el" or (primary == "fa" and trigger == "inferred")
                if failure and not args.overlay:
                    assert status == 2 and "check_confval_types" in output, output[-1200:]
                else:
                    assert status == int(args.strict) and "example_label" in output, output[-1200:]
                    if primary == "fa" and trigger == "explicit":
                        assert "پیکربندی" in output, output[-1200:]
                    if failure:
                        assert "The config value" in output, output[-1200:]


if __name__ == "__main__":
    main()
