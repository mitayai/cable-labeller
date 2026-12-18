# SPDX-License-Identifier: GPL-3.0-only
"""Generate the static pages the QR codes point at. Nothing is uploaded."""
from html import escape
from urllib.parse import urlsplit

from . import decode, render

PAGE = """<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Cable #{number}</title>
<style>
body {{ font: 1.05rem/1.5 system-ui, sans-serif; max-width: 32rem; margin: 1.5rem auto; padding: 0 1rem; }}
details {{ border-bottom: 1px solid #8884; }}
summary {{ display: flex; justify-content: space-between; gap: 1rem; padding: .8rem 0; cursor: pointer; list-style: none; }}
summary::-webkit-details-marker {{ display: none; }}
summary span:first-child {{ font-weight: 600; }}
summary span:first-child::after {{ content: " \\24D8"; font-weight: 400; opacity: .6; }}
summary span:last-child {{ text-align: right; }}
h2 {{ font-size: .8rem; text-transform: uppercase; letter-spacing: .06em; opacity: .6; margin: 1.6rem 0 .2rem; }}
.mono {{ font-family: ui-monospace, monospace; font-size: .9rem; word-break: break-all; }}
details p {{ margin: 0 0 .9rem; font-size: .95rem; opacity: .85; }}
@media (prefers-color-scheme: dark) {{ body {{ background: #111; color: #eee; }} }}
</style>
<h1>Cable #{number}</h1>
<p><strong>{title}</strong></p>
<p><small>Tap a line to see what it means.</small></p>
{rows}
<p><small>Values come from a tester: what the cable's chip reports, or an estimate from its wiring when it has no chip. They are not measured performance.</small></p>
</html>
"""

HELP = {
    "Tested": "The date this cable was read with the tester.",
    "Speed (chip)": "The fastest data speed the cable's chip says it supports, in gigabits per second. "
                    "Higher is faster for drives, docks and video. This is what the chip claims, not a speed test.",
    "Power": "The most power the cable is rated to carry: volts times amps. A cable rated lower than "
             "your charger or device will limit charging. 100 W is enough for most laptops.",
    "Length class": "A rough length worked out from the signal delay the chip reports. "
                    "It's an estimate, not a measurement.",
    "Type": "Passive means plain wire with nothing in the plugs boosting the signal. "
            "Active cables have electronics in the plugs and are used for longer or faster runs.",
    "Type (active)": "Active means the plugs contain electronics that boost or retime the signal. "
                     "These are used for longer or faster runs than plain wire allows.",
    "E-marker chip": "A small chip in the plug that tells devices what the cable can do. "
                     "Cables rated above 3 A (60 W), or faster than USB 2.0, need one.",
    "Far-end connector": "The kind of plug at the other end of the cable. USB-C is the small oval connector.",
    "Extended power (240 W)": "USB's newer extended power mode lets a cable carry up to 240 W. "
                              "No means this cable tops out below that.",
    "DisplayPort listed": "Whether the chip lists DisplayPort, a way to send video over USB-C. "
                          "No doesn't prove it can't carry video, only that it doesn't advertise it.",
    "Other modes listed": "Special modes the chip lists, such as DisplayPort or Thunderbolt. "
                          "None means ordinary data and charging.",
    "Tested through": "A-to-C cables are plugged into the tester through its USB-A adapter. "
                      "The speed and power on the label come from the tester's screen.",
    "Cable chip": "The identity the tester reads belongs to the adapter, not the cable, "
                  "so the vendor, product and chip words below describe the adapter.",
    "Power rating": "A-to-C readings carry no power rating, so any wattage on the label comes from the tester's screen.",
    "Vendor ID": "A four-character code registered to the cable's maker. "
                 "It's shown as reported and isn't looked up here.",
    "E-marker chip (none)": "This cable has no e-marker chip, so it reports no ratings. "
                            "Short or low-power cables often don't have one.",
    "Charging": "Without a chip the USB-C rules cap a cable at 3 A, which is 60 W at 20 V. "
                "That covers phones and most laptops.",
    "Data": "Estimated from how many wires the tester found connected. A cable with only a few "
            "wires is USB 2.0 class, at most 480 Mbps. Full wiring means it could carry faster "
            "data, but without a chip the speed can't be told.",
    "Wires lit": "How many of the cable's 19 internal wire connections the tester found. "
                 "Full-featured cables show 14 or 15. Basic charge cables show about 5. "
                 "The row of 1s and 0s is the same information, one digit per connection.",
    "Product ID": "A code the cable's maker gave this product. Only some chips fill it in.",
    "Device version": "The version of the cable's chip hardware, as the maker reports it.",
    "Certification ID": "The number USB-IF assigned when the cable was certified. "
                        "Most cables have none (all zeros), which only means it wasn't registered.",
    "Hardware / firmware": "Version numbers inside the chip. Many makers leave them at 0.",
    "USB communication": "Whether the chip says it can talk USB itself, as a host or as a device. "
                         "Cable chips normally say no.",
    "Alternate modes supported": "Whether the chip supports extra modes such as DisplayPort or Thunderbolt.",
    "Status word": "The tester's own wiring report: one bit per internal wire connection, plus a few "
                   "flags that aren't decoded. It's shown as the tester sent it.",
    "Resistance reading": "A number the tester reports for the cable. Its unit isn't confirmed (it may be "
                          "milliohms). Longer or thinner cables read higher, so it's useful for comparing cables.",
    "ID header": "The chip's identity word, as a USB Power Delivery value. Holds the vendor ID and the cable type.",
    "Certification word": "The certification ID as sent. All zeros means none.",
    "Product word": "The product ID and device version as sent. All zeros means none.",
    "Cable word 1": "The main cable ratings as sent: speed, current, voltage, length, connector.",
    "Cable word 2": "Extra ratings that apply to active cables only. Zero on passive cables.",
    "Alternate modes": "The extra modes the chip lists, as vendor-code and mode pairs.",
    "Raw record": "Everything the tester sent for this cable, exactly as received: status word, "
                  "resistance reading, then the chip's words.",
}


INDEX = """<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Cable inventory</title>
<style>
body {{ font: 1.05rem/1.5 system-ui, sans-serif; max-width: 32rem; margin: 1.5rem auto; padding: 0 1rem; }}
ul {{ list-style: none; padding: 0; margin: 0; }}
li {{ border-bottom: 1px solid #8884; }}
a {{ display: flex; justify-content: space-between; gap: 1rem; padding: .8rem 0; color: inherit; text-decoration: none; }}
a span:last-child {{ opacity: .7; white-space: nowrap; }}
@media (prefers-color-scheme: dark) {{ body {{ background: #111; color: #eee; }} }}
</style>
<h1>Cable inventory</h1>
<p><small>{count} cable(s) tested. Values are what each cable's chip reports to a tester, not measured performance.</small></p>
<ul>
{items}
</ul>
</html>
"""


def index(cables, prefix):
    """The home page: one link per cable, newest number last."""
    items = "\n".join(
        f'<li><a href="{escape(prefix)}/{escape(number)}/"><span>#{escape(number)} · {escape(record["title"])}</span>'
        f'<span>{escape(record["tested"])}</span></a></li>'
        for number, record in sorted(cables.items(), key=lambda item: int(item[0])))
    return INDEX.format(count=len(cables), items=items)


def rows(record):
    cable = decode.decode(record["cable"]["raw"]) or record["cable"]
    yes_no = lambda flag: "yes" if flag else "no"
    items = [("Tested", record["tested"])]
    if cable.get("adapter"):
        # The tester's own USB-A adapter reports a fixed identity of its own. None of it
        # describes the cable, so only the wiring and resistance are shown.
        items += [
            ("Tested through", "tester's USB-A adapter (A-to-C cable)"),
            ("Cable chip", "not readable through the adapter"),
            ("Data", {"basic": "USB 2.0 wiring (estimated)", "full": "full USB 3 wiring (estimated)"}.get(
                cable.get("wiring"), "partial wiring")),
            ("Power rating", "not reported by the tester"),
        ]
    elif cable["emarker"]:
        items += [
            ("Speed (chip)", cable["speed"] or "unknown"),
            ("Power", f"{cable['watts']} W ({cable['volts']} V, {cable['amps']} A)"
                      if cable["watts"] else "unknown"),
            ("Length class", cable["length"] or "unknown"),
            ("Type", "active" if cable["active"] else "passive"),
            ("E-marker chip", "yes"),
            ("Far-end connector", cable["plug"] or "unknown"),
            ("Extended power (240 W)", yes_no(cable["epr"])),
            ("DisplayPort listed", yes_no(cable["displayport"])),
            ("Other modes listed", ", ".join(cable["svids"]) if cable["svids"] else "none"),
            ("## Cable identity", ""),
            ("Vendor ID", cable["vendor_id"]),
            ("Product ID", cable.get("product_id") or "not given"),
            ("Device version", cable.get("device_version") or "not given"),
            ("Certification ID", cable.get("xid") or "none"),
            ("Hardware / firmware", f"{cable.get('hw_version', 0)} / {cable.get('fw_version', 0)}"),
            ("USB communication", ", ".join(
                name for name, on in (("host", cable.get("usb_host")), ("device", cable.get("usb_device"))) if on)
                or "none"),
            ("Alternate modes supported", yes_no(cable.get("modal"))),
        ]
    else:
        kind = cable.get("wiring")
        items += [
            ("E-marker chip", "none"),
            ("Charging", f"up to {decode.CHIPLESS_LIMIT_WATTS} W (limit without a chip)"),
            ("Data", {"basic": "USB 2.0 class (estimated)", "full": "unknown (full wiring)"}.get(
                kind, "unknown")),
        ]
    items += [
        ("## Raw tester data", ""),
        ("Status word", cable["status_hex"]),
        ("Wires lit", f"{cable['wires']} of 19"),
        ("Wiring map", cable["wire_bits"]),
        ("Resistance reading", f"{cable['resistance_raw']} (raw)"),
    ]
    if cable["emarker"]:
        items += [
            ("ID header", cable["id_header"]),
            ("Certification word", cable["cert_stat"]),
            ("Product word", cable["product_vdo"]),
            ("Cable word 1", cable["vdo1"]),
            ("Cable word 2", cable["vdo2"]),
            ("Alternate modes", ", ".join(f"{svid}:{mode}" for svid, mode in cable["modes"]) or "none"),
        ]
    items.append(("Raw record", cable["raw"]))
    mono = {"Status word", "Wiring map", "ID header", "Certification word", "Product word",
            "Cable word 1", "Cable word 2", "Raw record", "Vendor ID", "Product ID", "Device version",
            "Certification ID", "Alternate modes"}

    def item(label, value):
        if label.startswith("## "):
            return f"<h2>{escape(label[3:])}</h2>"
        key = "Type (active)" if label == "Type" and value == "active" else (
            "E-marker chip (none)" if label == "E-marker chip" and value == "none" else label)
        css = ' class="mono"' if label in mono else ""
        return (f"<details><summary><span>{escape(label)}</span><span{css}>{escape(str(value))}</span></summary>"
                f"<p>{escape(HELP.get(key, ''))}</p></details>")
    return "\n".join(item(k, v) for k, v in items)


def build(cables, out):
    """Write each cable's page at both c/<n> and C/<n>.

    Paths are case-sensitive, and a label's QR code may use either form.
    """
    prefix = urlsplit(render.BASE_URL).path.strip("/")
    written = []
    for number, record in sorted(cables.items(), key=lambda item: int(item[0])):
        html = PAGE.format(number=escape(number), title=escape(record["title"]), rows=rows(record))
        for folder in dict.fromkeys((prefix, prefix.upper())):
            directory = out / folder / number
            directory.mkdir(parents=True, exist_ok=True)
            page = directory / "index.html"
            page.write_text(html)
            written.append(page)
    home = out / "index.html"
    home.write_text(index(cables, "/" + prefix if prefix else ""))
    written.append(home)
    return written
