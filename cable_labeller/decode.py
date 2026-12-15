# SPDX-License-Identifier: GPL-3.0-only
"""Decode the tester's full result record.

The record is ASCII, comma-separated hex:
    status, resistance, ID header, cert stat, product, cable VDO 1, cable VDO 2,
    then (SVID, mode) pairs
The cable VDOs follow USB Power Delivery. This layout was worked out from captures
of one tester (firmware X10_1026) and is not a published protocol.
"""

# Highest speed the e-marker claims. Codes 1 and 2 assume a full-featured C-to-C
# cable with both lane pairs, so 5G is conservative and 20G is two 10G lanes.
SPEEDS = {0: "USB 2.0", 1: "USB 5G", 2: "USB 20G", 3: "USB 40G", 4: "USB 80G"}
LENGTHS = {1: "~1 m", 2: "~2 m", 3: "~3 m", 4: "~4 m", 5: "~5 m", 6: "~6 m", 7: "~7 m"}
DISPLAYPORT_SVID = 0xFF01
# Connector at the far end, from cable VDO 1 bits 19:18.
PLUGS = {0: "USB-A", 1: "USB-B", 2: "USB-C", 3: "captive (fixed cable)"}


def bits(value, high, low):
    return (value >> low) & ((1 << (high - low + 1)) - 1)


def decode(record):
    """Return a dict describing the cable, or None when nothing is connected."""
    fields = record.strip().split(",")
    if len(fields) < 7:
        raise ValueError(f"record has {len(fields)} fields, expected at least 7: {record!r}")
    values = [int(field, 16) for field in fields]
    if not any(values):
        return None
    status, resistance, id_header, cert_stat, product, vdo1, vdo2 = values[:7]
    pairs = zip(values[7::2], values[8::2])
    svids = [svid for svid, _mode in pairs if svid]
    cable = {
        "raw": record.strip(),
        "status": status,
        "resistance_raw": resistance,
        "emarker": bool(id_header),
        "vendor_id": None,
        "speed": None,
        "watts": None,
        "volts": None,
        "amps": None,
        "length": None,
        "displayport": DISPLAYPORT_SVID in svids,
        "active": False,
        "plug": None,
        "epr": False,
        "svids": [f"{svid:04X}" for svid in svids],
    }
    if not id_header:
        return cable
    cable["vendor_id"] = f"{id_header & 0xFFFF:04X}"
    product_type = bits(id_header, 29, 27)
    cable["active"] = product_type == 4
    if product_type not in (3, 4):
        return cable
    current = {1: 3, 2: 5}.get(bits(vdo1, 6, 5))
    volts = (20, 30, 40, 50)[bits(vdo1, 10, 9)]
    cable["speed"] = SPEEDS.get(bits(vdo1, 2, 0))
    cable["plug"] = PLUGS.get(bits(vdo1, 19, 18))
    cable["epr"] = bool(bits(vdo1, 17, 17))  # EPR (up to 240 W) capable, USB PD 3.1
    cable["volts"] = volts
    cable["amps"] = current
    if current:
        # USB PD tops out at 240 W even though a 50 V, 5 A cable multiplies to 250.
        cable["watts"] = min(volts * current, 240)
    if not cable["active"]:
        cable["length"] = LENGTHS.get(bits(vdo1, 16, 13))
    return cable


def title(cable):
    """Suggested main label line."""
    if not cable["emarker"]:
        return "No e-marker"
    parts = [cable["speed"], f"{cable['watts']}W" if cable["watts"] else None]
    return " · ".join(part for part in parts if part) or "Unknown cable"


def same_cable(a, b):
    """Compare two readings, ignoring the resistance value, which jitters."""
    if a is None or b is None:
        return a is b
    strip = lambda c: [f for i, f in enumerate(c["raw"].split(",")) if i != 1]
    return strip(a) == strip(b)
