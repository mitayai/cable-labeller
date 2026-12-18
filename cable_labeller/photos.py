# SPDX-License-Identifier: GPL-3.0-only
"""Hand-added photos: shrink them, drop hidden metadata, and keep one folder per cable."""
from pathlib import Path

from PIL import Image, ImageOps

from . import store

MAX_SIDE = 1200
MAX_PER_CABLE = 6


def folder(number):
    return store.DATA / "images" / str(number)


def add(number, source, existing):
    """Save a cleaned copy of `source` for this cable and return its file name.

    Phone photos carry location, device and time metadata. The copy is re-drawn from the
    pixels alone and saved without any of it, then shrunk so the page stays light.
    """
    if len(existing) >= MAX_PER_CABLE:
        raise ValueError(f"cable #{number} already has {MAX_PER_CABLE} photos; remove one first")
    with Image.open(source) as original:
        image = ImageOps.exif_transpose(original)
        if image.mode in ("RGBA", "LA", "P"):
            image = image.convert("RGBA")
            flat = Image.new("RGB", image.size, "white")
            flat.paste(image, mask=image.getchannel("A"))
            image = flat
        else:
            image = image.convert("RGB")
        image.thumbnail((MAX_SIDE, MAX_SIDE))
        used = {int(Path(item["file"]).stem) for item in existing if Path(item["file"]).stem.isdigit()}
        name = f"{max(used, default=0) + 1}.jpg"
        target = folder(number)
        target.mkdir(parents=True, exist_ok=True)
        image.save(target / name, "JPEG", quality=82, optimize=True)  # no exif= argument, so none is kept
    return name


def remove(number, name):
    (folder(number) / name).unlink(missing_ok=True)
