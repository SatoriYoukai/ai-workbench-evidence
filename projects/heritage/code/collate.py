"""Coordinate-only blind double-entry comparison.

Given a pair of raw UTF8 TSVs, match mutual nearest neighbours in the source
pixel frame. The threshold is fixed by image, not by text. All unpaired cases
are kept. Identical characters do not imply ground truth.
"""
import argparse, csv, hashlib, json, math, statistics
from pathlib import Path
from collections import Counter

RADII={'A':30,'B':75,'C':60}

def read(p):
    with open(p,encoding='utf-8-sig',newline='') as f:
        data=list(csv.DictReader(f,delimiter='\t'))
    assert all(None not in r and set(r)>={'x','y','kind','label'} for r in data)
    return data

def write(p,rows):
    with open(p,'w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,list(rows[0]),delimiter='\t')
        w.writeheader();w.writerows(rows)

def dist(a,b):
    return math.hypot(float(a['x'])-float(b['x']),float(a['y'])-float(b['y']))

def align(tag,a,b,rad=None,accepted1=None,accepted2=('桥',)):
    if accepted1 is None: accepted1={'A':('拱',),'B':('拱','直'),'C':('直',)}[tag]
    if rad is None: rad=RADII[tag]
    nearest=lambda x,l:min((dist(x,y),i) for i,y in enumerate(l))
    forward=[nearest(x,b) for x in a]
    backward=[nearest(y,a) for y in b]
    pairs={i:j for i,(d,j) in enumerate(forward) if d<=rad and backward[j][1]==i}
    result=[]
    for i,j in [(i,pairs.get(i)) for i in range(len(a))]+[(None,j) for j in range(len(b)) if j not in pairs.values()]:
        u={} if i is None else a[i]
        v={} if j is None else b[j]
        ulabel=u.get('label','')
        vlabel=v.get('label','')
        kind1=u.get('kind','');kind2=v.get('kind','')
        role1=kind1 in accepted1
        role2=kind2 in accepted2
        both=role1 and role2
        if not (u and v): verdict='漏配'
        elif role1!=role2: verdict='异类'
        elif not both: verdict='另类'
        elif not (ulabel or vlabel): verdict='双空'
        elif '□' in ulabel+vlabel: verdict='残读'
        elif ulabel==vlabel: verdict='同字'
        else: verdict='异读'
        row={'id':u.get('id',''),'line2':j+2 if v else '','x1':u.get('x',''),'y1':u.get('y',''),'x2':v.get('x',''),'y2':v.get('y',''),
             'distance':round(dist(u,v),2) if u and v else '', 'kind1':kind1,'kind2':kind2,
             'label1':ulabel,'label2':vlabel,'match':verdict,'note1':u.get('note',''),'note2':v.get('notes','')}
        result.append(row)
    summary={'radius':rad,'rows1':len(a),'rows2':len(b),'matched':len(pairs),'kinds1':dict(Counter(r['kind'] for r in a)),'kinds2':dict(Counter(r['kind'] for r in b)),
             'verdict':dict(Counter(r['match'] for r in result)),
             'flag1':sum(r['kind'] in accepted1 for r in a),'flag2':sum(r['kind'] in accepted2 for r in b),
             'paired_flag':sum(r['kind1'] in accepted1 and r['kind2'] in accepted2 for r in result)}
    d=[r['distance'] for r in result if r['kind1'] in accepted1 and r['kind2'] in accepted2]
    summary.update({'median_distance':statistics.median(d) if d else None,'max_distance':max(d,default=None)})
    return result,summary

def main():
 p=argparse.ArgumentParser();p.add_argument('tag',choices=RADII);p.add_argument('first');p.add_argument('second');p.add_argument('out')
 args=p.parse_args()
 a,b=read(args.first),read(args.second)
 rows,s=align(args.tag,a,b)
 s['recheck']={str(r):align(args.tag,a,b,r)[1]['paired_flag'] for r in [int(RADII[args.tag]*0.75),RADII[args.tag],int(RADII[args.tag]*1.25)]}
 s['sha256']=[hashlib.sha256(Path(path).read_bytes()).hexdigest() for path in [args.first,args.second]]
 path=Path(args.out)
 path.mkdir(exist_ok=True,parents=True)
 write(path/(args.tag+'-pairs.tsv'),rows)
 (path/(args.tag+'-pairs.json')).write_text(json.dumps(s,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(s,ensure_ascii=False))
 for r in rows:
    if r['match'] not in {'同字','双空','另类'}:
        print(r['id'],r['x2'],r['y2'],r['kind1'],r['kind2'],r['label1'],'/',r['label2'],r['match'])
if __name__=='__main__': main()
