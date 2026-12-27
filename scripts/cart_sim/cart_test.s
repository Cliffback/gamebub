@ ROM reads, Flash ID reads and ROM-area writes at 12 WAITCNT settings. Ends with a write to 0x0E00FFFF.
.arm
_start: b main
 .space 0x100-4  @ keep code out of the GPIO window 0x080000C2-C8, where the cart model returns no ROM data
main: ldr sp,=0x03007F00
 adr r0, wtab
 ldr r1,=0x04000204
 ldr r12,=0x0E005555
 ldr r11,=0x0E002AAA
 ldr r10,=0x0E000000
 ldr r9,=0x08001000
 ldr r8,=0x08002000
loop: ldrh r2,[r0],#2
 cmp r2,#0xFF00
 beq done
 strh r2,[r1]
 mov r3,#0xAA
 strb r3,[r12]
 mov r3,#0x55
 strb r3,[r11]
 mov r3,#0x90
 strb r3,[r12]
 ldrb r4,[r10,#1]
 ldrb r5,[r10]
 ldrb r6,[r10,#1]
 mov r3,#0xF0
 strb r3,[r12]
 ldr r7,=0x0E001230
 strb r2,[r7]
 strb r4,[r7,#1]
 strb r5,[r7,#2]
 strb r6,[r7,#3]
 ldrb r6,[r10]
 ldr r3,[r8]
 ldrh r3,[r8,#6]
 ldrb r3,[r8,#9]
 stmdb sp!,{r0-r2,r8-r12}
 ldmia r8!,{r0-r7}
 ldmia r8!,{r0-r7}
 ldmia sp!,{r0-r2,r8-r12}
 ldr r3,=0x1234A55A
 strh r3,[r9]
 str r3,[r9,#4]
 strh r3,[r9,#16]
 ldr r4,[r8,#32]
 ldr r3,=0xBEEF5AA5
 stmia r9,{r3,r4}
 ldr r4,[r8,#36]
 strb r3,[r7,#4]
 ldr r4,[r8,#40]
 b loop
done: ldr r7,=0x0E00FFFF
 mov r3,#0x5A
 strb r3,[r7]
1: b 1b
.ltorg
wtab: .hword 0x0000,0x4000,0x4014,0x4015,0x4016,0x4017,0x0018,0x401A,0x401B,0x000F,0x4317,0x0317,0xFF00,0
