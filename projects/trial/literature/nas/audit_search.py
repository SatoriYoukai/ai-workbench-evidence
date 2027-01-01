"""Trace the BANANAS plotting arrays to published bands in Figs 5 and 18.

Run python -B -X utf8 audit_search.py. Requires PyMuPDF; external programs
and archived pickle instructions are neither imported nor run.
"""
from pathlib import Path
import collections
import hashlib
import math
import statistics
import pickletools
import itertools
import struct
import csv
import json
import zipfile
import fitz
BASE = Path(__file__).resolve().parent
FILES = [('only_adj','266508fc587de2e0b41bc2921c257e7430b6a5043002c75b3b1b62f994afac6d'),
         ('only_zc','9f05a5ecbc93a5d0b060b3701701d1c2b5f857996138ffe2ed45b1dc30c585d8'),
         ('zc_and_adj','595d31deb219d4eca58c7df458e6c3060b5012b8743c044e6db101b798d7c70e')]
def read_inert(name,expected):
    """Read only string and float literals in a known, fixed-format archive.
    No pickle instructions are ever executed and no archived classes instantiated.
    """
    p=BASE/'orig'/'plotting'/(name+'.pkl')
    with p.open('rb') as fp:
        assert hashlib.sha256(fp.read()).hexdigest()==expected
        fp.seek(0)
        ops=iter(pickletools.genops(fp))
        header=list(itertools.islice(ops,175))
        assert [v for o,v,pos in header[100:116] if o.name=='SHORT_BINUNICODE']==[
            'search_space','dataset','seed','zc_names','val_accs','train_accs']
        assert [v for o,v,pos in header[166:168]]==[6,4400]
        labels=[]
        for op,v,pos in ops:
            if op.name=='SHORT_BINUNICODE':
                labels.append(v)
            elif op.name=='EMPTY_LIST':
                break
        assert len(labels)==17600
        result=collections.defaultdict(dict)
        count=0
        values=[]
        for op,v,pos in ops:
            if op.name=='BINFLOAT':
                values.append(v)
                if len(values)==500:
                    i=count % 4400
                    if labels[i]=='nasbench201' and count<4400:
                        key=labels[i+4400]
                        seed=int(labels[i+8800])
                        assert seed not in result[key]
                        result[key][seed]=values
                    values=[]
                    count+=1
                    if count==4400:
                        break
            elif op.name=='APPENDS':
                assert not values
            elif op.name not in ('MARK','EMPTY_LIST','MEMOIZE','FRAME'):
                raise ValueError(op.name)
        assert count==4400 and len(result)==3
        for k in result:
            assert set(result[k])==set(range(9000,9400))
        return result

from replay_fig2 import arch_string, check_file, DATA, ZC, OUT, TABLES
DATASETS = ('cifar10','cifar100','ImageNet16-120')

def float32(x):
    return struct.unpack('!f',struct.pack('!f',float(x)))[0]

def read_labels():
    # Verify our validation support against all three raw files.
    from audit_fields import load
    check_file(ZC, '9c42b5b371a20411314d57b11da2e7cfe97398163ed9fe14cbeb6b6dadbfad45')
    zc=json.loads(ZC.read_bytes())
    valid, test = {}, {}
    for ds,key,nam,idx in TABLES:
        curves=load(key+'.pickle')
        valid[ds]={}
        test[ds]={}
        for arch,row in zc[ds].items():
            values=curves[arch_string(arch)][nam]['eval_acc1es']
            assert len(values)==idx+2 and values[-1]==row['val_accuracy']
            valid[ds][arch]=float32(values[idx])
            test[ds][arch]=float32(values[-1])
        del curves
    return valid, test

def read_bands(filename, page, grid_groups):
    """Use tick/grid geometry and both halves of each shaded polygon.
    The lower and upper vertical endpoints follow the actual y-tick labels.
    Horizontal limits alone are reported. A point may be clipped vertically.
    """
    result={}
    with fitz.open(BASE/filename) as doc:
        graphics=doc[page-1].get_drawings()
        bands=[g for g in graphics if len(g['items'])==1000]
        for i,(ds,grid_ix,lo,hi) in enumerate(grid_groups):
            bottom,top=[graphics[j]['rect'] for j in grid_ix]
            assert bottom.height==top.height==0 and bottom.y0>top.y0
            assert bottom.x0==top.x0 and bottom.x1==top.x1
            scale=(hi-lo)/(bottom.y0-top.y0)
            for j in range(3):
                segments=bands[3*i+j]['items']
                assert all(seg[0]=='l' for seg in segments)
                # First segment runs vertically at the first x. Then
                # follow 499 upper edges, a second vertical, and the reverse.
                upper=[segments[t][2] for t in range(500)]
                lower=[segments[999-t][2] for t in range(500)]
                assert all(abs(a.x-b.x)<0.001 for a,b in zip(upper,lower))
                assert all(a.x<b.x for a,b in zip(upper,upper[1:]))
                means=[lo+(bottom.y0-(a.y+b.y)/2)*scale for a,b in zip(upper,lower)]
                sem=[(b.y-a.y)/2*scale for a,b in zip(upper,lower)]
                # PyMuPDF returns binary32 point coordinates. Admit a 0.001-pt margin.
                horizontal=[t for t,v in enumerate(upper) if bottom.x0-.001<=v.x<=bottom.x1+.001]
                result[(ds,j)] = (means,sem,horizontal)
    return result

def metrics(source, data, ds, j):
    means,sem,ix=source[(ds,j)]
    columns=zip(*data.values(),strict=True)
    avg=[]
    error=[]
    for col in columns:
        mu=statistics.fmean(col)
        avg.append(mu)
        error.append(math.sqrt(statistics.fmean((v-mu)**2 for v in col)/400))
    meanerr=max(abs(a-b) for a,b in zip(means,avg))
    semerr=max(abs(a-b) for a,b in zip(sem,error))
    assert len(means)==len(avg)==500 and meanerr<5e-6 and semerr<5e-6
    return dict(max_abs_mean_error_pp=meanerr,max_abs_sem_error_pp=semerr,
                first_horizontal_1based=min(ix)+1,last_horizontal_1based=max(ix)+1,
                steps=len(means),avg200=avg[199],avg500=avg[499])

def joint_matches(data,labels):
    calendar=collections.Counter(tuple(labels[ds][arch] for ds in DATASETS)
                                 for arch in labels[DATASETS[0]])
    hits=collections.Counter(calendar[tuple(data[ds][i][0] for ds in DATASETS)] for i in range(9000,9400))
    return dict(hits)

def tally(data,ds,valid,test):
    ts=set(test[ds].values())
    vs=set(valid[ds].values())
    all_values=list(itertools.chain.from_iterable(data.values()))
    assert all(all(a<=b for a,b in zip(r,r[1:])) for r in data.values())
    vmax=max(vs)
    return dict(n=len(data),positions=len(all_values),
                match_any_test=sum(v in ts for v in all_values),
                outside_valid=sum(v not in vs for v in all_values),
                runs_outside_valid=sum(any(v not in vs for v in r) for r in data.values()),
                runs_outside_valid_200=sum(any(v not in vs for v in r[:200]) for r in data.values()),
                runs_above_valid_max=sum(any(v>vmax for v in r) for r in data.values()))

def main():
    OUT.mkdir(exist_ok=True)
    valid,test=read_labels()
    fig5=read_bands('Zero.pdf',10,[
        ('cifar100',(28,64),70,73),('ImageNet16-120',(152,188),44,47)])
    fig18=read_bands('ZeroSupp.pdf',40,[
        ('cifar10',(22,36),90,91.4),('cifar100',(67,79),70,73),('ImageNet16-120',(107,119),44,47)])
    output={}
    init=None
    for j,(name,digest) in enumerate(FILES):
        data=read_inert(name,digest)
        result=dict(first_joint_test=joint_matches(data,test),first_joint_valid=joint_matches(data,valid))
        first={ds:{i:v[:10] for i,v in rows.items()} for ds,rows in data.items()}
        if init is None:
            init=first
        result['same_first_ten_as_adj']=init==first
        for ds,rows in data.items():
            r=tally(rows,ds,valid,test)
            r['fig18']=metrics(fig18,rows,ds,j)
            if ds!='cifar10':
                r['fig5']=metrics(fig5,rows,ds,j)
            result[ds]=r
        print(name,result,flush=True)
        output[name]=result
        del data
    (OUT/'search.json').write_text(json.dumps(output,indent=2),encoding='utf8')
if __name__=='__main__':
    main()
