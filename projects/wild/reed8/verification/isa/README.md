# RV32I integer unit tests

[The recorded run](../../evidence/isa.json) executed every rv32ui source in the [pinned upstream manifest](../../vendor/riscv-tests/isa/rv32ui/Makefrag). The run passed 43 of 43 tests. Three deliberately failing inputs reached three distinct outcomes, covering explicit test failure, watchdog timeout and illegal-instruction trap.

```sh
python verification/isa/run.py --work build/isa --prefix riscv-none-elf-
```

The host needs Icarus Verilog and a bare-metal RISC-V GCC toolchain. [The environment](env/riscv_test.h) starts at PC 0 with 64 KiB of testbench memory and reports results through an MMIO sentinel. It does not execute privileged initialization. The normal system has 8 KiB of program and data memory. Its tests and the [differential comparison](../oracle/README.md) are separate. The rv32ui suite is engineering evidence only and carries no architecture certification.
