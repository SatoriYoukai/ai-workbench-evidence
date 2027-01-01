"""Build the static, self-contained atlas data from reviewed maps and concordance.

Run this file from the release/code directory or supply --root.
Python >=3.10; relies on the standard library only. All input tables are UTF-8.
"""
from __future__ import annotations
import argparse, csv, hashlib, json, pathlib
from collections import Counter, defaultdict
from pathlib import Path

IMAGES = {
'A': {'title':'杭城西湖江干湖墅圖','date':'英国馆约 1900 年 · 數位方輿 1716–1727 年',
      'source':'英国图书馆 · Maps Tab.1.e.2','url':'https://commons.wikimedia.org/wiki/File:Plan_of_the_city_and_environs_of_Hang-chow_1716-27.jpg','original':'original/Old.jpg',
      'note':'11592 × 6277 像素。西在上，北在右。两处年款均为目录推测。见 A120「宝善」和中正桥旁「義倉」两处原字。'},
'B': {'title':'浙江省垣坊巷全圖','date':'1867 年著录',
      'source':'美国国会图书馆 · G7824.H2A5 1867 .Z5','url':'https://www.loc.gov/item/gm71005032/','original':'original/Fang.jpg',
      'note':'10404 × 7762 像素。西在上，北在右。题签年代和表现景况须分开，留意满营内旧建筑。像素坐标据 Commons 原图。'},
'C': {'title':'浙江省垣水利全圖','date':'1864–1874 年间著录',
      'source':'美国国会图书馆 · G7824.H2N44 1874 .Z5','url':'https://www.loc.gov/item/89691149/','original':'original/ct003393.jpg',
      'note':'9821 × 17912 像素。北在上，东在右。水道以双线为主，纸折处有残损。美国国会图书馆地理与地图部藏。'}
}
MEASURES={'A':(11592,6277),'B':(10404,7762),'C':(9821,17912)}
KINDS={'A':{'拱'},'B':{'拱','直'},'C':{'直'}}
FLAG={'定':'位置相合','疑':'位置待核','单':'仅志图对照'}
HIST={'残':'残题对序','名':'志图近名','注':'志注可参','序':'志书仅对序','-':'无志条'}
EXTRA={
 'A120':['宝善桥','寶善橋','寶善','茅瀚','乾隆二年'],'A121':['坝子桥','埧子','壩子橋','坝子','順應橋'],
 'A093':['回回新桥','回囘新橋','积善桥','積善橋'],'A128':['骆驼桥','骆驼'],
 'A111':['斗富二桥','豆腐二橋','閗富二橋'],'A112':['斗富三桥','豆腐三橋','閗富三橋'],
 'A110':['斗富一桥','豆腐一橋','閗富一橋'],'A119':['广积仓桥','新桥'],
 'A055':['永兴桥'],'A116':['万安桥'],'A117':['菜市桥'],'A115':['淳祐橋','淳祐桥'],
 'A101':['梅东高桥'],'A081':['六部桥'],'A074':['千胜桥'],'A016':['驻防城'],'A096':['盐桥','联桥'],
 'A123':['西横河桥'],'A124':['东横河桥'],'A126':['土桥'],'A113':['安乐桥'],
}
SIMP=dict(zip('橋門倉廣積樂靈鐵東雲慶寧開蘭長華豐萬觀貓龍葉聖寶聯雜會暫澤風楊壽壇長寺園備讀驢遠內鄉駱駝蘇簡濟興覺牆夾韻詳誌淨齊聲軍續無營經麗學壩則藝穩帶盡蘆鹽驛馬職從縣紅閘宮覌閣濱橫駕江聽義鵝鴨燈府爾富達謝緣錢環細廟獅錦燒員蓮場運湧獨臺與歷樣錄餘隱錫劉雙憲溝', '桥门仓广积乐灵铁东云庆宁开兰长华丰万观猫龙叶圣宝联杂会暂泽风杨寿坛长寺园备读驴远内乡骆驼苏简济兴觉墙夹韵详志净齐声军续无营经丽学坝则艺稳带尽芦盐驿马职从县红闸宫观阁滨横驾江听义鹅鸭灯府尔富达谢缘钱环细庙狮锦烧员莲场运涌独台与历样录余隐锡刘双宪沟',strict=True))
def tsv(p):
 with p.open(encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f,delimiter='\t'))
def write_table(p,rows):
 p.parent.mkdir(exist_ok=True,parents=True)
 with p.open('w',encoding='utf8',newline='') as f:
  writer=csv.DictWriter(f,list(rows[0]),delimiter='\t',lineterminator='\n')
  writer.writeheader();writer.writerows(rows)
def js(p,name,v):
 p.write_text('window.'+name+' = '+json.dumps(v,ensure_ascii=False,separators=(',',':'))+';\n',encoding='utf-8')
def read_slots(p):
 groups=[];members=set();ranks=Counter()
 for n,line in enumerate(p.read_text(encoding='utf-8-sig').splitlines(),1):
  if line.startswith('#') or not line.strip():continue
  if line.startswith('@'):
   code,name=line[1:].split(' ',1)
   continue
  a,b,c,k,status,ev,note=line.split(' ',6)
  row={tag:tag+t.zfill(3) if t!='-' else '' for tag,t in zip('ABCK',(a,b,c,k))}
  for i in row.values():
   if not i:continue
   assert i not in members,(n,i)
   members.add(i)
  ranks[code]+=1
  row.update(dict(group=code+str(ranks[code]).zfill(2),route=code,section=name,rank=ranks[code],spatial=FLAG[status],book_link=HIST[ev],basis=note))
  groups.append(row)
 return groups
def load_points(datadir):
 whole={}
 for tag in 'ABCK':
  f=datadir/('book' if tag=='K' else 'maps')/(tag+'.tsv')
  vals=tsv(f)
  for r in vals:
   i=r['id']
   assert i[0]==tag and i not in whole,(f,i)
   whole[i]=r
   if tag=='K':continue
   w,h=MEASURES[tag]
   assert 0<=int(r['x'])<w and 0<=int(r['y'])<h
   bounds=[r[k] for k in ['lx','ly','rx','ry']]
   if any(bounds):
    x,y,t,b=map(int,bounds)
    assert 0<=x<t<=w and 0<=y<b<=h,(i,bounds)
 return whole
def bridge(row):
 return row['kind'] in KINDS[row['id'][0]]
def alias_terms(ids,items):
 words=[]
 for i in ids:
  r=items[i]
  for w in [r['label'],*EXTRA.get(i,[]),*r.get('aliases','').replace('；',';').split(';')]:
   if not w or '□' in w:continue
   words.extend([w,w.translate(str.maketrans(SIMP))])
 return list(dict.fromkeys(words))
def crosslinks(root,slots,items):
 booklinks={}; groups=[]; connected={}; table=[]
 for r in slots:
  ids=[r[t] for t in 'ABC' if r[t]]
  k=r['K']
  names=[items[i]['label'] for i in ids]
  info=r['section']+' · '+str(r['rank'])+'　'+r['basis']
  hist=r['book_link']
  if k:
   kc=items[k]
   note=k+'　'+kc['label']+'（卷二叶'+kc['leaf']+'）'
   if kc['gloss']:note+='　'+kc['gloss']
   booklinks[k]={'ids':ids,'note':r['spatial']+' · '+hist+'　'+r['basis']}
  else:note=''
  shared=alias_terms(ids,items)
  if k and hist not in ('志书仅对序',): shared+=alias_terms([k],items)
  for i in ids:connected[i]=(r,shared)
  g={'id':r['group'],'ids':ids,'label':r['section']+' '+str(r['rank']),
      'status':r['spatial'],'uncertain':r['spatial']!='位置相合','note':info,
      'evidence':(hist+'　'+note if k else ''),'book':k}
  if 'A120' in ids:g.update(source='查乾隆《杭州府志》卷六叶四背',url='study.html#date')
  if 'A093' in ids:g.update(source='比较積善、回回新与丙图小注',url='study.html#aliases')
  if 'C059' in ids:g.update(source='看两处「二」形',url='study.html#twos')
  if len(ids)>1:groups.append(g)
  clean={'group':r['group'],'route':r['route'],'section':r['section'],'rank':r['rank']}
  for t in 'ABCK':
   i=r[t]; clean[t]=i;clean[t+'_label']=items[i]['label'] if i else ''
   if t!='K': clean[t+'_bridge']=int(bridge(items[i])) if i else ''
  clean.update({k:r[k] for k in ('spatial','book_link','basis')})
  table.append(clean)
 assert set(connected)<=set(items)
 write_table(root/'data'/'concordance.tsv',table)
 write_table(root/'data'/'unlinked.tsv',[dict(id=i,reading=r['label'],kind=r.get('kind','志书正条'),section=r['branch'],note=r.get('note','')) for i,r in items.items() if i not in connected and i not in booklinks])
 js(root/'book-links.js','BOOK_LINKS',booklinks)
 return groups,connected

def run(root):
 data=root/'data';items=load_points(data); slots=read_slots(data/'slots.txt')
 groups,connected=crosslinks(root,slots,items)
 points=[]
 for i,r in items.items():
  tag=i[0]
  if tag=='K':continue
  loc,keys=connected.get(i,({},alias_terms([i],items)))
  uncertain=r['confidence']!='确' or r['kind'] in ('疑','仅字')
  status= ('桥形' if bridge(r) else {'过墙':'墙口','直':'方格横水','疑':'疑形','仅字':'仅见题字','闸':'水工','其他':'地物参照'}.get(r['kind'],r['kind']))
  p={'id':i,'map':tag,'x':int(r['x']),'y':int(r['y']),'label':r['label'],'branch':r['branch'],
   'rank':int(r['rank']),'status':status,'uncertain':uncertain,'note':r['note'],'aliases':list(dict.fromkeys(t for t in keys if t and t!=r['label'])),
   'evidence':f"首录分类 {r['kind']}　校读 {r['confidence']}　{loc.get('section','')}",
   'book':loc.get('K','')}
  if r['lx']:p['bbox']=[int(r[k]) for k in ('lx','ly','rx','ry')]
  points.append(p)
 routes=[]
 for tag in 'ABC':
  f=data/'routes'/(tag+'-order.tsv')
  if f.exists():
   for r in tsv(f):
    routes.append({'map':tag,'branch':r['branch'],'layer':r.get('layer') or r.get('name') or '支段','direction':r.get('direction') or r.get('description') or ''})
 links=[
 {'title':'研究札记与原页','url':'study.html','note':'查宝善的年代、方位、十六桥的范围。'},
 {'title':'康熙本逐叶查字','url':'book.html','note':'康熙《杭州府志》卷二的132条桥名与夹注。'},
 {'title':'注释与原像素','url':'annotations/index.html','note':'Web Annotation、IIIF 和原图区域。'},
 {'title':'逐项对照表','url':'data/concordance.tsv','note':'UTF-8 制表符分隔。含位置理由和待考标记。'},
 {'title':'三图盲读比对','url':'study.html#quality','note':'三图各做两轮独立转录，对照原图坐标和原字。'},
 {'title':'资料出处与使用说明','url':'sources.html','note':'地图、刊本、页面、出处和取样口径。'}]
 errata=[
 {'id':'E01','title':'乙图的北向在右','map':'B','x':657,'y':3740,'zoom':1.42,'before':'「數位方輿」A103000150 中文项称「北在圖左」。','after':'左缘所题实为南。上西、下东，北在图右，与同站英文项相合。','note':'右边缘未据此断言印有北字。','source':'对照三处实字、两语言著录','url':'study.html#orientation'},
 {'id':'E02','title':'旧图的宝善题名','ids':['A120','B311','C067'],'map':'A','x':7571,'y':5347,'zoom':1.85,'before':'甲图常列在 1716–1727 年。','after':'若此题确指乾隆二年所建的桥，题名所含信息已晚于该时段。','note':'现有数字影像不能判定整图年代，也不能分出补笔或沿用旧名。','source':'看图、志与后出的创建记载','url':'study.html#date'},
 {'id':'E03','title':'两处二字，三座编号桥','ids':['A112','B303','C059'],'map':'C','x':6459,'y':10714,'zoom':1.52,'before':'从南依次为一、二、三的预期。','after':'丙图第三处仍像二，画面两横，上横有墨点。','note':'两次二字读法保留。此处依位置同甲乙第三位对照。','source':'比较两处数字','url':'study.html#twos'},
 {'id':'E04','title':'回回新与積善','ids':['A093','B014','C027'],'map':'C','x':5856,'y':9867,'zoom':1.5,'before':'主名不相同，按字匹配会落空。','after':'志 K013 解释甲、乙两名。丙小注一名回□新橋，残字疑回。','note':'位置可比，丙图主名首字和夹注残字仍需辨。','source':'同读两条小注','url':'study.html#aliases'}]
 field={'title':'清代杭州桥名三图对读','subtitle':'逆水看桥名','version':'研究校读本 · 1.0',
 'intro':'从东河的宝善桥出发。可搜桥名、坐标编号或志书记号。','notice':'位置相合只指图上次序相近。检索词含邻图和志书异写。□ 表示存疑字，选点看原图。','start':'A120','maps':IMAGES,'points':points,'groups':groups,'routes':routes,'errata':errata,'links':links}
 js(root/'atlas-data.js','ATLAS',field)
 from book_merge import merge
 merge(root)
 print('points',len(points),'groups',len(groups),Counter(g['status'] for g in groups),'book links',sum(bool(r['K']) for r in slots),'bridge shapes',sum(bridge(items[p['id']]) for p in points))
if __name__=='__main__':
 p=argparse.ArgumentParser()
 p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
 run(p.parse_args().root)

