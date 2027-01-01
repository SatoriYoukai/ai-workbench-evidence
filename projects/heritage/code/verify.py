"""Rebuild compact tables in a temporary directory and test published records."""
import csv
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


if not __debug__:
    raise SystemExit('Run without -O.')
root = Path(__file__).resolve().parents[1]


def read(path):
    return path.read_text(encoding='utf-8-sig')


def rows(path):
    return list(csv.DictReader(io.StringIO(read(path)), delimiter='\t'))


def value(path):
    if path.suffix == '.json':
        return json.loads(read(path))
    return rows(path)


def assigned(path):
    return json.loads(read(path).split('=', 1)[1].strip().rstrip(';'))


with tempfile.TemporaryDirectory() as scratch:
    out = Path(scratch)
    for folder in ['audit','code','data']:
        shutil.copytree(root/folder,out/folder)
    for script in ['adjudicate','atlas_data','stats','thirdcheck','months']:
        print('Running',script,flush=True)
        subprocess.run([sys.executable,'-B','-X','utf8',str(out/'code'/(script+'.py'))],
                       cwd=out,check=True,stdout=subprocess.DEVNULL)
    names = ['maps/A.tsv','maps/B.tsv','maps/C.tsv','summary.json','concordance.tsv',
             'book-crosswalk.tsv','months.tsv','audit/triple-text.tsv','audit/third-comparison.tsv',
             'audit/third-summary.json','audit/commons-overlap.tsv','audit/A-detection.tsv']
    for name in names:
        assert value(out/'data'/name) == value(root/'data'/name), name
    print(len(names), 'tables reproduced')
    atlas = assigned(out/'atlas-data.js')
    links = {**assigned(out/'book-links.js'), **assigned(out/'qbook-links.js')}
    forward = {(id, p) for id,v in links.items() for p in v['ids']}
    back = {(id, p['id']) for p in atlas['points']
            for id in ([p['book']] if isinstance(p['book'],str) else p['book']) if id}
    assert forward == back and len(forward)==581 and len({p for k,p in forward})==298
    cross = {(id, other) for id,v in links.items() for other in v.get('other',[])}
    assert len(cross)==258 and all((y,x) in cross for x,y in cross) and ('Q020','K053') in cross
    assert len(atlas['groups'])==126 and sum(g['status']=='位置相合' for g in atlas['groups'])==104
    assert len(atlas['points']) == 400 and sum(p['status']=='桥形' for p in atlas['points'])==344
    for t in 'ABC':
        expected = rows(root/'data/maps'/(t+'.tsv'))
        items = json.loads(read(root/'annotations'/(t+'.jsonld')))['first']['items']
        parsed = [json.loads(next(b['value'] for b in i['body'] if b['format']=='application/json'))['row'] for i in items]
        assert sorted(expected,key=lambda r:r['id']) == sorted(parsed,key=lambda r:r['id']), t
    tests = rows(out/'data/audit/third-comparison.tsv')
    firm = [r for r in tests if r['confidence']==r['third_confidence']=='确']
    assert (len(tests),sum(r['status']=='原字同' for r in tests),len(firm),sum(r['status']=='原字同' for r in firm))==(90,63,47,44)
    print('OK. 400 map records, 344 bridge symbols, 126 groups, 581 links, 129 pairs, 90 comparisons.')

