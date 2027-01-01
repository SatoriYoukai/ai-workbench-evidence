#!/usr/bin/env python3
"""Optional offline interoperability check against the real sigrok-cli."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
EXAMPLE = HERE.parent / 'examples'
RAW_SHA = '844982c9250f1f9ae65a6d75beeb358448054f28ead486e1265c9e245b1a8b5e'


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--cli', default='sigrok-cli', help='Native sigrok-cli executable')
    source.add_argument('--appdir', type=Path, help='Extracted Linux AppImage directory')
    args = parser.parse_args()
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    cli = args.cli
    if args.appdir:
        env['APPDIR'] = str(args.appdir.resolve())
        cli = str(args.appdir.resolve() / 'AppRun')

    def invoke(*args):
        return subprocess.check_output([cli, *args], env=env, timeout=90)

    raw = (EXAMPLE / 'rtc.bin').read_bytes()
    check(hashlib.sha256(raw).hexdigest() == RAW_SHA and len(raw) == 1000, 'Wrong input')
    print(invoke('--version').decode().splitlines()[0])
    with tempfile.TemporaryDirectory() as d:
        base = Path(d)
        sr, vcd = base / 'rtc.sr', base / 'rtc.vcd'
        output = subprocess.check_output([
            sys.executable, '-BS', HERE / 'reed8.py', 'convert', EXAMPLE / 'rtc.bin',
            '--div', '24', '-o', sr, '-o', vcd], timeout=30)
        result = json.loads(output)
        check(result['raw_sha256'] == RAW_SHA, 'Metadata hash mismatch')
        details = invoke('-i', sr, '--show').decode().splitlines()
        for line in ('Samplerate: 500000', 'Channels: 8', 'Logic unitsize: 1',
                     'Logic sample count: 1000', *(f'- D{i}: logic' for i in range(8))):
            check(line in details, f'Missing session detail {line}')
        recovered = base / 'session.bin'
        invoke('-i', sr, '-O', 'binary', '-o', recovered)
        check(recovered.read_bytes() == raw, 'Session changed samples')
        print('SR: 8 channels, 500000 Hz, all 1000 samples match.')
        annotations = invoke('-i', sr, '-P', 'i2c:scl=D0:sda=D1', '--protocol-decoder-samplenum')
        expected = (EXAMPLE / 'rtc.sigrok.txt').read_bytes().splitlines()
        check(annotations.splitlines() == expected, 'Decoded I2C annotations changed')
        print(f'SR: all {len(expected)} I2C annotation lines and sample positions match.')
        # At DIV=24 one period is exactly 2,000,000 one-picosecond VCD ticks.
        # Without downsampling, a sample-based importer could expand to 2e9 bytes.
        recovered = base / 'wave.bin'
        invoke('-i', vcd, '-I', 'vcd:downsample=2000000:skip=0', '-O', 'binary', '-o', recovered)
        output = recovered.read_bytes()
        meta = b'META samplerate: 500000\n'
        if len(output) == len(raw) + len(meta) and output.startswith(meta):
            print('VCD: verified the CLI binary output prefix META samplerate: 500000.')
            output = output[len(meta):]
        check(output == raw, 'VCD changed samples')
        print('VCD: all 1000 samples match.')
        print(f'PASS. Raw SHA-256 {RAW_SHA}')


if __name__ == '__main__':
    main()
