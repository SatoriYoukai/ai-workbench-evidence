"""Vector research brief. Run with ReportLab >=4. Standard Chinese fonts are embedded."""
from pathlib import Path
import csv,math,os,sys,json,collections,textwrap
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics as fm
from reportlab.pdfbase.ttfonts import TTFont
BASE=Path(__file__).resolve().parents[1];OUT=BASE/'results'
FONT=Path(os.environ.get('TIDE_FONTS','C:/Windows/Fonts'))
for key,file in [('zh','msyh.ttc'),('bold','msyhbd.ttc'),('reg','arial.ttf'),('heavy','arialbd.ttf'),('mono','consola.ttf')]:
    fm.registerFont(TTFont(key,str(FONT/file),subfontIndex=0))
def read(path):
    with path.open(encoding='utf8',newline='') as file:return list(csv.DictReader(file))
def rows(name):return read(OUT/name)
def z(v):return f'{v:,}'
W,H=A4;M=42;R=W-M;CW=R-M
navy='#103748';ink='#143546';muted='#46606D';gray='#627988';line='#CCDBDC'
teal='#00786D';amber='#B43F23';paper='#FFFFFF';mild='#EAF4F2';peach='#FFF0E8';ice='#F0F5F7'
def width(t,n=10,f='zh'):return fm.stringWidth(t,f,n)
class Report:
    def __init__(self,path):
        self.c=Canvas(str(path),pagesize=A4,pageCompression=1,invariant=1)
        self.c.setTitle('潮位日极值复核 | NOAA CO-OPS')
        self.c.setAuthor('沿海观测独立复核')
        self.c.setSubject('当地日界、整点采样与高水位达标日')
        self.n=0
    def box(self,x,y,w,h,color):
        c=self.c;c.setFillColor(HexColor(color));c.rect(x,H-y-h,w,h,stroke=0,fill=1)
    def rule(self,x,y,x2,y2,col=line,w=.65,dash=False):
        c=self.c;c.saveState();c.setStrokeColor(HexColor(col));c.setLineWidth(w)
        if dash:c.setDash(3,3)
        c.line(x,H-y,x2,H-y2);c.restoreState()
    def dot(self,x,y,r,col):
        c=self.c;c.setFillColor(HexColor(col));c.circle(x,H-y,r,stroke=0,fill=1)
    def text(self,x,y,t,n=10,f='zh',col=ink,align='left',limit=None):
        t=str(t);w=width(t,n,f)
        if limit and w>limit+0.1:raise ValueError((self.n,y,t,w,limit))
        f0={'left':0,'right':1,'center':.5}[align]
        if x-w*f0<-1 or x+w*(1-f0)>W+1:raise ValueError(('clipped',self.n,x,y,t))
        c=self.c;c.setFillColor(HexColor(col));c.setFont(f,n);c.drawString(x-w*f0,H-y,t)
    def link(self,x,y,t,url,n=9,f='zh'):
        self.text(x,y,t,n,f,teal)
        span=width(t,n,f)
        self.rule(x,y+2,x+span,y+2,teal,.4)
        self.c.linkURL(url,(x,H-y-3,x+span,H-y+n+2),relative=0,thickness=0)
    def para(self,x,y,t,w,n=10.5,lead=17,col=ink,f='zh'):
        lines=[]
        for paragraph in t.split('\n'):
            buf=''
            import re
            for v in re.findall(r'[A-Za-z0-9/_,.%:+−-]+|.',paragraph):
                if buf and width(buf+v,n,f)>w and v not in '。，、）！？】》':
                    lines.append(buf.rstrip());buf=v.lstrip()
                else:buf+=v
            if buf:lines.append(buf.rstrip())
        for i,u in enumerate(lines):self.text(x,y+lead*i,u,n,f,col)
        return y+lead*len(lines)
    def head(self,section,title,subtitle):
        self.n+=1
        self.box(0,0,W,6,teal)
        self.text(M,37,'COASTAL OBSERVATIONS',9,'heavy',teal)
        self.text(R,37,section,9,'bold',muted,'right')
        self.rule(M,50,R,50)
        self.text(M,88,title,24,'bold',navy,limit=CW)
        self.para(M,115,subtitle,CW,11.2,18,muted)
    def section(self,y,t):
        self.text(M,y,t,13.8,'bold',navy,limit=CW)
    def footer(self):
        self.rule(M,791,R,791)
        self.text(M,810,'NOAA CO-OPS 公开资料独立复核   /   数据快照 2027-01-01 UTC',8.3,'zh',muted)
        self.text(R,810,f'{self.n:02d}    /    09',9,'heavy',teal,'right')
        self.c.showPage()
    def note(self,y,h,title,body,shade=mild):
        self.box(M,y,CW,h,shade)
        self.text(M+14,y+21,title,10.7,'bold',teal if shade==mild else amber,limit=CW-28)
        last=self.para(M+14,y+42,body,CW-31,10,16,ink)
        if last-16>y+h-7:raise ValueError((self.n,'note overflow',last,y+h))
    def table(self,y,columns,rows,widths,h=27,bold_rows=(),font=9.6):
        xs=[M+sum(widths[:i]) for i in range(len(widths))]
        if abs(sum(widths)-CW)>.5:raise ValueError((widths,CW))
        for j,row in enumerate([columns]+rows):
            top=y+j*h
            if j==0:self.box(M,top,CW,h,navy)
            elif j in bold_rows:self.box(M,top,CW,h,mild)
            else:self.rule(M,top+h,R,top+h)
            for k,(x,text0) in enumerate(zip(xs,row)):
                txt=str(text0)
                f='bold' if j==0 or j in bold_rows else 'zh'
                n=font if j else font-.3
                xx=x+7 if k==0 else x+widths[k]-7
                self.text(xx,top+h*.5+n*.36,txt,n,f,paper if j==0 else ink,
                          'left' if k==0 else 'right',limit=widths[k]-13)
        return y+h*(1+len(rows))
    def bars(self,y,entries,maximum,width_label=124,h=24,suffix='',digits=2):
        x=M+width_label;room=R-x-55
        for i,(label,number,color) in enumerate(entries):
            yy=y+i*h
            self.text(M,yy+6,label,10,'zh',ink)
            self.box(x,yy-2,room,8,ice)
            self.box(x,yy-2,room*number/maximum,8,color)
            self.text(R,yy+6,f'{number:.{digits}f}'+suffix,10.3,'heavy',color,'right')
    def tide(self,y,case,off,early,title,values,yrange,threshold=None):
        with (BASE/'maintainer'/'fixtures'/f'{case}_6.csv').open(encoding='utf8') as f:
            v=[float(r['Water Level']) for r in csv.DictReader(f,skipinitialspace=True)]
        if len(v)!=240:raise ValueError(case)
        tick=off%24;x0=M+33;x1=R;w=x1-x0;top=y+29;h=107
        x=lambda h0:x0+h0/24*w
        yr0,yr1=yrange
        sy=lambda u:top+h*(yr1-u)/(yr1-yr0)
        self.text(M,y,title,11.5,'bold',navy)
        self.text(R,y,values,9.2,'zh',muted,'right')
        self.box(x(0 if early else tick),top,w*(tick if early else 24-tick)/24,h,peach)
        for u in (yr0,(yr0+yr1)/2,yr1):
            self.rule(x0,sy(u),x1,sy(u),line,.55)
            self.text(x0-8,sy(u)+3,f'{u:.1f}',8.4,'reg',muted,'right')
        for t in (0,6,12,18,24):
            self.text(x(t),top+h+14,f'{t:02d}',8.4,'reg',muted,'center')
        self.rule(x(tick),top,x(tick),top+h,amber,.9,True)
        self.text(x(tick),top-6,f'UTC 00:00  /  {tick:02d}:00',8.5,'heavy',amber,'center')
        if threshold:
            self.rule(x0,sy(threshold),x1,sy(threshold),amber,.8,True)
            self.text(x(11),sy(threshold)-5,f'NOS minor  {threshold:.3f} m',8.2,'heavy',amber)
        for k in range(239):
            self.rule(x(k/10),sy(v[k]),x((k+1)/10),sy(v[k+1]),teal,1.7)
        for a in (max(v),min(v)):
            k=v.index(a)
            self.dot(x(k/10),sy(a),2.8,navy)
            dx=-5 if k>212 else 5
            self.text(x(k/10)+dx,sy(a)-5 if a==max(v) else sy(a)+12,
                      f'{a:.3f}',8.2,'heavy',navy,'right' if k>212 else 'left')
def first(d):
    d.head('01   /   原始数据','为何日摘要只反映几小时的潮位？',
           '有些当地日跨越 UTC 月界，摘要只与其中一段吻合。我们核对了 133 站的记录，发现 1,896 个站日的极值与全天不符，其中 39 个站日改变了是否达标的判断。')
    d.box(M,157,13,9,peach);d.text(M+19,165,'与日摘要吻合的时段',9,'zh',muted)
    d.rule(M+148,161,M+167,161,teal,2);d.text(M+174,165,'完整的 240 个六分钟读数',9,'zh',muted)
    d.text(R,165,'横轴为当地标准时，纵轴为站点基准以上米数',8.5,'zh',muted,'right')
    d.tide(198,'1630000_2000-01-01',10,True,'关岛阿普拉港   2000-01-01','报告完整率 41%     日最高 1.018 m',(0.4,1.4))
    d.para(M,373,'当地上午 10 时是 UTC 午夜。摘要与前 100 个点吻合。全天最高值出现在 16:24，最低值出现在 23:00，两者都落在其余 140 个点中。',CW,10.5,17)
    d.tide(439,'8594900_2025-10-31',-5,False,'华盛顿特区   2025-10-31','报告完整率 20%     日最高 1.820 m',(1.2,3.2),2.892)
    d.para(M,613,'这次摘要与从 19:00 起的 50 个点吻合。完整记录在 02:18 已达 2.981 米，超过当前 NOS 轻度阈值 2.892 米。仅读摘要会把这一天归到阈值以下。',CW,10.5,17)
    d.note(668,81,'这些数据能说明什么',
           '六分钟筛查覆盖 1996 至 2025 年，逐时复核覆盖 2016 至 2025 年，同一站同一当地标准日只计一次。达标指水位达到或超过本站固定的轻度阈值，不能据此判断道路是否受淹或预警是否失误。')
    d.link(M,771,'NOAA 日极值产品说明','https://repository.library.noaa.gov/view/noaa/70864/noaa_70864_DS1.pdf')
    d.link(M+132,771,'六分钟原始数据及字段','https://api.tidesandcurrents.noaa.gov/api/prod/responseHelp.html')
    d.text(R,771,'对应离线案例见 maintainer/reproduce.py',8.6,'zh',muted,'right')
    d.footer()

def year_compare():
    old=rows('earlier_point_checks.csv')
    for p in old:p['group_utc']=int(p['utc_year'])
    if (OUT/'boundary_6min.csv').exists():
        for r in rows('boundary_6min.csv'):
            if r['group']=='UTC_newyear_2020':r['group_utc']=2020
            elif r['group']=='LST_Dec2024' or (int(r['offset'])>0 and r['day']=='2025-01-01'):r['group_utc']=2025
            else:continue
            old.append(r)
    rr=[]
    for year in sorted(set(p['group_utc'] for p in old)):
        a=[p for p in old if p['group_utc']==year and p['full']=='1']
        rr.append([str(year),str(len(a)),
                 str(sum(p['max_early_match']==p['min_early_match']=='1' for p in a)),
                 str(sum(p['max_late_match']==p['min_late_match']=='1' for p in a)),
                 str(sum(p['max_error']!='0' or p['min_error']!='0' for p in a)),
                 str(sum(p['clean']=='1' for p in a))])
    return rr
def second(d):
    d.head('02   /   早期记录','UTC 年界前后，哪一段与摘要吻合？',
           '以 UTC 元旦零点为界，负时差站的当地日期是上年 12 月 31 日，正时差站则是 1 月 1 日。这里的年份指观测年份，无法据此推断当年能查到什么摘要。')
    d.section(174,'各年跨界摘要中，符合前段或后段特征的占比')
    stats=rows('new_year_signatures.csv')
    b=collections.defaultdict(lambda:[0,0,0])
    for p in stats:
        a=b[int(p['utc_year'])]
        for i,k in enumerate(('available','early_signature','late_signature')):a[i]+=int(p[k])
    x0=M+47;room=R-x0-3;step=room/29;base=277;ht=57
    for val,lab in ((1,'前段'),(0,'0'),(-1,'后段')):
        d.rule(x0-3,base-val*ht,R,base-val*ht,line,.7)
        d.text(x0-12,base-val*ht+3,lab,8.8,'zh',muted,'right')
    for year in range(1997,2026):
        k=year-1997;x=x0+k*step+step/2
        alln,a,bn=b[year]
        if a:d.box(x-4.8,base-ht*a/alln,9.6,ht*a/alln,teal)
        if bn:d.box(x-4.8,base,9.6,ht*bn/alln,amber)
        if a/alln>.8:d.text(x,base-ht*a/alln-6,f'{100*a/alln:.0f}%',8.3,'heavy',teal,'center')
        if bn/alln>.8:d.text(x-9,base+ht*bn/alln-5,f'{100*bn/alln:.0f}%',8.3,'heavy',amber,'right')
        if year in (1997,2000,2005,2010,2015,2020,2025):
            d.text(x,350,str(year),8.7,'reg',muted,'center')
    d.para(M,372,'图示 1997 至 2025 年，按当年同时有六分钟高低值摘要的入选站计算，百分比取整。2026 年界仅有负时差站在档案范围内，129 份配对摘要中 127 份符合后段特征。',CW,9.4,15,muted)
    d.section(421,'回到原始数据，每个纳入日都有 240 个核验点')
    yr=year_compare()
    d.table(436,['UTC 年界','完整日','前段相符','后段相符','极值有差异','无旗标日'],yr,
            [81,77,89,89,91,CW-427],h=23.5,bold_rows=(2,),font=9.6)
    d.para(M,624,'“相符”要求最高和最低的数值、时刻及完整率都与该段吻合。至少一项极值与全天不同才记入“极值有差异”。2005 年是对照，不能据此认定存在固定周期。',CW,10.1,16)
    d.note(668,78,'更早的三次年界',
           '2000、2010、2015 年合计 347 个完整日，全部符合前段特征，167 个至少一项极值有差异。仅留无旗标的 172 日，前段特征仍全部成立。这三次未改变轻度阈值判定。')
    d.link(M,769,'Burgess 已报告 2025 至 2026 年月界问题','https://thomasburgess.dev/dev-log/how-my-dot-found-a-bug-in-noaas-water-level-data/')
    d.text(R,769,'数据表  new_year_signatures.csv',8.6,'zh',muted,'right')
    d.footer()
def signatures(d):
    d.head('03   /   六分钟资料','完整率偏低，原始读数真的少了吗？',
           '从 1996 至 2025 年共 1,302,128 组高低摘要出发，筛出 2,352 组可疑记录。只凭完整率不能改动任何一个数值。我们逐一取得相应当地日的六分钟记录。')
    d.section(172,'先按摘要筛查，再回到原始点')
    d.para(M,196,'我们把每个标准日按 UTC 零点分为前后两段。若最高和最低的报告时刻都在同一段，并且两项完整率都等于该段长度占比向下取整后的百分数，就列为待查。',CW,10.3,16.5)
    d.table(244,['分组','待查记录','满 240 点','核验点不足','极值有差异','达标改判'],
            [['跨 UTC 月界','2,316','2,171','145','1,872','38'],
             ['不跨月界','36','0','36','—','—'],
             ['合计','2,352','2,171','181','1,872','38']],
            [108,80,81,81,82,CW-432],h=25,bold_rows=(3,),font=9.6)
    d.para(M,368,'满 240 个核验点的 2,171 组均可用对应时段复现两项极值及其时刻。全天无旗标的 1,758 组中，1,575 组至少一项极值有差异，35 组影响是否达标。',CW,10.2,16.5)
    d.section(431,'按日历另取 2025 年每月的跨界日')
    d.para(M,455,'不依赖上述筛查，133 站各取 12 天。1,596 个目标站日中，1,579 个有完整逐点资料。按全天水位计算，47 个达到本站当前的 NOS 轻度阈值。',CW,10.3,17)
    d.table(503,['采用的资料','达标','未达标','按规则未判'],[
              ['六分钟原始点','47','1,532','17'],
              ['直接读摘要，限满点日','13','1,566','17'],
              ['只采纳最高值完整率 100%，限满点日','0','24','1,572']],
              [247,73,89,CW-409],h=24,bold_rows=(1,),font=9.5)
    d.para(M,621,'34 个达标日按摘要会被归到阈值以下。28 个即使将全天峰值下调 20 毫米、摘要峰值上调 20 毫米，仍在阈值两侧。这是敏感性试验，不能替代仪器误差模型。',CW,10,16)
    d.note(670,74,'未纳入整日统计的记录，有时仍能证明达标',
           '181 个核验点不足的站日中，15 个有 240 条非空记录，但含初报。8410140 站在 2025 年 4 月 30 日零点的核验值为 8.347 米，已超过 8.072 米。末 50 点为初报，故仍按整日规则排除。',peach)
    d.text(M,770,'逐站查看  inspector/index.html',9,'zh',teal)
    d.text(R,770,'数据表  candidate_checks.csv  /  boundary_6min.csv',8.6,'zh',muted,'right')
    d.footer()

def timing(d):
    d.head('04   /   切点核验','只看高低数值，能定位 UTC 零点吗？',
           '不读摘要的完整率和峰谷时刻。假设同一站日的两个极值来自同一前段或同一后段，切点相对 UTC 零点的偏移各站相同。我们逐一试过 240 个六分钟位置。')
    d.section(174,'关岛的两条相邻读数如何限定切点')
    d.table(191,['1630000   当地标准时','09:54','10:00','日最高摘要'],
             [['2025 年 4 月 1 日','1.392 米','1.372 米','1.372 米']],
            [184,100,101,CW-385],h=26,font=9.8)
    d.para(M,264,'1.372 米在当天只出现一次。任何包含 10:00 的前段都会包含更高的 09:54。后段也不能从更早的时刻开始。若晚一格，又会错过唯一的 1.372 米。唯一可行的后段从 10:00 开始，即 UTC 零点。',CW,10.2,16.5)
    d.section(333,'把同一检验用于按日历选择的多站资料')
    d.para(M,356,'取 2000、2005、2010、2015、2020 年界和 2025 年十二个月界，共 2,261 个目标。1,737 个站日满点，逐点和日极值均无旗标。1,459 个站日有极值差异，也都在第 3 页筛查结果中。',CW,10.2,16.5)
    vals={int(r['shift_minutes']):int(r['fit']) for r in rows('shift_scan.csv')}
    base=526;xstart=M+42;dx=(CW-52)/11
    for v in (0,750,1500):
        d.rule(xstart-2,base-v/16,R,base-v/16,line,.75)
        d.text(M+33,base-v/16+3,z(v),8.2,'reg',muted,'right')
    for k,delta in enumerate(range(-30,31,6)):
        x=xstart+dx*(k+.5)
        number=vals[delta]
        col=teal if not delta else muted
        d.box(x-10,base-number/16,20,number/16,col)
        if abs(delta)<=6:d.text(x,base-number/16-5,z(number),8.4,'heavy',col,'center')
        d.text(x,base+15,str(delta) if delta<=0 else '+'+str(delta),8.8,'reg',col,'center')
    d.text(M,410,'可同时复现高低值的站日数',9.2,'bold',navy)
    d.text(R,410,'横轴为切点相对 UTC 零点的偏移分钟数，图示最近 11 个位置',8.3,'zh',muted,'right')
    d.para(M,568,'零偏移能解释全部 1,459 个站日。次优的切点晚六分钟，只解释 776 个。任何其他位置至少在 129 个站失配。去掉 2025 年后，合并各时差组，零偏移仍解释全部 136 个站日，次优只能解释 97 个。',CW,10.2,16)
    d.para(M,617,'即便允许高低值各差 10 毫米，并允许取全天，其他每个位置仍至少在 104 个站失配。',CW,10,16)
    d.note(651,89,'识别的是共同切点，不能据此推断内部程序',
           '若允许每天任取一段连续时间，答案往往不唯一。按数值、时刻和完整率同时检查，1,640 个完整率不足且逐点无旗标的站日中，只有 398 个能唯一确定连续时段。')
    d.text(M,768,'两套独立复算  code/phase_offset.py  /  reviews/windows/timing.py',8.8,'zh',teal)
    d.text(R,768,'数据表  shift_scan.csv',8.6,'zh',muted,'right')
    d.footer()


def third(d):
    d.head('05   /   逐时资料','同一天的最高值和最低值要分开查',
           '对 2016 至 2025 年的逐时资料，分别按格林尼治时间（GMT）和当地标准时（LST）重排整点记录。只要一天有 24 个核验值，就可以直接复算日最高与最低。')
    d.table(166,['统计日界','满 24 点','完整率异常','极值有差异','达标归为未达标'],
            [['GMT','481,404','0','0','0'],['LST','481,512','1,702','1,625','27']],
            [80,96,107,96,CW-379],h=29,bold_rows=(2,),font=10.1)
    d.para(M,275,'两组日界各自统计。任一极值的完整率低于 100% 即记一次异常。1,702 个异常都在跨 UTC 月界的当地日。最高值和最低值要分别检查完整率。',CW,10.1,16,muted)
    d.section(335,'同份摘要，两个完整率')
    d.para(M,357,'纽约 The Battery 站（8518750）在 2025 年 1 月 31 日有 24 条无旗标整点记录。最高值与全天相符，最低值和完整率与从 19:00 起的 5 个整点吻合。',CW,10.4,17)
    d.table(396,['字段','报告完整率','摘要 / 米','全天 / 米','偏差 / 米'],
            [['日最高值','100%','2.757','2.757','0.000'],['日最低值','20%','2.024','0.778','+1.246']],
            [112,100,96,96,CW-404],h=25,font=9.8)
    d.para(M,491,'跨越 2025 年 2 月 1 日 UTC 零点的当地日，有 132 个满 24 点的站日同样出现最高值标 100%、最低值只标部分时段的组合。',CW,10.2,16)
    d.section(554,'对整点达标日计数的影响')
    d.para(M,578,'2025 年 48,161 个完整当地站日中，1,046 个达到本站固定的 NOS 轻度阈值。直接使用日最高摘要会少计 27 个，占 2.58%。若丢弃最高值完整率不足 100% 的记录，将剔除这 27 个达标日及另外 7 个达标日，共 34 个。',CW,10.5,17)
    d.note(645,94,'这个差异只针对当地日摘要',
           '把范围缩至跨 UTC 月界的 40 个达标站日，其中 27 个被摘要归到阈值以下。另查六站 2006 至 2015 年的 21,729 个可比站日，NOAA 历史产品峰值均与 GMT 逐时峰值相符。上述少计不能归给该产品。',peach)
    d.link(M,768,'NOAA 数据与时区定义','https://api.tidesandcurrents.noaa.gov/api/prod/')
    d.link(M+136,768,'NOAA 历史淹没统计手册','https://tidesandcurrents.noaa.gov/inundationanalysis/usersguide/Inundation_Analysis_Tool_User_Guide.pdf')
    d.text(R,768,'数据表  hourly_exceptions.csv',8.6,'zh',muted,'right')
    d.footer()

def periods(d):
    import gzip
    from decimal import Decimal
    d.head('06   /   月峰与年峰','拿 365 个日最高值，能读出年峰吗？',
           '西雅图站 2025 年的每一份六分钟日最高摘要都低于本站固定阈值。但当地标准时 3 月 31 日清晨，六个连续核验点已经达标。仅凭这一天，就能推翻全年未达标的判断。')
    d.section(174,'西雅图 9447130 站，3 月 31 日清晨')
    d.text(R,174,'当地标准时   /   STND，米',9,'zh',muted,'right')
    with gzip.open(BASE/'annual/inputs/boundary/9447130_20250331.csv.gz','rt',encoding='utf8') as f:
        v=[int(Decimal(x['Water Level'])*1000) for x in csv.DictReader(f,skipinitialspace=True)]
    if len(v)!=240 or max(v)!=6542 or sum(x>=6521 for x in v)!=6:raise ValueError('Seattle witness')
    obs=v[47:61]
    x0=M+39;x1=R-114
    x=lambda i:x0+(x1-x0)*i/(len(obs)-1)
    y=lambda mm:332-(mm-6440)*1.13
    for a in (6460,6480,6500,6520,6540):
        d.rule(x0,y(a),x1,y(a),line,.5)
        d.text(x0-9,y(a)+3,f'{a/1000:.3f}',8.7,'reg',muted,'right')
    for i in (0,3,6,9,12):
        mins=6*(47+i)
        d.text(x(i),347,f'{mins//60:02d}:{mins%60:02d}',8.8,'reg',muted,'center')
    for a,text,col in ((6521,'固定阈值  6.521',amber),(6502,'365 个日值中最高',navy)):
        d.rule(x0,y(a),x1+9,y(a),col,1,True)
        d.text(x1+15,y(a)+3,text,9,'bold',col)
    d.text(x1+15,y(6502)+17,'6.502 m',9.5,'heavy',navy)
    for i in range(len(obs)-1):
        d.rule(x(i),y(obs[i]),x(i+1),y(obs[i+1]),teal,1.45)
    for i,a in enumerate(obs):d.dot(x(i),y(a),2.65,teal if a>=6521 else muted)
    d.text(x(6),y(6542)-10,'05:18    6.542 m',9.4,'heavy',teal,'center')
    d.para(M,376,'当天摘要只报 6.058 米，完整率 33%。即便取全年 365 个日最高字段中的最大值，仍比这个核验点低 40 毫米。该例仅靠一天可证下界，无须假设另外 364 天的逐点水位。',CW,10.3,17)
    d.section(440,'用逐时资料核对每个月、每一年的峰谷')
    d.table(454,['日界与单位','完整组数','最高不同','最低不同','至少一项不同','达标改判'],
            [['当地站月','15,760','56','55','104','11'],
             ['当地站年','1,259','3','5','8','1'],
             ['GMT 站月','15,640','0','0','0','0'],
             ['GMT 站年','1,141','0','0','0','0']],
            [100,74,79,80,100,CW-433],h=21.8,bold_rows=(1,),font=9.5)
    d.para(M,590,'2016 至 2025 年间，只有每个整点都有值、每天都有高低摘要的月份或年份才入表。11 个改判月都在 2025 年，其中 8 个在 3 月。缅因州 Eastport 站 2 月全部 672 个整点均无旗标，最高 8.209 米，比日摘要拼出的月峰高 248 毫米。',CW,10.3,17)
    d.note(651,93,'这里核的是研究者从日摘要推算的结果',
           '没有核查 NOAA 单独发布的月产品或年产品。站月、站年分别指某一站在某一月或某一年的记录。西雅图的例子采用六分钟读数，表中采用逐时读数，二者不能混计。单独一天的核验点只能直接给出年峰下界。')
    d.text(M,770,'核验程序  annual/verify.py',8.9,'zh',teal)
    d.text(R,770,'数据表  period_points.csv  /  period_bounds.csv',8.8,'zh',muted,'right')
    d.footer()


def fourth(d):
    d.head('07   /   修复工具','先算能确定的范围，再查原始水位',
           '当地一天通常包含两个 UTC 日的一部分。已知这两个 UTC 日的最高值、最低值及其时刻，就能为当地最高值给出上下界。有时不必知道精确峰值，也能确定当天是否达标。')
    d.section(175,'先确认 UTC 摘要完整，且峰谷未标为推算')
    d.para(M,199,'上界取两天中更高的最高值。算下界时，若某天峰值时刻在目标当地日内，就保留此峰值，否则用该 UTC 日最低值作保守下界。取两项中较高的一项。',CW,10.5,17)
    d.para(M,246,'下界达到阈值就能确认达标。上界低于阈值就能排除。其余日期回查原始点，不足 240 个核验值则不纳入整日统计。这里只讨论六分钟整格、整小时时差和固定标准日。',CW,10.5,17)
    d.section(303,'纽约站同一日期，两个阈值得出不同的取数要求')
    x0=M+28;room=CW-53
    xx=lambda v:x0+(v-2.4)/.8*room
    y=365
    d.rule(x0,y,xx(3.2),y,line,2)
    for k in (2.4,2.6,2.8,3.,3.2):
        d.rule(xx(k),y-2,xx(k),y+5,muted,.8)
        d.text(xx(k),y+19,f'{k:.1f} m',8.5,'reg',muted,'center')
    d.rule(xx(2.487),y,xx(2.801),y,teal,6)
    for v in (2.487,2.801):
        d.dot(xx(v),y,4,teal)
        d.text(xx(v),y-12,f'{v:.3f}',9.7,'heavy',teal,'center')
    for v,t,col in [(2.6,'示例 2.600 m',amber),(3.105,'本站阈值 3.105 m',navy)]:
        d.rule(xx(v),y-25,xx(v),y+5,col,1,True)
        d.text(xx(v),y-31,t,9.2,'bold',col,'center')
    d.para(M,413,'2025 年 12 月 31 日的可能最高值为 2.487 至 2.801 米，整个区间都低于本站 NOS 阈值。若研究者另选 2.600 米，就需回查。当天 240 个核验点给出的最高值为 2.487 米。',CW,10.2,17)
    d.section(474,'在 2025 年的 1,596 个跨界站日上检验')
    if (OUT/'request_cost.csv').exists():
        a=rows('request_cost.csv')
        n=len(a);f=sum(int(x['fallback']) for x in a)
        known=sum(x['decision']!='' and x['truth']!='' for x in a)
        bad=sum(int(x['wrong']) for x in a)
        first=sum(x['decision']!='' and x['max_only']!=x['decision'] for x in a)
        direct=sum(int(x['direct_bytes']) for x in a)
        vol=sum(int(x['utc_bytes'])+int(x['direct_bytes'])*int(x['fallback']) for x in a)
        unknown=sum(x['truth']=='' and x['decision']=='' for x in a)
        entries=[['逐站逐日取点',z(n),f'{direct/1e6:.2f} MB',str(sum(x['truth']=='' for x in a))],
                 ['先取 UTC 高低值，再补点',z(133+f),f'{vol/1e6:.2f} MB',str(unknown)]]
        if (OUT/'peak_cost.csv').exists():
            peak=rows('peak_cost.csv')
            if len(peak)!=133 or any(int(x[k]) for x in peak for k in ('wrong','decision_mismatches','gmt_max_mismatches','decided_without_full_raw')):raise RuntimeError('check peak benchmark')
            fn=sum(int(x['fallbacks']) for x in peak)
            amount=sum(int(x['utc_max_bytes'])+int(x['fallback_bytes']) for x in peak)
            entries.append(['先取 UTC 最高值，再补点',z(133+fn),f'{amount/1e6:.2f} MB',str(sum(not x['peak_rule'] and not x['truth'] for x in a))])
        d.table(489,['计算方式','请求数','响应正文','按规则未判'],entries,
           [186,93,128,CW-407],h=23,bold_rows=(3,),font=9.4)
        d.para(M,602,f'UTC 高低值判定 {z(n-f)} 日，与完整逐点记录有 {bad} 日不符。47 个满点达标日中，42 个由摘要判定，5 个需回查。只取最高值判定 1,532 日，均与逐点记录一致。表中只计未压缩正文。',CW,10.1,16)
    else:
        d.note(490,90,'内部校对稿','正在回查完整样本。此页数据未定稿。')
    d.note(658,82,'为何单取最高值能多判五天',
           '只要两天的最高值均低于阈值，或其中一个达标峰值出现在当地日内，就能判定。这样可以保留最低值有标记的日期。两种办法都假设 UTC 摘要正确。查全天质量仍需逐点核实。')
    d.text(M,767,'离线示例  python code/recover.py 8518750 2025-01-31 2025-12-31 --cache demo_cache --offline',8.5,'zh',teal)
    d.footer()
def fifth(d):
    d.head('08   /   采样间隔','换成整点记录，多少达标日会消失？',
           '这一步只比较 GMT 日，不使用当地日摘要。入选站点在 2016 至 2025 年共有 478,834 个站日，两种频率的日最高值都标为完整且未标推算。')
    nums=[('14,277','六分钟达标日',teal),('11,916','整点达标日',navy),('2,361','仅六分钟达标',amber)]
    for j,(t,label,color) in enumerate(nums):
        x=M+(CW/3)*j
        d.text(x,194,t,26,'heavy',color)
        d.text(x,216,label,10,'zh',muted)
    d.para(M,249,'分歧占六分钟达标日的 16.54%，占全部可比站日的 0.49%。仅整点达标的站日为零。按辖区和年份交叉重抽 10,000 次，前一比例的中间 95% 为 13.56% 至 20.16%，反映样本构成的影响。',CW,10.4,17)
    d.section(310,'把各站阈值同时微调，差异仍在')
    d.bars(337,[('阈值降低 5 厘米',14.942,muted),('阈值降低 2 厘米',15.940,muted),('固定 NOS 阈值',16.537,teal),
               ('阈值提高 2 厘米',16.732,muted),('阈值提高 5 厘米',16.933,muted)],20,133,22.5,'%',2)
    d.para(M,458,'分母随阈值变化，均为六分钟达标日数。把范围缩至全天 24 个整点均无旗标的日期，该比例为 16.67%。',CW,9.6,15,muted)
    d.section(512,'整点之间的峰值与跨午夜的高水位')
    if (OUT/'phase_checks.csv').exists() and sum(x['response']=='1' for x in rows('phase_checks.csv'))==2030:
        a=[r for r in rows('phase_checks.csv') if r['response']=='1']
        n=sum(x['actual_sampling_flip']=='1' for x in a)
        c=sum(x['continued']=='1' for x in a)
        p=sum(x['hit_phases']=='1' for x in a)
        d.para(M,538,f'2,361 个分歧日中，按清单顺序取回 2,030 日的逐点记录。其余 331 日因服务超时后停止取数，未做逐点核验。已取回的 {z(n)} 日在同一组六分钟数据中只抽整点就能重现差异。',CW,10.3,17)
        d.para(M,604,f'按每小时的 00、06 至 54 分分别抽十组，{z(p)} 日只有一组会达标。另有 {z(c)} 日的 23:54 与次日 00:00 都达标。这里的样本是顺序截取，不能据此估算全网发生率。',CW,10.3,17)
    else:d.para(M,538,'正在回查所有分歧日的原始观测。',CW)
    d.note(660,83,'指标不同，结论也不同',
           '官方历史达标日依据整点。改为每天扫描 240 个点，会得到另一个指标。两者都不能直接代表道路积水。这里使用快照中的固定阈值回算，历史上曾调整过部分站点的阈值。')
    d.link(M,768,'NOAA 阈值变更说明','https://repository.library.noaa.gov/view/noaa/70863/noaa_70863_DS1.pdf')
    d.text(R,768,'数据表  sampling_sensitivity.csv  /  phase_checks.csv',8.6,'zh',muted,'right')
    d.footer()
def sixth(d):
    d.head('09   /   跨站复核','能从整点水位估算六分钟达标日数吗？',
           '用 93 站的 2016 至 2021 年资料选定模型。另在 8 个辖区的 40 个留出站上检验 2022 至 2025 年的结果。39 站满足主评条件，合计 151 站年、54,029 个共同有效日。')
    d.section(177,'每站每年相差多少天')
    d.text(M,199,'图示十种方法中的六种。提升树和残差法将逐日概率相加。只统计共同有效日，平均绝对误差越小越好。',9.6,'zh',muted)
    d.bars(227,[('直接取整点',1.410596,muted),('线性插值',1.331126,muted),('三次样条',.947020,muted),
               ('开发期选定的提升树',.732670,teal),('统一降低阈值 14 毫米',.701986,navy),
               ('分层残差分布',.6664836,navy)],1.5,148,24.5,'',3)
    d.para(M,391,'提升树较直接取整点减少 0.678 天误差。以六个地理组和四个年份交叉重抽，中间 95% 为 0.178 至 1.196 天。与样条相比，误差减少量的范围跨过零，不能据此认定稳定胜出。',CW,10.3,17)
    d.para(M,453,'留出集上有五种方法的误差低于提升树，包括统一平移阈值 14 毫米。分层残差法误差最低。测试后不更换主方法。在宾夕法尼亚州的 8 个站年中，提升树的误差还高于直接取整点。',CW,10.3,17)
    d.note(516,96,'这些方法只用于历史重建',
           '样条用到同一年内的后续整点值，无法用于事前预警。每站年只计两种频率均有效的日期，不折算全年。160 个候选站年中，3 个没有有效日，另有 6 个未达 90% 覆盖率。提升树对整点峰值低于阈值超过 250 毫米的日子一律判未达标，确有漏判。',peach)
    d.section(649,'复核入口')
    d.para(M,673,'十组原始案例可用 Python 标准库离线复算。完整代码、逐站结果、阈值快照和原始数据索引另附。研究由 AI 协同完成，方法经独立 AI 复核，尚未经领域专家审稿。',CW,10.2,16)
    d.link(M,726,'Baranes 等对小时资料的样条重建','https://doi.org/10.1029/2020JC016291')
    d.link(M+204,726,'NOAA 元数据文档','https://api.tidesandcurrents.noaa.gov/mdapi/prod/')
    d.link(M+346,726,'NOAA 数据字段与旗标','https://api.tidesandcurrents.noaa.gov/api/prod/responseHelp.html')
    d.text(M,765,'方法与留出记录  DESIGN.md  /  PRETEST.md  /  results/model_lock.json  /  results/test_scores.csv',8.5,'zh',muted)
    d.footer()
if __name__=='__main__':
    draft='--draft' in sys.argv
    if not draft:
        if len(rows('phase_checks.csv'))!=2361 or sum(x['response']=='1' for x in rows('phase_checks.csv'))!=2030:raise RuntimeError('wrong point audit snapshot')
        for key in ('request_cost.csv','phase_checks.csv','boundary_6min.csv','peak_cost.csv'):
            if not (OUT/key).is_file():raise RuntimeError('pending '+key)
    p=BASE/('tmp/pdfs/draft.pdf' if draft else 'output/pdf/NOAA-tide-audit-zh.pdf')
    p.parent.mkdir(parents=True,exist_ok=True)
    d=Report(p)
    for f in [first,second,signatures,timing,third,periods,fourth,fifth,sixth]:f(d)
    d.c.save()
    print(p)
