"""Produce an external, instruction-by-instruction reference using Unicorn."""

from collections import Counter
from dataclasses import dataclass, field
import struct

import unicorn as uc
from unicorn import riscv_const as rv

from program import (ALU, BRANCHES, DATA_SIZE, DATA_START, EBREAK, I_OPS,
                     LOADS, MNEMONICS, STORES, Program)


GPR = [getattr(rv, f"UC_RISCV_REG_X{i}") for i in range(32)]
SHIFT_OPS = ("sll", "srl", "sra", "slli", "srli", "srai")
DIRECT = {0x37: "lui", 0x17: "auipc", 0x6f: "jal", 0x67: "jalr"}
REG_WRITES = {0x03, 0x13, 0x17, 0x33, 0x37, 0x67, 0x6f}
STORE_MASKS = {1, 2, 3, 4, 6, 7, 8, 12, 14, 15}


def decode(word):
    """Label the executed word for coverage. Never evaluate its result here."""
    op, f3 = word & 127, (word >> 12) & 7
    if op == 0x33:
        return {0: "sub", 5: "sra"}[f3] if word >> 30 & 1 else ALU[f3]
    if op == 0x13:
        return "srai" if f3 == 5 and word >> 30 & 1 else I_OPS[f3]
    if op == 0x03:
        return LOADS[f3]
    if op == 0x23:
        return STORES[f3]
    if op == 0x63:
        return BRANCHES[f3]
    if op == 0x0f:
        return {0: "fence", 1: "fence.i"}[f3]
    return DIRECT[op]


@dataclass
class Coverage:
    counts: Counter = field(default_factory=Counter)
    op: Counter = field(default_factory=Counter)
    branches: Counter = field(default_factory=Counter)
    lanes: Counter = field(default_factory=Counter)
    masks: Counter = field(default_factory=Counter)
    shifts: Counter = field(default_factory=Counter)
    registers: Counter = field(default_factory=Counter)

    def export(self):
        def require(counter, keys):
            missing = sorted(set(keys) - set(counter))
            if missing:
                raise ValueError(f"reference coverage missing {missing}")

        require(self.op, MNEMONICS)
        require(self.branches, (f"{name}.{direction}" for name in BRANCHES.values()
                                for direction in ("taken", "untaken")))
        require(self.lanes, (f"{name}.{lane}" for name in (*LOADS.values(), *STORES.values())
                             for lane in range(4)))
        require(self.masks, (f"{mask:x}" for mask in STORE_MASKS))
        require(self.shifts, (f"{name}.{n}" for name in SHIFT_OPS for n in range(32)))
        require(self.registers, (f"x{i}" for i in range(32)))
        require(self.counts, ("backward_jump", "backward_branch", "split_load",
                              "split_store", "unchanged_write", "discarded_write",
                              "load_to_x0", "jalr_rd_rs1", "fence_reserved",
                              "fence_i_reserved", "misaligned_single_beat"))
        return {name: dict(sorted(c.items())) for name, c in vars(self).items()}


def beats(event, shadow):
    """Turn one byte-addressed Unicorn access into minimal aligned bus beats.

    Supply the whole containing word for reads. Only compare enabled lanes for
    stores. Maintain a separate byte array and cross-check it with Unicorn at
    the end of the program.
    """
    kind, addr, width, value = event
    offset = addr - DATA_START
    if not 0 <= offset <= DATA_SIZE - width or width not in (1, 2, 4):
        raise ValueError(f"reference memory out of bounds {event}")
    for base in range(addr & ~3, addr + width, 4):
        if kind == uc.UC_MEM_READ:
            yield base, 0, struct.unpack_from("<I", shadow, base - DATA_START)[0]
        else:
            mask = data = 0
            for lane in range(4):
                i = base + lane - addr
                if 0 <= i < width:
                    byte = (value >> (8 * i)) & 255
                    mask |= 1 << lane
                    data |= byte << (8 * lane)
                    shadow[offset + i] = byte
            yield base, mask, data


def write_hex(path, words):
    with path.open("w", encoding="ascii", newline="\n") as dst:
        dst.writelines(f"{word:08x}\n" for word in words)


def generate(program: Program, directory):
    words = program.words
    write_hex(directory / "code.hex", words)
    write_hex(directory / "data.hex", struct.unpack(f"<{DATA_SIZE // 4}I", program.initial_data))
    machine = uc.Uc(uc.UC_ARCH_RISCV, uc.UC_MODE_RISCV32)
    code = struct.pack(f"<{len(words)}I", *words)
    code_size = (len(code) + 4095) & ~4095
    machine.mem_map(0, code_size, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    machine.mem_write(0, code)
    machine.mem_map(DATA_START, DATA_SIZE, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    machine.mem_write(DATA_START, program.initial_data)
    shadow = bytearray(program.initial_data)
    memory = []

    def observe(_machine, kind, addr, width, value, _user):
        memory.append((kind, addr, width, value))

    machine.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, observe)
    cov = Coverage()
    old = [machine.reg_read(reg) for reg in GPR]
    if any(old):
        raise ValueError(f"unexpected nonzero reset registers {old}")
    pc = 0
    end = len(code) - 4
    with (directory / "expected.tsv").open("w", encoding="ascii", newline="\n") as dst:
        for index in range(len(words) * 8):
            if pc & 3 or not 0 <= pc <= end:
                raise ValueError(f"unexpected reference PC 0x{pc:x} at step {index}")
            word = words[pc // 4]
            dst.write(f"F\t{pc:08x}\t{word:08x}\n")
            if pc == end and word == EBREAK:
                # The runner verifies this one terminating local trap directly.
                dst.write("T\t3\n")
                break
            if word == EBREAK:
                raise ValueError(f"reference hit a guard at step {index} pc=0x{pc:x}")
            name = decode(word)
            op = word & 127
            rd = ((word >> 7) & 31) if op in REG_WRITES else 0
            memory.clear()
            try:
                machine.emu_start(pc, code_size, count=1)
            except uc.UcError as exc:
                raise ValueError(f"Unicorn step {index} pc={pc:08x} insn={word:08x}: {exc}") from exc
            nxt = machine.reg_read(rv.UC_RISCV_REG_PC)
            data = machine.reg_read(GPR[rd]) & 0xffffffff
            if rd == 0 and data != 0:
                raise ValueError("reference x0 changed")
            cov.op[name] += 1
            cov.counts["retired"] += 1
            if program.body_start <= pc < program.body_end:
                cov.counts["random_region_retired"] += 1
            if op in REG_WRITES:
                cov.registers[f"x{rd}"] += 1
                if not rd:
                    cov.counts["discarded_write"] += 1
                elif old[rd] == data:
                    cov.counts["unchanged_write"] += 1
            if name in SHIFT_OPS:
                rs2 = (word >> 20) & 31
                n = rs2 if op == 0x13 else old[rs2] & 31
                cov.shifts[f"{name}.{n}"] += 1
            if op == 0x63:
                outcome = "taken" if nxt != pc + 4 else "untaken"
                cov.branches[f"{name}.{outcome}"] += 1
                if nxt < pc:
                    cov.counts["backward_branch"] += 1
            if op in (0x67, 0x6f) and nxt < pc:
                cov.counts["backward_jump"] += 1
            if op == 0x67 and rd and rd == (word >> 15) & 31:
                cov.counts["jalr_rd_rs1"] += 1
            if op == 0x0f and word & 0xf00f8f80:
                cov.counts["fence_reserved" if name == "fence" else "fence_i_reserved"] += 1
            if len(memory) != int(op in (0x03, 0x23)):
                raise ValueError(f"unexpected Unicorn accesses at pc={pc:08x}: {memory}")
            if memory:
                kind, addr, size, _value = memory[0]
                is_load = op == 0x03
                if kind != (uc.UC_MEM_READ if is_load else uc.UC_MEM_WRITE):
                    raise ValueError(f"wrong Unicorn access direction at {pc:08x}")
                cov.lanes[f"{name}.{addr & 3}"] += 1
                if is_load and not rd:
                    cov.counts["load_to_x0"] += 1
                if (addr & 3) + size > 4:
                    cov.counts["split_load" if is_load else "split_store"] += 1
                elif addr % size:
                    cov.counts["misaligned_single_beat"] += 1
                for base, mask, value in beats(memory[0], shadow):
                    if mask:
                        cov.masks[f"{mask:x}"] += 1
                    cov.counts["data_beats"] += 1
                    dst.write(f"D\t{base:08x}\t{mask:x}\t{value:08x}\n")
            dst.write(f"R\t{pc:08x}\t{word:08x}\t{nxt:08x}\t{rd:02x}\t{data:08x}\n")
            old[rd] = data
            pc = nxt
        else:
            raise ValueError("Unicorn step limit exceeded")
    if shadow != machine.mem_read(DATA_START, DATA_SIZE):
        raise ValueError("Unicorn memory callbacks and final data memory disagree")
    if old != [machine.reg_read(reg) & 0xffffffff for reg in GPR]:
        raise ValueError("unexpected register side effect in reference")
    return cov.export()
