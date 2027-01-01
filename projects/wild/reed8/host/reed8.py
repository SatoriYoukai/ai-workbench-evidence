#!/usr/bin/env python3
"""Command-line interface for Reed 8 and offline session export."""
import argparse
from contextlib import ExitStack, contextmanager, closing
import json
import os
from pathlib import Path
import sys

if __package__:
    from . import reed8_formats as formats
    from . import reed8_protocol as wire
else:
    import reed8_formats as formats
    import reed8_protocol as wire


def number(text):
    try:
        return int(text, 0) if text.lower().startswith(('0x', '0b', '0o')) else int(text, 10)
    except ValueError as exc:
        raise argparse.ArgumentTypeError('expected a decimal, 0x hex or 0b binary integer') from exc


def connection_options(parser):
    parser.add_argument('--port', default=argparse.SUPPRESS, metavar='PORT',
                        help='explicit local serial port, e.g. COM4 or /dev/ttyUSB0')
    parser.add_argument('--io-timeout', type=float, default=argparse.SUPPRESS, metavar='SEC',
                        help='deadline per exchange, including a complete read (default 12 s)')


def output_options(parser):
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--div', type=number, help='12 MHz clock cycles per sample, 1..65536')
    group.add_argument('--period', metavar='TIME', help='sample period, e.g. 2us or 125ns')
    group.add_argument('--rate', metavar='HZ', help='target samples per second, e.g. 500000')
    parser.add_argument('-o', '--output', action='append', type=Path, required=True, metavar='FILE',
                        help='new .bin, .sr or .vcd file. Repeat for multiple formats')
    parser.add_argument('--metadata', '--json', type=Path, metavar='FILE',
                        help='new JSON sidecar (default FIRST_OUTPUT.json)')


def make_parser():
    parser = argparse.ArgumentParser(
        description='Reed 8 - eight-channel logic analyzer. No port probing.',
        epilog='Try "convert --help" for offline export or "capture --help" for triggering.',
        allow_abbrev=False)
    connection_options(parser)
    subs = parser.add_subparsers(dest='command', required=True, title='commands')
    for name, help_text in (
        ('info', 'check device identity and limits'),
        ('status', 'show busy, triggered and done flags'),
        ('abort', 'stop acquisition or discard completed data'),
        ('read', 'download a completed capture without consuming it'),
        ('capture', 'arm, poll and download a new capture'),
        ('convert', 'export a raw sample file offline, without pySerial'),
    ):
        p = subs.add_parser(name, help=help_text, description=help_text.capitalize(),
                            allow_abbrev=False)
        if name != 'convert':
            connection_options(p)
        if name in ('read', 'capture', 'convert'):
            output_options(p)
        if name == 'convert':
            p.add_argument('input', type=Path, help='raw file, one unsigned byte per sample')
        if name in ('convert', 'read'):
            p.add_argument('--trigger-index', type=number, metavar='N',
                           help='optional zero-based trigger position, if known')
            p.epilog = 'Supply --div, --period or --rate for .sr or .vcd. Raw bytes contain no timing.'
        if name == 'read':
            p.add_argument('--count', '--samples', type=number, help='expected sample count, if known')
        if name == 'capture':
            p.add_argument('--count', '--samples', type=number, required=True, metavar='N',
                           help='total samples including the trigger, 1..65536')
            p.add_argument('--pre', type=number, default=0, help='samples before trigger, 0..N-1')
            mode = p.add_mutually_exclusive_group()
            mode.add_argument('--mode', choices=('level', 'edge'), default='level',
                              help='level match or false-to-true match (default level)')
            mode.add_argument('--edge', dest='mode', action='store_const', const='edge',
                              help='alias for --mode edge')
            p.add_argument('--mask', type=number, default=0, help='compared bits, 0..255, e.g. 0x03')
            p.add_argument('--value', type=number, default=0, help='expected bits, 0..255, e.g. 0b01')
            p.add_argument('--timeout', type=float, metavar='SEC',
                           help='wait for completion (default 30 s plus one record duration)')
            p.add_argument('--poll', type=float, default=0.05, metavar='SEC',
                           help='status poll interval (default 0.05 s)')
            p.epilog = ('Default DIV is 1. A zero mask triggers after prefill in level mode. '
                        'Edge mode requires a nonzero mask and a previous unmatched sample. '
                        'Arming replaces any completed capture.')
    return parser


def open_port(port, io_timeout):
    """Open only the explicitly supplied local port. Never enumerate devices."""
    try:
        import serial
    except ImportError as exc:
        raise RuntimeError('serial commands require pySerial. Install with python -m pip install pyserial') from exc
    return serial.Serial(port=port, baudrate=115200, bytesize=8, parity='N', stopbits=1,
                         timeout=min(0.05, io_timeout), write_timeout=min(1.0, io_timeout),
                         xonxoff=False, rtscts=False, dsrdtr=False)


@contextmanager
def reserve(paths):
    """Reserve every destination exclusively before changing device state."""
    opened = []
    try:
        with ExitStack() as stack:
            for path in paths:
                f = stack.enter_context(path.open('xb'))
                opened.append((path, f, os.fstat(f.fileno())))
            yield [f for _, f, _ in opened]
    except BaseException:
        for path, _, stat in opened:
            try:
                if os.path.samestat(path.lstat(), stat):
                    path.unlink()
            except FileNotFoundError:
                pass
        raise


def export(streams, paths, data, timing, source, trigger, condition):
    info = formats.describe(data, timing, source, trigger, condition)
    for stream, path in zip(streams[:-1], paths[:-1]):
        suffix = path.suffix.lower()
        if suffix == '.bin':
            stream.write(data)
        elif suffix == '.sr':
            formats.write_sr(stream, data, timing, info)
        else:
            formats.write_vcd(stream, data, timing, info)
    streams[-1].write(formats.json_bytes(info))
    return {**info, 'files': [str(p) for p in paths]}


def run(args, opener=open_port):
    command = args.command
    port = getattr(args, 'port', None)
    io_timeout = wire.seconds('I/O timeout', getattr(args, 'io_timeout', 12.0))
    if command == 'convert':
        if port is not None or hasattr(args, 'io_timeout'):
            raise ValueError('convert is offline. Omit serial options')
    elif not port or not port.strip():
        raise ValueError('a serial command requires --port PORT')
    if command in ('info', 'status', 'abort'):
        with closing(opener(port, io_timeout)) as serial:
            device = wire.Reed8(serial, timeout=io_timeout)
            if command == 'info':
                return {'identity': device.info(), 'clock_hz': wire.CLOCK_HZ,
                        'capacity': wire.CAPACITY}
            if command == 'abort':
                device.abort()
                return {'aborted': True}
            flags = device.status()
            return {'status': int(flags), 'busy': bool(flags & wire.Status.BUSY),
                    'triggered': bool(flags & wire.Status.TRIGGERED),
                    'done': bool(flags & wire.Status.DONE)}

    timing = formats.choose_timing(div=args.div, period=args.period, rate=args.rate)
    trigger = getattr(args, 'trigger_index', None)
    condition = None
    if command == 'capture':
        timing = timing or formats.Timing(1)
        edge = args.mode == 'edge'
        wire.encode_request('E' if edge else 'A', args.count, timing.div,
                            args.pre, args.mask, args.value)
        trigger = args.pre
        condition = {'mode': args.mode, 'mask': args.mask, 'value': args.value}
        timeout = args.timeout if args.timeout is not None else 30 + args.count / float(timing.rate_hz)
        wire.seconds('capture timeout', timeout)
        wire.seconds('poll interval', args.poll, allow_zero=True)
    elif command == 'read':
        if args.count is not None:
            wire.integer('count', args.count, 1, wire.CAPACITY)
        if trigger is not None:
            wire.integer('trigger index', trigger, 0, (args.count or wire.CAPACITY) - 1)
    else:
        with args.input.open('rb') as f:
            data = f.read(wire.CAPACITY + 1)
        wire.integer('samples', len(data), 1, wire.CAPACITY)
        if trigger is not None:
            wire.integer('trigger index', trigger, 0, len(data) - 1)

    for path in args.output:
        if path.suffix.lower() not in ('.bin', '.sr', '.vcd'):
            raise ValueError(f'unknown output type for {path}. Use .bin, .sr or .vcd')
        if path.suffix.lower() != '.bin' and timing is None:
            raise ValueError('timed output requires --div, --period or --rate')
    sidecar = args.metadata or Path(str(args.output[0]) + '.json')
    if sidecar.suffix.lower() != '.json':
        raise ValueError('metadata filename must end in .json')
    paths = args.output + [sidecar]
    with reserve(paths) as streams:
        if command != 'convert':
            with closing(opener(port, io_timeout)) as serial:
                device = wire.Reed8(serial, timeout=io_timeout)
                if command == 'read':
                    data = device.read(args.count)
                else:
                    data = device.capture(args.count, timing.div, args.pre, args.mask, args.value,
                                          edge, timeout, args.poll)
        return export(streams, paths, data, timing, command, trigger, condition)


def main(argv=None, *, opener=open_port):
    parser = make_parser()
    args = parser.parse_args(argv)
    try:
        result = run(args, opener)
    except (wire.Reed8Error, ValueError, OSError, RuntimeError) as exc:
        error = {'error': str(exc), 'type': type(exc).__name__}
        if isinstance(exc, wire.DeviceError):
            error.update(op=exc.op, status=exc.status)
        print(json.dumps(error), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print('Interrupted. A capture may still be armed. Check status before aborting.', file=sys.stderr)
        return 130
    print(json.dumps(result, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
