/* Independent narrow SUMP firmware for the Reed 8 12 MHz instrument.
 * It accepts the stock ols driver's immediate or stage-0 parallel trigger.
 * An unsupported capture produces no data. Five 00 bytes reset the parser.
 */
typedef unsigned int u32;
typedef unsigned char u8;
#define IO(off) (*(volatile u32 *)(0x80000000u+(off)))
enum { UART=0, RX=4, TX=8, CLEAR=12, DIV=32, COUNT=36, PRE=40, MATCH=44,
       CAP=48, STATE=52, INDEX=56, BYTE=60 };
static const u8 ident[]={'1','S','L','O'};
static const u8 metadata[]={
    1,'R','e','e','d',' ','8',0, 0x40,8, 0x21,0,1,0,0,
    0x23,0,0x3d,9,0, 0x41,1,0
};
static void write_byte(u32 value){
    while (!(IO(UART)&2)) {}
    IO(TX)=value;
}
static void reply(const u8* bytes,u32 n){
    while(n--) write_byte(*bytes++);
}
struct config {
    u32 raw_divider, n, post, mask, value, stages, flags, bad;
};
static struct config cfg;
static void reset_config(void){
    IO(CAP)=2;
    cfg.raw_divider=0;
    cfg.n=cfg.post=cfg.mask=cfg.value=cfg.stages=cfg.flags=cfg.bad=0;
}
static void set(u32 op,u32 arg){
    switch(op){
    case 0x80:
        cfg.raw_divider=arg;
        break;
    case 0x81:
        cfg.n=((arg&65535u)+1)<<2;
        cfg.post=((arg>>16)+1)<<2;
        break;
    case 0x82: cfg.flags=arg;break;
    case 0xc0: cfg.mask=arg;break;
    case 0xc1: cfg.value=arg;break;
    case 0xc2: cfg.stages=arg;break;
    default: cfg.bad=1;
    }
}
/* SUMP timebase 100 MHz, local timebase 12 MHz. Exact D=(raw+1)*3/25.
 * Divide first and use a bounded number of shifts on RV32I.
 */
static u32 period(void){
    if(cfg.raw_divider>=546125u) return 0;
    u32 n=cfg.raw_divider+1u, bit=1u<<14, m=25u<<14, q=0;
    do {
        if(n>=m){ n-=m; q|=bit; }
        m>>=1;
        bit>>=1;
    } while(bit);
    return n ? 0 : q+q+q;
}
static void arm(void){
    if(cfg.bad || cfg.n==0 || cfg.n>65536 || cfg.post>cfg.n ||
       cfg.mask>255 || cfg.value>255 || cfg.stages!=0x08000000u ||
       (cfg.flags&~2u)!=0x38u)return;
    u32 d=period();
    if(!d)return;
    IO(DIV)=d-1;
    IO(COUNT)=cfg.n-1;
    IO(PRE)=cfg.n-cfg.post;
    IO(MATCH)=cfg.mask|(cfg.value<<8);
    IO(CAP)=1;
    while(!(IO(STATE)&4)){
        if(IO(UART)&5){ reset_config();return; }
    }
    for(u32 left=cfg.n;left;){
        IO(INDEX)=--left;
        if(IO(UART)&5){ reset_config();return; }
        write_byte(IO(BYTE));
    }
}
int main(void){
    u32 op=0, arg=0, pending=0;
    reset_config();
    IO(CLEAR)=1;
    for(;;){
        u32 state=IO(UART);
        if(state&4){
            pending=0;
            reset_config();
            cfg.bad=1;
            IO(CLEAR)=1;
            continue;
        }
        if(!(state&1)) continue;
        u32 b=IO(RX);
        if(pending) {
            arg=(arg>>8)|(b<<24);
            if(!--pending)set(op,arg);
            continue;
        }
        if(b&128u){ op=b;arg=0;pending=4; }
        else if(b==0) reset_config();
        else if(b==2) reply(ident,sizeof ident);
        else if(b==4) reply(metadata,sizeof metadata);
        else if(b==1) arm();
        else cfg.bad=1;
    }
}

