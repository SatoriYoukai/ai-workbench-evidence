# Reed 8 · interface contract v1

Reed 8 is an eight-channel logic analyzer for the iCEBreaker (iCE40UP5K-SG48, 12 MHz). A small RV32I processor runs the control and transfer protocol in C. A separate logic block captures one eight-bit sample per selected clock using 64 KiB of internal single-port RAM. Sampling stops before host readout. No USB handshake is on the sampling path.

## Clock, source and build

All RTL uses one rising-edge 12 MHz clock and an active-high synchronous reset inside the top. Use synthesizable Verilog-2005 or the subset of SystemVerilog accepted by both Yosys and Icarus. Module files have a .v suffix. The top is reed_top, with parameters MEMFILE = "firmware.hex" and CLKS_PER_BIT = 104. Top ports are input clk, input btn_n, input uart_rx, output uart_tx, input [7:0] probes, output led_g_n, output led_r_n. Reset comes from power-up sequencing and a synchronized active-low button. Green is lit while busy and red is lit on CPU trap. Both LEDs are active low. No PLL. No generated logic clocks.

## Core

In rtl/reed_cpu.v provide reed_cpu. Names are binding for direct test harnesses.

    input clk, rst
    output mem_valid, mem_instr
    output [31:0] mem_addr, mem_wdata
    output [3:0] mem_wstrb
    input mem_ready, mem_err
    input [31:0] mem_rdata
    output trap
    output [3:0] trap_cause
    output trace_valid
    output [31:0] trace_pc, trace_insn, trace_next_pc, trace_rd_data
    output [4:0] trace_rd

Reset PC to zero, x0 hardwired zero. Clear all other integer registers at reset, preferably via sequenced writes to an inferred BRAM register file. Execution starts after reset initialization. Single-outstanding unified bus. A transfer occurs only at a rising edge with mem_valid && mem_ready. Hold every request field stable until accepted. Address is always the little-endian aligned byte address, bits 1:0 zero. Zero wstrb means a read. Lane 0 is the byte at mem_addr. mem_instr distinguishes instruction fetch. mem_err is sampled at acceptance only and indicates no write took place at that address. No memory request in terminal trap state. The SoC may insert wait states.

Implement RV32I arithmetic, branches, jumps and data accesses. Allow misaligned data by splitting transactions as needed for addresses below 0x80000000. A split store is not atomic, and a fault on the second beat may leave the first beat committed. Reject all unaligned data transfers at or above 0x80000000 before any bus transfer. Trap on a misaligned taken jump or branch target with IALIGN=32, after clearing JALR bit 0. FENCE and FENCE.I retire as serialized operations with no side effect, including nonzero reserved fields. Separate instruction and data caches are absent. ECALL and EBREAK enter a sticky terminal trap. No privileged ISA, CSRs, interrupts, M, A, F, D or C. Trap causes 0 fetch target misalignment, 1 instruction access fault, 2 illegal, 3 breakpoint, 4 load misalignment, 5 load access fault, 6 store misalignment, 7 store access fault, 11 ECALL. trap_cause is local, not a CSR.

Publish a registered trace_valid pulse for each successfully retired instruction, never for an exception. Report its PC, word, next PC and GPR writeback. Report rd=0 and data=0 for no register write or discarded x0 write. The FPGA top may leave trace outputs open so they optimize away.

## Capture engine

In rtl/reed_capture.v provide reed_capture with the following ports.

    input clk, rst, arm, abort, edge_mode
    input [7:0] probes, mask, value
    input [15:0] div_m1, count_m1, pre, rd_index
    output [7:0] rd_data
    output busy, triggered, done

Synchronize all inputs from probes through two registers in this module. On arm, latch a legal configuration, clear old status and begin a new acquisition. Reset or abort clears busy, triggered, done, and takes priority over arm. Capture the first synchronized octet D = div_m1 + 1 clock edges after arm, and every D clocks thereafter. There are N = count_m1 + 1 samples including P = pre samples before the trigger and N-P-1 after. Require 0 <= P < N <= 65536. Use 17-bit arithmetic where needed. Never trigger before P real samples. The level condition is ((sample ^ value) & mask) == 0. In edge mode, a previous real sampled octet must exist, the condition must have been false for that octet and true now. In level mode a zero mask means unconditional trigger after prefill. The trigger octet is always at logical index P. The oldest sample is at logical index 0. Continue rolling indefinitely until a match or abort. busy covers prefill, waiting and post-trigger acquisition. triggered stays asserted from match through done. Once the last sample is written, set done and clear busy together. No retrigger until re-armed.

Use two SB_SPRAM256KA instances for 65536 bytes, byte mask writes and a coherent synchronous read path. The engine performs logical-to-physical translation internally. When done, rd_data is valid within two rising edges of a stable rd_index and remains valid until the index changes. Supply an equivalent portable simulation model guarded by REED_SIM only if required. Native simulation with the official IceStorm cells_sim.v model is a separate verification target.

## UART and MMIO

In rtl/reed_uart.v provide reed_uart #(parameter CLKS_PER_BIT=104).

    input clk, rst, rx
    output tx
    input tx_valid
    input [7:0] tx_data
    output tx_ready
    output rx_valid
    output [7:0] rx_data
    input rx_pop
    output rx_error
    input clear_error

Use 8N1, idle high, LSB first, nominal 115200 baud. TX accepts one byte at tx_valid && tx_ready. rx_valid is held with stable rx_data until rx_pop. Provide an RX FIFO with at least 16 bytes, preserving order under concurrent pop/push. Sticky framing/overrun rx_error is cleared with clear_error or reset. Synchronize RX. Only one rising edge per transferred byte shall produce a side effect.

In rtl/reed_top.v integrate modules under instance names cpu, capture, uart. Unified writable EBR at 0x00000000 through 0x00001fff (8 KiB) initialized using readmemh from MEMFILE, 2048 32-bit words, little-endian packing. The reset button does not reload the image. Disallow instruction fetch from peripherals, unmapped accesses and wrong-direction MMIO. All MMIO operations use full 32-bit words. Firmware only accesses documented registers. Use mem_err for unsupported bus transfers.

Offsets from 0x80000000, data right-justified, upper unused bits zero.

|Offset|Mode|Meaning|
|---|---|---|
|00|R|UART status bit 0 RX valid, bit 1 TX ready, bit 2 RX error|
|04|R|RX byte and pop once if valid|
|08|W|send low byte, wait for ready|
|0c|W|clear UART error|
|10|R|free-running 32-bit cycle count since reset|
|20|W|div_m1 [15:0]|
|24|W|count_m1 [15:0]|
|28|W|pre [15:0]|
|2c|W|mask [7:0], value [15:8], edge_mode [16]|
|30|W|1 arm or 2 abort, single-cycle pulse|
|34|R|capture status bit 0 busy, bit 1 triggered, bit 2 done|
|38|W|rd_index [15:0]|
|3c|R|rd_data [7:0] after the documented read latency|

## Wire protocol

Each request is exactly 13 octets. Integers are little-endian and operators are single ASCII characters. No unsolicited serial traffic. Host sends a new frame only after the prior response is complete.

    52 38 OP DIV_M1:u16 COUNT_M1:u16 PRE:u16 MASK:u8 VALUE:u8 A B

Each response carries a 32-bit body length, followed by the body and the same two-octet checksum.

    52 38 OP STATUS:u8 LENGTH:u32 BODY[LENGTH] A B

For each complete frame, initialize a=b=0. For each byte x starting at 0x52 and ending immediately before the two checksum bytes, set a=(a+x)&255 then b=(b+a)&255. Append a then b. This is a transport error check only. Responses echo OP. Status 0 OK, 1 checksum, 2 unknown command, 3 invalid parameters, 4 busy, 5 data not ready. Error body is empty. Good frame with bad checksum returns 1 without changing acquisition. Ignore junk before magic. Abandon a partial request after a 100 ms inter-byte gap, or on UART error. On error clear sticky flag and recover framing. For operations other than A and E the eight parameter bytes are sent as zero and ignored.

|OP|Successful effect and response body|
|---|---|
|I|ASCII REED8/1 12000000 65536 without newline or terminator|
|A|Arm level, validating pre <= count_m1. Empty body|
|E|Arm edge, validating pre <= count_m1 and nonzero mask. Empty body|
|S|Return one status byte matching capture MMIO 0x34|
|X|Abort or discard a completed capture. Empty body|
|R|Read N chronological sample bytes after done. Repeatable, non-destructive|

A and E while busy return 4. R without done returns 5. P, N and D refer to the accepted arm request. A valid arm discards any previous completed capture. All acquisition and control state remains local. The core must actually run the C firmware in the end-to-end check. No simulated shortcut may stand in for serial transfer when claiming a full-system result.

