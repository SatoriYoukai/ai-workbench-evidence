"""Replay the two original OneBetter checkers from a trusted local checkout."""

import hashlib
import json
import platform
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(repo):
    print(f"Python {platform.python_version()} on {platform.system()} {platform.machine()}")
    for area, tied in ((44, 9), (100, 25)):
        script = repo / "papers" / f"polyomino-deep-holes-n{area}" / "verify.py"
        witness = HERE / "examples" / f"n{area}.json"
        print(f"\n{script.relative_to(repo).as_posix()} SHA256 {digest(script)}")
        print(f"{witness.relative_to(HERE).as_posix()} SHA256 {digest(witness)}")
        for args in (["--self-test"], [str(witness)], ["--require-improvement", str(witness)]):
            cmd = [sys.executable, "-I", "-O", "-B", str(script), *args]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            print("python -I -O -B verify.py", *[Path(x).name for x in args])
            print(f"exit {proc.returncode}", (proc.stdout + proc.stderr).strip())
            if "--require-improvement" in args:
                if proc.returncode != 1 or f"({tied}) does not improve" not in proc.stderr:
                    raise RuntimeError("unexpected strict improvement result")
            else:
                proc.check_returncode()
                if "--self-test" not in args:
                    if json.loads(proc.stdout) != {"verified": True, "metric_value": tied}:
                        raise RuntimeError("unexpected official score")
    print("\nBoth witnesses tie the pinned baselines.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python replay.py PATH_TO_TRUSTED_ONEBETTER_REPO")
    run(Path(sys.argv[1]).resolve())
