"""Verify NASLib zero-cost labels against raw numeric buffers, without pickle.

No architecture-level validation or held-out values are emitted. Source text
is inspected as syntax only. Index comparisons do not by themselves prove
the semantic order of validation vs test splits.
"""
from pathlib import Path
from itertools import product, groupby
from math import isfinite, fsum, comb
from struct import unpack_from
import ast
import hashlib
import json
import re

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / 'nas_data'
DOC = HERE.parent / 'literature' / 'nas'
SOURCE = 'naslib/search_spaces/nasbench201/conversions.py.txt'
ARCHOPS = ['skip_connect', 'none', 'nor_conv_3x3', 'nor_conv_1x1', 'avg_pool_3x3']
EDGES = ((1, 2), (1, 3), (1, 4), (2, 3), (2, 4), (3, 4))
ZC_SHA = '9c42b5b371a20411314d57b11da2e7cfe97398163ed9fe14cbeb6b6dadbfad45'
SPEC = {
    'cifar10': ('c10', 201, '49f02bf89ccfe085c7f7aa0f90262d6e030adfedb1ec97fa3053a6c54886114f'),
    'cifar100': ('c100', 202, '3aa14de7bef8056d9dc10cc989434d62083ca70e2943ffccaec8c437e8a0f820'),
    'ImageNet16-120': ('im', 202, '8795cad8ba9b0095497ceed7468a49cb7a250d6504e75c79bf12b72b317996ce'),
}


def check(condition, label):
    if not condition:
        raise ValueError(label)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def source_check():
    results = {}
    for branch in ('orig', 'dev'):
        raw = (DOC / branch / SOURCE).read_bytes()
        check(len(raw) < 30000, 'conversion source length')
        body = ast.parse(raw.decode('utf-8-sig')).body
        fields = {x.targets[0].id: ast.literal_eval(x.value) for x in body
                  if isinstance(x, ast.Assign) and isinstance(x.targets[0], ast.Name)
                  and x.targets[0].id in ('EDGE_LIST', 'OP_NAMES_NB201')}
        check(fields == {'EDGE_LIST': EDGES, 'OP_NAMES_NB201': ARCHOPS}, branch + ' mapping')
        results[branch] = sha(raw)
    return results


def original_key(indices):
    # Build the original cell directly in (destination, source) order.
    network = {edge: ARCHOPS[i] for edge, i in zip(EDGES, indices)}
    stages = []
    for dst in (2, 3, 4):
        labels = [f'{network[(src, dst)]}~{src - 1}' for src in range(1, dst)]
        stages.append('|' + '|'.join(labels) + '|')
    return '+'.join(stages).encode('ascii')


def strict(pairs):
    obj = dict(pairs)
    check(len(pairs) == len(obj), 'duplicate JSON key')
    # Keep only relevant metadata, avoiding accidental proxy lookups.
    return obj['val_accuracy'] if 'val_accuracy' in obj else obj


def read_zc():
    raw = (DATA / 'zc_nasbench201.json').read_bytes()
    check(sha(raw) == ZC_SHA, 'zero-cost source hash')
    obj = json.loads(raw, object_pairs_hook=strict)
    by_key = {original_key(x): str(x) for x in product(range(5), repeat=6)}
    check(len(by_key) == 15625, 'mapping injectivity')
    out = {}
    for tag in SPEC:
        check(set(obj[tag]) == set(by_key.values()), tag + ' key coverage')
        out[tag] = {k: obj[tag][v] for k, v in by_key.items()}
        check(all(isfinite(y) and 0 <= y <= 100 for y in out[tag].values()), tag + ' values')
    return out


def direct_bytes(tag):
    # Read only the literal protocol-3 strings and the inline double arrays.
    # The first eval_acc1es key gets memo entry 11. All other keys refer
    # back to that literal. Reject any different shape or record alignment.
    name, length, expected = SPEC[tag]
    raw = (DATA / (name + '.pickle')).read_bytes()
    check(sha(raw) == expected, 'curve source hash')
    arch = re.compile(rb'X(.\x00\x00\x00)(?=\|[a-z_0-9]+~0\|[+]\|)', re.S)
    curves = re.compile(rb'(X\x0b\x00\x00\x00eval_acc1esq\x0b|h\x0b)\](?:q.|r....)\('
                        + rb'((?:G.{8}){' + str(length).encode() + rb'})e', re.S)
    labels = list(arch.finditer(raw))
    arrays = list(curves.finditer(raw))
    check(len(labels) == len(arrays) == 15625, 'direct buffer counts')
    values = {}
    for j, (k, a) in enumerate(zip(labels, arrays)):
        end = labels[j+1].start() if j+1 < len(labels) else len(raw)
        check(k.end() < a.start() < a.end() < end, 'record alignment')
        check((a[1].startswith(b'X')) == (j == 0), 'unknown memo assignment')
        size = int.from_bytes(k[1], 'little')
        name = raw[k.end():k.end()+size]
        check(name.endswith(b'~2|') and name not in values, 'key')
        values[name] = {i: unpack_from('>d', raw, a.start(2)+9*i+1)[0]
                        for i in range(199, length)}
    return values


def reversals(rows):
    # Count strict preference reversals across all unordered pairs.
    # Accuracy rounded at 1e-5 percentage points to remove representation noise.
    pairs = sorted((round(v*1e5), round(w*1e5)) for v, w in rows)
    ranks = {y: i+1 for i, y in enumerate(sorted({y for x, y in pairs}))}
    tree = [0]*(len(ranks)+1)
    greater = lower = seen = 0
    def prefix(i):
        total = 0
        while i:
            total += tree[i]
            i -= i & -i
        return total
    for _, group in groupby(pairs, key=lambda x:x[0]):
        block = [ranks[b] for _, b in group]
        for i in block:
            greater += seen - prefix(i)
            lower += prefix(i-1)
        for i in block:
            seen += 1
            while i < len(tree):
                tree[i] += 1
                i += i & -i
    total = comb(len(rows), 2)
    return dict(all_pairs=total, reversed=greater, concordant=lower,
                tied_in_either=total-lower-greater,
                reversed_among_strict=greater/(greater+lower) if greater+lower else None)


def run():
    mapping = source_check()
    zc = read_zc()
    result = dict(mapping_source_hashes=mapping, json_sha256=ZC_SHA, datasets={})
    for tag, (k, length, expected) in SPEC.items():
        values = direct_bytes(tag)
        target = zc[tag]
        check(values.keys() == target.keys(), 'cross-source identity ' + k)
        stats = {}
        for i in range(199, length):
            rows = [(target[s], arr[i]) for s, arr in values.items()]
            errors = [abs(a-b) for a, b in rows]
            stats[i] = dict(exact=sum(a == b for a, b in rows),
                            close_1e5=sum(e < 1e-5 for e in errors),
                            mae_pp=fsum(errors)/len(rows), max_pp=max(errors),
                            pair_order=reversals(rows))
        check(stats[length-1]['exact'] == 15625, k + ' last entry identity failed')
        result['datasets'][tag] = dict(sha256=expected, rows=len(values), by_index=stats)
    return result


if __name__ == '__main__':
    info = run()
    payload = json.dumps(info, indent=2) + '\n'
    (HERE / 'zc_check.json').write_text(payload, encoding='utf-8')
    print(payload)
