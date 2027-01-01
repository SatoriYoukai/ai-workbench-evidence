"""Read the two public source snapshots, validate contents and apply local diffs.
The caller supplies the snapshots. No network access or writes to either tree.
"""
from pathlib import Path
from hashlib import sha256
from tempfile import TemporaryDirectory
import subprocess, argparse, ast

HERE=Path(__file__).resolve().parent
SOURCE=HERE.parents[1]/"literature"/"envpool"
FN="envpool/classic_control/heuristic.py"
EXPECTED={
    "evaluator":"ee2ae94180f245affe0dc697361c225fe054f9ba9b0a6cb6e38a0ac1827a5526",
    "old":"2862e8e18172e9b3531c170f405186761ab2f52cbc6232090ab23ec7059280b1",
    "main":"c364a9eb0acfa4ea0f2f920f9fadff3f0fac515637c152b2c2688a2757272237",
    "four":"099a6eed651761527beaf40e170c2c44174c213a8d8e0eba0ad3e22f7c1da41f",
    "alternate":"54195f8f670e958949a867f3f9bec7b5b762b6ee6ce2cbf132aaccca405aade0",
}
def parse():
    if not __debug__:raise RuntimeError("assertions required")
    ap=argparse.ArgumentParser()
    ap.add_argument("--pr",type=Path,default=SOURCE/"pr458")
    ap.add_argument("--head",type=Path,default=SOURCE/"contribution"/"upstream")
    ap.add_argument("--out",type=Path,required=True)
    return ap.parse_args()

def verified(key,f):
    b=f.read_bytes().replace(b"\r\n",b"\n")
    assert sha256(b).hexdigest()==EXPECTED[key],(key,f,sha256(b).hexdigest())
    return b

def method(source):
    cls=next(n for n in ast.parse(source).body if isinstance(n,ast.ClassDef) and n.name=="MountainCar")
    return next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=="__call__")

def sources(args):
    result={"evaluator":verified("evaluator",args.pr/"envpool"/"heuristic.py"),
            "old":verified("old",args.pr/FN)}
    main=verified("main",args.head/FN)
    assert ast.dump(method(main))==ast.dump(method(result["old"]))
    for key in ("four","alternate"):
        with TemporaryDirectory(prefix="mountaincar-local-") as tmp:
            f=Path(tmp)/FN
            f.parent.mkdir(parents=True)
            f.write_bytes(main)
            patch=(HERE/(key+".patch")).read_bytes().replace(b"\r\n",b"\n")
            git=["git","-c","core.autocrlf=false","apply","--whitespace=error"]
            for flags in (["--check"],[]):
                subprocess.run(git+flags+["-"],cwd=tmp,input=patch,check=True)
            result[key]=verified(key,f)
            subprocess.run(git+["--reverse","-"],cwd=tmp,input=patch,check=True)
            assert f.read_bytes()==main
    return result
