#!/usr/bin/env python3
"""Check the archived RTL results offline. Needs only standard Python 3.10+."""
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EVIDENCE = HERE / 'evidence/rtl'


def check(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return sha256(data).hexdigest()


def main():
    manifest = json.loads((EVIDENCE / 'inputs.json').read_bytes())
    for base, key in [(ROOT, 'build_input_sha256'), (EVIDENCE, 'case_files_sha256')]:
        for name, expected in manifest[key].items():
            check(digest((base / name).read_bytes()) == expected, f'Changed file: {name}')

    reference = (ROOT / 'examples/rtc.bin').read_bytes()
    check(len(reference) == 1000 and all(b & 4 for b in reference), 'Invalid reference trace')
    late = b'\xfb' * 16 + reference[:984]
    check(late[16:] + late[-1:] * 16 == reference, 'Invalid idle tail')
    annotations = (ROOT / 'examples/rtc.sigrok.txt').read_text(encoding='utf8').splitlines()
    check(len(annotations) == 115, 'Wrong annotation count')
    metadata = bytes.fromhex('01 52 65 65 64 20 38 00 40 08 21 00 01 00 00 23 00 3d 09 00 41 01 00')
    for name in ('show', 'd2', 'free', 'late-d2', 'late-free'):
        directory = EVIDENCE / name
        report = json.loads((directory / 'report.json').read_bytes())
        check(report['source'] == 'external-model' and report['transport'] == 'private-linux-pty'
              and report['pty_metadata_adapter'] and report['identity'] == '1SLO', name)
        check(report['backend']['sha256'] == manifest['generated_sha256']['ols-pins'], name)
        log = (directory / 'backend.log').read_bytes()
        check(digest(log) == report['backend_log_sha256'], name)
        delayed = name.startswith('late-')
        level = name.endswith('d2')
        drive = late if delayed else reference
        if delayed:
            check((directory / 'driven-probes.bin').read_bytes() == drive, name)
        pins = report['pin_model']
        check(pins['stream_discovery'] and pins['clocks_per_probe'] == 24
              and pins['probe_input_sha256'] == digest(drive)
              and pins['d2_low_after_arm'] == (16 if delayed else 0), name)
        expected = reference if level else drive
        commands = [bytes(5) + b'\x02', b'\x04']
        replies = [b'1SLO', metadata]
        if name != 'show':
            # SUMP writes a stage mask, value, stage config, divider, two
            # counts and low-byte group flags before command 01.
            operand = (4 if level else 0).to_bytes(4, 'little')
            arm = b'\xc0' + operand + b'\xc1' + operand
            arm += bytes.fromhex('c200000008 80c7000000 81f900f900 823a000000 01')
            commands.extend([(bytes(5) if level else b'') + arm, bytes(5)])
            replies.extend([expected[::-1], b''])
            check(report['trigger'] == ('d2' if level else 'free'), name)
            check(report['ols_divider_field'] == 199 and report['hardware_divider'] == 24, name)
            check(report['sample_rate_hz'] == 500000 and report['channels'] == 8
                  and report['samples'] == 1000 and report['sha256'] == digest(expected), name)
            check((directory / 'samples.bin').read_bytes() == expected, name)
            check((directory / 'wire-samples.bin').read_bytes() == expected[::-1], name)
            with ZipFile(directory / 'capture.sr') as recording:
                check(recording.read('logic-1-1') == expected, name)
                for field in (b'samplerate=500 kHz', b'total probes=8', b'unitsize=1'):
                    check(field in recording.read('metadata').splitlines(), name)
            recorded = (directory / 'i2c.txt').read_text(encoding='utf8').splitlines()
            check(len(recorded) == report['i2c_lines'] == len(annotations), name)
            offset = 16 if delayed and not level else 0
            for line, original in zip(recorded, annotations):
                start, end, text = re.fullmatch(r'(\d+)-(\d+) (.+)', original).groups()
                check(line == f'{int(start)+offset}-{int(end)+offset} {text}', f'{name}: {line}')
        else:
            show = (directory / 'device.txt').read_text(encoding='utf8')
            for field in ('Reed 8 with 8 channels: 0 1 2 3 4 5 6 7', '65536', '4 MHz'):
                check(field in show, name)
        check(report['identify_only'] == (name == 'show'), name)
        check(len(report['messages']) == len(commands), name)
        for index, (entry, sent, received) in enumerate(zip(report['messages'], commands, replies)):
            check(bytes.fromhex(entry['host_hex']) == sent, f'{name}: command {index}')
            check(entry['reply_size'] == len(received)
                  and entry['reply_sha256'] == digest(received), f'{name}: reply {index}')
            if index != 2:
                check(bytes.fromhex(entry['reply_hex']) == received, name)
            if index < 2:
                check(entry['streamed_bytes'] == len(received)
                      and 0 < entry['first_byte_ms'] <= entry['reply_ms'], name)
        totals = f'host_tx={sum(map(len, commands))} device_tx={sum(map(len, replies))}'
        check(log.rstrip().endswith(totals.encode()), name)
        print(f'PASS {name}  {totals}')
    print('All five archived RTL cases and project source hashes match.')


if __name__ == '__main__':
    main()
