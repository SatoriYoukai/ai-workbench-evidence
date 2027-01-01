"""Deterministic RV32I instruction streams for the Reed 8 external-port test.

The encoder selects operands and builds blocks. It does not compute result
registers, branch outcomes during execution, or effective memory addresses.
"""

from dataclasses import dataclass, field
from random import Random


DATA_START = 0x4000_0000
DATA_SIZE = 8192
BASE = DATA_START + 4096
EBREAK = 0x0010_0073
ALU = ("add", "sll", "slt", "sltu", "xor", "srl", "or", "and")
R_OPS = ALU + ("sub", "sra")
I_OPS = ("addi", "slli", "slti", "sltiu", "xori", "srli", "ori", "andi", "srai")
LOADS = {0: "lb", 1: "lh", 2: "lw", 4: "lbu", 5: "lhu"}
STORES = {0: "sb", 1: "sh", 2: "sw"}
BRANCHES = {0: "beq", 1: "bne", 4: "blt", 5: "bge", 6: "bltu", 7: "bgeu"}
MNEMONICS = set(R_OPS + I_OPS + ("lui", "auipc", "jal", "jalr", "fence", "fence.i"))
MNEMONICS.update(LOADS.values(), STORES.values(), BRANCHES.values())
OFFSETS = (-2048, -2047, -2046, -2045, -1024, -512, -33, -32, -31, -4, -3, -2,
           -1, 0, 1, 2, 3, 4, 15, 16, 31, 32, 33, 127, 128, 255, 256, 511, 512,
           1023, 1024, 2044, 2045, 2046, 2047)


def encode_i(op, rd, f3, rs, imm):
    if not -2048 <= imm <= 2047:
        raise ValueError(f"bad I immediate {imm}")
    return ((imm & 4095) << 20) | (rs << 15) | (f3 << 12) | (rd << 7) | op


def addi(rd, rs, imm):
    return encode_i(0x13, rd, 0, rs, imm)


def store(f3, rs1, rs2, imm):
    if not -2048 <= imm <= 2047:
        raise ValueError(f"bad S immediate {imm}")
    return (((imm & 0xfe0) << 20) | (rs2 << 20) | (rs1 << 15) |
            (f3 << 12) | ((imm & 31) << 7) | 0x23)


def branch(f3, rs1, rs2, offset):
    if offset % 2 or not -4096 <= offset <= 4094:
        raise ValueError(f"bad branch offset {offset}")
    return (((offset & 0x1000) << 19) | ((offset & 0x7e0) << 20) | (rs2 << 20) |
            (rs1 << 15) | (f3 << 12) | ((offset & 0x1e) << 7) |
            ((offset & 0x800) >> 4) | 0x63)


def jal(rd, offset):
    if offset % 2 or not -1048576 <= offset <= 1048574:
        raise ValueError(f"bad jump offset {offset}")
    return (((offset & 0x100000) << 11) | ((offset & 0x7fe) << 20) |
            ((offset & 0x800) << 9) | (offset & 0xff000) | (rd << 7) | 0x6f)


def alu(f3, rd, rs1, rs2, alternate=False):
    if alternate and f3 not in (0, 5):
        raise ValueError("not a SUB or SRA")
    return ((int(alternate) << 30) | (rs2 << 20) | (rs1 << 15) |
            (f3 << 12) | (rd << 7) | 0x33)


def upper(rd, imm20, pc=False):
    return ((imm20 & 0xfffff) << 12) | (rd << 7) | (0x17 if pc else 0x37)


def fence(insn, unused=0):
    return (unused & 0xffff8f80) | (int(insn) << 12) | 0x0f


@dataclass
class Program:
    seed: int
    random_blocks: int
    words: list[int] = field(default_factory=list, init=False)

    def __post_init__(self):
        self.rng = Random(self.seed)
        self.initial_data = self.rng.randbytes(DATA_SIZE)
        self.prelude()
        self.body_start = len(self.words) * 4
        for _ in range(self.random_blocks):
            self.random_block()
        self.body_end = len(self.words) * 4
        self.signature()

    def emit(self, *words):
        self.words.extend(words)

    def prelude(self):
        # Read each register before this program can have changed it.
        for rs in reversed(range(32)):
            self.emit(addi(31, rs, 0))
        self.emit(upper(30, BASE >> 12), addi(1, 0, -1), addi(2, 0, 1),
                  upper(3, 0x80000), addi(4, 3, -1), addi(5, 0, -2048),
                  addi(6, 0, 2047), upper(7, 0xfffff, pc=True))
        # Simultaneously test discarded writes and genuine unchanged writes.
        self.emit(addi(0, 1, 0), addi(0, 0, -1), addi(8, 0, 0), addi(8, 8, 0))
        for rd in range(1, 32):
            if rd != 30:
                self.emit(addi(rd, rd, 0))
        for f3 in range(8):
            self.emit(alu(f3, 9, 3, 4), alu(f3, 9, 1, 2))
            if f3 in (0, 5):
                self.emit(alu(f3, 9, 3, 4, True), alu(f3, 9, 4, 1, True))
            if f3 not in (1, 5):
                for imm in (-2048, -1, 0, 1, 2047):
                    self.emit(encode_i(0x13, 10, f3, 3, imm))
        # Shift counts exercise every low-five-bit value with nonzero high bits.
        for n in range(32):
            self.emit(addi(11, 0, n - 32))
            for f3, alt in ((1, False), (5, False), (5, True)):
                self.emit(alu(f3, 12, 3, 11, alt),
                          encode_i(0x13, 13, f3, 3, n + (1024 if alt else 0)))
        for f3, (a, b) in {0: (0, 0), 1: (0, 1), 4: (1, 0),
                            5: (0, 1), 6: (0, 1), 7: (1, 0)}.items():
            self.emit(branch(f3, a, b, 8), EBREAK)
            # An untaken branch must not trap for a two-byte aligned target.
            c, d = ((0, 1) if f3 == 0 else (0, 0) if f3 == 1 else (b, a))
            self.emit(branch(f3, c, d, 2), addi(14, 14, 1))
        self.emit(addi(29, 0, 3), addi(29, 29, -1), branch(1, 29, 0, -4))
        # Execute both forward and backward targets including noncontiguous
        # immediate bits in B/J encodings. Guard words must never retire.
        for width in (8, 2052, 4096):
            self.emit(jal(15, width), jal(0, width))
            self.emit(*([EBREAK] * (width // 4 - 2)))
            self.emit(jal(16, 4 - width))
        self.emit(branch(0, 0, 0, 2052), jal(0, 2052))
        self.emit(*([EBREAK] * (2052 // 4 - 2)))
        self.emit(branch(0, 0, 0, -2048))
        # JALR must use the old rs1 when rd == rs1, clearing bit zero.
        self.emit(upper(29, 0, True), encode_i(0x67, 29, 0, 29, 13), EBREAK)
        self.emit(upper(29, 0, True), addi(29, 29, 31),
                  encode_i(0x67, 0, 0, 29, -14), EBREAK)
        self.emit(upper(29, 0, True), jal(0, 8), jal(0, 8),
                  encode_i(0x67, 28, 0, 29, 9))
        self.emit(fence(False), fence(True), fence(False, -1), fence(True, -1))
        # Each load/store width at every byte offset. Deliberately force 0x80
        # and 0xff as the sign byte and check both signed and unsigned reads.
        self.emit(upper(20, 0x80808), addi(20, 20, 0x080))
        for lane in range(4):
            for imm in (-2048 + lane, 2044 + lane, -4 + lane, lane):
                for f3 in STORES:
                    self.emit(store(f3, 30, 20 if imm >= 0 else 1, imm))
                    for load_f3 in LOADS:
                        self.emit(encode_i(0x03, 21, load_f3, 30, imm))
                    self.emit(encode_i(0x03, 0, f3, 30, imm))
        self.emit(store(2, 30, 30, 19), encode_i(0x03, 22, 2, 30, 19))
        # A load may overwrite its own address register.
        self.emit(addi(28, 30, -19), encode_i(0x03, 28, 2, 28, 20))

    def random_block(self):
        r = self.rng
        choose = r.choice
        a, b = r.randrange(32), r.randrange(32)
        # x30 is a stable base for all random accesses.
        rd = choose([r.randrange(30), r.randrange(1, 30), a if a != 30 else 31])
        imm = choose((choose(OFFSETS), r.randrange(-2048, 2048)))
        n = r.randrange(100)
        if n < 23:
            op = r.randrange(10)
            f3 = (0, 5)[op - 8] if op >= 8 else op
            self.emit(alu(f3, rd, a, b, op >= 8))
        elif n < 43:
            op = r.randrange(9)
            f3 = 5 if op == 8 else op
            if f3 in (1, 5):
                imm = r.randrange(32) + (1024 if op == 8 else 0)
            self.emit(encode_i(0x13, rd, f3, a, imm))
        elif n < 50:
            self.emit(upper(rd, r.getrandbits(20), bool(r.getrandbits(1))))
        elif n < 65:
            self.emit(encode_i(0x03, rd, choose(tuple(LOADS)), 30, imm))
        elif n < 79:
            f3 = choose(tuple(STORES))
            self.emit(store(f3, 30, a, imm))
            if r.getrandbits(1):
                self.emit(encode_i(0x03, rd, choose(tuple(LOADS)), 30, imm))
        elif n < 90:
            distance = r.randint(1, 4)
            self.emit(branch(choose(tuple(BRANCHES)), a, b, 4 * (1 + distance)))
            for _ in range(distance):
                self.emit(addi(rd, a, imm))
        elif n < 94:
            skip = r.randint(1, 6)
            self.emit(jal(rd, 4 * (skip + 1)), *([EBREAK] * skip))
        elif n < 98:
            # Random signed low offset, random low bit, and rd/rs1 aliasing.
            bias = r.randint(-2000, 2000)
            dest = choose((rd, 29, 0))
            self.emit(upper(29, 0, True), addi(29, 29, bias),
                      encode_i(0x67, dest, 0, 29, 16 + r.getrandbits(1) - bias),
                      EBREAK)
        elif n == 98:
            self.emit(addi(29, 0, r.randint(2, 6)), addi(29, 29, -1),
                      branch(1, 29, 0, -4))
        else:
            self.emit(fence(bool(r.getrandbits(1)), r.getrandbits(32)))

    def signature(self):
        # Observe the architectural state on the real bus before a register
        # is clobbered by the final memory sweep. The separate signature page
        # never overlaps the random access window, even at an unaligned end.
        self.emit(addi(30, 30, -2048), store(2, 30, 29, -2048 + 29 * 4),
                  addi(29, 30, -2048), addi(30, 30, 1024), addi(30, 30, 1024))
        for reg in range(32):
            if reg != 29:
                self.emit(store(2, 29, reg, reg * 4))
        # Re-read every byte that a random store could have affected.
        for off in range(-2048, 2048, 4):
            self.emit(encode_i(0x03, 28, 2, 30, off))
        self.emit(addi(29, 30, 1), encode_i(0x03, 28, 2, 29, 2047))
        self.emit(EBREAK)
