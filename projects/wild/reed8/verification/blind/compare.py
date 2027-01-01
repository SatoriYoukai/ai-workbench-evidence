"""Compare two independently replayed result folders, preserving all differences."""
import json
from pathlib import Path
import sys

from runpy import run_path

root = Path(__file__).resolve().parent
verify = run_path(str(root / 'verify.py'))['verify']
left, right = sys.argv[1:] or ('first','second')
for d in (left, right):
    verify(d)
a,b=(json.loads((root / d / 'report.json').read_bytes()) for d in (left,right))
different = []
for row1, row2 in zip(a['runs'], b['runs'], strict=True):
    tag=row1['label']
    assert tag == row2['label']
    for suffix in ('.bin','.json') if row1['id'] in ('lcd','spi') else ('.bin',):
        filename=tag+suffix
        if (root / left / filename).read_bytes() != (root / right / filename).read_bytes():
            different.append({'file':filename})
    for field in set(row1).union(row2)-{'elapsedMs'}:
        if row1.get(field)!=row2.get(field):
            different.append({'call':tag, 'field':field, left:row1.get(field),right:row2.get(field)})
if a['probes']!=b['probes']:
    different.append({'field':'probes',left:a['probes'],right:b['probes']})
print('Changes in return data, decoded values, diagnostics or invalid probes:')
print(json.dumps(different,ensure_ascii=False,indent=2))
