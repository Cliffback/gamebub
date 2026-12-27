.section .init
.globl _start
_start: li sp,0x7FE0
 call main
1: j 1b
