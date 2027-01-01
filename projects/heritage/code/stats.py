"""Compute checks from the published source tables. Standard library only."""
import argparse,csv,itertools,json,math,statistics
from pathlib import Path
from collections import Counter
from atlas_data import tsv,write_table,read_slots,load_points,bridge,MEASURES
from collate import align,dist,RADII
PAIRS=['AB','AC','BC']
FOLD=str.maketrans({'橫':'横','宫':'宮','圣':'聖','鉄':'鐵','荐':'薦','宝':'寶','龙':'龍','樓':'楼','灵':'靈','寧':'宁','甯':'宁','觀':'覌','壩':'埧','垻':'埧','廻':'回','塲':'場','祐':'佑'})
def classify(a,b):
 if not a or not b:return '无字'
 if '□' in a+b:return '缺字'
 if a==b:return '原字同'
 x,y=[t[:-1] if len(t)>1 and t[-1:] in ('橋','桥') else t for t in (a,b)]
 if x==y:return '末字异体' if a!=x and b!=y else '有无通名'
 if x.translate(FOLD)==y.translate(FOLD):return '并字后同'
 return '余异'
def clean_keys(f):
 return set((r[a],r[b]) for r in f for a,b in PAIRS if r[a] and r[b])
def blind(d,items):
 results={}
 for t in 'ABC':
  a,b=map(tsv,(d/'raw'/f'{t}-{n}.tsv' for n in [1,2]))
  v,s=align(t,a,b)
  first={r['id']:r for r in a}
  chk=[r for r in v if r['id'] and bridge(first[r['id']]) and r['kind2']=='桥']
  assert s['paired_flag']==len(chk)
  x=json.loads((d/'audit'/f'{t}-pairs.json').read_text(encoding='utf8'))
  assert all(s[k]==x[k] for k in s)
  s['thresholds']={r:align(t,a,b,r)[1]['paired_flag'] for r in sorted({10,20,30,int(RADII[t]*0.75),RADII[t],int(RADII[t]*1.25)})}
  s['changed_all']=sum(items[r['id']]['label']!=r['label'] for r in a)
  s['changed_bridge']=sum(items[r['id']]['label']!=r['label'] for r in a if bridge(r))
  rvs=[items[r['id']] for r in a if bridge(r)]
  s['edited']=dict(Counter('空' if not r['label'] else '缺' if '□' in r['label'] else '疑' if r['confidence']=='疑' else '确' for r in rvs))
  s['both_marked']=sum(bool(r['label1'] and r['label2'] and '□' not in r['label1']+r['label2']) for r in chk)
  s['label_folds']=dict(Counter(classify(r['label1'],r['label2']) for r in chk))
  decisions={r['id']:r for r in tsv(d/'audit'/f'{t}-decisions.tsv')}
  assert all(r['id'] in decisions for r in chk if r['match']!='同字')
  before={r['id']:r for r in tsv(d/'raw'/f'{t}-pre-third.tsv')}
  revisions={r['id']:r for r in tsv(d/'audit'/'final-edits.tsv')}
  assert all(before[k]['label']==r['final'] for k,r in decisions.items())
  for k,r in before.items():
   if k in revisions:
    assert r['label']==revisions[k]['before'] and items[k]['label']==revisions[k]['after']
   else:assert items[k]==r
  s['changed_before_third']=sum(before[r['id']]['label']!=r['label'] for r in a)
  s['changed_at_third']=sum(before[r['id']]['label']!=items[r['id']]['label'] for r in a)
  s['reviewed']=len(decisions)
  results[t]=s
 ka,kb=[tsv(d/'raw'/f'K-{n}.tsv') for n in (1,2)]
 assert len(ka)==len(kb)==132
 assert all(a['id']==b['id'] for a,b in zip(ka,kb))
 results['K']={'rows':len(ka),'same':sum(a['label']==b['label'] for a,b in zip(ka,kb)),'first_total':dict(Counter(x['group_no'] for x in ka)),
 'second_total':dict(Counter(x['section'] for x in kb)),'diff':[a['id'] for a,b in zip(ka,kb) if a['label']!=b['label']]}
 return results
def comparisons(d,items,slots):
 a,b=clean_keys(read_slots(d/'raw'/'slot-lead.txt')),clean_keys(tsv(d/'raw'/'slot-separate.tsv'))
 final=clean_keys(slots)
 write_table(d/'audit'/'comparison.tsv',[dict(left=u,right=v,lead=int((u,v) in a),other=int((u,v) in b),published=int((u,v) in final)) for u,v in sorted(a|b|final)])
 result=dict(first=len(a),other=len(b),shared=len(a&b),union=len(a|b),published=len(final))
 result['all_slots']=len(slots)
 result['map_book']=dict(Counter(r['book_link'] for r in slots if r['K']))
 result['multiple_maps']=dict(Counter(r['spatial'] for r in slots if sum(bool(r[t]) for t in 'ABC')>1))
 return result
def concepts(d,items,slots):
 rows=[]
 for slot in slots:
  r={t:items.get(slot[t]) for t in 'ABC'}
  if not all(v and bridge(v) for v in r.values()):continue
  z={k:slot[k] for k in ('group','route','section','spatial','A','B','C','K')}
  for t in 'ABC':z[t+'_text']=r[t]['label']
  z['all_certain']=int(all(v['confidence']=='确' and v['label'] and '□' not in v['label'] for v in r.values()))
  for a,b in PAIRS:z[a+b]=classify(r[a]['label'],r[b]['label'])
  z['ABC']=max((z[t] for t in PAIRS),key=['原字同','末字异体','有无通名','并字后同','余异','缺字','无字'].index)
  rows.append(z)
 write_table(d/'audit'/'triple-text.tsv',rows)
 def summarize(vals):
  return dict(n=len(vals),certain=sum(r['all_certain'] for r in vals),**{pair:dict(Counter(r[pair] for r in vals)) for pair in PAIRS+['ABC']})
 return {k:summarize(values) for k,values in {
 'all_triples':rows,'spatial_stable':[r for r in rows if r['spatial']=='位置相合'],
 'high_confidence':[r for r in rows if r['spatial']=='位置相合' and r['all_certain']],
 'east':[r for r in rows if r['route']=='E'],'east_sides':[r for r in rows if r['route'] in ('EN','EX')],
 'main':[r for r in rows if r['route'] in ('D','DT')],
 'main_before_turn':[r for r in rows if r['route']=='D'],
 'two_routes':[r for r in rows if r['route'] in ('E','D','DT')]}.items()}
def public_notes(d,items):
 boxes=tsv(d/'raw'/'commons-geometry.tsv')
 result={}; rows=[]
 for tag in 'ABC':
  points=[r for i,r in items.items() if i[0]==tag and bridge(r)]
  bs=[r for r in boxes if r['map']==tag]
  assert all((int(b['frame_width']),int(b['frame_height']))==MEASURES[tag] for b in bs)
  def hit(p,b,margin):
   x,y,w,h=[int(b[t]) for t in ['x','y','w','h']]
   return x-margin<=int(p['x'])<=x+w+margin and y-margin<=int(p['y'])<=y+h+margin
  def label_overlap(p,b):
   if not p['lx']:return False
   x,y,w,h=[int(b[t]) for t in ['x','y','w','h']]
   return x<int(p['rx']) and y<int(p['ry']) and x+w>int(p['lx']) and y+h>int(p['ly'])
  values=[]
  for p in points:
   near=[b for b in bs if hit(p,b,0) or label_overlap(p,b)]
   loose=[b for b in bs if hit(p,b,40) or label_overlap(p,b)]
   values.append(dict(id=p['id'],revision=bs[0]['revision'],center=' '.join(b['box'] for b in bs if hit(p,b,0)),center_or_text=' '.join(b['box'] for b in near),expanded_or_text=' '.join(b['box'] for b in loose)))
  result[tag]={'revision':bs[0]['revision'],'all_boxes':len(bs),'shapes':len(points),**{k:sum(bool(v[k]) for v in values) for k in ('center','center_or_text','expanded_or_text')}}
  rows+=values
 write_table(d/'audit'/'commons-overlap.tsv',rows)
 return result
def geometry(d,items):
 shapes=[r for i,r in items.items() if i[0]=='A' and bridge(r)]
 comp=tsv(d/'raw'/'components.tsv')
 rows=[]
 for c in comp:
  distance,i=min((dist(c,r),r['id']) for r in shapes)
  match=i if distance<=30 else ''
  rows.append(dict(component=c['component'],x=c['x'],y=c['y'],stage='算法' if c['left'] else '图像复看',assessment=c['assessment'],point=match,nearest=i,distance=round(distance,2)))
 write_table(d/'audit'/'A-detection.tsv',rows)
 auto=[r for r in rows if r['stage']=='算法']
 matched={r['point'] for r in auto if r['point']}
 return {'proposed':len(auto),'manual_all':len(shapes),'matched':len(matched),'matched_rows':sum(bool(r['point']) for r in auto),'missed':sorted(set(r['id'] for r in shapes)-matched),'categories':dict(Counter(r['assessment'] for r in auto))}
def run(root):
 d=root/'data';items=load_points(d);slots=read_slots(d/'slots.txt')
 stats={'blind':blind(d,items),'alignment':comparisons(d,items,slots),'text':concepts(d,items,slots),
 'glyph_folds':{chr(k):v for k,v in FOLD.items()},'existing':public_notes(d,items),'geometry':geometry(d,items)}
 (d/'summary.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 return stats
if __name__=='__main__':
 p=argparse.ArgumentParser()
 p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
 print(json.dumps(run(p.parse_args().root),ensure_ascii=False))
