import argparse
import struct
import time
import usb.core

REQUEST_TYPE_VENDOR_OUT = 0x41
REQUEST_TYPE_VENDOR_IN = 0xC1

REQUEST_GET_INFO = 0
REQUEST_REBOOT = 1
REQUEST_ENABLE_DEBUG = 2
REQUEST_GAMEPAD_CONNECT = 4
REQUEST_GAMEPAD_DISCONNECT = 5
REQUEST_GAMEPAD_DATA = 6
REQUEST_SCREENSHOT = 7
REQUEST_LCD_DEBUG = 8
REQUEST_FPGA_READ = 9
REQUEST_FPGA_WRITE = 10

FPGA_TRANSFER_CHUNK = 256

GAMEPAD_ID = 0x1234

# Data byte index and bit mask for each button, matching control/mod.rs.
BUTTON_BITS = {
    "A": (0, 0x01),
    "B": (0, 0x02),
    "X": (0, 0x04),
    "Y": (0, 0x08),
    "UP": (0, 0x10),
    "DOWN": (0, 0x20),
    "RIGHT": (0, 0x40),
    "LEFT": (0, 0x80),
    "SYSTEM": (1, 0x01),
    "SELECT": (1, 0x02),
    "START": (1, 0x04),
    "CAPTURE": (1, 0x08),
    "L1": (1, 0x10),
    "R1": (1, 0x20),
    "L2": (1, 0x40),
    "R2": (1, 0x80),
    "L3": (2, 0x01),
    "R3": (2, 0x02),
}


def parse_int(value: str) -> int:
    return int(value, 0)


def handle_get_info(device: usb.core.Device, args) -> None:
    data = device.ctrl_transfer(
        bmRequestType=REQUEST_TYPE_VENDOR_IN,
        bRequest=REQUEST_GET_INFO,
        data_or_wLength=24,
    )
    assert len(data) >= 24
    _, serial, hw_version, fw_version, commit = struct.unpack("<IIII8s", data)
    print(f"Serial Number:     {serial:08X}")
    print(f"Hardware Version:  {hw_version:08X}")
    print(f"Firmware Version:  {fw_version:08X}")
    print(f"Firmware Commit:   {commit.hex()}")


def handle_enable_debug(device: usb.core.Device, args) -> None:
    device.ctrl_transfer(
        bmRequestType=REQUEST_TYPE_VENDOR_OUT,
        bRequest=REQUEST_ENABLE_DEBUG,
    )


def handle_reboot(device: usb.core.Device, args) -> None:
    mode = 1
    if args.dfu:
        mode = 2

    device.ctrl_transfer(
        bmRequestType=REQUEST_TYPE_VENDOR_OUT,
        bRequest=REQUEST_REBOOT,
        wValue=mode,
    )


def handle_screenshot(device: usb.core.Device, args) -> None:
    device.ctrl_transfer(
        bmRequestType=REQUEST_TYPE_VENDOR_OUT,
        bRequest=REQUEST_SCREENSHOT,
    )


def handle_lcd_debug(device: usb.core.Device, args) -> None:
    device.ctrl_transfer(
        bmRequestType=REQUEST_TYPE_VENDOR_OUT,
        bRequest=REQUEST_LCD_DEBUG,
        data_or_wLength=bytes(args.values)
    )


def fpga_read_chunk(device: usb.core.Device, address: int, length: int) -> bytes:
    data = device.ctrl_transfer(
        bmRequestType=REQUEST_TYPE_VENDOR_IN,
        bRequest=REQUEST_FPGA_READ,
        wValue=address & 0xFFFF,
        wIndex=(address >> 16) & 0xFFFF,
        data_or_wLength=length,
    )
    if len(data) != length:
        raise SystemExit(f"Short FPGA read: expected {length} bytes, got {len(data)}")
    return bytes(data)


def fpga_write_chunk(device: usb.core.Device, address: int, data: bytes) -> None:
    device.ctrl_transfer(
        bmRequestType=REQUEST_TYPE_VENDOR_OUT,
        bRequest=REQUEST_FPGA_WRITE,
        wValue=address & 0xFFFF,
        wIndex=(address >> 16) & 0xFFFF,
        data_or_wLength=data,
    )


def handle_fpga_read(device: usb.core.Device, args) -> None:
    address = args.address
    length = args.length
    if length <= 0 or length % 4 != 0:
        raise SystemExit("Length must be a positive multiple of 4")

    output = bytearray()
    remaining = length
    current_address = address
    while remaining > 0:
        chunk = min(FPGA_TRANSFER_CHUNK, remaining)
        output.extend(fpga_read_chunk(device, current_address, chunk))
        current_address += chunk
        remaining -= chunk

    if args.output:
        with open(args.output, "wb") as f:
            f.write(output)
    else:
        print(bytes(output).hex())


def parse_hex_data(text: str) -> bytes:
    text = text.strip()
    if text.startswith(("0x", "0X")):
        text = text[2:]
    text = "".join(text.split())
    try:
        return bytes.fromhex(text)
    except ValueError as e:
        raise SystemExit(f"Invalid hex data: {e}")


def handle_fpga_write(device: usb.core.Device, args) -> None:
    data = parse_hex_data(args.hexdata)
    if not data:
        raise SystemExit("Data must not be empty")
    if len(data) % 4 != 0:
        raise SystemExit("Data length must be a multiple of 4")

    for offset in range(0, len(data), FPGA_TRANSFER_CHUNK):
        chunk = data[offset:offset + FPGA_TRANSFER_CHUNK]
        fpga_write_chunk(device, args.address + offset, chunk)


def gamepad_connect_payload(gamepad_id: int) -> bytes:
    # 4 byte id, 4 byte flags (bit 0 = has_analog), 8 byte device id, 32 byte model name.
    return struct.pack("<II8s32s", gamepad_id, 0, b"DEBUGPAD", b"Game Bub Debug Gamepad")


def gamepad_data_payload(gamepad_id: int, data: bytes) -> bytes:
    assert len(data) == 16
    return struct.pack("<I", gamepad_id) + data


def parse_buttons(tokens: list[str]) -> list[str]:
    names = []
    for token in tokens:
        for part in token.replace(",", " ").split():
            names.append(part.upper())
    if not names:
        raise SystemExit("No buttons specified")
    unknown = [name for name in names if name not in BUTTON_BITS]
    if unknown:
        raise SystemExit(
            f"Unknown button(s): {', '.join(unknown)}. "
            f"Valid buttons: {', '.join(BUTTON_BITS)}"
        )
    return names


def handle_press(device: usb.core.Device, args) -> None:
    names = parse_buttons(args.buttons)
    buttons = bytearray(16)
    for name in names:
        byte_index, mask = BUTTON_BITS[name]
        buttons[byte_index] |= mask

    connect_payload = gamepad_connect_payload(GAMEPAD_ID)
    device.ctrl_transfer(
        bmRequestType=REQUEST_TYPE_VENDOR_OUT,
        bRequest=REQUEST_GAMEPAD_CONNECT,
        data_or_wLength=connect_payload,
    )
    try:
        pressed_payload = gamepad_data_payload(GAMEPAD_ID, bytes(buttons))
        device.ctrl_transfer(
            bmRequestType=REQUEST_TYPE_VENDOR_OUT,
            bRequest=REQUEST_GAMEPAD_DATA,
            data_or_wLength=pressed_payload,
        )
        if args.hold_ms > 0:
            time.sleep(args.hold_ms / 1000.0)
        released_payload = gamepad_data_payload(GAMEPAD_ID, bytes(16))
        device.ctrl_transfer(
            bmRequestType=REQUEST_TYPE_VENDOR_OUT,
            bRequest=REQUEST_GAMEPAD_DATA,
            data_or_wLength=released_payload,
        )
    finally:
        disconnect_payload = struct.pack("<I", GAMEPAD_ID)
        device.ctrl_transfer(
            bmRequestType=REQUEST_TYPE_VENDOR_OUT,
            bRequest=REQUEST_GAMEPAD_DISCONNECT,
            data_or_wLength=disconnect_payload,
        )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Utility for interacting with Game Bub handheld"
    )
    subparsers = parser.add_subparsers(dest="command", help="Commands")

    debug_parser = subparsers.add_parser(
        "enable-debug", help="Enable USB Serial/JTAG mode"
    )
    debug_parser.set_defaults(func=handle_enable_debug)

    get_info_parser = subparsers.add_parser("get-info", help="Get device info")
    get_info_parser.set_defaults(func=handle_get_info)

    reboot_parser = subparsers.add_parser("reboot", help="Reboot device")
    reboot_parser.add_argument("--dfu", action="store_true")
    reboot_parser.set_defaults(func=handle_reboot)

    screenshot_parser = subparsers.add_parser("screenshot", help="Save a screenshot")
    screenshot_parser.set_defaults(func=handle_screenshot)

    lcd_parser = subparsers.add_parser("lcd", help="LCD")
    lcd_parser.add_argument("values", nargs="+", type=parse_int)
    lcd_parser.set_defaults(func=handle_lcd_debug)

    fpga_read_parser = subparsers.add_parser("fpga-read", help="Read FPGA memory")
    fpga_read_parser.add_argument("address", type=parse_int)
    fpga_read_parser.add_argument("length", type=parse_int)
    fpga_read_parser.add_argument("--output", "-o", help="Write raw bytes to file")
    fpga_read_parser.set_defaults(func=handle_fpga_read)

    fpga_write_parser = subparsers.add_parser("fpga-write", help="Write FPGA memory")
    fpga_write_parser.add_argument("address", type=parse_int)
    fpga_write_parser.add_argument("hexdata")
    fpga_write_parser.set_defaults(func=handle_fpga_write)

    press_parser = subparsers.add_parser(
        "press", aliases=["gamepad"], help="Inject a scripted gamepad button press"
    )
    press_parser.add_argument("buttons", nargs="+")
    press_parser.add_argument("--hold-ms", type=int, default=100)
    press_parser.set_defaults(func=handle_press)

    args = parser.parse_args()
    if not hasattr(args, "func"):
        parser.print_help()
        return

    device = usb.core.find(idVendor=0x1209, idProduct=0xB010)
    if device is None:
        if usb.core.find(idVendor=0x303A, idProduct=0x1001):
            raise SystemExit("Device not found (USB Serial/JTAG present)")
        else:
            raise SystemExit("Device not found")

    args.func(device, args)


if __name__ == "__main__":
    main()
