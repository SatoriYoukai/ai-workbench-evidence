"""Offline method-level integration test, NOT a complete NASLib install.

Apply the pinned two-file diff to a private scratch copy. Compile only the
reviewed query method and conversion functions from fixed source hashes.
Rebuild Metric from the original auto() declarations. Both graph lookup
paths use minimal non-training objects. Read numeric buffers, not pickle.
"""
import ast
from collections import Counter
from enum import Enum
from itertools import product
import hashlib
import json
import math
from pathlib import Path
import re
from struct import iter_unpack
from subprocess import run
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import query_contract as q
import zc_check as z

FIX = HERE.parent/'SplitAudit'
DEV = z.DOC/'dev'
SUB = Path('naslib/search_spaces/nasbench201')
GRAPH = DEV/SUB/'graph.py.txt'
ENUM = DEV/'naslib/search_spaces/core/query_metrics.py.txt'
CONVERT = DEV/SUB/'conversions.py.txt'
PATCH = FIX/'naslib-8cb5d2b-split.patch'
SIDE = FIX/'split_metric.py'
PIN = {
    GRAPH:'41743f2dffa59b78a19dd5dbe42bfa83708d63da11a3141197a6ed253766b7e0',
    ENUM:'374d143f24c58a5be309e62f1c2742a871c20b0938d43f7b16db59e61bf0121b',
    CONVERT:'a342698119b3b048c74c04321067abfb56f6868b45f2ca0fef4d50b9f4c860cf',
    PATCH:'3e6402e369971424ac19d265801a3b7ba5af6f9725c21a2e1db322c5bf818346',
    SIDE:'68ad5baa9ecdf8e3f16b65df97ca4465cd779f8997b7679b05b0c3783b9e5f50',
}


def checked(path):
    buf = path.read_bytes()
    z.check(hashlib.sha256(buf).hexdigest()==PIN[path], 'source changed '+path.name)
    return buf


def prepare():
    src, patch = checked(GRAPH), checked(PATCH)
    with TemporaryDirectory(dir=HERE,prefix='applycheck_') as root:
        folder = Path(root)
        (folder/SUB).mkdir(parents=True)
        (folder/SUB/'graph.py').write_bytes(src)
        for args in (['--check'],[]):
            run(['git','-c','core.autocrlf=false','apply',*args,'-'],cwd=root,input=patch,check=True)
        applied = (folder/SUB/'graph.py').read_bytes()
        helper = (folder/SUB/'split_metric.py').read_bytes()
        z.check(helper.replace(b'\r\n',b'\n')==checked(SIDE), 'helper differs from patch content')
    return src,applied,helper


def compile_selected(text, allowed, namespace, cls=None):
    nodes = ast.parse(text).body
    if cls:
        nodes = next(n for n in nodes if isinstance(n,ast.ClassDef) and n.name==cls).body
    body = [n for n in nodes if isinstance(n,ast.FunctionDef) and n.name in allowed]
    z.check(set(n.name for n in body)==set(allowed) and len(body)==len(allowed),'functions')
    z.check(not any(n.decorator_list for n in body),'unexpected decorator')
    exec(compile(ast.Module(body=body,type_ignores=[]),'<pinned functions>','exec'),namespace)


def metric_enum():
    body = next(n.body for n in ast.parse(checked(ENUM)).body
                if isinstance(n,ast.ClassDef) and n.name=='Metric')
    labels = []
    for n in body:
        z.check(isinstance(n,ast.Assign) and isinstance(n.value,ast.Call)
                and n.value.func.id=='auto' and not n.value.args,'unexpected Enum')
        labels.append(n.targets[0].id)
    return Enum('Metric', labels)


def context(src, helper):
    metric = metric_enum()
    restricted = {f.__name__:f for f in (dict,str,int,bool,float,isinstance,zip,sorted,len,
                                          NotImplementedError,ValueError)}
    helpers = {'__builtins__':restricted}
    compile_selected(helper, ['split_metric'], helpers)
    module = SimpleNamespace(split_metric=helpers['split_metric'])
    def single_import(name, globals, locals, fromlist, level):
        z.check(name=='split_metric' and level==1 and fromlist==('split_metric',),'unexpected import')
        return module
    funcs = {'__builtins__':dict(restricted,__import__=single_import), 'Metric':metric}
    literals = ('EDGE_LIST', 'OP_NAMES_NB201','OPS_TO_NB201','OP_NAMES')
    for item in ast.parse(checked(CONVERT)).body:
        if isinstance(item,ast.Assign) and item.targets[0].id in literals:
            funcs[item.targets[0].id] = ast.literal_eval(item.value)
    compile_selected(checked(CONVERT), ['convert_naslib_to_str','convert_op_indices_to_str'],funcs)
    compile_selected(src,['query'],funcs,'NasBench201SearchSpace')
    return funcs


def fake(ctx,key,mounted):
    if not mounted:
        return SimpleNamespace(instantiate_model=False,get_hash=lambda:key,max_epoch=199)
    edges = {e:{'op':SimpleNamespace(get_op_name=ctx['OP_NAMES'][i])}
             for e,i in zip(ctx['EDGE_LIST'],key)}
    link = SimpleNamespace(op=SimpleNamespace(edges=edges))
    return SimpleNamespace(instantiate_model=True,edges={(2,3):link},max_epoch=199)


def call_with(ctx,mounted):
    obj = fake(ctx,(2,2,2,2,2,2),mounted)
    def run_query(ds,metric,row,**kwargs):
        api = {'nb201_data':{q.KEY:{q.normalize(ds):row}}}
        return ctx['query'](obj,ctx['Metric'][metric],ds,dataset_api=api,**kwargs)
    return run_query


def row_buffers(ds):
    short, n, expected = z.SPEC[ds]
    raw = (z.DATA/(short+'.pickle')).read_bytes()
    z.check(z.sha(raw)==expected, 'raw curve digest')
    keys = list(re.finditer(rb'X(.\x00\x00\x00)(?=\|[a-z_0-9]+~0\|[+]\|)',raw,re.S))
    loc = {}
    for label,code in (('eval_acc1es',11),('eval_losses',7)):
        i = bytes([code])
        pattern = (rb'(?:X\x0b\x00\x00\x00'+label.encode()+rb'q'+i+rb'|h'+i+
                   rb')\](?:q.|r....)\(((?:G.{8}){'+str(n).encode()+rb'})e')
        loc[label] = list(re.finditer(pattern,raw,re.S))
        z.check(len(loc[label])==len(keys)==15625,'raw count '+label)
    for idx,k in enumerate(keys):
        name = raw[k.end():k.end()+int.from_bytes(k[1],'little')].decode()
        end = keys[idx+1].start() if idx+1<len(keys) else len(raw)
        row = {}
        for label,arr in loc.items():
            m = arr[idx]
            z.check(k.end()<m.start()<m.end()<end,'alignment')
            row[label] = [value for op,value in iter_unpack('>cd',m[1])]
        yield name, row


def same(x,y):
    return x==y or math.isnan(x) and math.isnan(y)


def evaluate(ctx):
    keys = {z.original_key(idx).decode():idx for idx in product(range(5),repeat=6)}
    summary = {}
    for ds in q.DATA:
        counts = Counter()
        seen = set()
        for name, row in row_buffers(ds):
            z.check(name not in seen and name in keys, 'unknown or duplicate input')
            seen.add(name)
            arch = fake(ctx, keys[name], False)
            api = {'nb201_data':{name:{q.normalize(ds):row}}}
            for metric in q.METRICS:
                values = row['eval_acc1es' if metric.endswith('ACCURACY') else 'eval_losses']
                expected = values[199 if ds=='cifar10' else 200] if metric.startswith('VAL') else values[-1]
                actual = ctx['query'](arch,ctx['Metric'][metric],ds,dataset_api=api)
                z.check(same(actual,expected), 'endpoint mismatch')
                counts[metric] += 1
                if not math.isfinite(actual):
                    counts[metric+'_nonfinite'] += 1
        z.check(len(seen)==15625, 'missing code')
        summary[ds] = counts
    return summary


def main():
    orig, fixed, helper = prepare()
    report = {'scope':'Pinned query and conversion functions only. Synthetic graph shells. No training.',
              'hashes':{p.name:k for p,k in PIN.items()},'applied_graph':z.sha(fixed),'synthetic':{}}
    for tag, text in [('original',orig),('patched',fixed)]:
        ctx = context(text,helper)
        for mounted in (False,True):
            n,errors = q.test_api(call_with(ctx,mounted))
            z.check((not errors)==(tag=='patched'), 'control outcome')
            report['synthetic'][tag+'_'+('graph' if mounted else 'indices')] = {
                'assertions':n,'violations':len(errors),'default_errors':sum(e.endswith(' default') for e in errors)}
    report['native_endpoints'] = evaluate(ctx)
    payload = json.dumps(report, indent=2)+'\n'
    (HERE/'patch_check.json').write_text(payload,encoding='utf8')
    print(payload)


if __name__=='__main__':
    main()
