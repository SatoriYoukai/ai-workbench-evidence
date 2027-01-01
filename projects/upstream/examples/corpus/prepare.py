"""Resolve release artifacts once. Never import packages in the test corpus."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import sys
from urllib.request import urlopen
from zipfile import ZipFile

PROJECTS = {
    "indico": "3.3.15",
    "sphinx": "9.2.0",
    "django": "6.1.4",
    "wagtail": "8.1.1",
    "weblate": "2026.12.2",
    "pretix": "2026.10.2",
    "django-allauth": "65.23.4",
    "django-cms": "5.1.3",
    "djangorestframework": "3.18.3",
    "django-oscar": "4.2.1",
    "mailman": "3.3.10",
    "octoprint": "2.0.3",
}


def download(url):
    with urlopen(url, timeout=90) as response:
        return response.read()


def resolve(item):
    project, version = item
    data = json.loads(download(f"https://pypi.org/pypi/{project}/{version}/json"))
    wheel, = [f for f in data["urls"] if f["filename"].endswith("none-any.whl")]
    return dict(project=project, version=version, filename=wheel["filename"],
                url=wheel["url"], sha256=wheel["digests"]["sha256"])


def fetch(item):
    destination = cache / item["filename"]
    content = destination.read_bytes() if destination.exists() else download(item["url"])
    if hashlib.sha256(content).hexdigest() != item["sha256"]:
        raise ValueError("Digest mismatch: " + str(destination))
    if not destination.exists():
        destination.write_bytes(content)
    with ZipFile(destination) as wheel:
        files = [f for f in wheel.namelist() if f.endswith(".po")]
        size = sum(wheel.getinfo(f).file_size for f in files)
    print(item["project"], item["version"], len(files), size, files[:1], flush=True)


if __name__ == "__main__":
    cache = Path(sys.argv[1])
    cache.mkdir(exist_ok=True, parents=True)
    manifest = Path(__file__).with_name("wheels.json")
    with ThreadPoolExecutor(max_workers=4) as pool:
        if not manifest.exists():
            pins = list(pool.map(resolve, PROJECTS.items()))
            manifest.write_text(json.dumps(pins, indent=2) + "\n", encoding="utf-8")
        list(pool.map(fetch, json.loads(manifest.read_text(encoding="utf-8"))))
