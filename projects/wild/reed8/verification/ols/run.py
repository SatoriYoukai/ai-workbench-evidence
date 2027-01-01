#!/usr/bin/env python3
"""Exercise sigrok-cli's stock OLS driver over a newly allocated private Linux PTY.

--fake deliberately replays the known capture. --pins and --backend forward
the driver's bytes and accept only the model's replies. No port scanning.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import pty
import re
import select
import subprocess
import threading
import time
import tty

ROOT = Path(__file__).resolve().parents[2]
RESET = bytes(5)
META = bytes.fromhex('01 52 65 65 64 20 38 00 40 08 21 00 01 00 00 23 00 3d 09 00 41 01 00')
SHA = '844982c9250f1f9ae65a6d75beeb358448054f28ead486e1265c9e245b1a8b5e'
DELAY = 16


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def expected_commands(level):
    setting = b'\x04' if level else b'\x00'
    arm = RESET if level else b''
    for command in (0xc0, 0xc1):
        arm += bytes([command]) + setting + bytes(3)
    arm += bytes.fromhex('c2 00 00 00 08 80 c7 00 00 00 81 f9 00 f9 00 82 3a 00 00 00 01')
    return [RESET + b'\x02', b'\x04', arm, RESET]


def readable(fd, deadline, label):
    delay = deadline - time.monotonic()
    if delay <= 0 or not select.select([fd], [], [], delay)[0]:
        raise TimeoutError(f'Timed out waiting for {label}')


def line(stream, deadline, buf):
    # Pipes may split any line or deliver several lines in one read.
    while b'\n' not in buf:
        readable(stream, deadline, 'model reply')
        data = os.read(stream.fileno(), 4096)
        check(data, 'Model closed stdout before a complete reply')
        buf.extend(data)
        check(len(buf) <= 8192, 'Unexpectedly long model response')
    n = buf.index(b'\n')
    check(n <= 4096, 'Unexpectedly long model line')
    result = bytes(buf[:n]).removesuffix(b'\r')
    del buf[:n+1]
    return result


def stop(process):
    if process and process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def run_ols(driver, environment, args, target, raw):
    commands = expected_commands(args.trigger == 'd2')
    # These values are expectations only when an external backend is selected.
    expected = [args.identity.encode(), META, raw[::-1], b'']
    model = child = None
    pending = bytearray()
    log = bytearray()
    wire = []
    master, slave = pty.openpty()
    try:
        tty.setraw(slave)
        name = os.ttyname(slave)
        check(re.fullmatch(r'/dev/pts/[0-9]+', name), f'Expected a Linux PTY, got {name}')
        env = environment.copy()
        if args.adapter:
            env.update(REED_OLS_PTY=name, LD_PRELOAD=str(args.adapter.resolve()))
        cmd = [driver, '-l', '4', '-d', 'ols:conn=' + name]
        if args.identify_only:
            commands = commands[:2]
            cmd += ['--show']
        else:
            cmd += ['-c', 'samplerate=500000', '--samples', '1000',
                    '-O', 'srzip', '-o', str(target / 'capture.sr')]
            if args.trigger == 'd2':
                cmd += ['--triggers', '2=1']
        if args.backend:
            # Wait for the entire model to initialize before the two 20 ms probes.
            with (target / 'backend.log').open('wb') as diagnostics:
                model = subprocess.Popen(args.backend, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=diagnostics, bufsize=0)
            check(line(model.stdout, time.monotonic() + 60, pending) == b'READY' and not pending,
                  'Missing or malformed model READY line')
        stdout = subprocess.PIPE if args.identify_only else subprocess.DEVNULL
        child = subprocess.Popen(cmd, env=env, stdout=stdout, stderr=subprocess.PIPE)
        reader = threading.Thread(target=lambda: log.extend(child.stderr.read()), daemon=True)
        reader.start()
        for idx, want in enumerate(commands):
            # Coalesce arbitrary PTY fragments into four command groups. Never
            # substitute a template for the actual bytes read from the master.
            request = bytearray()
            deadline = time.monotonic() + 15
            while len(request) < len(want):
                ready = select.select([master], [], [], 0.05)[0]
                if not ready:
                    check(child.poll() is None, f'CLI exited during command group {idx + 1}')
                    check(time.monotonic() < deadline, f'No complete command group {idx + 1}')
                    continue
                request.extend(os.read(master, len(want) - len(request)))
                check(want.startswith(request), f'Unexpected group {idx + 1}: {request.hex(" ")}')
            start = time.monotonic_ns()
            streamed = bytearray()
            first_ms = None
            if args.fake:
                reply = expected[idx]
            else:
                model.stdin.write(request.hex().encode() + b'\n')
                model.stdin.flush()
                model_deadline = time.monotonic() + 120
                while True:
                    text = line(model.stdout, model_deadline, pending)
                    if not text.startswith(b'+'):
                        break
                    check(idx < 2 and re.fullmatch(b'[+][0-9A-Fa-f]{2}', text),
                          'Only discovery may stream single bytes')
                    octet = bytes.fromhex(text[1:].decode('ascii'))
                    streamed.extend(octet)
                    check(expected[idx].startswith(streamed), 'Unexpected discovery prefix')
                    check(os.write(master, octet) == 1, 'Short discovery write')
                    if first_ms is None:
                        first_ms = (time.monotonic_ns() - start) / 1e6
                check(not pending, 'More than one terminal response line')
                check(re.fullmatch(b'(?:[0-9A-Fa-f]{2})*', text), 'Model output must be hex bytes')
                reply = bytes.fromhex(text.decode('ascii'))
            if reply:
                check(os.write(master, reply) == len(reply), 'Short PTY write')
            elapsed = (time.monotonic_ns() - start) / 1e6
            reply = bytes(streamed) + reply
            wire.append({'host_hex': request.hex(' '), 'reply_size': len(reply),
                         'reply_hex': reply.hex(' ') if idx != 2 else None,
                         'reply_sha256': sha(reply), 'reply_ms': round(elapsed, 3)})
            if streamed:
                wire[-1].update(streamed_bytes=len(streamed), first_byte_ms=round(first_ms, 3))
            check(reply == expected[idx], f'Group {idx + 1}: unexpected device output, '
                  f'{len(reply)} bytes, SHA-256 {sha(reply)}')
            if idx == 2:
                (target / 'wire-samples.bin').write_bytes(reply)
        check(child.wait(timeout=10) == 0, 'sigrok-cli acquisition failed')
        reader.join(timeout=3)
        check(not reader.is_alive(), 'CLI diagnostics pipe remained open')
        check(not select.select([master], [], [], 0)[0], 'Unexpected trailing serial command')
        if args.identify_only:
            details = child.stdout.read().decode()
            check('Reed 8 with 8 channels: 0 1 2 3 4 5 6 7' in details, 'Wrong channel list')
            check('Maximum number of samples: 65536' in details, 'Wrong sample capacity')
            check('4 MHz' in details, 'Wrong maximum rate')
            (target / 'device.txt').write_text(details, encoding='utf-8')
        if model:
            model.stdin.close()
            check(model.wait(timeout=10) == 0, 'Model backend failed at shutdown')
            check(not model.stdout.read(), 'Unexpected trailing model output')
        return wire
    except Exception:
        stop(child)
        if child:
            reader.join(timeout=3)
        # Keep local diagnostics only on failure. Paths can be machine-specific.
        (target / 'failed.log').write_bytes(log)
        raise
    finally:
        stop(child)
        stop(model)
        os.close(slave)
        os.close(master)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True, help='New results directory')
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--appdir', type=Path, help='Extracted official sigrok-cli AppImage')
    source.add_argument('--cli', default='sigrok-cli', help='Native sigrok-cli path')
    parser.add_argument('--adapter', type=Path, help='Linux PTY metadata adapter shared library')
    parser.add_argument('--trigger', choices=['d2', 'free'], default='d2')
    parser.add_argument('--identify-only', action='store_true', help='Use --show without arming')
    parser.add_argument('--identity', choices=['1SLO', '1ALS'], default='1SLO')
    parser.add_argument('--delay-d2', action='store_true',
                        help='With --pins, hold D2 low for 16 sample intervals after arm')
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--fake', action='store_true', help='Replay recording from Python')
    mode.add_argument('--pins', type=Path, help='CXXRTL ols-pins executable with streamed discovery')
    mode.add_argument('--backend', nargs=argparse.REMAINDER, metavar='COMMAND',
                      help='External UART model command and arguments, must come last')
    args = parser.parse_args()
    if not args.fake and not args.backend and not args.pins:
        parser.error('provide an external model command after --backend')
    if args.delay_d2 and (not args.pins or args.identify_only):
        parser.error('--delay-d2 requires a --pins acquisition')
    if args.pins and (not args.pins.is_file() or args.identity != '1SLO'):
        parser.error('provide an existing --pins executable and keep the 1SLO identity')
    if args.adapter and not args.adapter.is_file():
        parser.error('adapter is missing')
    target = args.out.resolve()
    target.mkdir(exist_ok=False, parents=True)
    probe_file = ROOT / 'examples/rtc.bin'
    raw = probe_file.read_bytes()
    check(len(raw) == 1000 and sha(raw) == SHA, 'Unexpected 500 kHz input trace')
    check(all(x & 4 for x in raw), 'D2 must remain high throughout the trigger fixture')
    shift = 0
    if args.delay_d2:
        # A constant prefix differentiates an actual trigger from an ignored
        # one. The bridge holds the final probe value until the UART is quiet.
        check(raw[-DELAY-1:] == b'\xff' * (DELAY+1), 'Expected a constant idle tail')
        probe_file = target / 'driven-probes.bin'
        drive = b'\xfb' * DELAY + raw[:-DELAY]
        probe_file.write_bytes(drive)
        if args.trigger == 'free':
            raw = drive
            shift = DELAY
    if args.pins:
        args.backend = [str(args.pins.resolve()), str(probe_file), '24', '--stream-discovery']
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    driver = args.cli
    if args.appdir:
        env['APPDIR'] = str(args.appdir.resolve())
        driver = str(args.appdir.resolve() / 'AppRun')

    def invoke(*options):
        return subprocess.check_output([driver, *options], env=env, timeout=90)

    version = invoke('--version').decode().splitlines()
    wire = run_ols(driver, env, args, target, raw)
    report = {
        'source': 'python-fake' if args.fake else 'external-model',
        'transport': 'private-linux-pty', 'pty_metadata_adapter': bool(args.adapter),
        'cli': version[0], 'libsigrok': next(x.strip() for x in version if '- libsigrok ' in x),
        'identity': args.identity, 'messages': wire, 'identify_only': args.identify_only,
    }
    if args.backend:
        backend = Path(args.backend[0])
        if backend.is_file():
            report['backend'] = {'program': backend.name, 'sha256': sha(backend.read_bytes())}
        diagnostics = (target / 'backend.log').read_bytes()
        report['backend_log_sha256'] = sha(diagnostics)
        print(diagnostics.decode(errors='replace'), end='')
    if args.pins:
        report['pin_model'] = {
            'stream_discovery': True, 'clocks_per_probe': 24,
            'd2_low_after_arm': DELAY if args.delay_d2 else 0,
            'probe_input_sha256': sha(probe_file.read_bytes()),
        }
    if args.identify_only:
        (target / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        print(f"{report['source']} {args.identity}: Reed 8 identified, 8 channels, 65536 samples.")
        return
    # Reopen the actual CLI-created session. There is no PTY adapter here.
    session = target / 'capture.sr'
    details = invoke('-i', session, '--show').decode().splitlines()
    for key in ['Samplerate: 500000', 'Channels: 8', 'Logic unitsize: 1', 'Logic sample count: 1000']:
        check(key in details, f'Session is missing {key}')
    recovered = target / 'samples.bin'
    invoke('-i', session, '-O', 'binary', '-o', recovered)
    check(recovered.read_bytes() == raw, 'Recovered bytes differ from input')
    decoded = invoke('-i', session, '-P', 'i2c:scl=0:sda=1', '--protocol-decoder-samplenum')
    annotation_ref = (ROOT / 'examples/rtc.sigrok.txt').read_bytes().splitlines()
    if shift:
        def shifted(match):
            return b'-'.join(str(int(x) + shift).encode('ascii') for x in match.groups())
        annotation_ref = [re.sub(br'^(\d+)-(\d+)', shifted, s) for s in annotation_ref]
    check(decoded.splitlines() == annotation_ref,
          'Unexpected I2C data or sample spans')
    (target / 'i2c.txt').write_bytes(decoded)
    report.update({
        'trigger': args.trigger,
        'ols_divider_field': 199, 'hardware_divider': 24, 'sample_rate_hz': 500000,
        'channels': 8, 'samples': len(raw), 'sha256': sha(raw), 'i2c_lines': len(decoded.splitlines()),
    })
    (target / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(f"{report['source']} {args.trigger} {args.identity}: 8 channels, 500 kHz, 1000 bytes, "
          f"{report['i2c_lines']} I2C annotations match. ID/metadata latencies "
          f"{wire[0]['reply_ms']}/{wire[1]['reply_ms']} ms.")


if __name__ == '__main__':
    main()
