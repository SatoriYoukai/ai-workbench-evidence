"""Run the supplied arithmetic checks. All checks here run offline."""
from argparse import ArgumentParser
from pathlib import Path
from subprocess import run
import os
import sys

BASE = Path(__file__).resolve().parent
S = BASE / "submissions"


def check(name, flags="-IBS"):
    file = S / name
    print("\nChecking", name, flush=True)
    run([sys.executable, flags, "-X", "utf8", str(file)],
        cwd=file.parent, check=True)


def main():
    parser = ArgumentParser(description=__doc__)
    groups = parser.add_mutually_exclusive_group()
    groups.add_argument("--discrete", action="store_true",
                        help="Rectangle-free boards and deep holes only. No external inputs.")
    groups.add_argument("--sphere", action="store_true",
                        help="Spherical code only. Requires the Cohn input and NumPy.")
    args = parser.parse_args()
    if sys.version_info < (3, 10):
        raise SystemExit("Use Python 3.10 or later.")
    if not args.discrete:
        if not (S / "Sphere52/cohn-24-52-coordinates.txt").is_file():
            raise SystemExit("First run python fetch_sources.py or supply the Cohn file manually.")
        if not args.sphere and not (BASE / "data/repo/papers/spherical-code-angle-d24-n52/"
                                   "submissions/queelius_44381134.json").is_file():
            raise SystemExit("Run python fetch_sources.py or use --sphere for the main theorem.")
    for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "BLIS_NUM_THREADS"):
        os.environ[k] = "1"
    if not args.sphere:
        check("Incidence/verify_z.py")
        check("Incidence/verify_extensions.py")
        check("DeepHoles/code/test_deep_holes.py", "-BS")
    if not args.discrete:
        check("Rigidity/verify_root.py")
        check("Rigidity/curvature.py", "-IB")
        check("Stronger/stronger.py")
        check("Capped/tight.py", "-IB")
        check("Symmetry/full_group.py")
        check("Sphere52/verify_witness.py")
        check("Sphere52/verify_stress.py")
        check("HighPrecision/check.py")
        if not args.sphere:
            check("Rigidity/check_alignment.py")
            check("Incidence/bridge.py")
    print("\nAll selected computations passed. The papers give the mathematical arguments.")


if __name__ == "__main__":
    main()
