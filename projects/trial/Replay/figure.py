"""Static scientific figure from the scored CSV files, with a machine-readable row key."""
import csv,math,os,sys
from pathlib import Path
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[key]='1'
ROOT=Path(__file__).resolve().parent
os.environ['MPLCONFIGDIR']=str(ROOT.parent/'tmp/mpl')
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.ticker import MaxNLocator
from matplotlib.patches import Rectangle
from matplotlib.lines import Line2D
from matplotlib.transforms import blended_transform_factory
mpl.rcParams.update({'svg.fonttype':'path','svg.hashsalt':'nb201-20270101','pdf.fonttype':42,'axes.unicode_minus':False})
NORMAL=Path(os.getenv('WINDIR','C:/Windows'))/'Fonts/msyh.ttc'
BOLD=NORMAL.with_name('msyhbd.ttc')
def font(size,bold):
    path=BOLD if bold else NORMAL
    return FontProperties(fname=str(path),size=size) if path.exists() else FontProperties(family='Noto Sans CJK SC',size=size,weight='bold' if bold else 'normal')
DSS=['cifar10','cifar100','ImageNet16-120']
NAMES=['CIFAR-10','CIFAR-100','ImageNet16-120']
MODES=['only_adj','only_zc','zc_and_adj']
LABELS=['架构编码','代理指标','两者合并']
SPLITS={'gate':'主样本','holdout':'复验样本','both':'主样本与复验样本','extension':'扩展样本','all':'全部历史种子','calibration':'校准样本'}
INK='#102e3c';FAINT='#4a6171';GRID='#d1dce3';LIGHT='#f1f6f8';TEAL='#006b6c';ORANGE='#9a431c'
def data(directory,filename):
    with (directory/filename).open(encoding='utf8') as f:
        return {(r['dataset'],r['mode']):r for r in csv.DictReader(f) if int(r['step'])==200}
def endpoints(low,hi,slack=.10):
    left=min(0,min(low));right=max(0,max(hi))
    gap=max(.001,right-left)
    return (left-slack*gap,right+slack*gap)
def signed(q):
    return ('+' if q>.0005 else '−' if q<-.0005 else '')+f'{abs(q):.3f}'
def draw(name):
    folder=ROOT/'results'/name
    a=data(folder,'absolute.csv');b=data(folder,'relative.csv')
    assert len(a)==9 and len(b)==6
    n=int(a[DSS[0],MODES[0]]['n'])
    rows=[a[ds,mode] for ds in DSS for mode in MODES]
    assert all(int(r['n'])==n for r in rows)
    activeplot=[]
    fig=plt.figure(figsize=(13.4,9.1),facecolor='white',dpi=112)
    def txt(x,y,s,size=10.4,bold=False,align='left',color=INK):
        return fig.text(x,y,s,ha=align,va='center',fontproperties=font(size,bold),color=color)
    def line(x1,y1,x2,y2,col=GRID,lw=.7):
        fig.add_artist(Line2D([x1,x2],[y1,y2],transform=fig.transFigure,color=col,lw=lw,zorder=-1))
    def backdrop(y,h):
        fig.add_artist(Rectangle((.031,y),.938,h,transform=fig.transFigure,color=LIGHT,lw=0,zorder=-2))
    def axis(x,y,w,h,limits):
        ax=fig.add_axes([x,y,w,h],facecolor='none')
        ax.set(ylim=(0,1),xlim=limits)
        for side in ax.spines.values():side.set_visible(False)
        ax.set_yticks([])
        ax.xaxis.set_major_locator(MaxNLocator(nbins=5,steps=[1,2,2.5,5,10]))
        ax.tick_params(axis='x',length=0,pad=2,labelsize=9,labelcolor=FAINT)
        ax.grid(axis='x',lw=.52,color=GRID)
        ax.axvline(0,color=FAINT,lw=1,ls=':')
        return ax

    txt(.04,.955,'按验证集重新搜索后，报告分数改变了多少？',21,True)
    txt(.96,.953,'NAS-Bench-201   /   BANANAS',11,True,'right',TEAL)
    txt(.04,.908,f'每个设置使用相同的 {n} 个随机种子，每次入选 200 个架构记录。分数为最终赢家的平均测试准确率，所有差值单位均为百分点。',11,False,'left',FAINT)
    line(.034,.88,.966,.88,INK,1.2)
    for x,h,align in [(.042,'数据集','left'),(.173,'预测器输入','left'),(.322,'原版 %','right'),(.395,'更正后 %','right'),(.539,'原版减更正后 · 95% 区间','center'),(.731,'总差值','right'),(.851,'同一名单重选','right'),(.958,'提案改变','right')]:
        txt(x,.855,h,10,True,align)
    allrows=[];area=(.398,.825)
    for i in range(3):
        for j in range(3):
            allrows.append(.795-.143*i-.045*j)
    backdrop(.533,.131)
    chart=axis(.421,area[0],.232,area[1]-area[0],endpoints([float(r['lo']) for r in rows],[float(r['hi']) for r in rows]))
    for i,ds in enumerate(DSS):
        y=allrows[3*i+1]
        txt(.042,y,NAMES[i],10.2,True)
        for j,mode in enumerate(MODES):
            num=3*i+j;y=allrows[num];yy=(y-area[0])/(area[1]-area[0]);r=rows[num]
            txt(.173,y,LABELS[j],10.8,j==2)
            txt(.322,y,f"{float(r['published']):.3f}",10.5,False,'right')
            txt(.395,y,f"{float(r['clean']):.3f}",10.5,False,'right')
            mean,lo,hi=map(float,(r['mean'],r['lo'],r['hi']))
            chart.plot([lo,hi],[yy,yy],lw=2.2,color=TEAL,solid_capstyle='round')
            chart.scatter([mean],[yy],s=32,color=TEAL,zorder=3)
            txt(.731,y,signed(mean),10.7,True,'right',TEAL)
            txt(.851,y,signed(float(r['selection_component'])),10.5,False,'right')
            txt(.958,y,signed(float(r['proposal_component'])),10.5,False,'right')
            assert abs(mean-float(r['selection_component'])-float(r['proposal_component']))<1e-9
        if i<2:line(.04,y-.026,.96,y-.026)
    txt(.04,.339,'合并代理指标后，比只用架构编码高多少？',14,True)
    txt(.958,.338,'○  原版均值          ◆  更正后均值',10,False,'right',FAINT)
    for x,h in [(.671,'原版优势'),(.786,'更正后优势'),(.956,'优势变化及 95% 区间')]:
        txt(x,.296,h,10,True,'right')
    d=[b[ds,'zc_and_adj'] for ds in DSS]
    raw=[float(r['old_mean']) for r in d];clean=[float(r['clean_mean']) for r in d]
    box=axis(.205,.147,.35,.133,endpoints(raw+clean,raw+clean,.16))
    for i,ds in enumerate(DSS):
        y=.257-.044*i;yy=(y-.147)/.133;r=d[i]
        txt(.042,y,NAMES[i],10.2,True)
        box.plot([raw[i],clean[i]],[yy,yy],lw=1.7,color=FAINT)
        box.scatter([raw[i]],[yy],s=50,facecolors='white',edgecolors=FAINT,lw=1.5,zorder=3)
        box.scatter([clean[i]],[yy],s=38,marker='D',c=TEAL,zorder=4)
        txt(.671,y,signed(raw[i]),10.7,False,'right',FAINT)
        txt(.786,y,signed(clean[i]),10.7,True,'right',TEAL)
        txt(.956,y,signed(float(r['mean']))+'  ['+signed(float(r['lo']))+', '+signed(float(r['hi']))+']',10.3,False,'right')
    line(.04,.106,.96,.106)
    txt(.04,.080,'同一名单重选先固定旧搜索试过的架构，改按验证分挑赢家。再改成按验证分逐批训练预测器，得到提案改变的贡献。',10.1,False,'left',FAINT)
    txt(.04,.049,f'{SPLITS[name]}。每个区间按整组种子配对重采样 20,000 次，反映随机种子差异。原版列取重放成绩。优势变化为更正后减原版。',10.1,False,'left',FAINT)
    fig.savefig(folder/'comparison.png',dpi=150)
    fig.savefig(folder/'comparison.svg',metadata={'Date':None})
    plt.close(fig)
if __name__=='__main__':
    for n in sys.argv[1:]:draw(n)
