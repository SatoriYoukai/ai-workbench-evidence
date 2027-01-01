"""Generate revised label tables from frozen pre-sample copies. No raw table is modified."""
from pathlib import Path
from atlas_data import tsv,write_table
from collections import Counter
d=Path(__file__).resolve().parents[1]/'data'
inputs=d/'raw';out=d/'audit'
blind=[{r['file']:r for r in tsv(inputs/f'glyph-{n}.tsv')} for n in (1,2)]
audit={r['id']:r for r in tsv(inputs/'glyph-3.tsv')}
work={t:tsv(inputs/f'{t}-pre-third.tsv') for t in 'ABC'}
lookup={r['id']:r for t in work.values() for r in t}
backup={key:dict(r) for key,r in lookup.items()}
reviews=[]
ids=set()
for k in tsv(out/'glyph-keys.tsv'):
 f=k['file'];i=k['id'];u,v=[a[f] for a in blind]
 r=lookup[i]
 old=r['label']
 if i.startswith('A'):
  assert audit[i]['old']==old
  r['label']=audit[i]['new']
  if r['label']!=old:
   assert u['char']==v['char']=='桥'
   r['note']=r['note'].replace(old,r['label']).replace('末字橋','末字桥')
   for term in ('三橋','左橋','左見橋','新、橋','土橋'):r['note']=r['note'].replace(term,term.replace('橋','桥'))
   r['note']+=(' ' if r['note'] else '')+'复核通名。'+audit[i]['note']
 if i in ('A124','A102','C126','C094','C016'):
  r['confidence']='疑'
  r['note']+=' 複核通名，'+{'A124':'右旁下端隱約分作兩腳，與斜線相接，暫取乔。','A102':'下部折鉤圍合但內口不清，暫從原讀。','C126':'右側內筆黏連，下方框口未全，保留橋。','C094':'上口明，下框斷，底部細筆漫漶。','C016':'木旁尚在，喬旁下半漫漶，未能獨立確認下框。'}[i]
 ids.add(i)
 if i=='C004':
  r['note']+=' 字框複讀只裁決末字，首字不據其中一稿的框形判為橋。'
 reviews.append({'file':f,'id':i,'before':old,'read1':u['char'],'certainty1':u['confidence'],'memo1':u['note'],'read2':v['char'],'certainty2':v['confidence'],'memo2':v['note'],'edition':r['label'],'resolution':audit.get(i,{}).get('note',r['note'] if (u['confidence']!='确' or v['confidence']!='确' or i=='C004') else '')})
assert len(reviews)==len(ids)==172
assert ids=={k for k,r in backup.items() if '桥' in r['label'] or '橋' in r['label']}
write_table(out/'glyph-review.tsv',reviews)
for i in ('A030','A077'):
 r=lookup[i];r['label']=audit[i]['new'];r['note']=audit[i]['note']
r=lookup['C053'];r['label']='□脂橋';r['note']='月旁可辨。右部似巴，但横下有分向两侧的斜笔，似因中之大。C080 園亦有断框。胭、肥并存，前稿肥字依据不足。'
r=lookup['C054'];r['confidence']='疑';r['note']='末字左侧近亻。主竖自上贯下，与 C024 保、C047 偶从斜撇中另起一竖不同，近 C011、C060、C118 橋的木旁省笔，暂读橋。'
r=lookup['C062'];r['note']+=' 复核仍不能从下框辨出皿底。温、滄、淳诸读均留疑。'
r=lookup['B003'];r['note']+=' 人形与下部合读倉，通名下端分作乔脚。'
r=lookup['B016'];r['note']='下字右侧大折围口，左侧长撇，按局。另读油石。'
r=lookup['B507'];r['note']='首字上有斜挑与并排笔画，按馬，另读马。'
for t,rows in work.items():write_table(d/'maps'/(t+'.tsv'),rows)
changes=[]
for key,old in backup.items():
 r=lookup[key]
 if old==r:continue
 changes.append({'id':key,'before':old['label'],'after':r['label'],'from':old['confidence'],'to':r['confidence'],'summary':r['note']})
write_table(out/'final-edits.tsv',changes)
print('agreement',sum(v['read1']==v['read2'] for v in reviews),'changed labels',sum(r['before']!=r['after'] for r in changes),'notes or labels revised',len(changes))

