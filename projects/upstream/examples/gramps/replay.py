"""Headless replay of two Czech date-range translations from Gramps 6.0.8.

The only external tool is GNU msgfmt, as used by the distribution's setup.py.
Use python -IB -X utf8 replay.py PATH/gramps-6.0.8.tar.gz [--wsl-local ROOT].
"""
from __future__ import annotations

import argparse
import ast
import collections
import gettext
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
from types import ModuleType, SimpleNamespace

HERE = Path(__file__).resolve().parent
PIN = "d095528cd01d4e0838a39ee623c6ddcfb92b50025a1efe7ff3a02f9513fbd3d0"
DISPLAY = "gramps/gen/datehandler/_datedisplay.py"
STRINGS = "gramps/gen/datehandler/_datestrings.py"
CZECH = "gramps/gen/datehandler/_date_cs.py"
TRANSLATION = "gramps/gen/utils/grampstranslation.py"
PO = "po/cs.po"
DATE = "gramps/gen/lib/date.py"
HANDLER = "gramps/gen/datehandler/_datehandler.py"
FILES = (DISPLAY, STRINGS, CZECH, TRANSLATION, PO, DATE, HANDLER, "setup.py", "po/LINGUAS")
SOURCE = "{long_month} {year}"


def read_archive(path):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != PIN:
        raise ValueError("Expected the reviewed 6.0.8 source distribution")
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        return {p: archive.extractfile("gramps-6.0.8/" + p).read().decode("utf-8") for p in FILES}


def compile_po(text, local):
    cmd = ["msgfmt"]
    if local:
        p = local.resolve()
        prefix = "/mnt/" + p.drive[0].lower() + p.as_posix()[2:] + "/usr"
        cmd = ["wsl.exe", "-d", "Ubuntu", "--exec", "env", "LC_ALL=C.UTF-8",
               "LD_LIBRARY_PATH=" + prefix + "/lib/x86_64-linux-gnu", prefix + "/bin/msgfmt"]
    task = subprocess.run(cmd + ["-o", "-", "-"], input=text.encode("utf-8"),
                          capture_output=True, check=True, timeout=90)
    version = subprocess.check_output(cmd + ["--version"], stderr=subprocess.PIPE,
                                      timeout=60).decode().splitlines()[0]
    return task.stdout, version


def reviewed_classes(src):
    # Only named declarations from the hash-pinned sources are compiled.
    # No distribution setup, package initializer, parser, or GUI is loaded.
    module = ModuleType("review._datehandler")
    module.locale_tformat = {"cs_CZ": "%/d.%/m.%Y"}
    sys.modules[module.__name__] = module
    scope = dict(__name__="review.display", __package__="review", collections=collections,
                 gettext=gettext, BaseObject=object)
    for path, names in [(TRANSLATION, {"Lexeme", "GrampsTranslations"}),
                        (STRINGS, {"DateStrings"}), (DATE, {"Date"}),
                        (DISPLAY, {"_T_", "DateDisplay"}), (CZECH, {"DateDisplayCZ"})]:
        body = [node for node in ast.parse(src[path]).body
                if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in names]
        assert {node.name for node in body} == names
        if path == DATE:
            # Real constants and accessors on a bounded date record.
            getters = {"get_calendar", "get_quality", "get_modifier", "get_new_year",
                       "get_start_date", "get_stop_date", "is_compound"}
            body[0].body = [node for node in body[0].body
                            if 584 <= node.lineno <= 623 or getattr(node, "name", "") in getters]
        exec(compile(ast.Module(body, type_ignores=[]), path, "exec"), scope)
    return SimpleNamespace(**scope)


def evaluate(src, mo):
    g = reviewed_classes(src)
    tr = g.GrampsTranslations(io.BytesIO(mo))
    display = g.DateDisplayCZ(format=4, blocale=SimpleNamespace(translation=tr, calendar="cs_CZ"))
    selectors = [tr.sgettext("", ctx) for ctx in ("between-date", "and-date")]
    assert selectors == ["between", "and"]
    assert [display.FORMATS_long_month_year[k] for k in selectors] == [
        "{long_month.forms[X]} {year}", "{long_month.forms[O]} {year}"]
    months = []
    for i, month in enumerate(display.long_months[1:], 1):
        assert type(month) is g.Lexeme and list(month.forms) == ["P", "D", "T", "O"]
        record = {"month": i, "type": type(month).__name__, "forms": month.forms}
        for selector in selectors:
            try:
                record[selector] = display._display_gregorian((0, i, 2024, False), inflect=selector)
            except KeyError as exc:
                record[selector] = repr(exc)
        assert record["between"] == "KeyError('X')"
        assert record["and"] == month.forms["O"] + " 2024"
        months.append(record)
    assert len(months) == 12
    interval = g.Date()
    interval.modifier, interval.quality = g.Date.MOD_RANGE, g.Date.QUAL_NONE
    interval.calendar, interval.newyear = g.Date.CAL_GREGORIAN, g.Date.NEWYEAR_JAN1
    interval.dateval = (0, 1, 2024, False, 0, 2, 2024, False)
    try:
        display.display(interval)
    except KeyError as exc:
        assert exc.args == ("X",)
        full = repr(exc)
    else:
        raise AssertionError("Expected the first endpoint to stop the full range")
    interval.dateval = (0, 0, 2023, False, 0, 2, 2024, False)
    control = display.display(interval)
    assert "únorem 2024" in control
    return dict(selectors=selectors, months=months, january_to_february=full,
                year_only_start_to_february=control)


def main():
    if not __debug__:
        raise SystemExit("Run without Python optimization so assertions stay enabled")
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("--wsl-local", type=Path)
    args = parser.parse_args()
    src = read_archive(args.archive)
    mo, version = compile_po(src[PO], args.wsl_local)
    report = evaluate(src, mo)
    report.update(sdist_sha256=PIN, msgfmt=version, mo_sha256=hashlib.sha256(mo).hexdigest())
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
