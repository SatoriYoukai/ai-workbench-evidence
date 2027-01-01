"""Integer certificate for the appendix to Rigidity. Python 3.10+."""
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
import json, sys

HERE=Path(__file__).resolve().parent
DEFAULT=HERE.parent/'Sphere52/stress.json'
T=10**14
def require(ok,message):
    if not ok: raise ArithmeticError(message)

def verify(path):
    raw=path.read_bytes()
    require(sha256(raw).hexdigest()=='d5ae54c3da626c72ce67b74aa3544366fb965db887c6b89edc49521094e70b4a','stress input')
    data=json.loads(raw)
    ell=data['normal']
    require(len(ell)==52 and all(type(e) is int for e in ell),'normal')
    mat=[[0]*52 for _ in range(52)]
    for i,j,t in data['weights']:
        require(all(type(x) is int for x in (i,j,t)) and 0<=j<i<52 and 0<t and not mat[i][j],'weights')
        mat[i][j]=mat[j][i]=t
    require(len(data['weights'])==1060,'edge count')
    for i,x in enumerate(ell): mat[i][i]=1599*T//100-x
    # Fraction-free elimination. The kth pivot is the order-(k+1) leading minor.
    previous=1
    for k in range(52):
        pivot=mat[k][k]
        require(pivot>0,'nonpositive minor')
        for i in range(k+1,52):
            for j in range(k+1,52):
                mat[i][j],rem=divmod(pivot*mat[i][j]-mat[i][k]*mat[k][j],previous)
                require(rem==0,'nonexact division')
        previous=pivot
    print('Stress SHA-256',sha256(raw).hexdigest())
    print('All 52 leading minors of 10^14(15.99 I - diag(ell) + W) are positive.')
    print('Integer determinant digits:',len(str(previous)))
    require(F('15.99')+F('0.0000006')<16,'transferred stress')
    require(F('.28')**2<F('.079') and 27**2>718 and 718+F('.28')*27<726,'weight')
    require(F('1.08')**2>F('2.33')/2,'quadratic error')
    for r,scale,coef in ((4000,F('.00181'),F('5e-6')),(3300,F('.0022'),F('1e-6'))):
        require(52*(F(1,r)+F('2e-12'))**2<scale**2,'row to Frobenius')
        for s,h in ((F(4,3),F('.029')),(F(8),F('.0679'))):
            sq=h**2+F('2.5')*scale**2
            if s==F(4,3): require(sq<F('.00089'),'flat part')
            require(sq<F('.00015')+F('.00056')*s,'endpoint norm')
            lower=(F('.28')*(h-F('1.08')*scale)-scale*s)/726
            require(lower>coef,'linear slope')
            print('row radius',1,'/',r,'F cap',scale,'stress coefficient',s,'slope lower bound',lower,'~',float(lower))
    print('All scalar inequalities verified, conditional on the manuscript transfer lemma.')
if __name__=='__main__':
    verify(Path(sys.argv[1]) if len(sys.argv)==2 else DEFAULT)

