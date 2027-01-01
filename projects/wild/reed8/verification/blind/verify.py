"""Read the evidence only. Does not import the Reed implementation."""
from pathlib import Path
from hashlib import sha256
import json
import sys

root = Path(__file__).resolve().parent
pinned = '0c7b4d355335a2670370750fb7ea314eb8afe26023f38f193c0002ea26610e71'
digest = lambda b: sha256(b).hexdigest()


def compare(expected, observed):
    different = abs(len(expected) - len(observed))
    first = None
    for i, (u, v) in enumerate(zip(expected, observed)):
        if u != v:
            different += 1
            if first is None:
                first = i
    if different and first is None:
        first = min(len(expected), len(observed))
    return different, first


def verify(dirname):
    if not __debug__:
        raise ValueError('Do not disable Python assertions')
    seal = (root / 'commitment.json').read_bytes()
    assert digest(seal) == pinned
    for filename, known in json.loads(seal)['sha256'].items():
        assert digest((root / filename).read_bytes()) == known, filename
    manifest = json.loads((root / 'manifest.json').read_bytes())
    folder = root / dirname
    report_raw = (folder / 'report.json').read_bytes()
    report = json.loads(report_raw)
    assert report['seal'] == pinned
    assert digest((root / 'run.cjs').read_bytes()) == report['runnerHash']
    total = 0
    for i,(spec,res) in enumerate(zip(manifest['runs'],report['runs'],strict=True)):
        label = f"{i+1:02d}-{spec['id']}"
        assert all(spec[k] == res[k] for k in spec) and res['label'] == label
        assert res == json.loads((folder / f'{label}.result.json').read_bytes())
        expected = (root / 'inputs' / (spec['id'] + '.bin')).read_bytes()
        observed = (folder / f'{label}.bin').read_bytes()
        count, first = compare(expected, observed)
        assert count == res['diffCount'] == 0 and first is None, (label,count,first)
        assert digest(expected) == digest(observed) == res['gotHash'] == res['expectedHash']
        assert len(observed) == res['n'] == res['gotLength'] and res['match']
        if spec['id'] in ('spi', 'lcd'):
            decoded = json.loads((folder / f'{label}.json').read_bytes())
            ref = manifest['oracle'][spec['id']]
            assert decoded['match'] and res['decodedMatch']
            if spec['id']=='lcd':
                assert decoded['text']==ref['text'] and decoded['edges']==ref['edges']
            else:
                assert decoded['frames']==ref
        # Negative controls modify copies in memory. File evidence is left intact.
        k = len(observed)//2
        corrupt = observed[:k] + bytes([observed[k]^0x80]) + observed[k+1:]
        assert compare(expected,corrupt)==(1,k)
        assert compare(expected,observed[:-1])==(1,len(observed)-1)
        total += len(observed)
        print(label,len(observed),'match')
    assert report['totalPoints'] == total and report['passed'] == len(manifest['runs'])
    assert all(all(res[k]==spec[k] for k in spec) for spec,res in
               zip(manifest['probes'],report['probes'],strict=True))
    print('Passed',report['passed'],'calls,',total,'points. Negative controls OK.')
    print('report.json SHA-256',digest(report_raw))


if __name__ == '__main__':
    verify(sys.argv[1] if len(sys.argv)>1 else 'first')
