"""CLI and offline timing checks. No physical port or third-party package needed."""
from contextlib import redirect_stderr, redirect_stdout
from fractions import Fraction
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
from zipfile import ZipFile

if __package__:
    from . import reed8, reed8_formats as fmt
    from .test_protocol import FakeSerial, request, response
else:
    import reed8
    import reed8_formats as fmt
    from test_protocol import FakeSerial, request, response


class HostTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.raw = self.base / 'input.bin'
        self.raw.write_bytes(bytes([0, 3, 3, 0x81, 0xff, 0]))

    def cli(self, *args, serial=None, code=0):
        def opener(port, timeout):
            if serial is None:
                self.fail('unexpected serial access')
            self.assertEqual(port, 'SIM')
            self.assertGreater(timeout, 0)
            return serial

        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            result = reed8.main(list(map(str, args)), opener=opener)
        self.assertEqual(result, code, err.getvalue() or out.getvalue())
        if serial is not None:
            self.assertTrue(serial.closed and serial.finished())
        self.assertEqual((out if code else err).getvalue(), '')
        return json.loads((err if code else out).getvalue())

    def test_no_default_connections(self):
        for verb in ['status', 'abort', 'info']:
            self.assertIn('--port', self.cli(verb, code=1)['error'])
        self.cli('--port', 'SIM', 'convert', self.raw, '-o', self.base / 'out.bin', code=1)
        self.cli('read', '-o', self.base / 'out.sr', '--port', 'SIM', code=1)
        self.cli('capture', '--port', 'SIM', '--count', 3, '--edge', '-o',
                 self.base / 'out.sr', code=1)
        self.assertEqual(list(self.base.iterdir()), [self.raw])

    def test_serial_settings_without_opening_hardware(self):
        module = mock.Mock()
        with mock.patch.dict(sys.modules, {'serial': module}):
            result = reed8.open_port('SIM', 12.0)
        self.assertIs(result, module.Serial.return_value)
        module.Serial.assert_called_once_with(
            port='SIM', baudrate=115200, bytesize=8, parity='N', stopbits=1,
            timeout=0.05, write_timeout=1.0, xonxoff=False, rtscts=False, dsrdtr=False)

    def test_info_status_abort_and_valid_error(self):
        sr = FakeSerial([(request('I'), response('I', b'REED8/1 12000000 65536'))])
        ident = self.cli('--port', 'SIM', 'info', serial=sr)
        self.assertEqual(ident['capacity'], 65536)
        sr = FakeSerial([(request('S'), response('S', b'\x03'))])
        state = self.cli('status', '--port', 'SIM', serial=sr)
        self.assertEqual(state, {'busy': True, 'triggered': True, 'done': False, 'status': 3})
        sr = FakeSerial([(request('X'), response('X'))])
        self.assertTrue(self.cli('abort', '--port', 'SIM', serial=sr)['aborted'])
        sr = FakeSerial([(request('R'), response('R', status=5))])
        failed = self.cli('read', '--port', 'SIM', '-o', self.base / 'empty.bin', serial=sr, code=1)
        self.assertEqual(failed['status'], 5)
        self.assertEqual(list(self.base.iterdir()), [self.raw])

    def test_capture_modes_through_cli(self):
        for mode, op in [('level', 'A'), ('edge', 'E')]:
            with self.subTest(mode=mode):
                data = self.raw.read_bytes()
                output = self.base / f'{mode}.bin'
                sr = FakeSerial([(request(op, 6, 24, 1, 3, 3), response(op)),
                                 (request('S'), response('S', b'\x06')),
                                 (request('R'), response('R', data))])
                out = self.cli('capture', '--count', '6', '--pre', 1, '--mode', mode,
                               '--mask', '0x03', '--value', '0b11', '--rate', '500000',
                               '--port', 'SIM', '-o', output, serial=sr)
                self.assertEqual(output.read_bytes(), data)
                self.assertEqual(out['trigger_index'], 1)
                self.assertEqual(out['condition'], {'mode': mode, 'value': 3, 'mask': 3})
                self.assertEqual(out['timing']['div'], 24)

    def test_standalone_read_does_not_invent_timing(self):
        sr = FakeSerial([(request('R'), response('R', b'\xff'))])
        result = self.cli('read', '--port', 'SIM', '-o', self.base / 'one.bin', serial=sr)
        self.assertIsNone(result['timing'])
        self.assertIsNone(result['trigger_index'])
        self.assertEqual(result['samples'], 1)

    def test_exclusive_creation_and_rollback(self):
        dst = self.base / 'out.bin'
        sidecar = self.base / 'saved.json'
        sidecar.write_bytes(b'keep')
        self.cli('read', '--port', 'SIM', '-o', dst, '--metadata', sidecar, code=1)
        self.assertEqual(sidecar.read_bytes(), b'keep')
        self.assertFalse(dst.exists())
        self.cli('convert', self.raw, '-o', self.raw, code=1)
        self.cli('convert', self.raw, '-o', dst, '-o', dst, code=1)
        self.assertFalse(dst.exists())
        self.assertEqual(self.raw.read_bytes(), b'\x00\x03\x03\x81\xff\x00')
        with mock.patch.object(fmt, 'write_sr', side_effect=OSError('disk full')):
            self.cli('convert', self.raw, '--div', 24, '-o', dst, '-o', self.base / 'bad.sr', code=1)
        self.assertEqual(set(self.base.iterdir()), {self.raw, sidecar})

    def test_offline_exports_and_metadata(self):
        sr, vcd, dst = [self.base / f'out.{s}' for s in ('sr', 'vcd', 'bin')]
        sidecar = self.base / 'result.json'
        out = self.cli('convert', self.raw, '-o', sr, '-o', vcd, '-o', dst,
                       '--period', '2us', '--metadata', sidecar, '--trigger-index', 3)
        info = json.loads(sidecar.read_bytes())
        self.assertEqual(info, {k: v for k, v in out.items() if k != 'files'})
        self.assertEqual(info['timing']['period_error_ps']['numerator'], 0)
        self.assertEqual(info['trigger_index'], 3)
        self.assertEqual(dst.read_bytes(), self.raw.read_bytes())
        with ZipFile(sr) as z:
            self.assertEqual(z.read('version'), b'2')
            self.assertEqual(z.read('logic-1-1'), self.raw.read_bytes())
            self.assertEqual(json.loads(z.comment), info)
            metadata = z.read('metadata').decode('ascii')
            self.assertIn('samplerate=500000 Hz\n', metadata)
            for i in range(8):
                self.assertIn(f'probe{i+1}=D{i}\n', metadata)
        self.assertIn('$timescale 1 ps $end', vcd.read_text())
        self.assertIn('$comment trigger index 3 $end', vcd.read_text())
        self.assertTrue(vcd.read_text().endswith('#12000000\n'))

    def test_invalid_offline_inputs(self):
        dst = self.base / 'out.sr'
        for extra in [[], ['--trigger-index', 6, '--div', 1], ['--rate', '0'],
                      ['--period', '1'], ['--period', '2s'], ['--period', '1ns'],
                      ['--rate', 'nan'], ['--div', -1], ['--div', 65537]]:
            self.cli('convert', self.raw, '-o', dst, *extra, code=1)
        for size in (0, 65537):
            self.raw.write_bytes(bytes(size))
            self.cli('convert', self.raw, '-o', dst, '--div', 24, code=1)
        self.assertFalse(dst.exists())

    def test_fractional_division_and_no_accumulated_drift(self):
        choice = fmt.choose_timing(period='125ns')
        self.assertEqual(choice.div, 2)
        self.assertEqual(choice.describe(4)['period_error_ps']['numerator'], 125000)
        self.assertEqual(fmt.choose_timing(rate='500000').div, 24)
        for div in (1, 7, 24, 65536):
            t = fmt.Timing(div)
            period = Fraction(div * 10**12, 12_000_000)
            for index in (0, 1, 2, 3, 7, 19, 55001, 65535, 65536):
                self.assertLessEqual(abs(t.tick(index) - index * period), Fraction(1, 3))
            self.assertLessEqual(abs(t.sr_hz - Fraction(12_000_000, div)), Fraction(1, 2))
        meta = fmt.Timing(7).describe(65536)
        self.assertEqual(meta['sample_rate_hz']['numerator'], 12_000_000)
        self.assertEqual(meta['sample_rate_hz']['denominator'], 7)
        self.assertEqual(meta['sr']['sample_rate_hz'], 1714286)
        self.assertEqual(meta['sr']['rate_error_hz']['numerator'], 2)
        self.assertEqual(meta['sr']['rate_error_hz']['denominator'], 7)

    def test_vcd_roundtrip_all_channel_bits_and_long_runs(self):
        data = bytes(range(256)) + bytes(65536 - 256)
        self.raw.write_bytes(data)
        target = self.base / 'long.vcd'
        self.cli('convert', self.raw, '-o', target, '--div', 7)
        now = prev = state = 0
        decoded = bytearray()
        for line in target.read_text('ascii').splitlines():
            if line.startswith('#'):
                now = int(line[1:])
                index = round(Fraction(now * 12_000_000, 7 * 10**12))
                self.assertLessEqual(abs(Fraction(7 * index * 10**12, 12_000_000) - now), Fraction(1, 3))
                decoded.extend(bytes([state]) * (index - prev))
                prev = index
            elif line[:1] in ('0', '1'):
                bit = ord(line[1]) - ord('a')
                state = (state & ~(1 << bit)) | (int(line[0]) << bit)
        self.assertEqual(decoded, data)


if __name__ == '__main__':
    unittest.main()
