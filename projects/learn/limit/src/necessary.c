/*
  Prove that a real control suffix cannot rescue a wrong binary prefix.
  Reuses the integer enclosure, the switch proof and the coarse event
  exclusions in extreme.c. All units of position in output are 1e-15.
*/
#define main coarse_entry
#include "extreme.c"
#undef main
static int left_start,left_end,error_tick;
static int prefix_bound(Goal *g,Box a,int depth){
    I x=a.mid[0],v=0,bx[4]={a.rad[0],0,0,0},bv[4]={0},r=0;
    int next=0,split=0,success=1,wt=0;
    I worst=-8*S;
    if(steps>g->budget){g->unresolved=1;return 0;}
    for(int t=0;t<g->T;t++){
        int j=0;
        I force=g->sign*(((g->n-next)&1)?-F:F);
        if(t<=error_tick){
            force=left_start<=t && t<left_end ? -F:F;
            if(t==error_tick)force=-force;
        } else if(next<g->n&&t==g->times[next]){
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
    if(!prefix_bound(g,a,depth+1))return 0;
    a.mid[split]+=2*delta;
    return prefix_bound(g,a,depth+1);
}

/* Error at k means first deviation from C(a,b), tick k inclusive.
   Maximize the terminal free position over the remaining real suffix. */
static int stencil(I lo,I hi,int T,int a,int b,int tick){
    assert(-600*F<=lo && lo<hi && hi<=-400*F && 83<=T && T<=103);
    assert(0<=a&&a<b&&b<T&&0<=tick&&tick<T);
    left_start=a; left_end=b;
    Goal g={.T=T,.speed=0,.sign=1,.threshold=500*F,.worst=-8*S,.budget=5000000,.first=T};
    Box box={{(lo+hi)/2,0,0,0},{(hi-lo+1)/2,F,F,F}};
    assert(box.mid[0]-box.rad[0]<=lo && hi<=box.mid[0]+box.rad[0]);
    steps=leaves=0;
    int count=0;
    for(error_tick=0;error_tick<=tick;error_tick++){
        g.n=0;
        count++;if(!prefix_bound(&g,box,0))goto done;
        for(int i=error_tick+1;i<T-36;i++){
            g.n=1;g.times[0]=i;
            count++;if(!prefix_bound(&g,box,0))goto done;
            for(int j=i+36;j<T-36;j++){
                g.n=2;g.times[1]=j;
                count++;if(!prefix_bound(&g,box,0))goto done;
            }
        }
    }
done:
    printf("%d,%d,%d,%d,%lld,%lld,%d,%lld,%lld,%d,%lld,%s\n",
           T,a,b,tick,lo,hi,count,g.worst,leaves,g.maxdepth,steps,g.unresolved?"OPEN":"OK");
    fflush(stdout);
    return !g.unresolved;
}
int main(int argc,char **argv){
    assert(S%G==0);
    prepare();
    if(argc!=2){fprintf(stderr,"usage: necessary cases.txt\n");return 2;}
    FILE *in=fopen(argv[1],"r");
    assert(in);
    I lo,hi;
    int T,a,b,tick,count=0,ok=1;
    while(fscanf(in,"%d%d%d%d%lld%lld",&T,&a,&b,&tick,&lo,&hi)==6){
        if(!stencil(lo,hi,T,a,b,tick))ok=0;
        count++;
    }
    assert(feof(in)&&count==4);
    fclose(in);
    return !ok;
}
