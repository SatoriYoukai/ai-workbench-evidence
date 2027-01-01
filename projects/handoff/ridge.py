"""One-shot comparator. Reads only the prompts from stdin. Exact arithmetic. Python 3.10+."""
from fractions import Fraction as Q
import re,json,sys

def kernel(a,b):
    return Q(sum(x==y for x,y in zip(a,b)),6)
def solve(M,b):
    n=len(b)
    rows=[M[i]+[b[i]] for i in range(n)]
    for i in range(n):
        scale=rows[i][i]
        rows[i]=[v/scale for v in rows[i]]
        for j in range(n):
            if i==j:continue
            scale=rows[j][i]
            rows[j]=[x-scale*y for x,y in zip(rows[j],rows[i])]
    assert all(row[j]==(i==j) for i,row in enumerate(rows) for j in range(n))
    return [row[-1] for row in rows]

def propose(x):
    tasks=re.findall(r"(?m)^Task ([A-C]) ([^\n]+)\nPilot cells \(first three evaluations\): ([CBPS ]+)\nChoices for the next three: ([CBPS ]+)$",x)
    observations=re.findall(r"(?m)^([A-C]) ((?:[CBPS]{6}=\d+[.]\d{6} ){2}[CBPS]{6}=\d+[.]\d{6})$",x)
    assert len(tasks)==len(observations)==3
    out={}
    for (a,ds,p,c),(b,r) in zip(tasks,observations):
        assert a==b and a not in out
        pilot=p.split();choices=c.split()
        assert len(pilot)==3 and len(choices)==37 and len(set(pilot+choices))==40
        assert all(len(v)==6 for v in pilot+choices)
        line=[t.split('=') for t in r.split()];assert [k for k,y in line]==pilot
        y=[Q(value) for k,value in line]
        mean=sum(y)/3
        M=[[kernel(p,q)+(p==q) for q in pilot] for p in pilot]
        centered=[v-mean for v in y]
        w=solve(M,centered)
        assert all(sum(row[j]*w[j] for j in range(3))==centered[i] for i,row in enumerate(M))
        def fit(code):return mean+sum(w[j]*kernel(code,pilot[j]) for j in range(3))
        scores={c:fit(c) for c in choices}
        rank=sorted(choices,key=scores.get,reverse=True)
        out[a]=dict(selected=rank[:3],tied_cutoff=scores[rank[2]]==scores[rank[3]],
                    point_forecasts=[str(scores[c]) for c in choices])
    return out

def batch(prompts):return {k:propose(v) for k,v in prompts.items()}
if __name__=='__main__':
    json.dump(batch(json.load(sys.stdin)),sys.stdout,indent=2)
