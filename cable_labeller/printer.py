# SPDX-License-Identifier: GPL-3.0-only
"""Print 1-bit images on a PT-D610BT, over USB (usblp device) or Bluetooth (RFCOMM).

The byte sequence follows the ptouch-print project's handling of this model
(128 pin head, no compression, no half cut). It is not an official reference.
"""
import glob
import os
import select
import socket
import time
from pathlib import Path

VENDOR, PRODUCT = "04f9", "20e1"
HEAD_PINS = 128
BYTES_PER_LINE = HEAD_PINS // 8
TAPE_PIXELS = {4: 24, 6: 32, 9: 52, 12: 76, 18: 120, 24: 128}  # 3.5 mm tape reports 4
STATUS_LENGTH = 32
ERRORS_1 = {0: "no tape", 1: "end of tape", 2: "cutter jam", 4: "printer busy",
            5: "printer turned off", 7: "fan motor error"}
ERRORS_2 = {0: "replace tape", 1: "expansion buffer full", 2: "communication error",
            3: "communication buffer full", 4: "cover open", 5: "cancel key pressed",
            6: "tape cannot be fed", 7: "system error"}


class PrinterError(Exception):
    pass


def usb_device():
    """Path of the printer's /dev/usb/lpN node, or None."""
    for node in sorted(glob.glob("/sys/class/usbmisc/lp*")):
        parent = Path(node, "device").resolve().parent
        try:
            ids = (parent / "idVendor").read_text().strip(), (parent / "idProduct").read_text().strip()
        except OSError:
            continue
        if ids == (VENDOR, PRODUCT):
            return "/dev/usb/" + os.path.basename(node)
    return None


class Link:
    """Byte transport with a timed read. Subclasses supply `_fd` or a socket."""

    def write(self, data):
        raise NotImplementedError

    def read(self, count, timeout):
        raise NotImplementedError

    def close(self):
        raise NotImplementedError

    def read_exactly(self, count, timeout):
        data, end = b"", time.monotonic() + timeout
        while len(data) < count and time.monotonic() < end:
            data += self.read(count - len(data), min(1.0, max(0.0, end - time.monotonic())))
        return data


class UsbLink(Link):
    def __init__(self, path):
        try:
            self.fd = os.open(path, os.O_RDWR)
        except PermissionError as err:
            raise PrinterError(f"no permission for {path}") from err
        except OSError as err:
            raise PrinterError(f"cannot open {path}: {err.strerror}") from err

    def write(self, data):
        view = memoryview(data)
        while view:
            view = view[os.write(self.fd, view):]

    def read(self, count, timeout):
        if select.select([self.fd], [], [], timeout)[0]:
            return os.read(self.fd, count)
        return b""

    def close(self):
        os.close(self.fd)


class BluetoothLink(Link):
    def __init__(self, address, channel=2):
        self.sock = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)
        self.sock.settimeout(10)
        try:
            self.sock.connect((address, channel))
        except OSError as err:
            self.sock.close()
            raise PrinterError(f"cannot connect to {address} channel {channel}: {err.strerror}") from err

    def write(self, data):
        self.sock.sendall(data)

    def read(self, count, timeout):
        self.sock.settimeout(timeout or 0.01)
        try:
            return self.sock.recv(count)
        except socket.timeout:
            return b""

    def close(self):
        self.sock.close()


def parse_status(raw):
    if len(raw) != STATUS_LENGTH or raw[:2] != b"\x80\x20":
        raise PrinterError(f"unexpected printer status: {raw.hex() or 'no reply'}")
    errors = [name for bit, name in ERRORS_1.items() if raw[8] >> bit & 1]
    errors += [name for bit, name in ERRORS_2.items() if raw[9] >> bit & 1]
    return {"errors": errors, "tape_mm": raw[10], "tape_type": raw[11],
            "status_type": raw[18], "phase": raw[19]}


def encode_lines(image, tape_pixels):
    """One 19-byte raster line per image column, left to right."""
    if image.mode != "1":
        raise ValueError("image must be 1-bit")
    width, height = image.size
    if height > tape_pixels:
        raise PrinterError(f"image is {height} px tall; this tape prints {tape_pixels}")
    offset = HEAD_PINS // 2 - height // 2
    pixels = image.load()
    lines = []
    for x in range(width):
        line = bytearray(BYTES_PER_LINE)
        for row in range(height):
            if pixels[x, height - 1 - row] == 0:  # black is ink; the bottom row is the lowest pin
                pin = offset + row
                line[BYTES_PER_LINE - 1 - (pin >> 3)] |= 1 << (pin & 7)
        lines.append(b"\x47\x10\x00" + bytes(line))
    return lines


def job(image, tape_mm, tape_pixels):
    """Everything sent after the status request, as (label, bytes) steps."""
    lines = encode_lines(image, tape_pixels)
    info = b"\x1b\x69\x7a\x00\x00" + bytes([tape_mm]) + b"\x00" + len(lines).to_bytes(4, "little") + b"\x02"
    return [("raster mode", b"\x1b\x69\x61\x01"), ("print info", info),
            ("margin, no compression", b"\x1b\x69\x64\x01\x00\x4d\x00"),
            ("raster data", b"".join(lines)), ("print and feed", b"\x1a")]


def status(link):
    link.write(bytes(100) + b"\x1b\x40" + b"\x1b\x69\x53")
    return parse_status(link.read_exactly(STATUS_LENGTH, 6))


def print_image(link, image, copies=1):
    """Print `copies` of a 1-bit image. Returns the final status."""
    current = status(link)
    if current["errors"]:
        raise PrinterError("printer reports: " + ", ".join(current["errors"]))
    tape_pixels = TAPE_PIXELS.get(current["tape_mm"])
    if not tape_pixels:
        raise PrinterError(f"unrecognised tape width {current['tape_mm']} mm")
    for _ in range(copies):
        for index, (_name, data) in enumerate(job(image, current["tape_mm"], tape_pixels)):
            link.write(data)
            if index == 0:
                link.read(STATUS_LENGTH, 1)  # the printer answers the mode switch; ignore it
        # Wait for the "printing completed" status (type 1), up to a minute.
        end = time.monotonic() + 60
        while time.monotonic() < end:
            raw = link.read_exactly(STATUS_LENGTH, 2)
            if len(raw) == STATUS_LENGTH:
                current = parse_status(raw)
                if current["errors"]:
                    raise PrinterError("printer reports: " + ", ".join(current["errors"]))
                if current["status_type"] == 1:
                    break
    return current
