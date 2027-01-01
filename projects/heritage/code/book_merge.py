"""Link the Qianlong headings to K entries, at uncertain loci keeping negative evidence."""
from pathlib import Path
import csv,json
def rows(f):
 with f.open(encoding='utf-8-sig',newline='') as v:return list(csv.DictReader(v,delimiter='\t'))
def load(f):
 return json.loads(f.read_text(encoding='utf8').split(' = ',1)[1].strip().rstrip(';'))
def save(f,tag,v):
 f.write_text('window.'+tag+' = '+json.dumps(v,ensure_ascii=False,separators=(',',':'))+';\n',encoding='utf8')
def merge(root):
 d=root/'data'
 names={r['id']:r['label'] for t in 'KQ' for r in rows(d/'book'/f'{t}.tsv')}
 qtable=rows(d/'book'/'Q.tsv')
 klinks=load(root/'book-links.js'); qlinks={}
 atlas=load(root/'atlas-data.js')
 mp={p['id']:p for p in atlas['points']}
 gs={g['id']:g for g in atlas['groups']}
 order=rows(d/'concordance.tsv')
 kg={r['K']:r['group'] for r in order if r['K']}
 gm={r['group']:[r[t] for t in 'ABC' if r[t]] for r in order}
 report=[]
 for line in (d/'q-slots.txt').read_text(encoding='utf8').splitlines():
  if not line.strip() or line.startswith('#'):continue
  q,k,to,note=line.split(' ',3)
  q='Q'+q.zfill(3)
  ks=[] if k=='-' else ['K'+x.zfill(3) for x in k.split(',')]
  group=kg[ks[0]] if to=='=' else to
  pts=[] if group=='-' else (gm[group] if group in gm else [group])
  for key in ks:
   rec=klinks.setdefault(key,{'ids':[], 'note':''})
   rec.setdefault('other',[]).append(q)
   rec['note']+=('\n' if rec['note'] else '')+'参 '+q+' '+names[q]+'。'+note
  qlinks[q]={'ids':pts,'other':ks,'note':note}
  report.append({'id':q,'label':names[q],'K':' '.join(ks),'K_label':' '.join(names[t] for t in ks),'group':group if group!='-' and group in gm else '', 'points':' '.join(pts),'comment':note})
  subject='（与康熙 '+ '、'.join(ks)+' 对读）' if ks else '（与图位对读）'
  for p in [mp[i] for i in pts]+([gs[group]] if group in gs else []):
   bb=p.get('book') or []
   if isinstance(bb,str):bb=[bb]
   p['book']=bb+[q]
   if 'map' in p:p['evidence']+='\n'+q+'　'+names[q]+subject+'。'+note
   else:p['evidence']+='\n乾隆卷六 '+q+'　'+names[q]+subject+'。'+note
  if q not in {'Q100'}:
   for i in pts:mp[i]['aliases'].append(names[q])
 for p in mp.values():
  p['aliases']=list(dict.fromkeys(z for z in p['aliases'] if z!=p['label'] and not (p['id'] in ('A049','B406','C118') and '小新' in z)))
 atlas['notice']='位置相合只指图上次序相近。检索含邻图和志书对读词，非题字等同。□ 表示存疑字。'
 assert [r['id'] for r in report]==[r['id'] for r in qtable]
 with (d/'book-crosswalk.tsv').open('w',encoding='utf8',newline='') as f:
  w=csv.DictWriter(f,report[0].keys(),delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(report)
 atlas['links'].insert(2,{'title':'乾隆本逐叶查字','url':'qbook.html','note':'卷六的142个桥题，含附记十三条。'})
 for r in rows(d/'maps'/'C-notes.tsv'):
  mp[r['id']]['note']+='\n'+('附近水道说明' if r['id'] in ('C129','C139') else '图面小注')+'「'+r['text']+'」。'+r['note']
 atlas['errata'].insert(1,{'id':'E05','title':'武林门内的普济堂与义仓','ids':['A045'],'map':'A','x':7538,'y':4138,'zoom':1.72,'before':'西上，图右为北。中正桥东有三个小框。','after':'右上到左下依次是普濟堂、義倉、萬壽宫，天主堂另在其南。','note':'义仓题名是检验全图年代的重要线索。约 1900 年是英国原馆的估计。','source':'查义仓碑记与馆藏日期','url':'study.html#granary'})
 for e in atlas['errata']:
  if e['id']=='E02':e['before']='「數位方輿」系于 1716–1727 年，英国图书馆估作约 1900 年。'
 for outfile,tag,v in [('atlas-data.js','ATLAS',atlas),('qbook-links.js','QBOOK_LINKS',qlinks),('book-links.js','BOOK_LINKS',klinks)]:save(root/outfile,tag,v)
 print('K/Q link records',sum(bool(r['ids']) for r in klinks.values()),sum(bool(r['ids']) for r in qlinks.values()),'headings linked K/Q',sum(bool(r.get('other')) for r in klinks.values()),sum(bool(r['other']) for r in qlinks.values()))

