"""Proposed upstream NASLib split-isolation tests for the 200-epoch release.

No arguments: check synthetic positive and negative controls only, stdlib.
--upstream: call an installed NASLib graph.query API with synthetic inputs.
The second mode needs the development API, including instantiate_model=False.
The synthetic records intentionally have distinct endpoint and mixed scores.
These are proposed contracts, not observations of an uninstalled release.
"""
import argparse
import math
from types import SimpleNamespace

DATA = ('cifar10', 'cifar100', 'ImageNet16-120')
KEY = '|nor_conv_3x3~0|+|nor_conv_3x3~0|nor_conv_3x3~1|+|nor_conv_3x3~0|nor_conv_3x3~1|nor_conv_3x3~2|'
METRICS = ('VAL_ACCURACY', 'VAL_LOSS', 'TEST_ACCURACY', 'TEST_LOSS')
MISSING = (NotImplementedError, ValueError)


def fixture(ds, variant):
    """Only one partition is perturbed in each variant."""
    val = 71 if variant != 'val' else 76
    test = 83 if variant != 'test' else 89
    merged = 61 if variant != 'mixed' else 67
    validation = [30.0+i/10 for i in range(199)] + [float(val)]
    if ds == 'cifar10':
        observed = validation + [float(test)]
    else:
        observed = [float(merged)]*200 + [float(val), float(test)]
    row = dict(eval_acc1es=observed, eval_losses=[1-y/100 for y in observed],
               train_acc1es=[50.0]*200, train_losses=[0.5]*200)
    return row, validation, val, test


def normalize(ds):
    return 'cifar10-valid' if ds == 'cifar10' else ds


def test_api(query):
    failures = []
    checks = 0
    def expect(cond, name):
        nonlocal checks
        checks += 1
        if not cond:
            failures.append(name)
    for ds in DATA:
        for variant in ('none', 'test', 'val', 'mixed'):
            row, validation, val, test = fixture(ds, variant)
            def call(metric, **config):
                return query(ds, metric, row, **config)
            prefix = f'{ds}/{variant}'
            for metric in METRICS:
                name = prefix + '/' + metric
                isval = metric.startswith('VAL')
                loss = metric.endswith('LOSS')
                target = val if isval else test
                if loss:
                    target = 1-target/100
                # A real API must return the requested endpoint by default.
                value = call(metric)
                expect(math.isclose(value,target,rel_tol=0,abs_tol=1e-12), name + ' default')
                # Explicit last training epoch must not return a mixed split.
                try:
                    value = call(metric, epoch=199)
                except MISSING:
                    expect(not (ds=='cifar10' and isval), name+' unavailable final epoch')
                else:
                    expect(math.isclose(value,target,rel_tol=0,abs_tol=1e-12), name+' final')
                if ds=='cifar10' and isval:
                    scores = [1-y/100 for y in validation] if loss else validation
                    expect(list(call(metric,full_lc=True)) == scores, name+' full validation curve')
                    expect(list(call(metric,full_lc=True,epoch=17)) == scores[:17], name+' prefix')
                    expect(call(metric,epoch=9) == scores[9], name+' early epoch')
                else:
                    # No independent intermediate data exists for this split.
                    try:
                        result = call(metric,full_lc=True)
                    except MISSING:
                        expect(True, name+' unavailable full curve')
                    else:
                        result = list(result)
                        finite = [x for x in result if x is not None and math.isfinite(x)]
                        expect(len(finite)==1 and math.isclose(finite[0],target),
                               name+' unavailable epochs leaked')
                    for kwargs in ({'epoch':9},{'epoch':17,'full_lc':True}):
                        try:
                            result = call(metric,**kwargs)
                        except MISSING:
                            expect(True, name+' unavailable')
                        else:
                            vals = list(result) if 'full_lc' in kwargs else [result]
                            expect(not any(x is not None and math.isfinite(x) for x in vals),
                                   name+' unavailable early epochs')
            expect(call('TRAIN_ACCURACY') == 50.0, prefix+'/train unchanged')
            expect(call('TRAIN_LOSS') == 0.5, prefix+'/train loss unchanged')
    return checks, failures


def synthetic_query(ds, metric, row, epoch=-1, full_lc=False, fixed=True):
    train = metric.startswith('TRAIN')
    key = ('train' if train else 'eval') + ('_losses' if metric.endswith('LOSS') else '_acc1es')
    curve = row[key]
    if fixed and not train:
        if ds == 'cifar10' and metric.startswith('VAL'):
            curve = curve[:-1]
        else:
            if full_lc or epoch not in (-1,199):
                raise NotImplementedError('Only a final point is available for this partition')
            return curve[-2 if metric.startswith('VAL') else -1]
    return curve[epoch] if not full_lc else curve if epoch==-1 else curve[:epoch]


def upstream(ds, metric, row, **config):
    # A lightweight stand-in avoids creating or training a network. Only
    # metadata exposed by the closed-over query implementation is needed.
    from naslib.search_spaces.core.query_metrics import Metric
    from naslib.search_spaces.nasbench201.graph import NasBench201SearchSpace
    graph = SimpleNamespace(instantiate_model=False, get_hash=lambda:(2,2,2,2,2,2), max_epoch=199)
    api = {'nb201_data':{KEY:{normalize(ds):row}}}
    return NasBench201SearchSpace.query(graph, getattr(Metric,metric), ds, dataset_api=api, **config)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--upstream',action='store_true')
    args = p.parse_args()
    n, failures = test_api(synthetic_query)
    _, negative = test_api(lambda *a,**kw:synthetic_query(*a,**kw,fixed=False))
    if failures or not all(any(x.startswith(ds+'/') for x in negative) for ds in DATA):
        raise RuntimeError('fixture contract failed')
    print(f'Synthetic controls only: {n} assertions, {len(negative)} violations detected in mixed control')
    if args.upstream:
        count, failures = test_api(upstream)
        print(f'Installed API: {count} assertions, {len(failures)} violations')
        if failures:
            raise AssertionError('\n'.join(failures))


if __name__ == '__main__':
    main()
