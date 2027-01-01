"""Reed 8 sample timing and offline export. All time calculations use rationals."""
from dataclasses import dataclass
from fractions import Fraction
import hashlib
import json
import re
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

if __package__:
    from .reed8_protocol import CLOCK_HZ, CAPACITY, integer
else:
    from reed8_protocol import CLOCK_HZ, CAPACITY, integer

_PS = 10**12
_CHANNELS = [f'D{i}' for i in range(8)]
_UNITS = {'s': 1, 'ms': 1000, 'us': 10**6, 'ns': 10**9, 'ps': _PS}


def _nearest(x):
    """Round a nonnegative rational to an integer. Break ties upwards."""
    return (2 * x.numerator + x.denominator) // (2 * x.denominator)


def _decimal(text):
    if not re.fullmatch(r'(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)', text) or len(text) > 50:
        raise ValueError('expected a positive decimal number')
    x = Fraction(text)
    if not x:
        raise ValueError('expected a positive number')
    return x


def _quantity(x):
    return {'numerator': x.numerator, 'denominator': x.denominator, 'approx': float(x)}


@dataclass(frozen=True)
class Timing:
    div: int
    requested_period: Fraction | None = None

    def __post_init__(self):
        integer('div', self.div, 1, CAPACITY)

    @property
    def rate_hz(self):
        return Fraction(CLOCK_HZ, self.div)

    @property
    def period_ps(self):
        return Fraction(self.div * _PS, CLOCK_HZ)

    def tick(self, index):
        # Round absolute timestamps, never a previously rounded period.
        return (index * self.div * _PS + CLOCK_HZ // 2) // CLOCK_HZ

    @property
    def sr_hz(self):
        return _nearest(self.rate_hz)

    def describe(self, n):
        period = self.period_ps
        requested = self.requested_period * _PS if self.requested_period else period
        return {
            'clock_hz': CLOCK_HZ, 'div': self.div,
            'sample_rate_hz': _quantity(self.rate_hz),
            'period_ps': _quantity(period),
            'requested_period_ps': _quantity(requested),
            'period_error_ps': _quantity(period - requested),
            'last_sample_ps': _quantity((n - 1) * period),
            'duration_ps': _quantity(n * period),
            'vcd': {
                'tick_ps': 1,
                'max_abs_error_ps': _quantity(Fraction(1, 3) if period.denominator == 3 else Fraction(0)),
                'end_error_ps': _quantity(self.tick(n) - n * period),
            },
            'sr': {
                'sample_rate_hz': self.sr_hz,
                'rate_error_hz': _quantity(self.sr_hz - self.rate_hz),
                'end_error_ps': _quantity(n * (Fraction(_PS, self.sr_hz) - period)),
            },
        }


def choose_timing(*, div=None, period=None, rate=None):
    """Select the nearest hardware period. Return None for an unknown divider."""
    if sum(v is not None for v in (div, period, rate)) > 1:
        raise ValueError('select only one of div, period or rate')
    if div is not None:
        return Timing(div)
    if period is not None:
        match = re.fullmatch(r'([0-9.]+)\s*(s|ms|us|ns|ps)', str(period).strip())
        if not match:
            raise ValueError('period must include units, for example 2us or 125ns')
        requested = _decimal(match[1]) / _UNITS[match[2]]
    elif rate is not None:
        requested = 1 / _decimal(str(rate))
    else:
        return None
    cycles = requested * CLOCK_HZ
    if not 1 <= cycles <= CAPACITY:
        raise ValueError('requested period is outside 1..65536 clock cycles at 12 MHz')
    return Timing(_nearest(cycles), requested)


def describe(data, timing, source, trigger_index=None, condition=None):
    n = integer('samples', len(data), 1, CAPACITY)
    if trigger_index is not None:
        integer('trigger index', trigger_index, 0, n - 1)
    return {
        'schema': 'reed8.samples.v1', 'source': source,
        'samples': n, 'channels_lsb_first': _CHANNELS.copy(),
        'raw_sha256': hashlib.sha256(data).hexdigest(),
        'trigger_index': trigger_index, 'condition': condition,
        'timing': None if timing is None else timing.describe(n),
    }


def json_bytes(info):
    return (json.dumps(info, ensure_ascii=True, sort_keys=True, indent=2) + '\n').encode()


def write_sr(stream, data, timing, info):
    """Write a sigrok session v2. The ZIP comment retains the precise timebase."""
    metadata = (
        '[global]\nsigrok version=0.6.0\n\n[device 1]\n'
        'capturefile=logic-1\nunitsize=1\ntotal probes=8\ntotal analog=0\n'
        f'samplerate={timing.sr_hz} Hz\n'
        + ''.join(f'probe{i + 1}={name}\n' for i, name in enumerate(_CHANNELS))
    )
    with ZipFile(stream, 'w') as z:
        for name, payload in (('version', b'2'), ('metadata', metadata.encode()),
                              ('logic-1-1', data)):
            z.writestr(ZipInfo(name), payload, compress_type=ZIP_DEFLATED)
        z.comment = json_bytes(info)


def write_vcd(stream, data, timing, info):
    """Eight scalar signals. The end marker closes the last sample interval."""
    def emit(text):
        stream.write(text.encode('ascii'))

    emit('$version Reed 8 $end\n$timescale 1 ps $end\n')
    emit(f'$comment sample rate {CLOCK_HZ}/{timing.div} Hz, {len(data)} samples $end\n')
    if info['trigger_index'] is not None:
        emit(f"$comment trigger index {info['trigger_index']} $end\n")
    emit('$scope module reed8 $end\n')
    for bit, name in enumerate(_CHANNELS):
        emit(f'$var wire 1 {chr(97 + bit)} {name} $end\n')
    emit('$upscope $end\n$enddefinitions $end\n#0\n$dumpvars\n')
    prev = data[0]
    for bit in range(8):
        emit(f'{(prev >> bit) & 1}{chr(97 + bit)}\n')
    emit('$end\n')
    for index, value in enumerate(data[1:], 1):
        changed = prev ^ value
        if changed:
            emit(f'#{timing.tick(index)}\n')
            for bit in range(8):
                if changed & (1 << bit):
                    emit(f'{(value >> bit) & 1}{chr(97 + bit)}\n')
            prev = value
    emit(f'#{timing.tick(len(data))}\n')
