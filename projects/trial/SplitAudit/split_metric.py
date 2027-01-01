"""Safely select an evaluation metric for the pinned NASLib 200-epoch NB201 curves.
Call only for the supported datasets and validation/test accuracy or loss.
The CIFAR-10 test endpoint is for the 25k-training protocol.
"""
def split_metric(dataset, metric_name, values, epoch=-1, full_lc=False):
    if dataset not in ('cifar10-valid', 'cifar100', 'ImageNet16-120'):
        raise ValueError('Unknown NB201 split layout')
    if metric_name not in ('VAL_ACCURACY', 'VAL_LOSS', 'TEST_ACCURACY', 'TEST_LOSS'):
        raise ValueError('Not a validation/test score')
    c10 = dataset == 'cifar10-valid'
    if len(values) != (201 if c10 else 202):
        raise ValueError('Unknown NB201 200-epoch curve layout')
    val = metric_name.startswith('VAL_')
    if c10 and val:
        if full_lc:
            if epoch == -1:
                return values[:200]
            if 0 <= epoch <= 200:
                return values[:epoch]
            raise ValueError('A prefix contains between 0 and 200 epochs')
        if epoch == -1:
            return values[199]
        if 0 <= epoch < 200:
            return values[epoch]
        raise ValueError('Validation uses zero-based epoch indices 0 to 199')
    if full_lc or epoch not in (-1, 199):
        raise NotImplementedError('Only the final score is available for this split')
    return values[-2 if val else -1]
