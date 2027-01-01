from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from measure import *
X=np.linspace(-.6,-.4,30001)
for c in [[-.8463,8.64,178],[-.846,8.65,178],[-.846,8.7,178],[-.847,8.22,150],[-.8473,8.22,148],[-.849,7.67167493,120.2968628]]:
    eval_batch(X,[[-.474,8,-250],c])
