"""One-core run. Scan daily source files, compare the raw day totals, then verify candidate source rows."""
import os,sys,time
if os.name=="nt":
    import ctypes
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    cpu=ctypes.c_size_t()
    system=ctypes.c_size_t()
    handle=ctypes.c_void_p(-1)
    if kernel.GetProcessAffinityMask(handle,ctypes.byref(cpu),ctypes.byref(system)):
        selected=cpu.value&(-cpu.value)
        if kernel.SetProcessAffinityMask(handle,ctypes.c_size_t(selected)):
            print("Using one logical processor.",flush=True)
from tests import check
from stop_scan import implementation
from rollup import rollup,raw_check
from verify_raw import verify
from compare import compare
from supplement import supplement
if __name__=="__main__":
    for action in [check,implementation,rollup,raw_check,verify,compare,supplement]:
        print(action.__name__,"start",flush=True)
        t=time.perf_counter()
        action()
        print(action.__name__,"finished",round(time.perf_counter()-t,2),"seconds",flush=True)


