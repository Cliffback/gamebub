#!/bin/bash
# run.sh <worktree> <new output folder>: simulate the GBA core with a physical cartridge in Vivado's xsim.
# Needs the CartridgePins outputs (branch gba-cartridge-registered-pins), clang and Vivado on the PATH.
# Passes if it prints END with bad=0 and 0 model complaints. Takes under a minute.
set -e
H=$(cd "$(dirname "$0")" && pwd); W=$1; mkdir "$2"; O=$(cd "$2" && pwd)
( cd "$W/fpga" && SIM_PHYSICAL_CART=1 SIM_PHYSICAL_FLASH=1 LOG_LEVELS=sim.flash:debug \
  ./mill -i --no-build-lock root.runMain net.gamebub.core.gba.SimGba --target-dir="$O" ) > "$O/chisel.log" 2>&1
cd "$O"; clang -target armv4t-none-eabi -c "$H/cart_test.s" -o t.o; llvm-objcopy -O binary t.o t.bin
python3 -I - <<'P'
import random, struct
code = open("t.bin", "rb").read(); rom = bytearray(random.Random(1).randbytes(0x10000)); rom[:len(code)] = code
open("rom.hex", "w").write("\n".join("%04x" % x for x in struct.unpack("<32768H", rom)))
open("bios.hex", "w").write("\n".join(["e59ff000", "00000000", "08000000"] + ["eafffffe"] * 50))  # jumps to the ROM
P
{ xvlog -sv -d PRINTF_COND_=1 -d NEW *.sv "$H/tb.sv" && xelab -timescale 1ns/1ps -debug off tb -s s && xsim s -R; } > sim.log 2>&1
grep -E "PINBAD|^END|^TIMEOUT" sim.log || true
echo "model complaints: $(grep -cE 'FLASH: |CARTBUS|BUSCHECK' sim.log)"
