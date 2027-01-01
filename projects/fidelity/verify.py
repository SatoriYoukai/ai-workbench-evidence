"""Verify the research note, certificates, exact counts and Lean transcripts."""
from pathlib import Path
from hashlib import sha256
import subprocess
import sys

root = Path(__file__).resolve().parent


def verify():
    lines = (root/"SHA256SUMS").read_text(encoding="utf8").splitlines()
    for row in lines:
        expected, name = row.split("  ", 1)
        if sha256((root/name).read_bytes()).hexdigest() != expected:
            raise SystemExit("Checksum mismatch: "+name)
    print("Matched", len(lines), "research note checksums.", flush=True)
    note = (root/"main.tex").read_text(encoding="utf8")
    code = note.split(r"\begin{verbatim}")[1].split(r"\end{verbatim}")[0]
    if code.strip() != (root/"certificate.py").read_text(encoding="utf8").strip():
        raise SystemExit("Certificate differs from printed code")
    for script in ("certificate.py","exact.py","kernel7/verify.py"):
        print("Checking", script, flush=True)
        subprocess.run([sys.executable,"-IBS","-X","utf8",str(root/script)],
                       cwd=root, check=True)
    print("All checks passed.")


if __name__ == "__main__":
    verify()

