"""Build localized sites using Nikola's own CLI in disposable project folders."""
from __future__ import annotations

import argparse
import datetime
import html
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from babel.dates import format_date, format_skeleton

ERROR_KEYS = {
    "ar": ("شَهْر - سَنَة ", "شَهْر - يَوْم - سَنَة"),
    "sk": ("year", "day"),
}
CONTROLS = {
    "en": ("Posts for March 2024", "Posts for March 18, 2024"),
    "pl": ("Posty z marca 2024", "Posty z 18 marca 2024"),
    "zh_cn": ("2024年3月的文章", "2024年3月18日的文章"),
    "cs": ("Příspěvky v březen 2024", "Příspěvky v 18. března 2024"),
}


def one(root, lang, level, site_fix=False):
    site = root / f"{lang}-{level}"
    (site / "posts").mkdir(parents=True)
    options = {
        "BLOG_AUTHOR": "Example", "BLOG_TITLE": "Archive check", "BLOG_DESCRIPTION": "Archive",
        "SITE_URL": "https://example.org/", "DEFAULT_LANG": lang,
        "TRANSLATIONS": {lang: ""}, "NAVIGATION_LINKS": {lang: ()},
        "POSTS": (("posts/*.rst", "posts", "post.tmpl"),), "PAGES": (),
        "CREATE_FULL_ARCHIVES": level == "daily", "CREATE_MONTHLY_ARCHIVE": level == "monthly",
        "USE_BUNDLES": False,
    }
    if site_fix:
        shutil.copytree(Path(__file__).parent / "themes", site / "themes")
        options.update(THEME="archive-local", LOCALES={"cz": "cs"})
    conf = "".join(f"{key} = {value!r}\n" for key, value in options.items())
    (site / "conf.py").write_text(conf, encoding="utf-8")
    (site / "posts" / "first.rst").write_text(
        ".. title: Spring\n.. slug: spring\n.. date: 2024-03-18 14:15:00 UTC\n\nFirst post.\n",
        encoding="utf-8",
    )
    command = [sys.executable, "-m", "nikola", "build"]
    if site_fix:
        command.append("--strict")
    proc = subprocess.run(command, cwd=site, timeout=90,
                          env={**os.environ, "PYTHONUTF8": "1"}, capture_output=True, encoding="utf-8")
    logs = proc.stdout + "\n" + proc.stderr
    page = site / "output" / "2024" / "03"
    if level == "daily":
        page /= "18"
    path = page / "index.html"
    title = ""
    if path.is_file():
        markup = path.read_text(encoding="utf-8")
        title = html.unescape(re.search("<title>(.*?)</title>", markup, flags=re.S).group(1))
    print(json.dumps({"language": lang, "level": level, "exit": proc.returncode, "title": title,
                      "warnings": logs.count("Unknown date placeholder"),
                      "error": [s.strip() for s in logs.splitlines()
                                if "KeyError:" in s or "UnknownLocaleError:" in s]},
                     ensure_ascii=False), flush=True)
    return proc.returncode, title, logs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expect", choices=("baseline", "fixed", "site"), required=True)
    parser.add_argument("--langs", nargs="+", default=["en", "ar", "sk", "pl", "zh_cn", "cs", "cz"])
    options = parser.parse_args()
    errors = []
    with tempfile.TemporaryDirectory() as tmp:
        for lang in options.langs:
            for idx, level in enumerate(("monthly", "daily")):
                code, title, logs = one(Path(tmp), lang, level, options.expect == "site")
                expected_failure = options.expect == "baseline" and lang in ("ar", "sk", "cz")
                if expected_failure:
                    expected = ("UnknownLocaleError: unknown locale 'cz'" if lang == "cz"
                                else f"KeyError: {ERROR_KEYS[lang][idx]!r}")
                    if code != 3 or expected not in logs:
                        errors.append((lang, level, logs[-1100:]))
                elif code or not title or "{" in title or "2024" not in title:
                    errors.append((lang, level, logs[-1100:]))
                elif lang in ("ar", "sk"):
                    date = datetime.date(2024, 3, 18)
                    if level == "daily":
                        expected = format_date(date, "long", locale=lang)
                    else:
                        expected = format_skeleton("yMMMM", date, locale=lang)
                    assert title == expected + " | Archive check", (title, expected)
                    warnings = 0 if options.expect == "site" else idx + 1
                    assert logs.count("Unknown date placeholder") == warnings
                else:
                    expected = CONTROLS["cs" if lang == "cz" else lang][idx]
                    assert title == expected + " | Archive check", (title, expected)
                    assert "Unknown date placeholder" not in logs
    if errors:
        raise AssertionError(errors[:2])


if __name__ == "__main__":
    main()
