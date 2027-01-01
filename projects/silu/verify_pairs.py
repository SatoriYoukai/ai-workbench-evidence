"""Rerun the two supplements on CPU and compare against the original archive."""
import json
import math
from pathlib import Path
import subprocess
import sys

src=Path(__file__).resolve().parent/'experiments'


def read(program,archive):
    print('运行',program,flush=True)
    run=subprocess.run([sys.executable,'-IB','-X','utf8',str(src/program)],cwd=src,
                       capture_output=True,text=True,encoding='utf8')
    if run.returncode:
        print(run.stderr)
        raise RuntimeError('复算未完成。需要 Python、NumPy、SciPy 和 mpmath，不会自动修改环境。')
    return json.loads(run.stdout),json.loads((src/archive).read_text('utf8'))


def main():
    values,archive=read('paired_flow.py','pairs.json')
    assert len(values)==len(archive)==2
    for current,saved in zip(values,archive):
        assert all(current[n]==saved[n] for n in ('width','T','loss'))
        assert current['match_abs']<1e-9
        delta=max(abs(x-y) for x,y in zip(current['initial'],saved['initial']))
        for side in ['P','Z']:
            v=current[side]['observations']
            w=saved[side]['observations']
            assert len(v)==len(w)==8
            for x,y in zip(v,w):
                for name in ('radius_ratio','silu_over_opt','relu_over_opt','special_u','special_b'):
                    assert math.isfinite(x[name])
                    delta=max(delta,abs(x[name]-y[name])/max(1.,abs(y[name])))
            print('  宽',current['width'],side,'末次同权 ReLU 间隔占最优值 %.6f%%'%(100*v[-1]['relu_over_opt']))
        assert delta<2e-5
        print('  与存档的最大缩放差 %.3g'%delta)
    values,archive=read('kernel_pair.py','kernel_pair.json')
    assert len(values)==len(archive)==2
    for x,y in zip(values,archive):
        assert all(x[n]==y[n] for n in ('precision','ordinary_groups','copies','special','statistics','shifts'))
        assert float(x['max_scaled_discrepancy'])<1e-150
        assert float(x['moment_max'])<1e-160
        print(' ',x['precision'],'位内部计算，初始化各项最大缩放差',x['max_scaled_discrepancy'])
    print('完成。第二项只核对初始化，内部求解保留的精度高于存档显示位数。')


if __name__=='__main__':
    main()
