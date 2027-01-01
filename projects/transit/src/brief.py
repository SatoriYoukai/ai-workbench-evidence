"""Recreate the two-page Chinese portfolio brief from local evidence.

Requires reportlab 4.4.10 and Windows' Microsoft YaHei regular and bold faces.
The default output lives in output/pdf. All chart marks use archived records.
"""
from pathlib import Path
import csv,json,gzip,datetime as dt,argparse
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import simpleSplit

ROOT=Path(__file__).resolve().parents[1]
W,H=A4
L=38;R=W-L;WIDTH=R-L
ink="#173641";muted="#49636C";line="#D0DCD7";paper="#F6F7F2";green="#106A55";teal="#C4DFD3";blue="#1A6088";red="#A63230";gold="#A5661A"
BASE="https://performancedata.mbta.com/lamp/subway-on-time-performance-v1/"
DICTIONARY="https://github.com/mbta/lamp/blob/main/Data_Dictionary.md#subway-performance-data"
TABLEAU="https://github.com/mbta/lamp/blob/51c8290c46a5d86b6595fe154f5519fd292162b3/src/lamp_py/tableau/jobs/rt_rail.py#L54-L95"
GTFS="https://github.com/mbta/gtfs-documentation/blob/master/reference/gtfs.md#transferstxt"
def dayurl(d):return BASE+d+"-subway-on-time-performance-v1.parquet"

def text(x,y,s,size=10,font="C",color=ink,align="left",limit=0):
    s=str(s);w=pdfmetrics.stringWidth(s,font,size)
    if limit and w>limit:raise ValueError((s,w,limit))
    x-=w if align=="right" else w/2 if align=="center" else 0
    if x<10 or x+w>W-10:raise ValueError((x,w,s))
    c.setFillColor(HexColor(color));c.setFont(font,size)
    c.drawString(x,H-y,s)
    return w

def lines(x,y,ss,width=WIDTH,size=10.3,spacing=16.2,color=ink,font="C"):
    for s in ss:
        text(x,y,s,size,font,color,limit=width)
        y+=spacing

def rect(x,y,w,h,color):
    c.setFillColor(HexColor(color));c.rect(x,H-y-h,w,h,stroke=0,fill=1)

def rule(x,y,x2,y2,color=line,weight=.65):
    c.setStrokeColor(HexColor(color));c.setLineWidth(weight);c.line(x,H-y,x2,H-y2)

def link(x,y,s,url):
    w=text(x,y,s,8.1,"CB",green)
    rule(x,y+2,x+w,y+2,green,.35)
    c.linkURL(url,(x,H-y-3,x+w,H-y+9),relative=0)
    return w

def head(n,topic,title):
    rect(0,0,W,5,green)
    text(L,33,"波士顿地铁档案核验",10.2,"CB")
    text(L+111,33,topic,9.5,"C",muted)
    text(R,33,"2026.01.01   /   2026.12.30",9,"B",muted,"right")
    rule(L,44,R,44)
    text(L,82,title,24.2,"CB",limit=WIDTH)
    rule(L,779,R,779)
    text(L,798,"Data provided by the Massachusetts Department of Transportation (MassDOT), via MBTA.",8,"A",muted)
    text(L,811,"Independent historical review. No agency endorsement or guarantee.",8,"A",muted)
    text(R,808,f"{n} / 2",10,"B",green,"right")

def section(y,n,title):
    text(L,y,n,10.6,"B",green);text(L+24,y,title,13.7,"CB")

def chart(y):
    with (ROOT/"data/network/red_daily.csv").open(encoding="utf-8") as f:
        counts={(r["service_date"],r["start"]):(int(r["eligible"]),int(r["missing"]))
                for r in csv.DictReader(f) if r["start"] in ("70075","70078")}
    rect(L,y,WIDTH,139,paper)
    text(L+14,y+21,"Park Street 与 Downtown Crossing 之间的移动时刻缺失率",10.8,"CB")
    left=L+66;right=R-16;dx=(right-left)/183
    dt0=dt.date(2026,7,1)
    for mon in range(7,13):
        x=left+(dt.date(2026,mon,1)-dt0).days*dx
        text(x,y+43,str(mon)+" 月",8.3,"C",muted)
    for k,label in enumerate(("南行","北行")):
        start=("70075","70078")[k]
        top=y+51+25*k
        text(L+14,top+12.5,label,9.8,"CB")
        for i in range(183):
            d=(dt0+dt.timedelta(days=i)).strftime("%Y%m%d")
            n,m=counts.get((d,start),(0,0))
            shade="#A5AEAF" if n==0 else red if m==n else "#DA9A3E" if m/n>=.1 else teal
            rect(left+i*dx,top,dx+.03,17,shade)
    x=left+43.5*dx
    rule(x,y+44,x,y+99,ink,.65)
    text(x+5,y+111,"8 月 13 日",8.7,"CB",red)
    x=L+14
    for title,color in (("低于 10%",teal),("10% 至不足 100%","#DA9A3E"),("全部缺失",red),("无合格记录","#A5AEAF")):
        rect(x,y+120,7,7,color);x+=text(x+11,y+127,title,8.3,"C",muted)+27
    text(R-15,y+127,"每天一格，共 183 天",8.3,"C",muted,"right")

def table(y,headers,rows,offsets,widths,height=27):
    rect(L,y,WIDTH,23,ink)
    for h,dx,limit in zip(headers,offsets,widths):text(L+dx,y+15.4,h,9.0,"CB","#FFFFFF",limit=limit)
    for i,values in enumerate(rows):
        top=y+23+i*height
        if i%2==0:rect(L,top,WIDTH,height,paper)
        for j,(value,dx,limit) in enumerate(zip(values,offsets,widths)):
            text(L+dx,top+height*.65,value,9.8,"CB" if j==0 else "C",ink,limit=limit)
        rule(L,top+height,R,top+height)

def first():
    head(1,"站间时刻缺口","列车到了下一站，发车时刻却断了")
    lines(L,109,["波士顿地铁红线从 Park Street 南行，两站到站时间都在，用来推算发车时间的记录却连续",
                 "缺失了 28,230 对。若只保留有发车时刻的列车，历史换乘查询就会漏掉整条路径。"],size=11)
    section(162,"01","8 月 13 日，连续两班车之间发生了什么")
    table(177,("红线车次","到 Park Street","下一站移动时刻","到 Downtown Crossing"),
        (("76734386","12:56:26","12:56:43","12:58:23"),
         ("76734694","13:03:29","空白","13:04:47")),
        (12,108,222,357),(89,105,118,148))
    lines(L,274,["官方移动字段记录车辆驶向下一站的状态，可近似表示离开前一站。上表第二班起至 12 月 30 日服务日，",
                 "当天 123 对和此后 28,107 对合格记录全部缺失。8 月 14 日起，反向只有 227 / 28,225 对缺失。"],size=9.7,color=muted)
    chart(305)
    section(477,"02","只看全日缺失率，会漏掉午后才出现的缺口")
    lines(L,500,["检查 363 份日表的 1,473 万行记录，同车次、同方向、相邻站序相差 10 且到站相隔 1 至 600 秒的",
                 "记录对有 11,059,960 对。对每个区间按日核查，连续缺失至少 20 对的规则，找出整日缺失率至少",
                 "95% 且样本不少于 20 对的全部 138 个区间日，还多找出两个有原始记录支持的区间日。"])
    table(550,("服务日与区间","缺失 / 合格","全日缺失率","最长连续缺失"),
          (("8 月 13 日  红线 Park Street 至 Downtown Crossing","123 / 211","58.29%","123 对"),
           ("9 月 18 日  蓝线 Wood Island 至 Airport","83 / 185","44.86%","81 对")),
          (10,264,352,438),(250,82,75,73),height=26)
    lines(L,648,["蓝线当日 Airport 有 82 条原始行连续缺移动时刻。其中 1 条还缺前站到站时刻，未能配对。",
                 "反向 Wood Island 在 9 月 15 至 18 日另有连续 693 条到站时间为空，移动时间却都在。"],size=9.5)
    rect(L,689,3,46,green)
    lines(L+12,703,["复核范围    1 月 6 日未列入索引，另有 11 份日表为空。红线断点先有线索，再做全网复查。",
                    "同源 Tableau 底表补上两天红线日表空白，按相同时间限制及载客标记，断点后 28,462 对仍全空。",
                    "缺失反映档案状态，无法由此推断停运、实际关门时刻或具体成因。"],size=9.2,width=WIDTH-12,spacing=14,color=muted)
    text(L,759,"核对原件",8.4,"CB")
    x=L+51
    for title,url in (("日表索引",BASE+"index.csv"),("8 月 13 日原表",dayurl("2026-08-13")),
                      ("9 月 18 日原表",dayurl("2026-09-18")),("字段定义",DICTIONARY),("官方汇总代码",TABLEAU)):
        x+=link(x,759,title,url)+19
    c.showPage()

def second():
    head(2,"历史换乘回放","不知道发车时刻，还能判断换乘吗？")
    lines(L,109,["红线发车代理缺失时，把这班车的发车时间保留在前后两站到站时刻之间。列出可能最先赶上的",
                 "所有列车，再看它们到达 South Station 的时间。即使发车时间未知，目的站时刻也可能唯一。"],size=11)
    section(162,"03","一条可亲自回放的换乘")
    lines(L,184,["10 月 15 日 06:52:41，绿线 E 支线 77745156 到达 Park Street。两条路线都前往 South Station。"])
    table(200,("上车站","换乘用时","到达红线站台","候选红线车次","到达终点"),
          (("Park Street","133 秒","06:54:54","77871378","06:58:17"),
           ("Downtown Crossing","322 秒","06:58:03","77871058","07:01:25")),
          (11,152,234,350,447),(130,75,100,85,66),height=26)
    lines(L,296,["前一班车最晚在 06:53:37 离开 Park Street。下一班 77871378 最早也要 06:55:33 才能离开。",
                 "因此按默认换乘用时能赶上它。若走地下通道去下一站，该车的发车代理为 06:57:53，早了 10 秒。",
                 "若直接删除发车时间为空的记录，第一种方案就查不到候选列车。"],size=9.9,color=muted)
    section(365,"04","23,303 条历史到站记录，可以确定多少")
    text(L,386,"10 月 15 日至 12 月 30 日，77 天中有 62 天符合绿线东行 06:00 至 22:00 之前的到站条件。",10)
    x=L
    for n,shade in ((16127,green),(7105,"#ABBFC2"),(71,gold)):
        w=n/23303*WIDTH
        rect(x,401,w,18,shade);x+=w
    for dx,n,s,shade in ((0,"16,127","目的站时刻唯一",green),(183,"7,105","多种可能，均不足 30 分钟",ink),
                         (389,"71","可能或一定达到上限",gold)):
        text(L+dx,449,n,19,"B",shade)
        text(L+dx,466,s,9.4,"C",muted)
    lines(L,492,["为何不直接填一个估计值？把上半年分组中位停站时长用于断点前 11,006 条有参考值的换乘，",
                 "341 条的目的站时刻会算错，其中 167 条至少差 5 分钟。完整范围仍让 8,108 条有唯一结果。",
                 "范围包含参考值由模型保证，不能据此估算断点之后的真实准确率。"],size=10.1)
    section(560,"05","本站多花 13 秒、通道少花 13 秒，谁更快就不确定了")
    lines(L,584,["所有记录共用同一份日时刻表，每班红线在同站只取一个发车时刻。按 30 分钟封顶，本站方案",
                 "的平均用时少 24.80 至 122.87 秒。若每次本站多花 13 秒、通道少花 13 秒，两种排序都能成立。",
                 "结果仅限档案模型。通道换乘在官方表中标为轮椅不可达，拥挤、步速和实际关门时刻均未测量。"],size=10.2)
    rect(L,642,WIDTH,85,paper)
    text(L+13,663,"如何复核",10.5,"CB",green)
    lines(L+13,682,["全网逐日页可导出任一区间的计数，换乘页可回放 53,825 条记录。另一套程序独立核对了",
                     "322,950 个时间端点与 576 份共用时刻表，均吻合。没有测量乘客的真实节时或运营成效。",
                     "AI 团队完成选题、取证、编程、计算、复核及界面。项目组织者确定工作目标和质量要求。"],
          size=9.4,width=WIDTH-26,spacing=15)
    text(L,757,"核对原件",8.4,"CB")
    x=L+51
    for title,url in (("10 月 15 日原表",dayurl("2026-10-15")),("站内换乘字段",GTFS),
                      ("年度换乘表","https://performancedata.mbta.com/lamp/gtfs_archive/2026/transfers.parquet")):
        x+=link(x,757,title,url)+22
    c.showPage()

def verify():
    with (ROOT/"data/interval/comparisons.csv").open(encoding="utf-8") as f:
        row=next(r for r in csv.DictReader(f) if r["period"]=="after_holdout" and r["scenario"]=="interval")
        assert (row["n"],row["park_identified"],row["park_guaranteed"])==("23303","16127","23232")
    with (ROOT/"data/monitor/alerts.csv").open(encoding="utf-8") as f:
        rows=list(csv.DictReader(f))
        assert len(rows)==140 and {(r["service_date"],r["longest"]) for r in rows if r["day95"]=="0"}=={("2026-08-13","123"),("2026-09-18","81")}
    with (ROOT/"data/network/breakpoint.json").open() as f:assert json.load(f)["missing_sequence"]==28230
    evidence=json.loads((ROOT/"review/validity/shared_crosscheck.json").read_text())
    assert not evidence["discrepancies"] and evidence["counts"]["stored_schedules_replayed"]==576


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fonts",type=Path,default=Path("C:/Windows/Fonts"))
    p.add_argument("--out",type=Path,default=ROOT/"output/pdf/Transit-brief.pdf")
    a=p.parse_args();verify()
    a.out.parent.mkdir(exist_ok=True,parents=True)
    for name,filename in (("C","msyh.ttc"),("CB","msyhbd.ttc"),("A","arial.ttf"),("B","arialbd.ttf")):
        pdfmetrics.registerFont(TTFont(name,str(a.fonts/filename),subfontIndex=0))
    c=Canvas(str(a.out),pagesize=A4,invariant=1,pageCompression=1)
    c.setTitle("波士顿地铁档案核验 | 站间时间与历史换乘")
    c.setAuthor("Independent transit data review")
    first();second();c.save()
    print("Saved",a.out.name,a.out.stat().st_size)

