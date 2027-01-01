"""Deterministic sweep of singular gettext lookups from released wheel files, without executing packages."""
from __future__ import annotations
import collections, gettext, hashlib, io, itertools, json, re, sys, zipfile, unicodedata
from pathlib import Path
from difflib import SequenceMatcher
TOKEN=re.compile(r'(?i)\b(?:after|before|less|more|earl\w+|later|tomorrow|yesterday|today|weekdays?|weekends?|days?|minutes?|seconds?|months?|hours?|years?|exceed\w*|below|above|least|most|maximum|minimum|end|start|from|until|since|into|expire\w*|valid|invalid|higher|lower|increas\w*|decreas\w*|active|inactive|true|false|enabled?|disabled?|un\w{3,}|includ\w*|exclud\w*|denied|allow\w*|cancell?ed|refund\w*|pay\w*|paid|send|receive|buyer|seller|accept\w*|reject\w*|delet\w*|remov\w*|keep\w*|no|only|not|never|all|none|yes|in|out|cannot|can|without|with|order|event|discount|surcharge|cancel\w*|approved?|declined?|required?|optional|public|private|archived?|visible|invisible|hidden|show|hide|\d+)\b')
TOKENIZE=re.compile(r"[\w'-]+")
FORMAT=re.compile(r'\{[^{}]+\}|%(?:\([^)]+\))?[-+ 0#]*(?:\d+|\*)?(?:\.[\d*]+)?[diouxXeEfFgGcrsa%]|<[^>]+>')
def flatten(s):
 return ' '.join(TOKENIZE.findall(unicodedata.normalize('NFKC',s).casefold()))
def distinguish(a,b):
 aa=flatten(a);bb=flatten(b)
 if aa==bb:return 0
 left=aa.split();right=bb.split()
 diff=(set(left)^set(right))
 tokens=[w for w in diff if TOKEN.fullmatch(w)]
 if not tokens:return 0
 similarity=SequenceMatcher(None,left,right,autojunk=False).ratio()
 return round((min(len(tokens),4)+1)*4+similarity*25 + min(len(aa),110)/12-max(0,len(diff)-5),2)
def digits(s):
 return sorted(int(x) for x in re.findall(r'(?<![\w])\d+(?![\w])',FORMAT.sub(' ',unicodedata.normalize('NFKC',s))) if len(x)<9)
def scan(archive,name):
 with zipfile.ZipFile(archive) as z:
  for path in sorted(z.namelist()):
   if not path.endswith('.mo') or set(path.split('/'))&{'tests','test','testing'}:continue
   rec=dict(project=name,path=path,locale=path.split('/')[-3])
   try:catalog=gettext.GNUTranslations(io.BytesIO(z.read(path)))._catalog
   except Exception as e:
    yield 'error',dict(rec,error=repr(e));continue
   groups=collections.defaultdict(list)
   count=0
   for k,v in catalog.items():
    if not isinstance(k,str) or not k or not v:continue
    context,_,s=k.rpartition('\x04')
    count+=1
    groups[v].append((context,s))
    if re.search(r'\d',s):
     a,b=digits(s),digits(v)
     if a and b and a!=b:yield 'number',dict(rec,source=s,context=context,target=v,old=a,new=b)
   ndup=0
   for t,group in groups.items():
    if len(group)<2:continue
    for (ca,a),(cb,b) in itertools.combinations(group,2):
     if a==b:continue
     ndup+=1
     score=distinguish(a,b)
     if score>0:yield 'pair',dict(rec,score=score,sources=[a,b],contexts=[ca,cb],target=t)
   yield 'file',dict(rec,lookups=count,collisions=ndup)
if __name__=='__main__':
 src=Path(sys.argv[1]);outdir=Path(sys.argv[2]);manifest=Path(sys.argv[3])
 outdir.mkdir(parents=True,exist_ok=True)
 files={s:(outdir/(s+'.jsonl')).open('w',encoding='utf8') for s in ['error','file','number','pair']}
 summary={}
 for f in json.loads(manifest.read_text(encoding='utf8')):
  z=src/f['filename']
  if hashlib.sha256(z.read_bytes()).hexdigest()!=f['sha256']:raise ValueError(z)
  counts=collections.Counter()
  for key,row in scan(z,f['project']):
   print(json.dumps(row,ensure_ascii=False),file=files[key]);counts[key]+=1
   if key=='file':counts['lookups']+=row['lookups'];counts['collisions']+=row['collisions']
  print(f['project'],counts,flush=True)
  summary[f['project']]=dict(counts)
 for fp in files.values():fp.close()
 (outdir/'summary.json').write_text(json.dumps(summary,indent=2)+'\n',encoding='utf8')
