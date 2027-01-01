"""Run the three accompanying CPU checks in place, without modifying saved outputs."""
from pathlib import Path
import json
import math
import subprocess
import sys

base=Path(__file__).resolve().parent/'experiments'
checks=(('compress.py','compression-results.json'),('two_flow.py','flow-results.json'),('four_flow.py','four-flow-results.json'))


def main():
    for program, archive in checks:
        print("运行",program,flush=True)
        run=subprocess.run([sys.executable,'-IB','-X','utf8',str(base/program)],
                           cwd=base,capture_output=True,text=True,encoding='utf8')
        if run.returncode:
            print(run.stderr)
            print("复算中止。三个实验需要 Python 3.10 或更新版本及 NumPy、SciPy。本程序不自动安装软件。")
            return run.returncode
        result=json.loads(run.stdout)
        original=json.loads((base/archive).read_text('utf8'))
        if program=='compress.py':
            if len(result)!=len(original):
                raise RuntimeError("样例数量不同")
            # SVD may select different generators across systems. Rely on the script's
            # assertions for the statistics actually promised by each construction.
            for a,b in zip(result,original):
                for k in ('test','widths_before','widths_after'):
                    if a[k]!=b[k]:
                        raise RuntimeError("压缩方案或维度不符")
                print(" ",a['test'],a['widths_before'],"→",a['widths_after'],
                      "总核最大绝对差 %.3g"%a['kernel'])
        else:
            if len(result['cases'])!=len(original['cases']):
                raise RuntimeError("样例数量不同")
            worst=0.
            for a,b in zip(result['cases'],original['cases']):
                if a['depth']!=b['depth'] or len(a['observations'])!=len(b['observations']):
                    raise RuntimeError("轨迹元信息不符")
                for x,y in zip(a['observations'],b['observations']):
                    for key in ('silu_over_opt','relu_over_opt','within_class_scatter','activation_cosines_silu'):
                        if key not in y:
                            continue
                        xv,yv=(x[key],y[key]) if isinstance(y[key],list) else ([x[key]],[y[key]])
                        if len(xv)!=len(yv): raise RuntimeError('维数不符')
                        for v,q in zip(xv,yv):
                            if not math.isfinite(v): raise RuntimeError('结果非有限值')
                            worst=max(worst,abs(v-q))
                print("  D =",a['depth'],"宽度",a.get('hidden_width',a.get('width')),
                      "末次 ReLU 间隔占最优值 %.6f%%"%(100*a['observations'][-1]['relu_over_opt']))
            print("  与存档的核心观测量最大绝对差 %.3g"%worst)
            if worst>2e-5:
                raise RuntimeError('偏差大于复算容差，需检查版本和运行日志')
        print("  全部 JSON 数值与存档相同" if result==original else "  核心检查通过，部分浮点数值或环境字段与存档有差异")
    print("完成。数值复算仅用于检查程序和有限样例。")
    return 0


if __name__=='__main__':
    sys.exit(main())
