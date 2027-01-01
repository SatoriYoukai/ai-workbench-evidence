/*
  Integer checks of free endpoint bounds for the MountainCar switch lemma.
  Reference model and old single-start verifier: heuristic-learning-studies v1.0,
  selected/clock/certify.py. Compile with C11 and signed __int128 support.
  Ranges below are inclusive. Margin failures never count as proofs.
*/
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <assert.h>
#include <string.h>
#ifdef NDEBUG
#error Assertions must be enabled
#endif
typedef long long I;
typedef __int128 Z;
#define S 1000000000000000LL
#define F (S/1000)
#define Q (400*S)
#define E (S/10000000000LL)
#define G 4096
#define UNIT (S/G)
typedef struct { I c,s; } Pair;
static Pair table[7*G+1];
static I steps=0,leaves=0;
static inline I mag(I x) { return x<0 ? -x:x; }
static inline I up(Z a,Z b) { assert(a>=0&&b>0);return (I)((a+b-1)/b); }
static void prepare(void){
    I err=0,total=1;
    for(int j=1;j<=48;j++){err=up(7*err,j)+1;total+=err;}
    assert(total<2048);
    for(int k=0;k<=7*G;k++){
        I z=k*UNIT,t=S,c=S,s=0;
        for(I j=1;j<=48;j++){
            t=(I)(((Z)t*z)/(S*j));
            I v=(j&2)?-t:t;
            if(j&1)s+=v;else c+=v;
        }
        table[k]=(Pair){c,s};
    }
}
static inline Pair trig(I z){
    I a=mag(z),j=a/UNIT,q=a-j*UNIT;
    assert(j<=7*G);
    Pair u=table[j];
    I cs=S-(I)((Z)q*q/(2*S));
    I sn=q-(I)((Z)q*q*q/((Z)6*S*S));
    I c=(I)(((Z)u.c*cs-(Z)u.s*sn)/S);
    I s=(I)(((Z)u.s*cs+(Z)u.c*sn)/S);
    return (Pair){c,z<0?-s:s};
}
typedef struct { I mid[4],rad[4]; } Box;
typedef struct {
    int n, times[3], T, speed, sign, first;
    I threshold,worst;
    int worst_t, maxdepth, unresolved;
    I budget;
} Goal;
static int bound(Goal *g,Box a,int depth){
    I x=a.mid[0],v=0,bx[4]={a.rad[0],0,0,0},bv[4]={0},r=0;
    if(x==-1200*F)r=10*E;
    int next=0,split=0,success=1,wt=0;
    I worst=-8*S;
    if(steps>g->budget){g->unresolved=1;return 0;}
    for(int t=0;t<g->T;t++){
        int j=0;
        I force=g->sign*(((g->n-next)&1)?-F:F);
        if(next<g->n&&t==g->times[next]){
            j=++next;
            force=a.mid[j];
        }
        I w=r;
        for(int h=0;h<=g->n;h++) w+=mag(bx[h]);
        if(w>S || mag(x)*3>7*S){success=0;break;}
        steps++;
        Pair p=trig(3*x);
        I l=3*p.s,d=mag(l)+mag(Q/10+10*l);
        assert(5*d<=Q);
        r+=up((Z)21*d*r,(Z)40*Q)+11*(up((Z)9*w*w,800*S)+64+E)+E;
        v+=force-p.c/400;
        x+=v;
        for(int h=0;h<=g->n;h++){
            bv[h]+=(I)((Z)l*bx[h]/Q)+((h==j&&j>0)?a.rad[j]:0);
            bx[h]+=bv[h];
        }
        if(t+1>=g->first){
            I z=g->sign*(g->speed?v:x)+(g->speed?up(r,10):r);
            for(int h=0;h<=g->n;h++) z+=mag(g->speed?bv[h]:bx[h]);
            if(z>=g->threshold){success=0;break;}
            if(z>worst){worst=z;wt=t+1;}
        }
    }
    if(success){
        assert(wt>=g->first);
        if(worst>g->worst){g->worst=worst;g->worst_t=wt;}
        if(depth>g->maxdepth)g->maxdepth=depth;
        leaves++;
        return 1;
    }
    I best=-1;
    for(int h=0;h<=g->n;h++){
        I weight=a.rad[h]*(h?12:1);
        if(weight>best){best=weight;split=h;}
    }
    if(depth>=66||best<=0||a.rad[split]<=1){
        g->unresolved=1;
        fprintf(stderr,"unresolved start %lld radius %lld n %d times %d %d %d mid %lld %lld %lld\n",a.mid[0],a.rad[0],g->n,g->times[0],g->times[1],g->times[2],a.mid[1],a.mid[2],a.mid[3]);
        return 0;
    }
    I delta=a.rad[split]/2;
    a.rad[split]-=delta;
    a.mid[split]-=delta;
    if(!bound(g,a,depth+1))return 0;
    a.mid[split]+=2*delta;
    return bound(g,a,depth+1);
}
static int check(I lo,I hi,int T,int speed,int sign,I threshold,I budget){
    int L=speed?18:36,count=0;
    Goal g={.T=T,.speed=speed,.sign=sign,.threshold=threshold,.worst=-8*S,.budget=budget};
    Box b={{(lo+hi)/2,0,0,0},{(hi-lo+1)/2,F,F,F}};
    assert(lo<=hi && b.mid[0]-b.rad[0]<=lo && hi<=b.mid[0]+b.rad[0]);
    I pre=steps,leaves0=leaves;
    g.n=0;g.first=1;
    count++;if(!bound(&g,b,0))goto done;
    for(int i=0;i<T-L;i++){
        g.n=1;g.times[0]=i;g.first=i+1+L;
        count++;if(!bound(&g,b,0))goto done;
        for(int j=i+36;j<T-L;j++){
            g.n=2;g.times[1]=j;g.first=j+1+L;
            count++;if(!bound(&g,b,0))goto done;
            for(int k=j+36;k<T-L;k++){
                g.n=3;g.times[2]=k;g.first=k+1+L;
                count++;if(!bound(&g,b,0))goto done;
            }
        }
    }
done:
    printf("%lld,%lld,%d,%c,%d,%lld,%lld,%d,%d,%lld,%d,%lld,%s\n",lo,hi,T,speed?'v':'x',sign,threshold,g.worst,g.worst_t,count,leaves-leaves0,g.maxdepth,steps-pre,g.unresolved?"OPEN":"OK");
    fflush(stdout);
    return !g.unresolved;
}
static int band(I lo,I hi,int T){
    assert(-600*F<=lo && lo<=hi && hi<=-400*F && 37<=T && T<=103);
    steps=leaves=0;
    I budget=5000000;
    int ok=check(lo,hi,T,0,1,500*F,budget);
    ok=check(lo,hi,T,1,1,70*F,budget)&&ok;
    ok=check(lo,hi,T,1,-1,70*F,budget)&&ok;
    ok=check(lo,hi,T-36,0,-1,1200*F,budget)&&ok;
    return ok;
}
static int after_wall(void){
    steps=leaves=0;
    I wall=-1200*F, budget=5000000;
    int ok=check(wall,wall,35,0,1,500*F,budget);
    ok=check(wall,wall,35,1,1,70*F,budget)&&ok;
    return check(wall,wall,35,1,-1,-E,budget)&&ok;
}
int main(int argc,char **argv){
    assert(S%G==0);
    prepare();
    if(argc==4)return !(band(atoll(argv[1]),atoll(argv[2]),atoi(argv[3])) && after_wall());
    if(argc!=2){fprintf(stderr,"usage: extreme bands.txt or extreme LO HI T (integer units of 1e-15)\n");return 2;}
    FILE *in=fopen(argv[1],"r");
    assert(in);
    I lo=-600*F,hi;
    int T=103,ok=1;
    while(fscanf(in,"%lld",&hi)==1){
        if(!band(lo,hi,T))ok=0;
        lo=hi;
        T--;
    }
    assert(feof(in)&&lo==-400*F&&T==81);
    fclose(in);
    return !(ok&&after_wall());
}
