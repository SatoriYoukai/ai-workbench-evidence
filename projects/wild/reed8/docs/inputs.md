# Inputs and scope of the checks

## Target board

The [iCEBreaker documentation](https://docs.icebreaker-fpga.org/hardware/icebreaker/) describes a 12 MHz FTDI clock, an iCE40UP5K in the SG48 package, an FT2232H serial link and internal single-port memory. The constraint file targets board **v1.0e**. Each pin below was checked against the QFN-48 pads in the [original KiCad PCB](https://github.com/icebreaker-fpga/icebreaker/blob/6b06cbc097fa48a813004fbfcbf2dc9a1ef448f6/hardware/v1.0e/icebreaker.kicad_pcb). The upstream PCB file has SHA-256 `5fdeded74e6dcaea43feb040877e73d3435fd4da4585ed725d6152a7d00481bf`.

|Function|FPGA pad|PCB net|
|---|---|---|
|Clock|35|FTDI_CLK|
|Reset button|10|~BUTTON|
|UART RX / TX|6 / 9|Rx_TTL / Tx_TTL|
|Green / red LED|37 / 11|~LEDG / ~LEDR|
|D0, D1, D2, D3|4, 2, 47, 45|P1A1 through P1A4|
|D4, D5, D6, D7|3, 48, 46, 44|P1A7 through P1A10|

The input bank is an unbuffered digital interface. No analog front end, level shifting, protection circuit, voltage characterization, board programming, or physical signal-integrity measurement is part of this project. The simulation and timing checks concern a synchronous design. Independent input synchronizers can introduce skew between channels on physical asynchronous buses.

## Real trace

[The sigrok project’s DS1307 directory](https://github.com/sigrokproject/sigrok-dumps/tree/0ad13477abc959d37fc9a5acbd23901c371c9c76/i2c/rtc_dallas_ds1307) contains a 500 kHz capture of a real-time clock bus, recorded with a Saleae Logic clone. The original `rtc_ds1307_500khz_sqw32khz_mode12h_pm.sr` is copied to `examples/rtc.sr` with SHA-256 `bd0ee369a1c8f134b8505fd928700088ee4e3034bb09226bf1e67d81eb438db5`. The [repository notice](https://github.com/sigrokproject/sigrok-dumps/blob/0ad13477abc959d37fc9a5acbd23901c371c9c76/README) places dump files in the public domain unless otherwise indicated. This capture has no contrary notice.

The archive contains three logic chunks with 10, 862 and 128 octets. Their direct concatenation is `examples/rtc.bin`. D0 carries SCL and D1 carries SDA. D2–D7 are high throughout this recording. The 200 kHz example in the same upstream directory represents a different transaction. Its published expected byte sequence cannot be used for this 500 kHz capture.

Raw samples can be read with [sigrok-cli’s binary input](https://sigrok.org/wiki/File_format%3ABinary).

```sh
sigrok-cli -i examples/rtc.bin -I binary:numchannels=8:samplerate=500000 -P i2c:scl=0:sda=1 --protocol-decoder-samplenum
```

## Processor tests

The vendored subset of [riscv-tests](https://github.com/riscv-software-src/riscv-tests/tree/7cd98fb4c6c96ef2b9c98f232a3538d444eb089e/isa/rv32ui) includes all 43 rv32ui sources, their rv64ui bodies and the scalar test macros. Upstream license terms are preserved under [vendor/riscv-tests/LICENSE](../vendor/riscv-tests/LICENSE). A project-specific bare-metal environment supplies reset, pass and fail conventions. The integer unit tests run on the processor with testbench memory. The SoC uses separate firmware and a smaller memory map. Neither these unit tests nor the other checks constitute [RISC-V certification](https://github.com/riscv/riscv-arch-test).
