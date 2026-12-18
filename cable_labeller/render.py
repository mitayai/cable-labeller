# SPDX-License-Identifier: GPL-3.0-only
"""Draw labels for 12 mm tape on a 180 dpi printer (PT-D610BT: 76 px printable)."""
import os

import qrcode
from PIL import Image, ImageDraw, ImageFont

from . import store

DPI = 180
PRINT_HEIGHT = 76
TAPE_HEIGHT = round(12 / 25.4 * DPI)
QR_PADDING = 12  # four 3 px modules of quiet zone along the tape
FLAG_WRAP = round(16 / 25.4 * DPI)  # blank middle that goes round the cable
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_PLAIN = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
STYLES = ("strip", "flag")


def configured_url():
    """CABLE_LABELLER_URL, else the one line in data/base-url, else a placeholder."""
    if os.environ.get("CABLE_LABELLER_URL"):
        return os.environ["CABLE_LABELLER_URL"].rstrip("/")
    try:
        return (store.DATA / "base-url").read_text().strip().rstrip("/")
    except FileNotFoundError:
        return "https://example.com/c"


BASE_URL = configured_url()


def url_for(number):
    return f"{BASE_URL}/{number}"


def qr_text(number, caps=True):
    """Capitals fit a smaller code (compact alphanumeric mode)."""
    return url_for(number).upper() if caps else url_for(number)


def qr_image(text):
    # A lower-case URL needs a version 2 code (25 modules, 75 px); capitals fit
    # version 1 (63 px). Use the stronger error correction while it costs no size.
    for level in (qrcode.constants.ERROR_CORRECT_M, qrcode.constants.ERROR_CORRECT_L):
        code = qrcode.QRCode(error_correction=level, border=0)
        code.add_data(text, optimize=0)
        code.make(fit=True)
        if code.version <= (1 if text.isupper() else 2):
            break
    scale = PRINT_HEIGHT // code.modules_count
    if scale < 2:
        raise ValueError(f"URL too long for a readable code on this tape: {text}")
    side = code.modules_count * scale
    image = Image.new("1", (side, side), 1)
    draw = ImageDraw.Draw(image)
    for y, row in enumerate(code.get_matrix()):
        for x, dark in enumerate(row):
            if dark:
                draw.rectangle((x * scale, y * scale, (x + 1) * scale - 1, (y + 1) * scale - 1), fill=0)
    return image


def panel(number, title, subtitle, caps=True):
    """QR code followed by two lines of text. `subtitle` is a string, or a list of (text, bold) pieces."""
    code = qr_image(qr_text(number, caps))
    big = ImageFont.truetype(FONT_BOLD, 28)
    small = ImageFont.truetype(FONT_PLAIN, 19)
    small_bold = ImageFont.truetype(FONT_BOLD, 19)
    pieces = [(subtitle, False)] if isinstance(subtitle, str) else list(subtitle)
    pieces = [(text, small_bold if bold else small) for text, bold in pieces]
    subtitle_width = sum(font.getlength(text) for text, font in pieces)
    text_width = int(max(big.getlength(title), subtitle_width)) + 2
    width = QR_PADDING + code.width + QR_PADDING + text_width + QR_PADDING
    image = Image.new("1", (width, PRINT_HEIGHT), 1)
    image.paste(code, (QR_PADDING, (PRINT_HEIGHT - code.height) // 2))
    draw = ImageDraw.Draw(image)
    draw.fontmode = "1"
    x = QR_PADDING + code.width + QR_PADDING
    draw.text((x, 25), title, font=big, fill=0, anchor="lm")
    for text, font in pieces:
        draw.text((x, 58), text, font=font, fill=0, anchor="lm")
        x += font.getlength(text)
    return image


def label(number, title, subtitle, style="strip", caps=True):
    """The exact pixels to print."""
    face = panel(number, title, subtitle, caps)
    if style == "strip":
        return face
    if style != "flag":
        raise ValueError(f"unknown style {style}")
    image = Image.new("1", (face.width * 2 + FLAG_WRAP, PRINT_HEIGHT), 1)
    image.paste(face, (0, 0))
    # Printed upright on both halves: folded round the cable, each side reads correctly.
    image.paste(face, (face.width + FLAG_WRAP, 0))
    return image


CUT_GAP = round(8 / 25.4 * DPI)  # blank between labels printed in one go


def join(images, gap=CUT_GAP):
    """Labels side by side on one strip, with a small tick at top and bottom of each gap to cut along."""
    width = sum(image.width for image in images) + gap * (len(images) - 1)
    strip = Image.new("1", (width, PRINT_HEIGHT), 1)
    draw = ImageDraw.Draw(strip)
    x = 0
    for index, image in enumerate(images):
        strip.paste(image, (x, 0))
        x += image.width
        if index < len(images) - 1:
            middle = x + gap // 2
            draw.line((middle, 0, middle, 5), fill=0)
            draw.line((middle, PRINT_HEIGHT - 6, middle, PRINT_HEIGHT - 1), fill=0)
            x += gap
    return strip


def preview(printed, scale=5):
    """Enlarged picture of the label on its tape, with fold guides left off."""
    margin = 16
    tape = Image.new("L", (printed.width + margin * 2, TAPE_HEIGHT), 255)
    tape.paste(printed.convert("L"), (margin, (TAPE_HEIGHT - PRINT_HEIGHT) // 2))
    canvas = Image.new("L", (tape.width + 12, tape.height + 12), 150)
    canvas.paste(tape, (6, 6))
    return canvas.resize((canvas.width * scale, canvas.height * scale), Image.NEAREST)


def millimetres(pixels):
    return pixels / DPI * 25.4
