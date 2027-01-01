"""Check the mathematical MountainCar rule from EnvPool, not a binary build.
Rule source: https://github.com/sail-sg/envpool/blob/44ad079b35ae0ea22a14ffb324f6632bf35c1033/envpool/classic_control/heuristic.py#L36-L58
No EnvPool import or simulator is used. The exact law is also covered.
"""
from continuous import S,F,LEFT,RIGHT,GOAL,OBS,init,xb,advance,velocity_min,cover,check_trig,up
import sys,json
MARGIN=S//10**6
def curve(l,h,base,m,n,pad=MARGIN):
    y1,y2=sorted((m+n*l,m+n*h))
    products=(l*y1,l*y2,h*y1,h*y2)
    return base+min(products)//S-pad,base+up(max(products),S)+pad

def choices(s,j,observation=OBS,pad=MARGIN):
    a,b=xb(s)
    a-=observation
    b+=observation
    v,w=velocity_min(s),2*s[1]-velocity_min(s)
    if j>0:
        v-=observation
        w+=observation
    possible=set()
    if v<0:
        l,h=curve(v,min(w,0),-849*F,8220*F,178,pad)
        if b>l:possible.add(-1)
        if a<=h:possible.add(1)
    if w>=0:
        L,H=curve(max(v,0),max(0,w),-474*F,6490*F,-133,pad)
        if a<0 and max(v,0)<22*F and b>=L: possible.add(-1)
        if b>=0 or w>=22*F or a<H: possible.add(1)
    assert possible
    return sorted(possible)

def bounds(l,h,width=None,nominal=False):
    if h-l>2*F:return
    paths=[init(l,h)]
    first=105
    for j in range(104):
        new=[]
        for s in paths:
            for u in (choices(s,j,0,0) if nominal else choices(s,j)):
                s2=advance(s,u,0) if nominal else advance(s,u)
                if s2 is None:return
                a,b=xb(s2)
                if b>=GOAL:first=min(first,j+1)
                if a>=GOAL and velocity_min(s2)>=0:continue
                new.append(s2)
        if not new:
            if width and first<j+1 and h-l>width:return
            return first,j+1
        if len(new)>16:return
        paths=new

def run(bits=None,nominal=False):
    check_trig()
    width=(RIGHT-LEFT)//(1<<bits)+1 if bits else None
    rows=cover(LEFT,RIGHT,lambda l,h:bounds(l,h,width,nominal))
    print('boxes',len(rows),'minimum',min(a[2][0] for a in rows),'maximum',max(a[2][1] for a in rows))
    print('averages',[sum((b-a)*k[i] for a,b,k in rows)/(RIGHT-LEFT) for i in range(2)])
    return rows

if __name__=='__main__':
    proof=run(int(sys.argv[2]) if len(sys.argv)>2 else None,'--nominal' in sys.argv[3:])
    if len(sys.argv)>1:
        with open(sys.argv[1],'w',encoding='utf-8') as f:
            json.dump(proof,f,indent=1)
            f.write('\n')
