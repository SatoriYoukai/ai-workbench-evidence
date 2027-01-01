"""Independent audit of NB201 serialization. No network access or fetched code execution.
Run with python -IBS -X utf8 audit_fields.py from any directory. Prints aggregate counts.
"""
from pathlib import Path
import pickle, struct, collections, math, hashlib, statistics, json, gc
HERE=Path(__file__).resolve().parent
sizes={'c10':('cifar10-valid',25000,10000,'cf10'),'c100':('cifar100',5000,5000,'cf100'),'im':('ImageNet16-120',3000,3000,'im120')}
HASH={'nb201_all.pickle':'b93135dacdf16327733f0c165ee9f431f624e1f896b56b4abdc24df99e5be45e','c10.pickle':'49f02bf89ccfe085c7f7aa0f90262d6e030adfedb1ec97fa3053a6c54886114f','c100.pickle':'3aa14de7bef8056d9dc10cc989434d62083ca70e2943ffccaec8c437e8a0f820','im.pickle':'8795cad8ba9b0095497ceed7468a49cb7a250d6504e75c79bf12b72b317996ce','nb2_cf10_test_accuracy.p':'c3c3f4b9a091886cad445149dcf608e1025b82ffca30fcf405f144cd7da078f4','nb2_cf100_test_accuracy.p':'fd1db96cd490146a33455dc9e3b33cf4ed4c68e1dba552d7d6de0898616ac1b6','nb2_im120_test_accuracy.p':'312e7e45215d0f40ec0a35deae6f3d224dd39ab4ace539909d9f95c8e82ab09c','nb2_cf10_hp12_info.p':'1217bae8967cc2539bb7a09a2ebe47b8ca19e1813d959bc0b2ad6472e6a67497'}
class SimpleType:
 def __init__(self,*a): assert a[0]=='f8'
 def __setstate__(self,state): assert state[1]=='<'
def scalar(d,b):
 assert type(d) is SimpleType and type(b)==bytes and len(b)==8
 return struct.unpack('<d',b)[0]
class DataOnly(pickle.Unpickler):
 def find_class(self,m,n):
  if (m,n)==('numpy.core.multiarray','scalar'): return scalar
  if (m,n)==('numpy','dtype'): return SimpleType
  raise ValueError((m,n))
 def persistent_load(self,pid):
  raise ValueError('Unexpected persistent reference')
def load(k):
 p=(HERE.parent.parent/'nas_data'/k if k in ('c10.pickle','c100.pickle','im.pickle') else HERE/k)
 with p.open('rb') as f:
  h=hashlib.sha256()
  while chunk:=f.read(1048576): h.update(chunk)
  if h.hexdigest()!=HASH[k]: raise ValueError('Unexpected data file '+k)
  f.seek(0)
  return DataOnly(f).load()
def iso(arch):
 nodes=['0']
 for group in arch.split('+'):
  cur=[]
  for item in group.strip('|').split('|'):
   op, i=item.split('~'); src=nodes[int(i)]
   cur.append('#' if op=='none' or src=='#' else src if op=='skip_connect' else '('+src+')@'+op)
  nodes.append('+'.join(sorted(cur)))
 return nodes[-1]
def int_count(vals,n):
 return sum(abs(v*n/100-round(v*n/100))<0.0002 for v in vals)
def rmse(a,b):
 return math.sqrt(statistics.fmean((x-y)**2 for x,y in zip(a,b,strict=True)))
def compare(k,nb):
 nam,nv,nt,pn=sizes[k]
 data=load(k+'.pickle')
 assert list(data)==list(nb)
 sec=[rec[nam] for rec in data.values()]
 a=[rec['eval_acc1es'] for rec in sec]
 b=[rec['eval_losses'] for rec in sec]
 t=load('nb2_'+pn+'_test_accuracy.p')
 x={'keys':len(data),'lengths':dict(collections.Counter(len(r) for r in a)),
 'matches_small_last':sum(val[-1]==nb[arch][nam]['eval_acc1es'] for val,arch in zip(a,data)),
 'matches_small_loss':sum(val[-1]==nb[arch][nam]['eval_losses'] for val,arch in zip(b,data)),
 'matches_small_train_time':sum(rec['cost_info']['train_time']==nb[arch][nam]['train_times'] for rec,arch in zip(sec,data)),
 'max_abs_train_time_ratio_error':max(abs(rec['cost_info']['train_time']/nb[arch]['cifar10-valid']['train_times']-{'c10':1,'c100':2,'im':151700/25000}[k]) for rec,arch in zip(sec,data)),
 'first200_on_grid':sum(int_count(row[:200],(nv if k=='c10' else 2*nv)) for row in a),
 'denominators_fraction':{j:{n:int_count([r[j] for r in a],n) for n in (nv,nt,2*nv)} for j in range(199,len(a[0]))},
 'rmse_pp_to_PO_NAS_test':{j:rmse([r[j] for r in a],t) for j in range(199,len(a[0]))}}
 assert all(len(tr['train_acc1es'])==len(tr['train_losses'])==200 and len(tr['eval_losses'])==len(tr['eval_acc1es'])==201+(k!='c10') for tr in sec)
 if k!='c10':
  for name,series in [('loss',b),('accuracy',a)]:
   err=[abs(r[199]-(r[200]+r[201])/2) for r in series]
   x[name+'_mix_err']={'within_1e-5':sum(v<1e-5 for v in err),'max':max(err),'median':statistics.median(err)}
  d=[r[201]-r[200] for r in a]; x['corr_difference_with_PO_minus_mix']=statistics.correlation(d,[v-r[199] for v,r in zip(t,a)])
 else:
  x['rmse_pp_to_PO_NAS_test']['cifar10_full']=rmse([row['cifar10']['eval_acc1es'] for row in nb.values()],t)
 return x
def main():
 nb=load('nb201_all.pickle')
 po=load('nb2_cf10_hp12_info.p')
 assert list(nb)==[row['arch'] for row in po]
 counts=collections.Counter(map(iso,nb))
 stats={'iso_classes':len(counts),'largest':max(counts.values()),'singletons':sum(v==1 for v in counts.values()),'matching_po_cost':sum(abs(a['cifar10-valid']['train_times']*12-b['cost'])<1e-4 for a,b in zip(nb.values(),po))}
 for k in sizes:
  stats[k]=compare(k,nb)
  gc.collect()
 print(json.dumps(stats,indent=2))
if __name__=='__main__':
 main()
