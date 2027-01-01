"""An edge-by-edge reference for the external pins of reed_capture."""

from collections import deque
from dataclasses import dataclass
from random import Random


@dataclass(frozen=True)
class Setup:
    n: int
    p: int
    d: int
    edge: bool
    mask: int
    value: int

    def __post_init__(self):
        if not (0 <= self.p < self.n <= 65536 and 1 <= self.d <= 65536
                and 0 <= self.mask <= 255 and 0 <= self.value <= 255
                and (not self.edge or self.mask)):
            raise ValueError(self)

    def matches(self, byte):
        return ((byte ^ self.value) & self.mask) == 0


# Non-arm pins deliberately contradict the armed settings and keep changing.
DECOYS = (Setup(2, 1, 3, True, 1, 1), Setup(17, 0, 1, False, 0, 0x81))


class Reference:
    def __init__(self):
        self.time = 0
        self.sync = deque([0, 0])
        self.busy = self.triggered = self.done = False
        self.stable = 0
        self.last_index = None
        self.samples = self.reads = 0

    def tick(self, probe, setup, rst, abort, index):
        self.time += 1
        if rst:
            self.sync.clear()
            self.sync.extend((0, 0))
            byte = 0
        else:
            self.sync.append(probe)
            byte = self.sync.popleft()
        previously_done = self.done
        sampled = None
        if rst or abort:
            self.busy = self.triggered = self.done = False
        elif setup is not None:
            if self.busy:
                raise ValueError("arm while busy is outside these tests")
            self.config = setup
            self.arm_time = self.time
            self.history = deque(maxlen=setup.n)
            self.prev_match = None
            self.trigger_index = None
            self.busy = True
            self.triggered = self.done = False
        elif self.busy:
            c = self.config
            elapsed = self.time - self.arm_time
            if elapsed % c.d == 0:
                ordinal = elapsed // c.d - 1
                self.history.append(byte)
                sampled = byte
                self.samples += 1
                match = c.matches(byte)
                if (not self.triggered and ordinal >= c.p and match
                        and (not c.edge or self.prev_match is False)):
                    self.triggered = True
                    self.trigger_index = ordinal
                self.prev_match = match
                if self.triggered and ordinal == self.trigger_index + c.n - c.p - 1:
                    self.busy, self.done = False, True
                    self.snapshot = bytes(self.history)
                    if len(self.snapshot) != c.n:
                        raise ValueError("reference window is incomplete")
        # The done edge itself still writes the final byte. Count two
        # subsequent rising edges with stable index before checking a read.
        if previously_done and self.done:
            self.stable = self.stable + 1 if self.last_index == index else 1
        else:
            self.stable = 0
        self.last_index = index
        expected = None
        if self.stable >= 2:
            expected = self.snapshot[index]
            self.reads += 1
        return sampled, expected


class Stimulus:
    def __init__(self, dst, seed):
        self.dst = dst
        self.rng = Random(seed)
        self.ref = Reference()
        self.cases = []
        self.number = 0
        self.checked_indices = 0
        self.tick(0, rst=True)
        self.tick(0, rst=True, abort=True, arm=DECOYS[0])
        self.tick(0, abort=True, arm=DECOYS[1])

    def tick(self, probe, *, arm=None, rst=False, abort=False, index=0):
        r = self.ref
        sampled, read = r.tick(probe, arm, rst, abort, index)
        c = arm or DECOYS[r.time & 1]
        ctl = (rst << 3) | ((arm is not None) << 2) | (abort << 1) | c.edge
        flags = (r.busy << 3) | (r.triggered << 2) | (r.done << 1) | (read is not None)
        # One 120-bit row per rising edge, most significant field first.
        self.dst.write(f"{self.number:04x}{ctl:x}{probe:02x}{c.mask:02x}{c.value:02x}"
                       f"{c.d - 1:04x}{c.n - 1:04x}{c.p:04x}{index:04x}"
                       f"{flags:x}{read or 0:02x}\n")
        return sampled, read

    def read_window(self, c, samples):
        # Every valid logical index, followed by non-sequential reads. The
        # latter include holds and deliberately too-short changes that must
        # not be checked until the new index has been stable for two clocks.
        for index, byte in enumerate(samples):
            self.tick(self.rng.getrandbits(8), index=index)
            _, observed = self.tick(self.rng.getrandbits(8), index=index)
            if observed != byte:
                raise ValueError("stimulus and chronological window disagree")
            self.checked_indices += 1
        points = [0, c.n - 1, c.p, c.p - 1, c.p + 1, c.n - 2,
                  32767, 32768, 1, 2, 65535, 16384, 16383, c.n // 2]
        for _ in range(16):
            self.tick(self.rng.getrandbits(8), index=self.rng.randrange(c.n))
        for index in points:
            if 0 <= index < c.n:
                for _ in range(4):
                    self.tick(self.rng.getrandbits(8), index=index)

    def play(self, name, c, samples, trigger, cancel=None, clear_after=None):
        """Drive a specified sequence of octets at the actual sample times."""
        self.number += 1
        r = self.ref
        start = r.time + 1
        sampled_at = []
        # Sample j occurs at relative edge (j+1)*D. Drive the corresponding
        # external probe byte two edges earlier, even if that precedes arm.
        # Unobserved clocks carry independent noise, including match pulses.
        for offset in range(-3, c.d * len(samples) + 1):
            target = offset + 2
            if 0 < target <= c.d * len(samples) and target % c.d == 0:
                probe = samples[target // c.d - 1]
            else:
                probe = self.rng.getrandbits(8)
            sample, _ = self.tick(probe, arm=c if offset == 0 else None)
            if sample is not None:
                sampled_at.append(sample)
        if bytes(sampled_at) != samples or r.trigger_index != trigger:
            raise ValueError(f"bad planned samples or trigger in {name}")
        arm_cycle = start + 3
        if cancel:
            if not r.busy or r.done:
                raise ValueError(f"{name} should still be busy")
            # Let reset/abort compete with arm on the next sampling edge.
            for _ in range(c.d - 1):
                self.tick(self.rng.getrandbits(8))
            self.tick(0xff, arm=DECOYS[0], rst=cancel == "reset", abort=cancel == "abort")
            for _ in range(6):
                self.tick(self.rng.getrandbits(8))
            if r.busy or r.done or r.triggered:
                raise ValueError(f"{name} did not cancel")
            done_cycle = None
        else:
            done_cycle = r.time
            if not r.done or r.busy or not r.triggered or trigger is None:
                raise ValueError(f"{name} should have completed")
            # Independent chronological slice, without using physical indices.
            intended = samples[trigger - c.p:trigger + c.n - c.p]
            if intended != r.snapshot or len(intended) != c.n:
                raise ValueError(f"incorrect window in {name}")
            self.read_window(c, intended)
            if clear_after:
                self.tick(0xa7, arm=DECOYS[1], rst=clear_after == "reset",
                          abort=clear_after == "abort")
                self.tick(0x58)
        self.cases.append(dict(id=self.number, name=name, **vars(c), start=start,
                               arm=arm_cycle, end=r.time, sampled=len(samples),
                               trigger=trigger, done=done_cycle, cancel=cancel,
                               clear_after=clear_after))

    def planned(self, name, c, trigger):
        if trigger < c.p or (c.edge and trigger == 0) or (not c.mask and trigger != c.p):
            raise ValueError(name)
        data = bytearray(self.rng.randbytes(trigger + c.n - c.p))
        nonmatch_bit = c.mask & -c.mask
        for i in range(c.p, trigger):
            if c.matches(data[i]):
                data[i] ^= nonmatch_bit
        if c.edge and c.matches(data[trigger - 1]):
            data[trigger - 1] ^= nonmatch_bit
        data[trigger] = (data[trigger] & ~c.mask) | (c.value & c.mask)
        self.play(name, c, bytes(data), trigger)

    def directed(self):
        c = Setup
        self.play("one_level", c(1, 0, 1, False, 0, 0xff), bytes([0x95]), 0)
        self.play("one_edge", c(1, 0, 1, True, 0x80, 0x80),
                  bytes([0x80, 0xff, 0x7f, 0x81]), 3)
        self.play("prefill_high", c(6, 5, 1, False, 0x0c, 0x8c),
                  bytes([0x4c, 0x9c, 0x1c, 0x5c, 0x6c, 0xfc]), 5)
        self.play("edge_already_high", c(5, 2, 2, True, 0x40, 0xc1),
                  bytes([0, 0x40, 0x41, 0x42, 0x01, 0x44, 0x80, 0x40]), 5)
        self.play("edge_at_prefill", c(5, 2, 3, True, 0x03, 0x01),
                  bytes([1, 0, 1, 0, 1]), 2)
        # The only match is the probe byte applied on the arm edge. It must
        # arrive two edges later, after the external pins have already moved.
        self.play("arm_edge_pulse", c(4, 0, 1, False, 0xff, 0x80),
                  bytes([0x10, 0x80, 0x00, 0x23, 0xff]), 1, clear_after="abort")
        self.play("arm_edge_div2", c(1, 0, 2, False, 0xff, 0xd6),
                  bytes([0xd6]), 0, clear_after="reset")
        self.play("abort_prefill", c(17, 15, 3, False, 0, 0),
                  self.rng.randbytes(12), None, "abort")
        self.play("abort_final_edge", c(8, 0, 1, False, 0, 0),
                  self.rng.randbytes(7), 0, "abort")
        self.play("reset_trigger_edge", c(11, 3, 1, False, 0, 0),
                  self.rng.randbytes(3), None, "reset")
        self.play("reset_after_trigger", c(9, 0, 2, False, 0, 0),
                  self.rng.randbytes(5), 0, "reset")
        self.play("edge_no_transition", c(1, 0, 3, True, 1, 1),
                  bytes([0x01, 0x83, 0x7f, 0x91]) * 1025, None, "abort")
        self.play("level_no_match", c(9, 5, 1, False, 0x0f, 0x0a),
                  bytes([0xb9, 0x8b, 0x0c, 0xff]) * 1025, None, "reset")
        self.planned("restart", c(19, 7, 5, True, 0xc3, 0x95), 47)

    def large(self):
        # The long edge case waits for more than three complete buffer
        # lengths. The oldest retained ordinal modulo 65536 is 32767.
        self.planned("full_first", Setup(65536, 0, 1, False, 0, 0xa9), 0)
        self.planned("full_last_wrap", Setup(65536, 65535, 1, True, 0xff, 0x6a),
                     65535 + 2 * 65536 + 32767)
        self.planned("full_middle", Setup(65536, 32768, 1, False, 0x3d, 0x9e),
                     32768 + 65536 + 11)
        self.play("max_divisor", Setup(3, 1, 65536, True, 0xf0, 0xa5),
                  bytes([0x71, 0xa2, 0x03]), 1)

    def random_cases(self, count):
        for i in range(count):
            r = self.rng
            n = r.randint(1, 151)
            p = r.choice([0, n - 1, r.randrange(n)])
            edge = bool(r.getrandbits(1))
            mask = 0 if not edge and i % 9 == 0 else r.randint(1, 255)
            c = Setup(n, p, r.choice([1, 2, 3, 7, 16, r.randint(1, 31)]),
                      edge, mask, r.getrandbits(8))
            trigger = max(p, int(edge)) + (r.randrange(52) if mask else 0)
            self.planned(f"random_{i:03d}", c, trigger)


def generate(directory, seed, count, quick):
    with (directory / "vectors.hex").open("w", encoding="ascii", newline="\n") as file:
        sim = Stimulus(file, seed)
        sim.directed()
        if not quick:
            sim.large()
        sim.random_cases(count)
    return dict(cycles=sim.ref.time, samples=sim.ref.samples, reads=sim.ref.reads,
                checked_indices=sim.checked_indices, cases=sim.cases)
