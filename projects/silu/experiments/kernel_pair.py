"""High-precision finite diagnostic for the two-layer kernel matching note.

The eleven types are groups of identical rows. No array or loop scales
with the represented width. This script tests initialization only.
"""
from mpmath import mp
import json


def run(precision):
    mp.dps=precision
    F=mp.mpf
    sig=lambda x: 1/(1+mp.exp(-x))
    phi=lambda x:x*sig(x)
    dphi=lambda x:sig(x)*(1+x*sig(-x))
    ddphi=lambda x:sig(x)*sig(-x)*(2+x*(1-2*sig(x)))
    s=mp.findroot(lambda t: 1+t+mp.exp(t), -1)
    mu=-phi(s)
    xi=mp.findroot(lambda x:phi(x)-mu, F('.45'))
    c=F('0.5')
    V=1+5/c
    Z=[V,V,4*V-F('1.5')]
    P=[F('.5'),3*V-1,3*V-1]
    U=F(3)
    # An extremely narrow rectangle, chosen for the asymptotic proof.
    v0=xi-F('0.000006')
    delta=F('0.000005')
    l=(1-c*c)*min(-phi(s-F('.1')),-phi(s+F('.1')))/2
    Bstar=F(1)/512
    assert 24*Bstar<F('.05') and xi-v0<l*Bstar/16 and delta<l*Bstar/32
    scale=F('0.0000003')
    grid=[(0,j) for j in (-3,-2,-1,1,2,3)]+[(j,-3) for j in (1,-1,3)]+[(j,-2) for j in (1,-1)]
    types=[(s+i*scale,v0+j*scale) for i,j in grid]
    a=F('1e-35')
    copies=10**120
    k=11*copies
    beta=a*mp.sqrt(k)
    T=F('1e10')
    def moment(u,v,b):
        p,d=phi(v),dphi(v)
        return mp.matrix([v,u*v,v*v,b*p,p*p,phi(u)*p,b*b*d*d,b*b*dphi(u)*d,
                          b*dphi(u)*v,b*u*d,b*v*d])
    def derivative(u,v):
        p,d,e=phi(v),dphi(v),ddphi(v)
        return [1,u,2*v,d,2*p*d,phi(u)*d,2*d*e,dphi(u)*e,dphi(u),u*e,d+v*e]
    def jac(h):
        return mp.matrix([derivative(u,v+h[j]) for j,(u,v) in enumerate(types)]).T
    goal=sum((moment(U,v,-beta)-moment(U,w,-beta) for v,w in zip(Z,P)),mp.matrix(11,1))/copies
    def residual(h):
        return sum((moment(u,v+h[j],1)-moment(u,v,1) for j,(u,v) in enumerate(types)),mp.matrix(11,1))-goal
    h=mp.matrix(11,1)
    initJ=jac(h)
    condition=mp.cond(initJ)
    for _ in range(8):
        h-=mp.lu_solve(jac(h),residual(h))
    assert max(abs(t) for t in h)<F('1e-8')
    assert max(abs(t) for t in residual(h))<F('1e-160')
    def rows(triple,offset):
        root=mp.sqrt(1-c*c)
        data=[(copies,u,v+offset[j],T) for j,(u,v) in enumerate(types)]
        for _,u,v,b in data:
            assert abs(u-s)<delta/4 and abs(v-v0)<delta/4 and u<0<v
            assert F('.99')*mu*mp.sqrt(1+3*a*a)<phi(v)<-phi(u)<=mu
        data+=[(1,U,v,-beta*T) for v in triple]
        return [(n,u,(v-c*u)/root,b) for n,u,v,b in data]

    # Recompute directly from the physical weights in R^2. Multiplicities
    # count parameters in independent rows. A group is not a shared weight.
    inputs=((F(1),F(0)),(c,mp.sqrt(1-c*c)))
    def observe(net):
        obs={}
        def dot(x,y):
            return x[0]*y[0]+x[1]*y[1]
        def add(key,value):
            obs[key]=obs.get(key,0)+value
        for n,x,y,b in net:
            w=(x,y)
            add('first_xx',n*x*x)
            add('first_xy',n*x*y)
            add('first_yy',n*y*y)
            add('readout_sq',n*b*b)
            z=[dot(w,X) for X in inputs]
            assert z[0]!=0 and z[1]>0
            for name,f,df in [('silu',phi,dphi),('relu',lambda x:max(x,0),lambda x:int(x>0))]:
                for i,X in enumerate(inputs):
                    add(f'{name}_out{i}',-n*b*f(z[i]))
                    for coord in range(2):
                        add(f'{name}_dx{i}{coord}',-n*b*df(z[i])*w[coord])
                    for j,Y in enumerate(inputs):
                        add(f'{name}_kernel2_{i}{j}',n*f(z[i])*f(z[j]))
                        add(f'{name}_kernel1_{i}{j}',n*b*b*df(z[i])*df(z[j])*dot(X,Y))
        return obs
    left=observe(rows(Z,mp.matrix(11,1)))
    right=observe(rows(P,h))
    err={key:abs(x-right[key])/max(1,abs(x)) for key,x in left.items()}
    assert max(err.values())<F('1e-150')
    r=mp.sqrt(left['first_xx']+left['first_yy']+left['readout_sq'])
    H=min(left['silu_out0'],-left['silu_out1'])
    H0=min(left['relu_out0'],-left['relu_out1'])
    assert H0>0 and H>0
    assert F('.99')<H/(r*mu*mp.sqrt(k+2))<(H+mp.log(4))/(r*mu*mp.sqrt(k+2))<1
    fmt=lambda x:mp.nstr(x,13)
    return dict(precision=precision,ordinary_groups=11,copies=str(copies),special=3,
                jacobian_1norm_condition=fmt(condition),
                step_max=fmt(max(abs(t) for t in h)),
                shifts=[mp.nstr(t,45) for t in h],
                moment_max=fmt(max(abs(x) for x in residual(h))),
                statistics=len(left),max_scaled_discrepancy=fmt(max(err.values())),
                H0_over_r=fmt(H0/r),H_over_r_threshold=fmt(H/(r*mu*mp.sqrt(k+2))))

if __name__=='__main__':
    out=[run(p) for p in (210,245)]
    assert out[0]['shifts']==out[1]['shifts']
    print(json.dumps(out,indent=2))
