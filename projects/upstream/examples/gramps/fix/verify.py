"""Apply the verified backport to an isolated copy and compare both catalogs."""
import argparse
import hashlib
import io
from itertools import product
import json
from pathlib import Path
import sys
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from replay import (CZECH, DATE, DISPLAY, HANDLER, PIN, PO, SOURCE, STRINGS, TRANSLATION,
                    compile_po, evaluate, read_archive, reviewed_classes)

def digest(data):
    return hashlib.sha256(data).hexdigest()


def apply_patch(original):
    line = b'msgstr "{long_month.forms[X]} {year}"'
    assert original.splitlines()[2262] == line and original.count(line) == 1
    patched = original.replace(line, line.replace(b"X", b"O"))
    return patched


def date_text(form, day, year, fmt):
    if not day:
        return f"{form} {year}"
    if fmt == 2:
        return f"{form} {day}, {year}"
    return f"{day}. {form} {year}"


def check(src, old_mo, fixed_mo):
    baseline = evaluate(src, old_mo)
    g = reviewed_classes(src)
    translations = [g.GrampsTranslations(io.BytesIO(mo)) for mo in (old_mo, fixed_mo)]
    original, patched = [t._catalog for t in translations]
    assert original.keys() == patched.keys()
    changed = [key for key in original if original[key] != patched[key]]
    assert changed == ["between\x04" + SOURCE]
    assert patched[changed[0]] == patched["and\x04" + SOURCE] == "{long_month.forms[O]} {year}"
    assert original[changed[0]] == "{long_month.forms[X]} {year}"
    selectors = baseline["selectors"]
    assert [translations[1].sgettext("", k) for k in ("between-date", "and-date")] == selectors
    locales = [SimpleNamespace(translation=t, calendar="cs_CZ") for t in translations]
    interval = g.Date()
    interval.modifier, interval.quality = g.Date.MOD_RANGE, g.Date.QUAL_NONE
    interval.calendar, interval.newyear = g.Date.CAL_GREGORIAN, g.Date.NEWYEAR_JAN1
    forms = {m["month"]: m["forms"]["O"] for m in baseline["months"]}
    assert len(forms) == 12
    counts, samples, endpoints = {}, {}, []
    for fmt in (4, 2, 0, 1, 3, 5):
        before, after = [g.DateDisplayCZ(format=fmt, blocale=loc) for loc in locales]
        recovered, unchanged = 0, 0
        if fmt == 4:
            for month, form in forms.items():
                values = [after._display_gregorian((0, month, 2024, False), inflect=sel)
                          for sel in selectors]
                assert values == [f"{form} 2024"] * 2
                assert values[1] == baseline["months"][month-1]["and"]
                endpoints.append(dict(month=month, between=values[0], and_date=values[1]))
            interval.dateval = (0, 1, 2024, False, 0, 2, 2024, False)
            samples["january_to_february"] = after.display(interval)
            assert samples["january_to_february"] == "mezi lednem 2024 a únorem 2024"
            interval.dateval = (0, 0, 2023, False, 0, 2, 2024, False)
            control = after.display(interval)
            assert control == baseline["year_only_start_to_february"] == before.display(interval)
            samples["year_only_start_to_february"] = control
        for m, n, d, e in product(forms, forms, (0, 14), (0, 15)):
            interval.dateval = (d, m, 2024, False, e, n, 2025, False)
            rendered = after.display(interval)
            if fmt in (2, 4):
                try:
                    before.display(interval)
                except KeyError as exc:
                    assert exc.args == ("X",)
                else:
                    raise AssertionError((fmt, interval.dateval, "expected failure before patch"))
                first = date_text(forms[m], d, 2024, fmt)
                last = date_text(forms[n], e, 2025, fmt)
                assert rendered == f"mezi {first} a {last}", (fmt, rendered, first, last)
                recovered += 1
            else:
                assert rendered == before.display(interval)
                unchanged += 1
            if (m, n, d, e) == (1, 2, 14, 15):
                samples[f"format_{fmt}"] = rendered
        counts[fmt] = dict(recovered=recovered, unchanged=unchanged)
    assert sum(c["recovered"] for c in counts.values()) == 1152
    assert sum(c["unchanged"] for c in counts.values()) == 2304
    return dict(catalog_keys=len(original), changed_keys=changed, counts=counts,
                endpoints=endpoints, samples=samples)


def main():
    if not __debug__:
        raise SystemExit("Run without Python optimization so assertions stay enabled")
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("--wsl-local", type=Path)
    parser.add_argument("--export", type=Path, help="new directory for the patched PO and MO")
    args = parser.parse_args()
    src = read_archive(args.archive)
    original = src[PO].encode("utf-8")
    patched = apply_patch(original)
    old_mo, version = compile_po(src[PO], args.wsl_local)
    fixed_mo, second_version = compile_po(patched.decode("utf-8"), args.wsl_local)
    assert version == second_version
    report = check(src, old_mo, fixed_mo)
    report.update(sdist_sha256=PIN, msgfmt=version,
                  original_po_sha256=digest(original), patched_po_sha256=digest(patched),
                  original_mo_sha256=digest(old_mo), patched_mo_sha256=digest(fixed_mo))
    if args.export:
        args.export.mkdir(exist_ok=False)
        (args.export / "cs.po").write_bytes(patched)
        (args.export / "gramps.mo").write_bytes(fixed_mo)
    result = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    print(result)


if __name__ == "__main__":
    main()
