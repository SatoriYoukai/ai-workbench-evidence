"""Static scientific figure for the archived and corrected Figure 2 correlations."""
import csv,math,os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/'Replay'))
from figure import font,mpl,plt,INK,FAINT,GRID,LIGHT,TEAL,ORANGE,Line2D,Rectangle,DSS,NAMES
def main():
    with (ROOT/'evidence/figure2_scipy.csv').open(encoding='utf8') as f:
        rows={(r['dataset'],r['proxy']):r for r in csv.DictReader(f)}
    assert len(rows)==39
    names=['nwot','jacov','synflow','params','epe_nas','l2_norm','flops','snip','grad_norm','grasp','fisher','zen','plain']
    assert set(names)==set(k for d,k in rows)
    names.sort(key=lambda x:-sum(float(rows[d,x]['validation_raw']) for d in DSS))
    fig=plt.figure(figsize=(13,8.1),dpi=100)
    def label(x,y,val,size=10.4,bold=False,align='left',color=INK):
        fig.text(x,y,val,fontsize=size,fontproperties=font(size,bold),ha=align,va='center',color=color)
    def barline(y):
        fig.add_artist(Line2D([.034,.966],[y,y],transform=fig.transFigure,color=GRID,lw=.8))
    label(.04,.95,'改用验证分后，三个任务的第一名仍是 NWOT',20,True)
    label(.963,.949,'NAS-Bench-201   /   图 2 复算',11,True,'right',TEAL)
    label(.04,.901,'13 个代理指标与架构准确率的 Spearman 秩相关。原版对照测试分，更正后对照验证分。横条为更正后减原版的变化。',10.7,False,'left',FAINT)
    barline(.868)
    label(.042,.77,'代理指标',10.4,True)
    for i,n in enumerate(names):
        y=.716-i*.046
        if i==0:fig.add_artist(Rectangle((.034,y-.021),.932,.042,transform=fig.transFigure,facecolor='#e1f2ef',lw=0,zorder=-1))
        elif i%2==0:fig.add_artist(Rectangle((.034,y-.021),.932,.042,transform=fig.transFigure,facecolor=LIGHT,lw=0,zorder=-1))
        label(.042,y,n.upper() if n in ['nwot','grasp','snip'] else n,10.7,i==0,'left',TEAL if i==0 else INK)
    for j,ds in enumerate(DSS):
        left=.155+.274*j
        label(left+.121,.823,NAMES[j],12,True,'center')
        label(left+.043,.77,'原版',10.2,False,'right',FAINT)
        label(left+.107,.77,'更正',10.2,False,'right',FAINT)
        label(left+.242,.77,'变化',10.2,False,'right',FAINT)
        axis=left+.168
        fig.add_artist(Line2D([axis,axis],[.144,.74],transform=fig.transFigure,color='#9db0ba',lw=.7))
        for i,n in enumerate(names):
            y=.716-i*.046
            r=rows[ds,n];old,new,diff=[float(r[k]) for k in ('source','validation_raw','raw_delta')]
            color=TEAL if diff>0 else ORANGE
            label(left+.043,y,f'{old:.3f}',10.5,i==0,'right')
            label(left+.107,y,f'{new:.3f}',10.5,i==0,'right')
            width=.034*diff/.018
            fig.add_artist(Rectangle((axis+min(0,width),y-.006),abs(width),.012,transform=fig.transFigure,facecolor=color,lw=0))
            digits=5 if abs(diff)<.00005 else 4
            label(left+.257,y,f'{diff:+.{digits}f}',9.2,abs(diff)>.017,'right',color)
    barline(.121)
    label(.04,.085,'各格取原论文 10 个种子的平均值，每个种子 1,000 个位置。保留同一批样本和预测值，只更换对应标签。39 格都复现原图的两位小数。',10,False,'left',FAINT)
    label(.04,.045,'横条共用同一尺度，方向不表示指标好坏。差值由未取整的数值计算。最大绝对变化出现在 ImageNet16-120 的 GRASP。',10,False,'left',FAINT)
    fig.savefig(ROOT/'evidence/figure2.png',dpi=150)
    fig.savefig(ROOT/'evidence/figure2.svg',metadata={'Date':None})
    plt.close(fig)
if __name__=='__main__':main()

