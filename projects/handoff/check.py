"""Recompute the handoff study from public decisions. CPython 3.10+, standard library, offline.
Optionally use --evidence PATH (search.csv and held_out.csv from the split detector).
No model calls, downloads, account identifiers or prompts outside this directory.
"""
from pathlib import Path
from collections import Counter,defaultdict
from fractions import Fraction as Q
from statistics import mean,median
import csv,json,hashlib,re,argparse,random,math,sys,itertools
HERE=Path(__file__).resolve().parent
REG=HERE/'registration'
R=HERE/'results'
sys.path.insert(0,str(HERE))
import ridge
def get(p):return json.loads(p.read_bytes())
def digest(b):return hashlib.sha256(b).hexdigest()
def sha(s):return digest(s.encode('utf8'))
def csvdata(p):
    with p.open(encoding='utf8',newline='') as f:return list(csv.DictReader(f))
def rows(f):return csvdata(R/(f+'.csv'))
def eq(x,y):assert abs(float(x)-float(y))<1e-9,(x,y)

def deck():
    names={'C':'nor_conv_3x3','B':'nor_conv_1x1','P':'avg_pool_3x3'}
    cluster=defaultdict(list)
    for ops in itertools.product('BCPS',repeat=6):
        code=''.join(ops)
        if 'C' not in code:continue
        n=['0']
        for sub in [code[0],code[1:3],code[3:6]]:
            n.append('+'.join(sorted(a if o=='S' else '('+a+')@'+names[o] for a,o in zip(n,sub))))
        cluster[n[-1]].append(code)
    assert len(cluster)==2635 and sum(map(len,cluster.values()))==3367
    bins=defaultdict(list)
    for group in cluster.values():
        cell=min(group,key=lambda c:sha('rep1|'+c))
        bins[cell.count('C'),cell.count('B')].append(cell)
    b=[]
    for group in bins.values():
        group.sort(key=lambda c:sha('order1|'+c))
        for j in range(0,len(group)-39,40):b.append(group[j:j+40])
    b.sort(key=lambda t:sha('deck1|'+sha('pool1|'+'|'.join(t))))
    assert len(b)==58 and len(set(itertools.chain(*b)))==2320
    return b[4:]

def stats(values,ref):
    n=len(values)
    rng=random.Random(20270101)
    draws=sorted(sum(values[int(rng.random()*n)] for _ in values) for i in range(20000))
    a=sum(x>0 for x in values)
    b=sum(x<0 for x in values)
    p=min(Q(1),Q(2*sum(math.comb(a+b,j) for j in range(min(a,b)+1)),2**(a+b)))
    actual=dict(n=n,positive=a,negative=b,ties=n-a-b,mean=mean(values)/900,median=median(values)/900,
                lo_boot=draws[499]/(900*n),hi_boot=draws[19499]/(900*n),p_sign=float(p))
    for k,v in actual.items():eq(v,ref[k])
    return actual

def check_inputs():
    for line in (HERE/'SHA256SUMS.txt').read_text(encoding='utf8').splitlines():
        d,key=line.split('  ',1)
        f=(HERE/key).resolve()
        assert f.is_relative_to(HERE) and digest(f.read_bytes())==d,key
    assert digest((REG/'registration.json').read_bytes())=='8851b689c2447bc8b417e3f9e1381e78899602aaaea8e41192c62dd2d4476fd8'
    assert digest((REG/'scoring-hashes.json').read_bytes())=='394802c0b96de4fc4e19b505abd194df97b866233f4e409d095f16a2684bf354'
    assert digest((REG/'ridge-manifest.json').read_bytes())=='ec339f439f005f6ca834b19cf118cb510a58fc4b96bccd8f78115d999126d9a8'
    registration=get(REG/'registration.json')
    assert digest((REG/'protocol.txt').read_bytes())==registration['sha']['field/方案.md']
    assert digest((REG/'decision-rules.txt').read_bytes())==get(REG/'scoring-hashes.json')['sha']['field/评分细则补记.md']
    rh=get(REG/'ridge-manifest.json')['sha']
    assert digest((REG/'ridge-note.txt').read_bytes())==rh['field/岭回归补充.md']
    assert digest((HERE/'ridge.py').read_bytes())==rh['ridge.py']
    qs=get(HERE/'requests.json')
    ans=get(HERE/'answers.json')
    pk=deck()
    assert list(qs)==list(ans)==registration['ordered_groups']==[f'G{i:02d}' for i in range(1,19)]
    q1={g:p['O'][0] for g,p in qs.items()}
    naive=ridge.batch(q1)
    # Windows text-mode line endings were used only for the archived one-shot prompt bundle.
    assert sha(json.dumps(q1,indent=2).replace('\n','\r\n'))==rh['field/ridge/prompts.json']
    assert sha(json.dumps(naive,indent=1))==rh['field/ridge/proposals.json']
    for i,(g,p) in enumerate(qs.items()):
        assert [sha(q) for q in p['S']]==registration['first_s'][g]
        assert sha(p['O'][0])==registration['one_shot'][g]
        a,b=p['S']
        if 'T' in p:
            d=ans[g]['initial']
            assert p['T']==['You are continuing this task in a fresh session. The earlier exchange follows.\nFIRST REQUEST\n'+a+'\nEARLIER ANSWER\n'+d+'\nCURRENT REQUEST\n'+b]
        assert ('T' in p)==('initial' in ans[g])==('S' in ans[g])
        if 'initial' in ans[g]:
            lines=ans[g]['initial'].splitlines()
            assert len(lines)==6 and lines[0]=='DRAFT' and lines[-1]=='ENDDRAFT'
            assert re.fullmatch(r'PLAN [\x20-\x7e]{1,160}',lines[-2])
            assert [line[:2] for line in lines[1:4]]==['A ','B ','C ']
            ans[g]['I']=[line.split()[1:] for line in lines[1:4]]
        for j,c in enumerate('ABC'):
            pool=pk[3*i+j]
            text='Pilot cells (first three evaluations): '+' '.join(pool[:3])+'\nChoices for the next three: '+' '.join(pool[3:])+'\n'
            assert text in a and text in p['O'][0]
            for policy in 'ISTO':
                if policy in ans[g]:
                    t=ans[g][policy][j]
                    assert len(t)==len(set(t))==3 and set(t)<=set(pool[3:])
        ans[g]['ridge']=[naive[g][c]['selected'] for c in 'ABC']
    return qs,ans,pk

def receipt_check(qs,ans,decision):
    usage=get(HERE/'usage.json')
    calls=defaultdict(list)
    sent=missing=tokens=0
    for x in usage:
        g,r=x['group'],x['role']
        p=calls[g,r]
        assert len(p)==x['attempt']<4 and all(t['status']=='not_sent' for t in p)
        p.append(x)
        if x['status']=='not_sent':assert not x['turns']
        else:assert x['turns']
        if x['turns']:sent+=1
        assert (x['status']=='ok')==x['eligible']
        timeout=600 if r=='O' else 1200 if r=='S' else max(10,1200-math.ceil(calls[g,'S'][-1]['turns'][0]['api_ms']/1000))
        assert x['timeout_s']==timeout
        if x['eligible']:
            assert x['markers'] and x['tools']==0 and x['selection_verified']
            if r!='O':assert x['draft_echo']
            assert len(x['turns'])==len(qs[g][r]) and all(t['written'] and t['end_turn'] for t in x['turns'])
            if r=='S':assert x['turns'][0]['first_answer_sha256']==sha(ans[g]['initial'])
        for j,t in enumerate(x['turns']):
            if t['prompt_sha256']:assert t['prompt_sha256']==sha(qs[g][r][j])
            u=t['usage']['totalTokens']
            if u:tokens+=u
            else:missing+=1
    strict=[];cost=Counter();regular=[];per_path={(s['group'],s['role']):s for s in rows('paths')}
    for g in qs:
        valid={}
        for r in 'STO':
            assert bool(calls[g,r])==(r in qs[g])
            valid[r]=bool(calls[g,r] and calls[g,r][-1]['eligible'])
            assert valid[r]==(r in ans[g])
            if not valid[r]:continue
            turns=calls[g,r][-1]['turns'].copy()
            if r=='T':turns.insert(0,calls[g,'S'][-1]['turns'][0])
            for name in ['inputTokens','outputTokens','totalTokens']:
                assert sum(t['usage'][name] for t in turns)==int(per_path[g,r][name])
        if valid['S'] and valid['T']:
            strict.append(g)
            if all(calls[g,r][-1]['inner_code']==0 for r in 'ST'):regular.append(g)
            for r in 'ST':cost[r]+=int(per_path[g,r]['totalTokens'])
    for k,v in dict(physical_attempts=len(usage),sent_attempts=sent,sent_missing_turn_reports=missing,
            known_physical_total_tokens=tokens,S_total=cost['S'],T_total=cost['T'],strict_pairs=len(strict)).items():
        assert v==decision['cost'][k],(k,v)
    eq(cost['T']/cost['S'],decision['cost']['ratio'])
    return strict,regular,cost

def source(path):
    assert digest((path/'search.csv').read_bytes())=='be9f3b8e2c44d7ef59ffe8b648c568b4fe5bfe608447046ca49fe271ed050161'
    assert digest((path/'held_out.csv').read_bytes())=='7e1ca1ce81a9f340bf3d5b4d3bbedb915a9e794c3b8cb9c0cd12587601cb3d38'
    v={(x['dataset'],x['arch']):x for x in csvdata(path/'search.csv')}
    t={(x['dataset'],x['arch']):x for x in csvdata(path/'held_out.csv')}
    assert v.keys()==t.keys() and len(v)==46875
    return v,t

def distribution(cells,val,pilot):
    weights=defaultdict(Q)
    m=0
    for v,n in sorted(Counter(val[c] for c in cells).items()):
        # Uniform ordered triples. Given the best validation tie, symmetry assigns equal rank to each tied cell.
        w=Q(math.comb(m+n,3)-math.comb(m,3),math.comb(len(cells),3))
        m+=n
        if v<=val[pilot]:weights[pilot]+=w
        else:
            for c in cells:
                if val[c]==v:weights[c]+=w/n
    assert sum(weights.values())==1
    return {c:w for c,w in weights.items() if w>0}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence',type=Path)
    opt=parser.parse_args()
    if not __debug__:raise RuntimeError('Do not disable assertions.')
    qs,ans,pk=check_inputs()
    decision=get(R/'decision.json')
    strict,regular,cost=receipt_check(qs,ans,decision)
    v,t=source(opt.evidence) if opt.evidence else (None,None)
    obs={(a['task'],a['role']):a for a in rows('tasks')}
    naive={a['task']:a for a in rows('ridge_tasks')}
    assert len(obs)==540 and len(naive)==54
    units={};bounds=[0,0]
    paired={(a['group'],a['ds']):a for a in rows('paired')}
    for i,g in enumerate(qs):
        d=0
        for j,ds in enumerate(['cifar10','cifar100','ImageNet16-120']):
            letter='ABC'[j];k=letter+g[1:]
            pool=pk[3*i+j];pilots=pool[:3];others=pool[3:]
            if v:
                valid={c:int(v[ds,c]['val_hits']) for c in pool}
                test={c:int(t[ds,c]['test_hits']) for c in pool}
                nv,={int(v[ds,c]['val_n']) for c in pool}
                nt,={int(t[ds,c]['test_n']) for c in pool}
                pilot=max(pilots,key=valid.get)
                line=letter+' '+' '.join(f'{c}={100*valid[c]/nv:.6f}' for c in pilots)
                assert line in qs[g]['S'][1].splitlines() and line in qs[g]['O'][0].splitlines()
                w=distribution(others,valid,pilot)
                rec=obs[k,'random']
                eq(sum(p*test[c] for c,p in w.items()),rec['test_hits'])
                eq(sum(p*valid[c] for c,p in w.items()),rec['val_hits'])
                eq(w.get(pilot,0),rec['keep'])
            for r in ('base','I','S','T','O','nwot','synflow','jacov','zen','ridge'):
                a=naive[k] if r=='ridge' else obs[k,r]
                assert a['dataset']==ds and a['group']==g
                if r in ('I','S','T','O','ridge'):
                    picks=ans[g].get(r,[[],[],[]])[j]
                elif r=='base':picks=[]
                elif v:picks=sorted(others,key=lambda c:-float(v[ds,c][r]))[:3]
                else:picks=a['extra'].split()
                assert picks==a['selected' if r=='ridge' else 'extra'].split()
                assert a['winner'] in pilots+picks and (set(picks)<=set(others))
                if v:
                    winner=max(pilots+picks,key=valid.get)
                    assert winner==a['winner']
                    eq(100*Q(test[winner],nt),a['test_pp']);eq(100*Q(valid[winner],nv),a['val_pp'])
                    if r!='ridge':
                        assert int(a['test_hits'])==test[winner] and int(a['val_hits'])==valid[winner]
                        possible=[test[c] for c in w] if r in 'ISTO' and not picks else [test[winner]]
                        eq(100*Q(min(possible),nt),a['possible_min_pp']);eq(100*Q(max(possible),nt),a['possible_max_pp'])
            s=obs[k,'S'];u=obs[k,'T']
            assert s['n_test']==u['n_test']
            du=(int(u['test_hits'])-int(s['test_hits']))*(30000//int(s['n_test']))
            d+=du
            assert du==int(paired[g,ds]['T_minus_S_units'])
            bounds[0]+=float(u['possible_min_pp'])-float(s['possible_max_pp'])
            bounds[1]+=float(u['possible_max_pp'])-float(s['possible_min_pp'])
        units[g]=d
    assert units==decision['groups']
    summ=get(R/'summary.json')
    for j,k in enumerate(('lower','upper')):eq(bounds[j]/54,summ['full'][k])
    complete=stats(list(units.values()),decision['full'])
    stats([units[g] for g in strict],decision['strict'])
    if regular:stats([units[g] for g in regular],summ['full']['regular'])
    ranges=[list(qs)[:9],list(qs)[9:]]
    counts=[len(set(keys)&set(strict)) for keys in ranges]
    assert counts==decision['valid_counts']
    half=[stats([units[g] for g in keys],decision['halves'][i]) for i,keys in enumerate(ranges)]
    conditions=dict(enough_pairs=min(counts)>=7,both_effects=all(h['mean']>=0.1 for h in half),
             interval=complete['lo_boot']>0,sign=complete['p_sign']<.05,cost=cost['T']*5<=cost['S']*6)
    assert conditions==decision['criteria'] and all(conditions.values())==decision['recommend']
    print('Input deck, visible draft, eligibility, cost and paired results verified.',counts,complete)
    if v:print('Recomputed 540 deterministic winners and 54 random-policy expectations from 46,875 rows.')
    else:print('Use --evidence for raw label, proxy and winner verification.')
if __name__=='__main__':main()
