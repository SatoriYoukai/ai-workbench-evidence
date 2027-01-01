#!/usr/bin/env python3
"""Compare both DS1307 cases using the upstream pdtest and compiled runtc."""
# SPDX-License-Identifier: GPL-2.0-or-later
import argparse
import difflib
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def copy(path, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(path.read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sigrok-test', type=Path, required=True, help='Original sigrok-test checkout')
    parser.add_argument('--runtc', type=Path, help='Default: <sigrok-test>/decoder/runtc')
    parser.add_argument('--appdir', type=Path, help='Use extracted Linux AppImage libraries')
    parser.add_argument('--decoders', type=Path, help='Original decoders directory')
    parser.add_argument('--bundle', type=Path, default=Path(__file__).resolve().parent.parent)
    args = parser.parse_args()
    if not args.appdir and not args.decoders:
        parser.error('Supply --appdir or --decoders.')
    root = args.bundle.resolve()
    helpers = runpy.run_path(str(root / 'verify.py'))
    digest = helpers['digest']
    hours, rate, golden = (helpers[key] for key in ('HOURS', 'RATE', 'GOLDEN'))
    fixtures = args.sigrok_test / 'decoder'
    runtc = args.runtc or fixtures / 'runtc'
    captures = {'rtc_ds1307_200khz': helpers['OTHER'],
                'rtc_ds1307_500khz_sqw32khz_mode12h_pm': root.parent / 'examples/rtc.sr'}
    small, large = captures.keys()
    hashes = {
        'pdtest': '9e77c1f451962f20700a92639a85bb3a6fe0e2a0b89175d76d187b5a4ea2b315',
        'runtc.c': 'ac2d94bc695182a7a018687d1d1a20bae85238de4a95b6ee52e8059a1b3d62fa',
        'test/ds1307/test.conf': 'ec5af27f1f228b89c8fa2d0f192ffafb0b66a31c0ab6d4da621abb027f20edb2',
        f'test/ds1307/{small}.output': helpers['GOLDEN_200'],
        f'test/ds1307/{large}.output': helpers['GOLDEN_500'],
    }
    for filename, expected in hashes.items():
        require(digest(fixtures / filename) == expected, f'Unexpected {filename}')
    require(digest(captures[small]) == helpers['OTHER_SHA'], 'Unexpected 200 kHz input')
    require(digest(captures[large]) == helpers['CAPTURE_SHA'], 'Unexpected 500 kHz input')

    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    source = args.decoders
    if args.appdir:
        usr = args.appdir.resolve() / 'usr'
        source = source or usr / 'share/libsigrokdecode/decoders'
        runtime = str(usr / 'share/pyshared')
        env.update(LD_LIBRARY_PATH=str(usr / 'lib'), PYTHONHOME=runtime, PYTHONPATH=runtime)
    require(digest(source / 'ds1307/pd.py') == helpers['DECODER_SHA'], 'Unexpected decoder')

    with tempfile.TemporaryDirectory() as temp:
        base = Path(temp).resolve()
        dumps = base / 'sigrok-dumps/i2c/rtc_dallas_ds1307'
        for name, src in captures.items():
            copy(src, dumps / (name + '.sr'))
        tests = {}
        rows = {}
        for version in ('stock', 'updated'):
            suite = base / version / 'sigrok-test'
            decoder = suite / 'decoder'
            for filename in hashes:
                copy(fixtures / filename, decoder / filename)
            copy(runtc, decoder / 'runtc')
            binary = decoder / 'runtc'
            if not os.access(binary, os.X_OK):
                binary.chmod(0o755)
            require(digest(binary) == digest(runtc), 'runtc copy mismatch')
            if version == 'updated':
                helpers['apply_patch'](suite, golden)
            tests[version] = decoder / 'pdtest'
            rows[version] = (decoder / f'test/ds1307/{large}.output').read_text().splitlines()

        changed = [i for i, (a, b) in enumerate(zip(rows['stock'], rows['updated'])) if a != b]
        require(changed == [36, 37] and all(len(r) == 38 for r in rows.values()),
                f'Unexpected companion patch changes: {changed}')
        require(rows['updated'][36] == rows['stock'][36].replace('"RS: 0"', '"RS: 32768Hz"'),
                'Wrong RS change')
        require(rows['updated'][37] == rows['stock'][37].replace('08:39:41', '20:39:41'),
                'Wrong time change')
        for variant, patches in [('stock', []), ('hours', [hours]), ('rate', [rate]),
                                 ('both', [hours, rate])]:
            tree = base / 'variants' / variant
            helpers['copy_decoder_tree'](source, tree, patches)
            env['SIGROKDECODE_PATH'] = str(tree / 'decoders')
            expected = rows['stock'][:]
            for patch, index in [(hours, 37), (rate, 36)]:
                if patch in patches:
                    expected[index] = rows['updated'][index]
            for version, runner in tests.items():
                diff = list(difflib.unified_diff(rows[version], expected))[2:]
                wanted = [line for line in diff if line.startswith(('-', '+'))]
                # -I isolates the pdtest host interpreter from PYTHONHOME.
                # The native child process still sees the AppImage runtime.
                result = subprocess.run([sys.executable, '-IBS', str(runner),
                                         '-r', '-v', '-S', str(base / 'sigrok-dumps'), 'ds1307'],
                                        env=env, text=True, capture_output=True)
                print(f'\nDecoder={variant}  expected={version}  exit={result.returncode}')
                print(result.stdout.rstrip(), flush=True)
                require(not result.stderr, result.stderr)
                require(result.returncode == (2 if wanted else 0), 'Unexpected exit status')
                statuses = re.findall(r'^ds1307/(\S+)/annotation [ .]+(OK|Output mismatch)$',
                                      result.stdout, flags=re.M)
                require(statuses == [(small, 'OK'), (large, 'Output mismatch' if wanted else 'OK')],
                        f'Unexpected per-test results: {statuses}')
                actual = [line for line in result.stdout.splitlines() if line.startswith(('-', '+'))]
                require(actual == wanted, f'Unexpected diff: {actual}')
    print('\nPASS. All eight pairings and every differing line matched expectations.')


if __name__ == '__main__':
    main()
