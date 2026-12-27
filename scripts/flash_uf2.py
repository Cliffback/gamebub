"""Flash a UF2 over USB without touching the Game Bub.

Reboots into flash mode (like `usb_tool.py reboot --dfu`), then uses the vendor bulk protocol in
firmware/handheld-dfu/src/protocol.rs. Everything is read back and compared before the device is
rebooted. If anything fails it stays in flash mode, so just run it again. The flash mode app itself
is write-protected and never touched.

    flash_uf2.py firmware.uf2 --serial 01234567
    flash_uf2.py firmware.uf2 --serial 01234567 --check    only compare with what's on the device
"""
import argparse
import hashlib
import struct
import time

import usb.core
import usb.util

VID, PID = 0x1209, 0xB010
OUT, IN = 0x01, 0x81
CTRL_OUT, CTRL_IN = 0x41, 0xC1  # vendor, interface
FLASH_BASE = 0x3C00_0000
SECTOR = 0x1000
CHUNK = 0x1_0000
ALLOWED = range(0x10_0000, 0x80_0000)  # factory + system_data, see partitions.csv


def load_uf2(path):
    """Return ({sector-aligned start: data}, hardware version tag)."""
    raw = open(path, "rb").read()
    if not raw or len(raw) % 512:
        raise SystemExit("Not a UF2 file")
    memory, hw, seen, total = {}, None, set(), len(raw) // 512
    for i in range(0, len(raw), 512):
        m0, m1, flags, addr, size, num, count, _ = struct.unpack_from("<8I", raw, i)
        if (m0, m1) != (0x0A324655, 0x9E5D5157) or raw[i + 508:i + 512] != b"\x30\x6f\xb1\x0a" or size > 476:
            raise SystemExit(f"Bad UF2 block {i // 512}")
        if count != total or flags & 1:
            raise SystemExit("Unexpected UF2 layout")
        if addr not in ALLOWED or addr + size > ALLOWED.stop:
            raise SystemExit(f"Address {addr:#x} is outside the firmware partitions")
        seen.add(num)
        memory[addr] = raw[i + 32:i + 32 + size]
        tags = raw[i + 32 + size:i + 508] if flags & 0x8000 else b""
        while len(tags) >= 4 and tags[0]:
            if int.from_bytes(tags[1:4], "little") == 0xC8A729:
                hw = tags[4:tags[0]]
            tags = tags[(tags[0] + 3) & ~3:]
    if len(seen) != total or len(memory) != total:
        raise SystemExit("Missing or duplicate UF2 blocks")
    segments, start, data = {}, None, bytearray()
    for addr in sorted(memory):
        if start is None or addr != start + len(data):
            if start is not None:
                segments[start] = data
            start, data = addr, bytearray()
        data += memory[addr]
    segments[start] = data
    for s, d in segments.items():
        if s % SECTOR:
            raise SystemExit("Segment is not sector-aligned")
        d += b"\xff" * (-len(d) % SECTOR)
    return segments, hw


def find(serial, dfu, timeout):
    """Wait for the device in the wanted mode. bcdDevice is 0xMMmX, X = 1 in flash mode."""
    end = time.time() + timeout
    while True:
        for dev in usb.core.find(idVendor=VID, idProduct=PID, find_all=True):
            try:
                if dev.serial_number == serial and (dev.bcdDevice & 0xF == 1) == dfu:
                    return dev
            except (usb.core.USBError, ValueError):
                pass
        if time.time() > end:
            return None
        time.sleep(0.3)


class Dfu:
    def __init__(self, dev):
        self.dev, self.token = dev, 0
        usb.util.claim_interface(dev, 0)

    def command(self, cmd, args, length=0):
        self.token += 1
        self.dev.write(OUT, struct.pack("<IIBBHI16s", 0x431FD10B, self.token, cmd, len(args), 0, length, args))

    def finish(self):
        for _ in range(100):
            token, status, _, busy = struct.unpack_from(
                "<IIBB", bytes(self.dev.ctrl_transfer(CTRL_IN, 0x42, 0, 0, 16)))
            if token == self.token and not busy:
                if status:
                    raise SystemExit(f"Device reported error {status}")
                return
            time.sleep(0.01)
        raise SystemExit("Command did not finish")

    def erase(self, addr, length):
        self.command(0x03, struct.pack("<II", addr, length))
        self.dev.read(IN, 64, 30000)
        self.finish()

    def write(self, addr, data):
        self.command(0x05, struct.pack("<II", FLASH_BASE + addr, len(data)), len(data))
        self.dev.write(OUT, data, 30000)
        self.dev.read(IN, 64, 30000)
        self.finish()

    def read(self, addr, length):
        self.command(0x84, struct.pack("<II", FLASH_BASE + addr, length), length)
        data = bytearray()
        while len(data) < length:
            data += self.dev.read(IN, length - len(data), 30000)
        self.dev.write(OUT, b"")
        self.finish()
        return bytes(data)


def chunks(segments):
    for start, data in segments.items():
        for i in range(0, len(data), CHUNK):
            yield start + i, bytes(data[i:i + CHUNK])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("uf2")
    parser.add_argument("--serial", required=True, help="only touch this device")
    parser.add_argument("--sha256", help="refuse any other file")
    parser.add_argument("--check", action="store_true", help="don't write")
    parser.add_argument("--dry-run", action="store_true", help="only parse the file")
    args = parser.parse_args()
    if args.sha256 and hashlib.sha256(open(args.uf2, "rb").read()).hexdigest() != args.sha256:
        raise SystemExit("sha256 mismatch")
    segments, hw = load_uf2(args.uf2)
    print({hex(s): len(d) for s, d in segments.items()}, "hardware tag", hw)
    if args.dry_run:
        return

    dev = find(args.serial, True, 0)
    if dev is None:
        app = find(args.serial, False, 0)
        if app is None:
            raise SystemExit("Device not found")
        app.ctrl_transfer(CTRL_OUT, 1, 2, 0)
        dev = find(args.serial, True, 20)
        if dev is None:
            raise SystemExit("Device did not enter flash mode")
    info = bytes(dev.ctrl_transfer(CTRL_IN, 0, 0, 0, 24))
    if not hw or hw[:4] != b"bub!" or hw[6:8] != info[10:12]:
        raise SystemExit(f"UF2 is for other hardware: {hw} vs {info[8:12].hex()}")

    dfu, started = Dfu(dev), time.time()
    if not args.check:
        for addr, data in chunks(segments):
            dfu.erase(addr, len(data))
            dfu.write(addr, data)
        print(f"Written in {time.time() - started:.0f} s")
    bad = [hex(addr) for addr, data in chunks(segments) if dfu.read(addr, len(data)) != data]
    print("Differs at " + ", ".join(bad) if bad else "Verified: device matches the file")
    if bad and not args.check:
        raise SystemExit("Not rebooting; run again")
    dev.ctrl_transfer(CTRL_OUT, 1, 1, 0)
    if find(args.serial, False, 30) is None:
        raise SystemExit("Device did not restart into normal firmware")
    print("Restarted into normal firmware")


if __name__ == "__main__":
    main()
