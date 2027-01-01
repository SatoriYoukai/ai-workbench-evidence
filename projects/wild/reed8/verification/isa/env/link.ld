/*
 * Bare-metal linker script for Reed 8 rv32ui ISA testbench.
 * Places _start at 0x00000000 in a 64 KiB unified RWX testbench RAM so both
 * unlocked data memory and self-modifying code in .data (fence_i.S) work
 * directly below the 0x80000000 MMIO/misalignment boundary.
 */

OUTPUT_ARCH("riscv")
ENTRY(_start)

MEMORY
{
    RAM (rwx) : ORIGIN = 0x00000000, LENGTH = 64K
}

SECTIONS
{
    .text.init 0x00000000 : ALIGN(4)
    {
        KEEP(*(.text.init))
    } > RAM

    .text : ALIGN(4)
    {
        *(.text .text.*)
        . = ALIGN(4);
    } > RAM

    .rodata : ALIGN(4)
    {
        *(.rodata .rodata.* .srodata .srodata.*)
        . = ALIGN(4);
    } > RAM

    .data : ALIGN(64)
    {
        *(.data .data.* .sdata .sdata.*)
        . = ALIGN(4);
    } > RAM

    .bss (NOLOAD) : ALIGN(4)
    {
        _bss_start = .;
        *(.bss .bss.* .sbss .sbss.*)
        *(COMMON)
        . = ALIGN(4);
        _bss_end = .;
    } > RAM

    /DISCARD/ :
    {
        *(.eh_frame*)
        *(.comment)
        *(.note.*)
        *(.riscv.attributes)
    }
}

ASSERT(_start == 0x00000000, "_start must be linked at 0x00000000")
ASSERT(_bss_end <= ORIGIN(RAM) + LENGTH(RAM), "ISA test image exceeds 64 KiB testbench RAM")
