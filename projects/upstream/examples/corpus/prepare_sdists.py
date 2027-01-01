"""Independent extension panel. Read only PO data from PyPI source archives."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import sys
import tarfile
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from prepare import download

PROJECTS = {
    "picard": "3.0.6", "gramps": "6.0.8", "nicotine-plus": "3.3.11",
    "deluge": "2.2.0", "calibreweb": "0.6.28", "weblate": "2026.12.2",
    "horizon": "27.0.0", "tryton": "8.2.3", "trytond": "8.2.7",
    "trac": "1.6", "guake": "3.10", "nikola": "8.3.3", "fava": "1.31",
    "git-cola": "4.21.0", "pympress": "1.8.6", "wagtail-localize": "1.15",
    "djangorestframework": "3.18.3",
}


def resolve(item):
    project, version = item
    data = json.loads(download(f"https://pypi.org/pypi/{project}/{version}/json"))
    f, = [u for u in data["urls"] if u["filename"].endswith(".tar.gz")]
    return dict(project=project, version=version, archive=f["filename"],
                url=f["url"], digest=f["digests"]["sha256"])


def fetch(item):
    dest = cache / item["archive"]
    content = dest.read_bytes() if dest.exists() else download(item["url"])
    if hashlib.sha256(content).hexdigest() != item["digest"]:
        raise ValueError("Digest mismatch: " + str(dest))
    if not dest.exists():
        dest.write_bytes(content)
    po_zip = cache / (item["project"] + ".zip")
    count = 0
    with tarfile.open(dest, mode="r|gz") as source, ZipFile(po_zip, "w") as out:
        for f in source:
            if f.isfile() and f.name.endswith(".po"):
                data = source.extractfile(f).read()
                out.writestr(ZipInfo(f.name.partition("/")[2]), data, compress_type=ZIP_DEFLATED)
                count += 1
    print(item["project"], item["version"], count, flush=True)
    return dict(item, filename=po_zip.name, sha256=hashlib.sha256(po_zip.read_bytes()).hexdigest())


if __name__ == "__main__":
    cache = Path(sys.argv[1])
    cache.mkdir(exist_ok=True, parents=True)
    manifest = Path(__file__).with_name("sdists.json")
    with ThreadPoolExecutor(max_workers=3) as pool:
        if not manifest.exists():
            pins = list(pool.map(resolve, PROJECTS.items()))
            manifest.write_text(json.dumps(pins, indent=2) + "\n", encoding="utf-8")
        local = list(pool.map(fetch, json.loads(manifest.read_text(encoding="utf-8"))))
    (cache / "sources.json").write_text(json.dumps(local, indent=2) + "\n", encoding="utf-8")
