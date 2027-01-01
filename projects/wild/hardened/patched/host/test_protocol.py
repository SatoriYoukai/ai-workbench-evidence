"""Wire-level tests. The fake checks the full request before it releases a reply."""
from collections import deque
import random
import struct
import unittest

if __package__:
    from . import reed8_protocol as p
else:
    import reed8_protocol as p


def independent_checksum(data):
    # The second sum is the weighted sum of the input, from n down to 1.
    return bytes((sum(data) % 256, sum(i * x for i, x in enumerate(reversed(data), 1)) % 256))


def request(op, count=1, div=1, pre=0, mask=0, value=0):
    b = b'R8' + op.encode() + (div - 1).to_bytes(2, 'little') + (count - 1).to_bytes(2, 'little')
    b += pre.to_bytes(2, 'little') + bytes([mask, value])
    return b + independent_checksum(b)


def response(op, data=b'', status=0, length=None):
    length = len(data) if length is None else length
    b = b'R8' + op.encode() + bytes([status]) + length.to_bytes(4, 'little') + data
    return b + independent_checksum(b)


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, n):
        self.now += n


class FakeSerial:
    """A byte stream, not a mock of the protocol methods. Zero chunks model idle reads."""

    def __init__(self, exchanges, reads=(1, 0, 3, 2, 4, 47), writes=(2, 3, 1, 7)):
        self.exchanges = deque(exchanges)
        self.reads, self.writes = deque(reads), deque(writes)
        self.received, self.pending = bytearray(), bytearray()
        self.sent = []
        self.closed = False

    def write(self, data):
        if self.pending or self.closed or not self.exchanges:
            raise AssertionError('premature or unexpected request')
        n = min(self.writes[0], len(data))
        self.writes.rotate(-1)
        self.received.extend(data[:n])
        if len(self.received) >= 13:
            req, reply = self.exchanges.popleft()
            if bytes(self.received) != req or req[11:] != independent_checksum(req[:11]):
                raise AssertionError(f'wrong request {self.received.hex()}, expected {req.hex()}')
            self.sent.append(req)
            self.received.clear()
            self.pending.extend(reply)
        return n

    def read(self, size):
        if self.closed or self.received:
            raise AssertionError('read before request was complete')
        if not 1 <= size <= 4096:
            raise AssertionError(f'unbounded read size {size}')
        n = min(self.reads[0], size, len(self.pending))
        self.reads.rotate(-1)
        data = self.pending[:n]
        del self.pending[:n]
        return bytes(data)

    def close(self):
        self.closed = True

    def finished(self):
        return not self.pending and not self.received and not self.exchanges


def client(pairs, *, timeout=12, **serial_options):
    fake = FakeSerial(pairs, **serial_options)
    clock = Clock()
    return p.Reed8(fake, clock=clock, sleep=clock.sleep, timeout=timeout), fake, clock


class WireTests(unittest.TestCase):
    def test_fixed_frames(self):
        for op, expected in {
                'I': '5238490000000000000000d347', 'S': '5238530000000000000000dda1',
                'X': '5238580000000000000000e2ce', 'R': '5238520000000000000000dc98'}.items():
            self.assertEqual(p.encode_request(op), bytes.fromhex(expected))
        self.assertEqual(p.encode_request('A', 1).hex(), '5238410000000000000000cbff')
        self.assertEqual(p.encode_request('E', 1000, 24, 15, 3, 1).hex(), '5238451700e7030f000301e397')
        self.assertEqual(p.encode_request('E', 65536, 65536, 65535, 255, 255).hex(),
                         '523845ffffffffffffffffc7ff')

    def test_arm_validation_precedes_io(self):
        device, fake, _ = client([])
        for bad in [{'count': 0}, {'count': 65537}, {'count': 1.0}, {'count': True},
                    {'div': 0}, {'div': 65537}, {'pre': -1}, {'pre': 4},
                    {'mask': -1}, {'mask': 256}, {'value': -1}, {'value': 256},
                    {'edge': True, 'mask': 0}, {'edge': 'no'}]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                device.arm(**({'count': 4} | bad))
        for op in ['a', 'II', '', None, 'Q', b'I']:
            with self.assertRaises(ValueError):
                p.encode_request(op)
        for invalid in [0, -1, float('nan'), float('inf'), True]:
            with self.assertRaises(ValueError):
                device.capture(5, timeout=invalid)
        self.assertTrue(fake.finished())

    def test_fragmented_capture_read_again_and_abort(self):
        data = b'R8\x00\xff'
        pairs = [(request('I'), b'noiseRR' + response('I', b'REED8/1 12000000 65536')),
                 (request('E', 4, 24, 1, 3, 1), response('E'))]
        pairs += [(request('S'), response('S', bytes([bits]))) for bits in (1, 3, 6)]
        pairs += [(request('R'), response('R', data))] * 2
        pairs += [(request('X'), response('X')), (request('S'), response('S', b'\0'))]
        device, fake, _ = client(pairs)
        self.assertEqual(device.info(), 'REED8/1 12000000 65536')
        self.assertEqual(device.capture(4, 24, 1, 3, 1, True), data)
        self.assertEqual(device.read(), data)
        device.abort()
        self.assertEqual(device.status(), p.Status.IDLE)
        self.assertTrue(fake.finished())

    def test_full_capacity_and_smallest_capture(self):
        for size in (1, 65535, 65536):
            data = (bytes(range(256)) * 256)[:size]
            reply = response('R', data)
            self.assertEqual(struct.unpack('<I', reply[4:8])[0], size)
            pairs = [(request('A', size, 65536, size - 1), response('A')),
                     (request('S'), response('S', b'\x06')), (request('R'), reply)]
            device, fake, _ = client(pairs, reads=(1, 255, 4096, 7, 2, 1001))
            self.assertEqual(device.capture(size, div=65536, pre=size - 1), data)
            self.assertTrue(fake.finished())

    def test_all_device_errors_keep_frame_alignment(self):
        for code in range(1, 6):
            d, fake, _ = client([(request('R'), response('R', status=code)),
                                 (request('S'), response('S', b'\x01'))])
            with self.assertRaises(p.DeviceError) as caught:
                d.read()
            self.assertEqual((caught.exception.status, caught.exception.op), (code, 'R'))
            self.assertEqual(d.status(), p.Status.BUSY)
            self.assertTrue(fake.finished())

    def test_rejected_rearm_retains_sample_count(self):
        d, fake, _ = client([(request('A', 3), response('A')),
                             (request('A', 9), response('A', status=4)),
                             (request('R'), response('R', b'abc'))])
        d.arm(3)
        with self.assertRaises(p.DeviceError):
            d.arm(9)
        with self.assertRaises(ValueError):
            d.read(9)
        self.assertEqual(d.read(), b'abc')
        self.assertTrue(fake.finished())

    def test_malformed_headers_and_payloads(self):
        invalid = [('S', response('X')), ('S', response('S', b'')),
                   ('S', response('S', b'12')), ('S', response('S', status=6)),
                   ('S', response('S', b'!', status=5)),
                   ('I', response('I', b'REED8/2 12000000 65536')),
                   ('I', response('I', b'REED8/1 12000000 65536\n')),
                   ('X', response('X', b'\0')), ('R', response('R')),
                   ('R', response('R', length=65537)), ('R', response('R', length=0xffffffff))]
        invalid += [('S', response('S', bytes([x]))) for x in (2, 4, 5, 7, 8, 255)]
        for op, reply in invalid:
            with self.subTest(op=op, reply=reply):
                d, fake, _ = client([(request(op), reply)])
                with self.assertRaises(p.ProtocolError):
                    {'I': d.info, 'X': d.abort, 'S': d.status, 'R': d.read}[op]()
                with self.assertRaises(p.ProtocolError):
                    d.status()
                self.assertEqual(len(fake.sent), 1)
        d, _, _ = client([(request('R'), response('R', b'abc'))])
        with self.assertRaisesRegex(p.ProtocolError, 'length'):
            d.read(4)

    def test_corruption_of_either_sum_or_body_is_fatal(self):
        for packet in [response('R', b'abc'), response('R', status=5)]:
            for byte in range(8, len(packet)):
                bad = bytearray(packet)
                bad[byte] ^= 1
                d, _, _ = client([(request('R'), bad)])
                with self.assertRaisesRegex(p.ProtocolError, 'checksum'):
                    d.read()

    def test_every_truncated_frame_stops_further_io(self):
        packet = response('R', b'R8\xff')
        for cut in range(len(packet)):
            d, fake, _ = client([(request('R'), packet[:cut])], timeout=0.01, reads=(2,))
            with self.assertRaises(p.TransportTimeout):
                d.read()
            with self.assertRaises(p.ProtocolError):
                d.abort()
            self.assertEqual(len(fake.sent), 1)

    def test_nonprogress_and_late_io(self):
        d, _, _ = client([(request('I'), b'')], writes=(0,))
        with self.assertRaises(p.TransportTimeout):
            d.info()
        d, fake, clock = client([(request('S'), response('S', b'\1'))], timeout=0.1)
        base = fake.read

        def late(n):
            clock.sleep(0.11)
            return base(n)

        fake.read = late
        with self.assertRaises(p.TransportTimeout):
            d.status()

    def test_wait_expiry_preserves_device_and_connection(self):
        d, fake, _ = client([(request('A', 1), response('A')),
                             (request('S'), response('S', b'\x01')),
                             (request('S'), response('S', b'\x06'))], reads=(4096,))
        with self.assertRaises(p.CaptureTimeout):
            d.capture(1, timeout=0.01, poll_interval=0.1)
        self.assertEqual(d.status(), p.Status.TRIGGERED | p.Status.DONE)
        self.assertTrue(fake.finished())

    def test_done_reply_after_wait_deadline_does_not_start_read(self):
        d, fake, clock = client([(request('A'), response('A')),
                                 (request('S'), response('S', b'\x06'))], reads=(4096,))
        base = fake.read

        def late_status(size):
            if len(fake.sent) == 2:
                clock.sleep(0.02)
            return base(size)

        fake.read = late_status
        with self.assertRaises(p.CaptureTimeout):
            d.capture(1, timeout=0.01)
        self.assertTrue(fake.finished())

    def test_invalid_transport_counts_are_rejected(self):
        for value in (None, -1, True, 14):
            d, fake, _ = client([])
            fake.write = lambda data: value
            with self.assertRaises(p.ProtocolError):
                d.info()
        for part in (None, 'R8', bytes(3)):
            d, fake, _ = client([(request('I'), b'')])
            fake.read = lambda size: part
            with self.assertRaises(p.ProtocolError):
                d.info()

    def test_randomized_stress(self):
        rng = random.Random(20270101)
        for i in range(256):
            n = rng.randint(1, 65536 if i % 16 == 0 else 1200)
            div, pre = rng.randint(1, 65536), rng.randrange(n)
            edge = bool(rng.getrandbits(1))
            mask, value = rng.randint(int(edge), 255), rng.randint(0, 255)
            op = 'E' if edge else 'A'
            data = rng.randbytes(n)
            pairs = [(request(op, n, div, pre, mask, value), response(op)),
                     (request('S'), response('S', b'\x06')),
                     (request('R'), response('R', data))]
            d, fake, _ = client(pairs, reads=(0, rng.randint(1, 8), rng.randint(9, 4096)),
                                writes=(rng.randint(1, 13), 1, 3))
            self.assertEqual(d.capture(n, div, pre, mask, value, edge), data)
            self.assertTrue(fake.finished())

    def test_idle_during_capture_poisons_client_and_clears_count(self):
        d, fake, _ = client([(request('A', 100), response('A')),
                             (request('S'), response('S', b'\x00'))])
        with self.assertRaises(p.ProtocolError):
            d.capture(100)
        with self.assertRaises(p.ProtocolError):
            d.status()
        with self.assertRaises(p.ProtocolError):
            d.read(50)
        self.assertEqual(len(fake.sent), 2)
        self.assertTrue(fake.finished())

    def test_standalone_idle_status_clears_cached_count(self):
        d, fake, _ = client([(request('A', 100), response('A')),
                             (request('S'), response('S', b'\x00')),
                             (request('R'), response('R', status=5))])
        d.arm(100)
        self.assertEqual(d.status(), p.Status.IDLE)
        with self.assertRaises(p.DeviceError) as caught:
            d.read(50)
        self.assertEqual((caught.exception.op, caught.exception.status), ('R', 5))
        self.assertTrue(fake.finished())
        d2, fake2, _ = client([(request('A', 100), response('A')),
                               (request('S'), response('S', b'\x01'))])
        d2.arm(100)
        self.assertEqual(d2.status(), p.Status.BUSY)
        with self.assertRaises(ValueError):
            d2.read(50)
        self.assertTrue(fake2.finished())


if __name__ == '__main__':
    unittest.main()
