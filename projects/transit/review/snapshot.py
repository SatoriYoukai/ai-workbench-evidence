"""Make a local offline input archive containing only the 364 pinned MBTA files."""
from pathlib import Path
from zipfile import ZipFile,ZIP_STORED
import argparse,csv,json,hashlib

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/"data"


def sources():
    for name in ("prehistory.csv","manifest.csv"):
        with (DATA/name).open(encoding="utf-8") as f:
            for r in csv.DictReader(f):
                yield r["file_url"].split("/")[-1],r["sha256"]
    yield "gtfs/transfers.parquet",json.loads((DATA/"gtfs.json").read_text())["transfers"]["sha256"]


def make(cache,dest):
    keys=dict(sources())
    assert len(keys)==364
    with ZipFile(dest,"x",ZIP_STORED) as z:
        for key,digest in keys.items():
            p=cache/key
            contents=p.read_bytes()
            if hashlib.sha256(contents).hexdigest()!=digest:raise ValueError(key)
            z.writestr(key,contents)
    with ZipFile(dest) as z:
        assert list(keys)==z.namelist() and z.testzip() is None
    h=hashlib.sha256()
    with dest.open("rb") as f:
        for block in iter(lambda:f.read(2**20),b""):h.update(block)
    print(json.dumps(dict(name=dest.name,bytes=dest.stat().st_size,sha256=h.hexdigest(),files=len(keys))))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",type=Path,required=True)
    p.add_argument("--dest",type=Path,required=True)
    a=p.parse_args()
    make(a.cache,a.dest)

