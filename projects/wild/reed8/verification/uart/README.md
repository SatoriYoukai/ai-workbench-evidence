# Reed 8 UART Verification (`reed_uart`)

Direct self-checking testbench for [reed_uart.v](../../rtl/reed_uart.v) targeting `iverilog -g2012` and Yosys `synth_ice40`.

## Running the Simulation

From the `reed8/` root directory:

```sh
iverilog -g2012 -Wall -s tb_reed_uart -o /tmp/tb_reed_uart.vvp \
    rtl/reed_uart.v verification/uart/tb_reed_uart.v
vvp /tmp/tb_reed_uart.vvp
```

Expected output on pass (exit status `0`):

```text
=== Starting reed_uart suite (CLKS_PER_BIT=104) ===
PASS [CLKS_PER_BIT=104]: all 10 test groups passed.
=== Starting reed_uart suite (CLKS_PER_BIT=8) ===
PASS [CLKS_PER_BIT=8]: all 10 test groups passed.
=== ALL REED_UART VERIFICATION SUITES PASSED ===
```

Any assertion failure prints a `FAIL [...]` diagnostic and terminates with nonzero exit code via `$fatal(1)`.

## Optional Synthesis Resource Check

From the `reed8/` root directory:

```sh
yosys -p "read_verilog -sv rtl/reed_uart.v; synth_ice40 -top reed_uart; check -assert; stat"
```

Expected resource profile:
- The selected receiver with a 16-byte RX FIFO maps to one `SB_RAM40_4K` and zero `SB_SPRAM256KA` on Yosys 0.72+162. The standalone count is 112 `SB_LUT4` and 24 `SB_CARRY` cells before placement. See [the synthesis report](../../evidence/uart-synth.log).
- Single clock domain (`clk`), no latches, `check -assert` clean.

## Covered Test Groups (Executed at Both `CLKS_PER_BIT=104` and `CLKS_PER_BIT=8`)

1. **Reset and idle qualification**: Post-reset state (`tx=1`, `tx_ready=1`, `rx_valid=0`, `rx_error=0`); releasing reset while `rx=0` produces no spurious RX byte or error and qualifies cleanly once `rx` returns high.
2. **TX framing and handshake**: LSB-first 8N1 bit order, start/stop levels, exact `CLKS_PER_BIT` timing, `tx_ready` deassertion after acceptance, and no duplicate frame when `tx_valid` stays high across two cycles.
3. **Back-to-back RX frames and stability**: 16 contiguous bytes with zero inter-frame gap, `rx_valid`/`rx_data` held stable until `rx_pop`, FIFO ordering, and safe no-op on `rx_pop` when empty.
4. **Simultaneous full-duplex TX/RX traffic**: 24 concurrent TX and RX frames with staggered phase and distinct byte streams, verifying zero cross-talk or dropped bytes.
5. **Accumulated baud-rate error**: At `CLKS_PER_BIT=104`, 12 back-to-back bytes at `+3.8%` fast (`100` clks/bit) and 12 back-to-back bytes at `-3.8%` slow (`108` clks/bit); at `CLKS_PER_BIT=8`, 12 back-to-back frames with dithered fast bit durations (`+2.5%`). Confirms stop-center re-arming prevents cumulative drift.
6. **Noise / glitch rejection**: Low pulses of 1, 2, and `(CLKS_PER_BIT/2)-1` clocks during idle (including immediately preceding a valid frame) produce no byte and no `rx_error`, while the subsequent frame is received intact.
7. **Framing error and break recovery**: Stop bit `0` followed by a 12-bit low break sets sticky `rx_error`, discards the bad frame, holds `rx_error` across valid frames and `rx_pop` until `clear_error`, and resumes cleanly once the line returns idle high.
8. **16-byte FIFO overrun and recovery**: Filling 16 entries keeps `rx_error=0`; a 17th byte sets sticky `rx_error=1` while preserving the original 16 bytes in order; `clear_error` + drain recovers normal operation.
9. **Exact-edge concurrent push/pop and error priority**:
   - Simultaneous `rx_push` and `rx_pop` on 1-entry, 8-entry, and full 16-entry FIFOs (verifying zero overrun and exact ordering).
   - Pop delayed by `+1` cycle on a full 16-entry FIFO confirms overrun detection (proving exact edge alignment of the concurrent test).
   - Simultaneous `clear_error` and framing error confirms the new error wins.
10. **Mid-flight synchronous reset**: Asserting `rst` during simultaneous active TX, active RX, and non-empty FIFO cleanly restores idle outputs and allows immediate post-reset TX/RX recovery.
