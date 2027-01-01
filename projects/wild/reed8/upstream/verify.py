#!/usr/bin/env python3
"""Exercise the two DS1307 patches in a real sigrok-cli process."""
# SPDX-License-Identifier: GPL-2.0-or-later
import argparse
import hashlib
from itertools import product
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
HOURS = HERE / '0001-ds1307-summary-hours.patch'
RATE = HERE / '0002-ds1307-rate-label.patch'
GOLDEN = HERE / 'sigrok-test/0001-ds1307-annotations.patch'
OTHER = HERE / 'fixtures/rtc_ds1307_200khz.sr'
DECODER_SHA = '562a3854003e74ff325444c0df88c2b05c76d4b696667703672c68e42e8a7b9f'
CAPTURE_SHA = 'bd0ee369a1c8f134b8505fd928700088ee4e3034bb09226bf1e67d81eb438db5'
OTHER_SHA = '963b2d1d34a7a1dedbbe04c59b70de305d4c19f8ae9789a8029ce2495795b96d'
# Exact upstream .output files at sigrok-test fc52cda1, including all spans.
GOLDEN_200 = 'a801e80a4143c6dd47c16dc5ad3d1493eceadd66fc3a4f6bbaf68087a156b431'
GOLDEN_500 = 'b78052c15eb7b4d69777de4a4534b3506ebb8f443b4ac2f0c60e60b3c3c3ee94'
RATES = ('1Hz', '4096Hz', '8192Hz', '32768Hz')
# The hour in this oracle is the intended time, before any encoding.
# mode, hour, direction, OUT, SQWE, RS
REAL = (12, 20, 'Read', 0, 0, 3)
CASES = list(product((12, 24), range(24), ('Read', 'Written'),
                     range(2), range(2), range(4)))


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def display_hour(mode, hour):
    return (hour - 1) % 12 + 1 if mode == 12 else hour


def waveform():
    # 1 MSa/s, bit 0 = SCL, bit 1 = SDA. Each level lasts 4 us or more.
    samples = bytearray()

    def hold(scl, sda, units=1):
        samples.extend(bytes([scl | sda << 1]) * (4 * units))

    def start():
        hold(1, 1, 2)
        hold(1, 0, 2)
        hold(0, 0)

    def send(byte, nack=False):
        for bit in range(8, -1, -1):
            level = (byte >> (bit - 1)) & 1 if bit else int(nack)
            hold(0, level)
            hold(1, level, 2)
            hold(0, level)

    for mode, hour, direction, out, sqwe, rs in CASES:
        reg = int(str(display_hour(mode, hour)), 16)  # Decimal to BCD.
        if mode == 12:
            reg |= 0x40 if hour < 12 else 0x60
        control = (out << 7) | (sqwe << 4) | rs
        data = [0x41, 0x39, reg, 0x06, 0x01, 0x01, 0x21, control]
        start()
        send(0xd0)
        send(0x00)
        if direction == 'Read':
            hold(0, 1)
            start()
            send(0xd1)
        for index, byte in enumerate(data):
            send(byte, nack=(direction == 'Read' and index == len(data) - 1))
        hold(0, 0)
        hold(1, 0, 2)
        hold(1, 1, 2)  # STOP
    return bytes(samples)


def apply_patch(tree, patch):
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(tree.parent))
    for flags in (['--check'], []):
        subprocess.run(['git', '-c', 'core.autocrlf=false', '-c', 'core.filemode=false',
                        'apply', '--whitespace=error-all', *flags, str(patch)],
                       env=env, cwd=tree, check=True)


def copy_decoder_tree(source, tree, patches):
    for module in ('ds1307', 'i2c', 'common'):
        for src in (source / module).rglob('*.py'):
            dest = tree / 'decoders' / src.relative_to(source)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(src.read_bytes())
    for patch in patches:
        apply_patch(tree, patch)


def decode(cli, appdir, tree, path, samplerate=None):
    env = dict(os.environ, SIGROKDECODE_PATH=str(tree / 'decoders'),
               PYTHONDONTWRITEBYTECODE='1')
    if appdir:
        # AppRun would append its bundled decoders to the search path and
        # shadow the very change we are testing. Use the binary directly.
        runtime = str(appdir / 'usr/share/pyshared')
        env.update(PYTHONHOME=runtime, PYTHONPATH=runtime)
    args = [cli, '-l', '4', '-i', str(path), '-A', 'ds1307']
    if samplerate is None:
        args += ['-P', 'i2c:scl=CLK:sda=DATA,ds1307']
    else:
        args += ['-I', f'binary:numchannels=8:samplerate={samplerate}',
                 '-P', 'i2c:scl=0:sda=1,ds1307']
    result = subprocess.run(args, env=env, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(result.stderr)
    first = re.search(r'Python system search paths:\n - ([^\n]+)', result.stderr)
    check(first and Path(first[1]) == tree / 'decoders',
          'Cannot verify decoder search order. Use the pinned CLI and -l 4.')
    return result.stdout


def test_format(output, offset=0):
    # sigrok-test identifies this decoder as ds1307 rather than ds1307-1.
    def shift(match):
        return f'{int(match[1]) - offset}-{int(match[2]) - offset} ds1307:'
    return re.sub(r'^(\d+)-(\d+) ds1307-1:', shift, output, flags=re.M).encode()


def blocks(output):
    block = []
    for line in output.splitlines():
        match = re.fullmatch(r'(\d+)-(\d+) ds1307-\d+: (\w+): (.*)', line)
        check(match, f'Unexpected CLI output: {line!r}')
        start, end, name, texts = match.groups()
        check(int(start) <= int(end), 'Reversed annotation interval')
        block.append((start, end, name, shlex.split(texts)))
        if name in ('read_date_time', 'write_date_time'):
            yield block
            block = []
    check(not block, 'Missing final date/time annotation')


def verify(output, cases, patches, real=False):
    # All variants use the same oracle. Only the two known stock errors are
    # permitted. Unexpected errors fail immediately even on the stock run.
    misses = [0, 0, 0]  # Summary, frequency string, contradictory numeric code.
    stable = hashlib.sha256()
    count = 0
    for block in blocks(output):
        check(count < len(cases), 'Extra transaction')
        case = cases[count]
        mode, hour, direction, out, sqwe, rs = case
        count += 1
        raw = display_hour(mode, hour)
        period = 'AM' if hour < 12 else 'PM'
        date = '02.02.2019' if real else '01.01.2021'
        prefix = f'{direction} date/time: Friday, {date} '
        cls = 'read_date_time' if direction == 'Read' else 'write_date_time'
        summary = f'{prefix}{hour:02d}:39:41'
        old_summary = f'{prefix}{raw:02d}:39:41'
        rate = RATES[rs]
        state = 'enabled' if sqwe else 'disabled'
        expected = {
            'bit_12_24_hours': [f'{mode}-hour mode', f'{mode}h mode', f'{mode}h'],
            'bit_hours': [f'Hour: {raw}', f'H: {raw}', 'H'],
            'bit_out': [f'Output control: {out}', f'OUT: {out}', f'O: {out}', 'O'],
            'bit_sqwe': [f'Square wave output: {state}', f'SQWE: {state}',
                         f'SQWE: {sqwe}', f'S: {sqwe}', 'S'],
            'bit_rs': [f'Square wave output rate: {rate}', f'Square wave rate: {rate}',
                       f'SQW rate: {rate}', f'Rate: {rate}', f'RS: {rate}', 'RS', 'R'],
            cls: [summary],
        }
        if mode == 12:
            expected['bit_am_pm'] = [period, period[0]]
        seen = set()
        for start, end, name, texts in block:
            if name == cls:
                check(texts == [summary if HOURS in patches else old_summary],
                      f'{case}: unexpected summary {texts}')
                misses[0] += texts != [summary]
                texts = [summary]
            if name == 'bit_rs':
                label = f'RS: {rate}' if RATE in patches else f'RS: {sqwe}'
                check(len(texts) == 7 and texts[4] == label,
                      f'{case}: unexpected RS annotation {texts}')
                misses[1] += texts[4] != f'RS: {rate}'
                if texts[4][4:].isdigit():
                    misses[2] += int(texts[4][4:]) != rs
                texts[4] = f'RS: {rate}'
            if name in expected:
                check(name not in seen and texts == expected[name],
                      f'{case}: wrong or duplicate {name} {texts}')
                seen.add(name)
            else:
                check(name not in ('warning', 'bit_am_pm', 'read_date_time',
                                   'write_date_time'), f'{case}: unexpected {name}')
            stable.update(repr((start, end, name, texts)).encode())
        check(seen == set(expected), f'{case}: missing {set(expected) - seen}')
    check(count == len(cases), f'Expected {len(cases)} transactions, saw {count}')
    return misses, stable.digest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--appdir', type=Path, help='Extracted Linux AppImage directory')
    parser.add_argument('--cli', default='sigrok-cli', help='Native executable without --appdir')
    parser.add_argument('--decoders', type=Path, help='Original libsigrokdecode/decoders')
    parser.add_argument('--capture', type=Path, default=HERE.parent / 'examples/rtc.sr')
    parser.add_argument('--logs', type=Path, help='Write the four real-capture CLI outputs here')
    args = parser.parse_args()
    appdir = args.appdir.resolve() if args.appdir else None
    if not appdir and not args.decoders:
        parser.error('Supply --appdir or --decoders.')
    cli = str(appdir / 'usr/bin/sigrok-cli') if appdir else args.cli
    source = args.decoders or appdir / 'usr/share/libsigrokdecode/decoders'
    check(digest(source / 'ds1307/pd.py') == DECODER_SHA, 'Unexpected ds1307 source')
    check(digest(args.capture) == CAPTURE_SHA, 'Unexpected capture')
    check(digest(OTHER) == OTHER_SHA, 'Unexpected 200 kHz capture')
    if args.logs:
        args.logs.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        binary = Path(temp) / 'cases.bin'
        binary.write_bytes(waveform())
        control = Path(temp) / 'control.bin'
        # test.conf sets initial_pin scl=1 and sda=1. CLI has no equivalent.
        # Prepend this one pre-trigger state, then undo its one-sample shift.
        with zipfile.ZipFile(OTHER) as archive:
            control.write_bytes(b'\x03' + archive.read('logic-1'))
        test_tree = Path(temp) / 'sigrok-test'
        fixture = test_tree / 'decoder/test/ds1307/rtc_ds1307_500khz_sqw32khz_mode12h_pm.output'
        fixture.parent.mkdir(parents=True)
        print(f'Generated {len(CASES)} transactions, SHA-256 {digest(binary)}')
        print('Counts: wrong summaries / missing RS frequency / wrong numeric RS codes')
        print('Variant          500 kHz       Synthetic          200 kHz golden')
        reference = None
        for name, patches in [('stock', ()), ('hours', (HOURS,)), ('rate', (RATE,)),
                              ('both', (HOURS, RATE))]:
            tree = Path(temp) / name
            copy_decoder_tree(source, tree, patches)
            trace = decode(cli, appdir, tree, args.capture)
            if name == 'stock':
                fixture.write_bytes(test_format(trace))
                check(digest(fixture) == GOLDEN_500, '500 kHz stock mismatch')
                apply_patch(test_tree, GOLDEN)
            if name == 'both':
                check(test_format(trace) == fixture.read_bytes(), '500 kHz patched mismatch')
            second = decode(cli, appdir, tree, control, 200000)
            normalized = test_format(second, offset=1)
            check(hashlib.sha256(normalized).hexdigest() == GOLDEN_200,
                  f'{name}: 200 kHz fixture mismatch')
            if args.logs:
                (args.logs / f'{name}.txt').write_bytes(trace.encode())
            real, digest1 = verify(trace, [REAL], patches, True)
            synthetic, digest2 = verify(decode(cli, appdir, tree, binary, 1000000),
                                        CASES, patches)
            if reference is None:
                reference = digest1, digest2
            check(reference == (digest1, digest2), f'{name}: unrelated annotation changed')
            print(f'{name:16} {str(real):13} {str(synthetic):18} {len(normalized.splitlines())} lines OK',
                  flush=True)
            check(real == [int(HOURS not in patches)] + [int(RATE not in patches)] * 2,
                  f'{name}: unexpected real trace result')
            check(synthetic == [0 if HOURS in patches else 384,
                                0 if RATE in patches else 1536,
                                0 if RATE in patches else 1152],
                  f'{name}: unexpected synthetic result')
    print('PASS. Both failures reproduced and isolated. All other annotations and spans match.')


if __name__ == '__main__':
    main()
