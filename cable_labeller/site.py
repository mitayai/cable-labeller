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
    "Vendor ID": "A four-character code registered to the cable's maker. "
                 "It's shown as reported and isn't looked up here.",
    "E-marker chip (none)": "This cable has no e-marker chip, so it reports no ratings. "
                            "Short or low-power cables often don't have one.",
    "Charging": "Without a chip the USB-C rules cap a cable at 3 A, which is 60 W at 20 V. "
                "That covers phones and most laptops.",
    "Data": "Estimated from how many wires the tester found connected. A cable with only a few "
            "wires is USB 2.0 class, at most 480 Mbps. Full wiring means it could carry faster "
            "data, but without a chip the speed can't be told.",
    "Wires detected": "How many of the cable's 19 internal wire connections the tester found. "
                      "Full-featured cables show 14 or 15. Basic charge cables show about 5.",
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
    cable = {**record["cable"], **{k: v for k, v in (decode.decode(record["cable"]["raw"]) or {}).items()
                                   if k in ("plug", "epr", "svids")}}
    yes_no = lambda flag: "yes" if flag else "no"
    items = [("Tested", record["tested"])]
    if cable["emarker"]:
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
            ("Vendor ID", cable["vendor_id"]),
        ]
    else:
        info = decode.decode(record["cable"]["raw"]) or {}
        kind = info.get("wiring")
        items += [
            ("E-marker chip", "none"),
            ("Charging", f"up to {decode.CHIPLESS_LIMIT_WATTS} W (limit without a chip)"),
            ("Data", {"basic": "USB 2.0 class (estimated)", "full": "unknown (full wiring)"}.get(
                kind, "unknown")),
            ("Wires detected", f"{info.get('wires', '?')} of 19"),
        ]
    def item(label, value):
        key = "Type (active)" if label == "Type" and value == "active" else (
            "E-marker chip (none)" if label == "E-marker chip" and value == "none" else label)
        return (f"<details><summary><span>{escape(label)}</span><span>{escape(str(value))}</span></summary>"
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
