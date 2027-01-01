"""Recreate a third, blinded reading sample from the final list of bridge symbols."""
import argparse, hashlib
from pathlib import Path
from atlas_data import tsv, bridge, write_table
def draw(base):
 rows=[]
 for t in 'ABC':
  vals=tsv(base/'data'/'maps'/(t+'.tsv'))
  ids=sorted(r['id'] for r in vals if bridge(r))
  keys=sorted(ids,key=lambda k:hashlib.sha256(('hangzhou-bridge-reading-20270101-v1|'+k).encode()).digest())[:30]
  rows.extend([r for r in vals if r['id'] in keys])
 rows.sort(key=lambda r:hashlib.sha256(('hz-shuffle|'+r['id']).encode()).digest())
 return [{'file':'P%03d.png'%i,'id':r['id'],'x':r['x'],'y':r['y']} for i,r in enumerate(rows,1)]
def main():
 p=argparse.ArgumentParser(description='Draw bridge labels for a third reading')
 p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
 p.add_argument('--crops',type=Path,help='Optional output for all 90 images. Needs Pillow.')
 a=p.parse_args();rows=draw(a.root)
 write_table(a.root/'data'/'audit'/'sample.tsv',rows)
 if a.crops:
  from PIL import Image
  Image.MAX_IMAGE_PIXELS=200_000_000
  a.crops.mkdir(parents=True,exist_ok=True)
  for k,name in zip('ABC',['Old.jpg','Fang.jpg','ct003393.jpg']):
   with Image.open(a.root/'original'/name) as im:
    for r in rows:
     if r['id'][0]!=k:continue
     x,y=int(r['x']),int(r['y'])
     im.crop((x-270,y-225,x+270,y+225)).save(a.crops/r['file'])
if __name__=='__main__':main()
