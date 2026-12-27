#!/usr/bin/env bash
# Build probe.bin for the boot core's picorv32 (needs clang, ld.lld and llvm-objcopy).
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
flags=(-target riscv32-unknown-elf -march=rv32i -mabi=ilp32 -Os -ffreestanding -fno-jump-tables)
clang "${flags[@]}" -c start.s -o "$tmp/start.o"
clang "${flags[@]}" -c probe.c -o "$tmp/probe.o"
ld.lld -T probe.ld "$tmp/start.o" "$tmp/probe.o" -o "$tmp/probe.elf"
llvm-objcopy -O binary "$tmp/probe.elf" probe.bin
