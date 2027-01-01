OUTPUT_ARCH("riscv")
ENTRY(_start)

MEMORY
{
    RAM (rwx) : ORIGIN = 0x00000000, LENGTH = 8K
}

_stack_min = 1024;
_stack_top = ORIGIN(RAM) + LENGTH(RAM);

/* Explicit ELF load flags for code and zero-initialized data.
   They describe the image. The physical EBR remains unified and writable. */
PHDRS
{
    program PT_LOAD FLAGS(5);
    state   PT_LOAD FLAGS(6);
}

SECTIONS
{
    .text : ALIGN(4)
    {
        KEEP(*(.text.reed_boot))
        *(.text .text.*)
        . = ALIGN(4);
    } > RAM :program

    .rodata : ALIGN(4)
    {
        *(.rodata .rodata.* .srodata .srodata.*)
        . = ALIGN(4);
    } > RAM :program

    .data : ALIGN(4)
    {
        _data_start = .;
        *(.data .data.* .sdata .sdata.*)
        . = ALIGN(4);
        _data_end = .;
    } > RAM :state

    .bss (NOLOAD) : ALIGN(4)
    {
        . = ALIGN(4);
        _bss_start = .;
        *(.bss .bss.* .sbss .sbss.*)
        *(COMMON)
        . = ALIGN(4);
        _bss_end = .;
    } > RAM :state

    PROVIDE(__global_pointer$ = ORIGIN(RAM) + 0x800);

    /DISCARD/ :
    {
        *(.eh_frame*)
        *(.comment)
        *(.note.*)
    }
}

ASSERT(_start == 0x00000000, "_start must be linked at 0x00000000")
ASSERT(_data_end == _data_start, "Initialized writable data (.data/.sdata) is forbidden because reset does not reload EBR")
ASSERT((_bss_start & 3) == 0 && (_bss_end & 3) == 0, ".bss bounds must be 4-byte aligned")
ASSERT((_stack_top & 15) == 0, "_stack_top must be 16-byte aligned")
ASSERT(_bss_end + _stack_min <= _stack_top, "Firmware image, .bss, and required stack headroom exceed 8 KiB EBR")
