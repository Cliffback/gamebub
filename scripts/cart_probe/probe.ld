SECTIONS {
  . = 0;
  .text : { *(.init) *(.text*) }
  .rodata : { *(.rodata* .srodata*) }
  .data : { *(.data* .sdata* .bss* .sbss*) }
}
