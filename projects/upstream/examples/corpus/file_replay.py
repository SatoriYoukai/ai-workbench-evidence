"""Replay the standalone checker's default file path on every non-test PO."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import babel
from babel_brace_check.cli import inspect_file


def run(cache, member, findings):
    counts = Counter()
    manifest_paths = [Path(__file__).with_name("wheels.json"), cache / "sdists" / "sources.json"]
    for folder, manifest in zip(("wheels", "sdists"), manifest_paths):
        for pin in json.loads(manifest.read_text(encoding="utf-8")):
            path = cache / folder / pin["filename"]
            if hashlib.sha256(path.read_bytes()).hexdigest() != pin["sha256"]:
                raise ValueError("Digest mismatch " + path.name)
            with ZipFile(path) as archive:
                for name in sorted(archive.namelist()):
                    if not name.endswith(".po"):
                        continue
                    counts["po"] += 1
                    if any("/" + d + "/" in "/" + name for d in ["tests", "test", "testing"]):
                        counts["test_fixtures"] += 1
                        continue
                    raw = archive.read(name)
                    member.write_bytes(raw)
                    records = list(inspect_file(member, include_fuzzy=False))
                    assert member.read_bytes() == raw
                    counts["files_checked"] += 1
                    bad = set()
                    for item in records:
                        counts[item.code] += 1
                        bad.add(item.code)
                        if item.code in {"invalid-format", "literal-source"}:
                            findings.append({"project": pin["project"], "file": name, "line": item.line,
                                             "code": item.code})
                    if "catalog-error" in bad:
                        counts["exit_2"] += 1
                    elif any(item.level == "error" for item in records):
                        counts["exit_1"] += 1
                    else:
                        counts["exit_0"] += 1
            print(pin["project"], counts["files_checked"], flush=True)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    findings = []
    with TemporaryDirectory() as temp:
        counts = run(args.cache, Path(temp) / "catalog.po", findings)
    assert counts["po"] == counts["test_fixtures"] + counts["files_checked"]
    assert counts["files_checked"] == sum(counts[f"exit_{i}"] for i in range(3))
    summary = {"babel": babel.__version__, "counts": counts, "errors_and_literal_warnings": findings}
    args.output.write_text(json.dumps(summary, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(counts, sort_keys=True))


if __name__ == "__main__":
    main()
