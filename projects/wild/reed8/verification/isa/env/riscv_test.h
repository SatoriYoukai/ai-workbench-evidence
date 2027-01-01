/*
 * Bare-metal riscv_test.h shim for Reed 8 RV32I soft core.
 *
 * Target constraints:
 *   - Reset PC = 0x00000000, no privileged ISA, no CSRs, no trap handler.
 *   - Unified writable/executable 64 KiB testbench RAM at 0x00000000..0x0000FFFF.
 *   - Unambiguous 32-bit aligned MMIO sentinel at 0x80000000:
 *       PASS: 0x50410001 with TESTNUM (x3/gp) == 1
 *       FAIL: 0xFA110000 | (TESTNUM & 0xFFFF) with TESTNUM (x3/gp) preserved
 *
 * Note: This custom bare-metal execution environment runs the unmodified
 * upstream riscv-tests rv32ui suite as a unit-level verification harness.
 * It does not constitute official RISC-V architectural certification
 * (riscv-arch-test).
 */

#ifndef _REED8_RISCV_TEST_H
#define _REED8_RISCV_TEST_H

#define TESTNUM gp

#define RVTEST_RV32U
#define RVTEST_RV64U

#define RVTEST_CODE_BEGIN           \
    .section .text.init, "ax";      \
    .align 2;                       \
    .globl _start;                  \
_start:                             \
    li   TESTNUM, 0;

#define RVTEST_PASS                 \
    fence;                          \
    li   TESTNUM, 1;                \
    lui  t0, 0x80000;               \
    lui  t1, 0x50410;               \
    addi t1, t1, 1;                 \
    sw   t1, 0(t0);                 \
    j    .

#define RVTEST_FAIL                 \
    fence;                          \
    lui  t0, 0x80000;               \
    lui  t1, 0x00010;               \
    addi t1, t1, -1;                \
    and  t1, TESTNUM, t1;           \
    lui  t2, 0xFA110;               \
    or   t1, t1, t2;                \
    sw   t1, 0(t0);                 \
    j    .

#define RVTEST_CODE_END             \
    RVTEST_FAIL

#define RVTEST_DATA_BEGIN           \
    .align 4;                       \
    .globl begin_signature;         \
begin_signature:

#define RVTEST_DATA_END             \
    .align 4;                       \
    .globl end_signature;           \
end_signature:

#endif /* _REED8_RISCV_TEST_H */
