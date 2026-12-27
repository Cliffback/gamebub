"""Drive a GBA cartridge's bus directly from the boot core, without the GBA core.

Needs the debug firmware, with Tools -> FlashGBX Cartridge Backup / Restore open.

    build.sh
    cart_probe.py header                 ROM title/code
    cart_probe.py dump save.sav          read 2 x 64 KiB twice, compare, save
    cart_probe.py ident                  Flash ID, and check that save data survived
    cart_probe.py strobes                Flash ID vs. nCS2/nRD falling order
"""
import argparse
import struct
import sys
import time
from collections import Counter
from pathlib import Path

import usb.core

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import usb_tool  # noqa: E402

REG_CPU_RESET_N = 0x0400_0000
MEM = 0x0500_0000
OPS, STATUS, RESULTS = 0x8000, 0x7FF0, 0xA000
MAX_OPS = (RESULTS - OPS) // 12
MAX_RESULTS = 0x10000 - RESULTS
# Ops, see probe.c
END, WRITE, READ, ROM_READ, WAIT, READ_TIMED = 0, 1, 2, 3, 4, 10


def read(dev, address, length):
    out = bytearray()
    while len(out) < length:
        out += usb_tool.fpga_read_chunk(dev, address + len(out), min(256, length - len(out)))
    return bytes(out)


def write(dev, address, data):
    data += bytes(-len(data) % 4)
    for i in range(0, len(data), 256):
        usb_tool.fpga_write_chunk(dev, address + i, data[i:i + 256])


def run(ops, length, timeout=20):
    """Run a list of (op, addr, value) and return `length` result bytes."""
    ops = [*ops, (END, 0, 0)]
    assert len(ops) <= MAX_OPS and length <= MAX_RESULTS
    dev = usb.core.find(idVendor=0x1209, idProduct=0xB010)
    if dev is None:
        raise SystemExit("Device not found")
    if read(dev, REG_CPU_RESET_N, 4) != b"\1\0\0\0":
        raise SystemExit("Boot core CPU isn't running: open Tools -> FlashGBX Cartridge Backup / Restore")
    code = (HERE / "probe.bin").read_bytes()
    code += bytes(-len(code) % 4)
    write(dev, REG_CPU_RESET_N, struct.pack("<I", 0))
    write(dev, MEM, code)
    ok = read(dev, MEM, len(code)) == code
    write(dev, MEM + STATUS, bytes(4))
    write(dev, MEM + OPS, b"".join(struct.pack("<III", *op) for op in ops))
    if not ok:
        raise SystemExit("Upload mismatch")
    write(dev, REG_CPU_RESET_N, struct.pack("<I", 1))
    deadline = time.time() + timeout
    while struct.unpack("<I", read(dev, MEM + STATUS, 4))[0] != 2:
        if time.time() > deadline:
            raise SystemExit("Probe timed out")
        time.sleep(0.05)
    return read(dev, MEM + RESULTS, length + (-length % 4))[:length]


def command(value):
    return [(WRITE, 0x5555, 0xAA), (WRITE, 0x2AAA, 0x55), (WRITE, 0x5555, value)]


def exit_id_mode():
    # Sanyo LE26FV10N1TS (62 13) only leaves ID mode after the extra, single 0xF0
    return [*command(0xF0), (WRITE, 0x5555, 0xF0), (WAIT, 40000, 0)]


def read_bank():
    return b"".join(run([(READ, a, 0x4000)], 0x4000) for a in range(0, 0x10000, 0x4000))


def select_bank(bank):
    run([*command(0xB0), (WRITE, 0, bank), (WAIT, 20000, 0)], 4)


def header(args):
    print(run([(ROM_READ, 0x50, 8)], 16))


def dump(args):
    first = read_bank()
    if first != read_bank():
        raise SystemExit("Bank 0 reads are unstable")
    try:
        select_bank(1)
        second = read_bank()
        stable = second == read_bank()
    finally:
        select_bank(0)
    if not stable:
        raise SystemExit("Bank 1 reads are unstable")
    if read_bank() != first:
        raise SystemExit("Bank 0 changed: not a 1 Mbit Flash? Don't trust this dump")
    if first == second:
        print("Banks are identical: probably a 512 Kbit save")
    with open(args.output, "xb") as f:
        f.write(first + second)
    print(f"Wrote {args.output}")


def ident(args):
    look = [(READ, 0, 2), (READ, 0x5555, 1), (READ, 0x2AAA, 1)]
    b = run([*look, *command(0x90), (WAIT, 40000, 0), *look, *exit_id_mode(), *look], 12)
    print(f"maker={b[4]:02x} device={b[5]:02x}")
    if b[8:] != b[:4]:
        # Not a Flash: the command bytes were stored as data. Put the originals back.
        run([(WRITE, 0x5555, b[2]), (WRITE, 0x2AAA, b[3])], 4)
        print("Commands were stored as data (SRAM/FRAM?); original bytes written back")


def strobes(args):
    n = 40
    for name, order in (("nCS2 and nRD together", 0), ("nCS2 first", 1), ("nRD first", 2)):
        value = 200 | order << 8 | 3 << 16
        b = run([*command(0x90), (WAIT, 2000, 0), *[(READ_TIMED, a, value) for _ in range(n) for a in (1, 0)],
                 *exit_id_mode()], 2 * n)
        print(f"{name:24}", Counter(b[i:i + 2].hex(" ") for i in range(0, 2 * n, 2)).most_common(3))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(required=True)
    for f in (header, dump, ident, strobes):
        p = sub.add_parser(f.__name__)
        p.set_defaults(func=f)
        if f is dump:
            p.add_argument("output")
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
