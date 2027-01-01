"""Offline audit of the bundled, projected MBTA data. No network requests.
Data provided by Massachusetts Department of Transportation (MassDOT), via MBTA.
"""
import json,sys,contextlib,io,tempfile
from pathlib import Path
sys.dont_write_bytecode=True
import audit_vp as vp
import audit_red_probe as red
import audit_checks as checks
ROOT=Path(__file__).resolve().parent
def run(where):
    with contextlib.redirect_stdout(io.StringIO()):
        vp.run(ROOT/'input',where)
        red.run(ROOT/'input',where)
        checks.main(ROOT/'input',where)
def main():
    if not __debug__:raise SystemExit('Please run without -O. This program uses assertions.')
    hashes=json.loads((ROOT/'hashes.json').read_text(encoding='utf8'))
    for name,expected in hashes.items():
        if checks.file_hash(ROOT/name)!=expected:raise ValueError('File changed: '+name)
    with tempfile.TemporaryDirectory() as temp:
        tmp=Path(temp)
        run(tmp)
        originals={a.name for a in (ROOT/'results').iterdir() if a.is_file()}
        computed={a.name for a in tmp.iterdir() if a.is_file()}
        if originals!=computed:raise ValueError('List of output files changed.')
        for name in sorted(originals):
            original=ROOT/'results'/name
            f=tmp/name
            if name.endswith('.json'):
                match=checks.info(f)==checks.info(original)
            else:
                match=vp.rows(f)==vp.rows(original)
            if not match:raise ValueError('Recomputation mismatch: '+name)
    print('Verified',len(hashes),'file hashes. Recomputed',len(originals),'result tables and receipts.')
if __name__=='__main__':main()
