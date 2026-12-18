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


# A cable with no e-marker chip reports nothing about itself, but the status word
# still shows which internal wires the tester found connected (one bit each, 19 bits).
# Calibrated on four captures: full-featured cables light 14-15 of them, a plain
# USB 2.0 charge cable lights 5. Without a chip the USB-C rules cap a cable at 3 A,
# so 60 W at 20 V. These are estimates from the wiring, not a chip's claim.
WIRE_BITS = 0x7FFFF
BASIC_MAX_WIRES = 7
FULL_MIN_WIRES = 12
CHIPLESS_LIMIT_WATTS = 60

# The tester's USB-A adapter reports its own fixed identity, with or without a cable on
# it: this ID header (vendor code CABE) and cable word 1. None of it describes the cable
# under test. Only the status word and resistance do. A USB-A plug has far fewer contacts
# than a USB-C one, so the wire counts are lower: 5 lit for a USB 2.0 cable and 10 for a
# full-featured USB 3 cable (one capture of each; an estimate).
ADAPTER_ID_HEADER = 0x2820CABE
ADAPTER_VDO1 = 0xFF080000
ADAPTER_POWER_ONLY_MAX_WIRES = 3  # too few wires to include a data pair (one cable, whose screen read 0 Gbit/s)
ADAPTER_BASIC_MAX_WIRES = 7
ADAPTER_FULL_MIN_WIRES = 9


def wire_count(status):
    return bin(status & WIRE_BITS).count("1")


def wiring(status, adapter=False):
    """'basic', 'full' or 'partial' for a cable with no chip, or one read through the adapter."""
    count = wire_count(status)
    if adapter and count <= ADAPTER_POWER_ONLY_MAX_WIRES:
        return "power"
    basic_max, full_min = ((ADAPTER_BASIC_MAX_WIRES, ADAPTER_FULL_MIN_WIRES) if adapter
                           else (BASIC_MAX_WIRES, FULL_MIN_WIRES))
    if count <= basic_max:
        return "basic"
    return "full" if count >= full_min else "partial"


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
    adapter = id_header == ADAPTER_ID_HEADER and vdo1 == ADAPTER_VDO1
    if adapter and not status:
        return None  # the adapter alone, with no cable on it
    pairs = zip(values[7::2], values[8::2])
    svids = [svid for svid, _mode in pairs if svid]
    cable = {
        "raw": record.strip(),
        "status": status,
        "resistance_raw": resistance,
        "emarker": bool(id_header) and not adapter,
        "adapter": adapter,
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
        "wires": wire_count(status),
        "wiring": wiring(status, adapter),
        "limit_watts": None,
        # Everything the tester sent, as it came (8 hex digits per 32-bit value).
        "status_hex": f"{status:08X}",
        "wire_bits": format(status & WIRE_BITS, "019b"),
        "id_header": f"{id_header:08X}",
        "cert_stat": f"{cert_stat:08X}",
        "product_vdo": f"{product:08X}",
        "vdo1": f"{vdo1:08X}",
        "vdo2": f"{vdo2:08X}",
        "modes": [(f"{svid:04X}", f"{mode:08X}") for svid, mode in zip(values[7::2], values[8::2]) if svid],
    }
    if adapter:
        return cable  # its chip words are the adapter's, so nothing else is decoded
    if not id_header:
        cable["limit_watts"] = CHIPLESS_LIMIT_WATTS
        return cable
    cable["vendor_id"] = f"{id_header & 0xFFFF:04X}"
    cable["usb_host"] = bool(bits(id_header, 31, 31))     # USB communications capable as host
    cable["usb_device"] = bool(bits(id_header, 30, 30))   # ... as device
    cable["modal"] = bool(bits(id_header, 26, 26))        # supports alternate modes
    cable["xid"] = f"{cert_stat:08X}" if cert_stat else None
    cable["product_id"] = f"{bits(product, 31, 16):04X}" if product else None
    cable["device_version"] = f"{bits(product, 15, 0):04X}" if product else None
    product_type = bits(id_header, 29, 27)
    cable["active"] = product_type == 4
    if product_type not in (3, 4):
        return cable
    current = {1: 3, 2: 5}.get(bits(vdo1, 6, 5))
    volts = (20, 30, 40, 50)[bits(vdo1, 10, 9)]
    cable["speed"] = SPEEDS.get(bits(vdo1, 2, 0))
    cable["plug"] = PLUGS.get(bits(vdo1, 19, 18))
    cable["epr"] = bool(bits(vdo1, 17, 17))  # EPR (up to 240 W) capable, USB PD 3.1
    cable["hw_version"] = bits(vdo1, 31, 28)
    cable["fw_version"] = bits(vdo1, 27, 24)
    cable["volts"] = volts
    cable["amps"] = current
    if current:
        # USB PD tops out at 240 W even though a 50 V, 5 A cable multiplies to 250.
        cable["watts"] = min(volts * current, 240)
    if not cable["active"]:
        cable["length"] = LENGTHS.get(bits(vdo1, 16, 13))
    return cable


def data_rate(title_text):
    """The data rate for the small print, when the main line names USB 2.0 without one."""
    if "charge only" in title_text:
        return "no data"
    if "USB 2.0" in title_text:
        return "480 Mbps"
    return "5-10 Gbps" if "~USB 3" in title_text else None


def title(cable):
    """Suggested main label line."""
    if cable.get("adapter"):
        # No rating comes from the tester, so both parts are estimates (the "~"): the speed from the
        # wiring, the power from the USB-C rule that an A-to-C cable only advertises default power.
        return {"basic": "A→C · ~USB 2.0 · ~4.5W", "full": "A→C · ~USB 3 · ~4.5W",
                "power": "A→C · charge only · ~4.5W"}.get(
            cable.get("wiring"), "A→C · partial wiring")
    if not cable["emarker"]:
        return {"basic": "~USB 2.0 · 60W max", "full": "Full wiring · 60W max"}.get(
            cable.get("wiring"), "No e-marker")
    limit = cable.get("limit_watts")
    parts = [cable["speed"],
             f"{cable['watts']}W" if cable["watts"] else (f"{limit}W max" if limit else None)]
    return " · ".join(part for part in parts if part) or "Unknown cable"


def same_cable(a, b):
    """Compare two readings, ignoring the resistance value, which jitters."""
    if a is None or b is None:
        return a is b
    strip = lambda c: [f for i, f in enumerate(c["raw"].split(",")) if i != 1]
    return strip(a) == strip(b)
