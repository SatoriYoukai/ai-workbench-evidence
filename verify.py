"""Verify the listed repository payload and re-read one archival image."""
from pathlib import Path
from hashlib import sha256
import subprocess, sys

root = Path(__file__).resolve().parent
manifest = root / "FILES.sha256"
seen = set()
for line in manifest.read_text(encoding="utf-8").splitlines():
    digest, name = line.split("  ", 1)
    path = (root / name).resolve()
    if not path.is_relative_to(root) or path in seen:
        raise ValueError(f"Invalid manifest entry: {name}")
    seen.add(path)
    result = sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1 << 20), b""):
            result.update(block)
    if result.hexdigest() != digest:
        raise ValueError(f"File changed: {name}")
if not {root/"verify.py", root/"docs/index.html", root/"projects/rescue/check.py"} <= seen:
    raise ValueError("Missing core entries")
print(f"Verified {len(seen)} files in FILES.sha256.", flush=True)
subprocess.run([sys.executable, "-IBS", "-X", "utf8", str(root/"projects/rescue/check.py")], check=True)
