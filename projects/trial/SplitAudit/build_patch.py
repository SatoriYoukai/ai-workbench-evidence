"""Build a small proposed patch against NASLib 8cb5d2b from the pinned local snapshot.
No upstream Python is imported. Existing working trees are untouched."""
from pathlib import Path
import hashlib,difflib,subprocess,tempfile,ast
ROOT=Path(__file__).resolve().parent
SUB=Path('naslib/search_spaces/nasbench201')
OLD=ROOT.parent/'literature/nas/dev'/SUB/'graph.py.txt'
HOOK="""        if (dataset in ("cifar10-valid", "cifar100", "ImageNet16-120")
                and metric in (Metric.VAL_ACCURACY, Metric.VAL_LOSS,
                               Metric.TEST_ACCURACY, Metric.TEST_LOSS)):
            from .split_metric import split_metric
            return split_metric(dataset, metric.name,
                                query_results[dataset][metric_to_nb201[metric]],
                                epoch, full_lc)

"""
def generate():
    assert hashlib.sha256(OLD.read_bytes()).hexdigest()=='41743f2dffa59b78a19dd5dbe42bfa83708d63da11a3141197a6ed253766b7e0'
    src=OLD.read_text(encoding='utf8')
    marker='        if full_lc and epoch == -1:\n'
    assert src.count(marker)==1
    fixed=src.replace(marker,HOOK+marker)
    ast.parse(fixed)
    helper=(ROOT/'split_metric.py').read_text(encoding='utf8')
    if not helper.endswith('\n'):helper+='\n'
    graph=(SUB/'graph.py').as_posix();side=(SUB/'split_metric.py').as_posix()
    diff='diff --git a/'+graph+' b/'+graph+'\n'
    diff+=''.join(difflib.unified_diff(src.splitlines(True),fixed.splitlines(True),'a/'+graph,'b/'+graph,n=2))
    diff+='diff --git a/'+side+' b/'+side+'\nnew file mode 100644\n'
    diff+=''.join(difflib.unified_diff([],helper.splitlines(True),'/dev/null','b/'+side,n=2))
    patch=ROOT/'naslib-8cb5d2b-split.patch'
    if patch.exists():assert patch.read_bytes()==diff.encode()
    else:patch.write_bytes(diff.encode())
    with tempfile.TemporaryDirectory() as d:
        base=Path(d)
        (base/SUB).mkdir(parents=True)
        (base/graph).write_bytes(src.encode())
        for options in (['--check'],[]):
            subprocess.run(['git','apply',*options,str(patch)],cwd=d,check=True)
        assert (base/graph).read_text(encoding='utf8')==fixed
        assert (base/side).read_text(encoding='utf8')==helper
    print('patch parsed and applied exactly to the pinned graph in an isolated temporary directory')
if __name__=='__main__':generate()
