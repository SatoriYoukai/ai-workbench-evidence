"""Compare the sealed 90-crop transcription with the pre-draw edition."""
from pathlib import Path
from collections import Counter
import hashlib,json
from atlas_data import tsv,write_table
from stats import classify
from sample import draw
root=Path(__file__).resolve().parents[1];d=root/'data'
for s in (root/'audit'/'third-freeze.txt').read_text(encoding='utf-8-sig').splitlines():
 digest,path=s.split()
 q=root/Path(*path.replace('\\','/').split('/')[2:])
 if q.parent.name=='maps':q=d/'raw'/(q.stem+'-pre-third.tsv')
 assert hashlib.sha256(q.read_bytes()).hexdigest()==digest
assert hashlib.sha256((d/'raw'/'third.tsv').read_bytes()).hexdigest()=='7990c43fdc39af207768b675041ecd1697fcd506c4260f605f95b65016ee2872'
assert draw(root)==tsv(d/'audit'/'sample.tsv')
maps={r['id']:r for t in 'ABC' for r in tsv(d/'raw'/f'{t}-pre-third.tsv')}
third={r['file']:r for r in tsv(d/'raw'/'third.tsv')}
assert len(third)==90
rows=[]
for r in tsv(d/'audit'/'sample.tsv'):
 u=maps[r['id']];v=third[r['file']]
 a=u['label'];b=v['label']
 status='双空' if not a and not b else '一空' if not a or not b else classify(a,b)
 if status in ('末字异体','有无通名'): status='省橋后同'
 rows.append({**r,'edition':a,'confidence':u['confidence'],'new':b,'third_confidence':v['certainty'],'status':status,'note':v['note']})
write_table(d/'audit'/'third-comparison.tsv',rows)
report={}
for key in ['A','B','C','all']:
 chunk=[r for r in rows if key=='all' or r['id'][0]==key]
 report[key]={}
 for label,group in [('all',chunk),('firm',[r for r in chunk if r['confidence']=='确']),('both_firm',[r for r in chunk if r['confidence']==r['third_confidence']=='确'])]:
  report[key][label]={'n':len(group),**dict(Counter(r['status'] for r in group))}
print(json.dumps(report,ensure_ascii=False))
(d/'audit'/'third-summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
