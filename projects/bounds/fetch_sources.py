"""Retrieve two numerical inputs. Never download or execute third-party scripts."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

BASE = Path(__file__).resolve().parent
COORDS = (
    "https://spherical-codes.org/coordinates/24/52",
    "submissions/Sphere52/cohn-24-52-coordinates.txt",
    "4926bdd91aecf89357d93984fb9394a37f4d4362d3287d427869ab4c1fd7a1c0",
)
GRAM = (
    "https://raw.githubusercontent.com/beatarxiv/beatarxiv/"
    "c16b7217db12605cf99a47e90eb01ac972947a61/papers/"
    "spherical-code-angle-d24-n52/submissions/queelius_44381134.json",
    "data/repo/papers/spherical-code-angle-d24-n52/submissions/queelius_44381134.json",
    "67cc223b302ff0ceb1cf7b11f2dc8d81cff1a3072cd7b55ee475b04646377662",
)


def obtain(source):
    url, name, expected = source
    path = BASE / name
    exists = path.exists()
    if exists:
        raw = path.read_bytes()
    else:
        print("Reading", url, flush=True)
        with urlopen(url, timeout=45) as response:
            raw = response.read(200_000)
    if sha256(raw).hexdigest() != expected:
        raise SystemExit("Unexpected SHA-256 for " + name + ". No data saved for this input.")
    if not exists:
        path.parent.mkdir(exist_ok=True, parents=True)
        with path.open("xb") as f:
            f.write(raw)
    print(expected, name, flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--cohn-only", action="store_true",
                        help="Skip the optional BeatArXiv PR 216 comparison")
    args = parser.parse_args()
    obtain(COORDS)
    if not args.cohn_only:
        obtain(GRAM)
