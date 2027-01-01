# Stock OLS driver profile

This is an alternate 972-byte firmware for the same RTL. [The main image](../../artifacts/reed8.bin) uses the regular Reed 8 protocol. The browser uses that same main configuration. To keep the projects separate, the [alternate firmware products](artifacts/build.json) include the ELF, raw bytes, disassembly and initialization image.

[Five recorded checks](../../verification/ols/README.md) exercise a stock sigrok-cli OLS driver against a simulated endpoint, including a pair of inputs that distinguish waiting for D2 from starting immediately. See [the supported request bytes](../../verification/ols/README.md#exact-capture-profile) before considering another client.

Supported requests identify the device, read metadata, reset, configure stage zero and arm. One parallel channel group of eight bits is active. Each acquisition uses a multiple of four samples through 65,536 and transmits the most recent byte first. The firmware accepts only exact integral divider conversions from the SUMP timebase. Unsupported requests can yield no data. The tested driver profile is 500 kHz, immediate or one high-level trigger, with no compression. Do not assume arbitrary rate support, protocol conformance or universal OLS compatibility.

```sh
python build.py firmware --main extras/ols-firmware/main.c --work build/ols
```

To build a separate FPGA image, use `board` in place of `firmware` with another scratch directory. No physical hardware operation is part of these checks.
