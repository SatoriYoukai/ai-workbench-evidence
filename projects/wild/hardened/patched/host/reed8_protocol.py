"""Reed 8 wire protocol v1. No serial-port discovery or pySerial dependency."""
from enum import IntFlag
import math
import struct
import threading
import time
from typing import Protocol

CLOCK_HZ = 12_000_000
CAPACITY = 65_536
IDENT = 'REED8/1 12000000 65536'
MAGIC = b'R8'
_REQUEST = struct.Struct('<2scHHHBB')
_RESPONSE = struct.Struct('<2scBI')
_ERRORS = {
    1: 'request checksum failed',
    2: 'unknown command',
    3: 'invalid parameters',
    4: 'acquisition busy',
    5: 'capture not ready',
}


class SerialLike(Protocol):
    """Both calls must return within a bounded time. No other methods needed."""

    def write(self, data: bytes) -> int: ...
    def read(self, size: int) -> bytes: ...


class Status(IntFlag):
    IDLE = 0
    BUSY = 1
    TRIGGERED = 2
    DONE = 4


class Reed8Error(Exception):
    """Base class for wire and acquisition errors."""


class DeviceError(Reed8Error):
    """Valid error frame from the device. The connection is still usable."""

    def __init__(self, op, status):
        self.op, self.status = op, status
        super().__init__(f'{op}: device error {status} ({_ERRORS[status]})')


class ProtocolError(Reed8Error):
    """Inconsistent or corrupt response. Reopen a clean transport before retrying."""


class TransportTimeout(Reed8Error, TimeoutError):
    """The deadline for one complete request/response exchange expired."""


class CaptureTimeout(Reed8Error, TimeoutError):
    """Polling timed out. The device may still be armed. No abort was sent."""


def checksum(data: bytes) -> bytes:
    a = b = 0
    for x in data:
        a = (a + x) & 255
        b = (b + a) & 255
    return bytes((a, b))


def integer(name, value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'{name} must be an integer in {low}..{high}')
    return value


def seconds(name, value, *, allow_zero=False):
    if (type(value) not in (int, float) or not math.isfinite(value)
            or value < 0 or (value == 0 and not allow_zero)):
        limit = 'nonnegative' if allow_zero else 'positive'
        raise ValueError(f'{name} must be finite and {limit}')
    return float(value)


def encode_request(op: str, count=None, div=1, pre=0, mask=0, value=0) -> bytes:
    """Encode an operation. Counts and dividers are actual values, never minus one."""
    if not isinstance(op, str) or len(op) != 1 or op not in 'IAESXR':
        raise ValueError('op must be I, A, E, S, X or R')
    if op in ('A', 'E'):
        integer('count', count, 1, CAPACITY)
        integer('div', div, 1, CAPACITY)
        integer('pre', pre, 0, count - 1)
        integer('mask', mask, 1 if op == 'E' else 0, 255)
        integer('value', value, 0, 255)
        payload = _REQUEST.pack(MAGIC, op.encode(), div - 1, count - 1, pre, mask, value)
    else:
        if (count, div, pre, mask, value) != (None, 1, 0, 0, 0):
            raise ValueError('only A and E accept parameters')
        payload = MAGIC + op.encode() + bytes(8)
    return payload + checksum(payload)


class Reed8:
    """One synchronous connection. The caller opens and closes its serial stream.

    timeout bounds each complete exchange including the body. Use a bounded
    transport read/write timeout so a stalled underlying call can return.
    """

    def __init__(self, serial_like: SerialLike, timeout=12.0, *,
                 clock=time.monotonic, sleep=time.sleep):
        self.port = serial_like
        self.timeout = seconds('timeout', timeout)
        self._clock, self._sleep = clock, sleep
        self._lock = threading.RLock()
        self._count = None
        self._lost = False

    def _check_time(self, deadline, phase):
        left = deadline - self._clock()
        if left <= 0:
            raise TransportTimeout(f'timeout during {phase}')
        return left

    def _write(self, frame, deadline):
        sent = 0
        while sent < len(frame):
            self._check_time(deadline, 'request write')
            start = self._clock()
            n = self.port.write(frame[sent:])
            self._check_time(deadline, 'request write')
            if type(n) is not int or not 0 <= n <= len(frame) - sent:
                raise ProtocolError('invalid serial write count')
            if n == 0 or (sent + n < len(frame) and self._clock() - start >= 0.1):
                raise TransportTimeout('serial write stalled during a request')
            sent += n

    def _read_exact(self, n, deadline, phase):
        data = bytearray()
        while len(data) < n:
            self._check_time(deadline, phase)
            size = min(4096, n - len(data))
            part = self.port.read(size)
            left = self._check_time(deadline, phase)
            if not isinstance(part, (bytes, bytearray, memoryview)):
                raise ProtocolError(f'invalid serial read during {phase}')
            part = bytes(part)
            if len(part) > size:
                raise ProtocolError(f'too many bytes during {phase}')
            if part:
                data.extend(part)
            else:
                self._sleep(min(0.001, left))
        return bytes(data)

    def _response(self, op, expected, deadline):
        prefix = self._read_exact(2, deadline, 'response magic')
        while prefix != MAGIC:
            prefix = prefix[1:] + self._read_exact(1, deadline, 'response magic')
        header = prefix + self._read_exact(_RESPONSE.size - 2, deadline, 'response header')
        _, echo, status, size = _RESPONSE.unpack(header)
        if echo != op.encode():
            raise ProtocolError(f'expected {op} response, received {echo!r}')
        if status and status not in _ERRORS:
            raise ProtocolError(f'{op}: unknown response status {status}')
        if status:
            valid = size == 0
        elif op == 'R':
            valid = 1 <= size <= CAPACITY and (expected is None or expected == size)
        else:
            valid = size == {'I': len(IDENT), 'A': 0, 'E': 0, 'S': 1, 'X': 0}[op]
        if not valid:
            raise ProtocolError(f'{op}: invalid response length {size} for status {status}')
        body = self._read_exact(size, deadline, 'response body')
        trailer = self._read_exact(2, deadline, 'response checksum')
        if trailer != checksum(header + body):
            raise ProtocolError(f'{op}: bad response checksum')
        if status:
            raise DeviceError(op, status)
        if op == 'I' and body != IDENT.encode():
            raise ProtocolError('unexpected device identification')
        if op == 'S' and body[0] not in (0, 1, 3, 6):
            raise ProtocolError(f'invalid capture flags 0x{body[0]:02x}')
        return body

    def _exchange(self, frame, expected=None):
        if self._lost:
            raise ProtocolError('incomplete or corrupt exchange. Reopen a clean connection')
        deadline = self._clock() + self.timeout
        # A broken exchange can leave delayed bytes in the receive stream.
        # Never issue another command on it or replay a side-effecting request.
        self._lost = True
        try:
            self._write(frame, deadline)
            result = self._response(chr(frame[2]), expected, deadline)
        except DeviceError:
            self._lost = False
            raise
        self._lost = False
        return result

    def info(self) -> str:
        with self._lock:
            return self._exchange(encode_request('I')).decode('ascii')

    def status(self) -> Status:
        with self._lock:
            flags = Status(self._exchange(encode_request('S'))[0])
            if flags == Status.IDLE:
                self._count = None
            return flags

    def arm(self, count, div=1, pre=0, mask=0, value=0, edge=False):
        if type(edge) is not bool:
            raise ValueError('edge must be a boolean')
        frame = encode_request('E' if edge else 'A', count, div, pre, mask, value)
        with self._lock:
            self._exchange(frame)
            self._count = count

    def abort(self):
        """Stop acquisition or discard the completed capture."""
        with self._lock:
            self._exchange(encode_request('X'))
            self._count = None

    def read(self, count=None) -> bytes:
        """Read a completed capture without consuming it."""
        with self._lock:
            if count is not None:
                integer('count', count, 1, CAPACITY)
                if self._count is not None and self._count != count:
                    raise ValueError(f'expected count conflicts with armed count {self._count}')
            data = self._exchange(encode_request('R'), self._count or count)
            self._count = len(data)
            return data

    def capture(self, count, div=1, pre=0, mask=0, value=0, edge=False,
                timeout=30.0, poll_interval=0.05) -> bytes:
        """Arm, wait for done, then read. timeout covers the polling phase only."""
        timeout = seconds('capture timeout', timeout)
        interval = seconds('poll interval', poll_interval, allow_zero=True)
        with self._lock:
            self.arm(count, div, pre, mask, value, edge)
            deadline = self._clock() + timeout
            while self._clock() < deadline:
                flags = self.status()
                if self._clock() > deadline:
                    break
                if flags & Status.DONE:
                    return self.read(count)
                if not flags & Status.BUSY:
                    self._lost = True
                    raise ProtocolError('acquisition returned to idle before completion')
                self._sleep(min(interval, max(0, deadline - self._clock())))
            raise CaptureTimeout('capture wait expired. Check status or explicitly abort')
