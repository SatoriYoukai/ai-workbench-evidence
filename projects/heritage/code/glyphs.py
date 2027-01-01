"""Reproduce 172 crops of labels containing the bridge character."""
from pathlib import Path
import hashlib,argparse
from atlas_data import tsv,write_table
from figures import from_tiles
root=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser()
p.add_argument('--out',type=Path,required=True)
a=p.parse_args();a.out.mkdir(exist_ok=True,parents=True)
rows=[r for t in 'ABC' for r in tsv(root/'data'/'raw'/f'{t}-pre-third.tsv') if any(c in r['label'] for c in '橋桥')]
rows.sort(key=lambda r:hashlib.sha256(('hz-glyph|'+r['id']).encode()).digest())
keys=[]
for n,r in enumerate(rows,1):
 i=r['id'];l,t,r,b=[int(r[k]) for k in ('lx','ly','rx','ry')]
 src=from_tiles(i[0],l-18,t-18,r+18,b+18)
 f=f'H{n:03}.png';src.save(a.out/f)
 keys.append({'file':f,'id':i})
write_table(root/'data'/'audit'/'glyph-keys.tsv',keys)
print(len(keys))
