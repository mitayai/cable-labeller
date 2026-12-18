# SPDX-License-Identifier: GPL-3.0-only
"""Generate the static pages the QR codes point at. Nothing is uploaded."""
import shutil
from html import escape
from urllib.parse import urlsplit

from . import decode, guide, photos, render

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
summary > span:first-child {{ font-weight: 600; }}
summary > span:first-child::after {{ content: " \\24D8"; font-weight: 400; opacity: .6; }}
summary > span:last-child {{ text-align: right; }}
h2 {{ font-size: .8rem; text-transform: uppercase; letter-spacing: .06em; opacity: .6; margin: 1.6rem 0 .2rem; }}
figure {{ margin: .8rem 0; }}
figure img {{ width: 100%; height: auto; border-radius: .4rem; }}
figcaption {{ font-size: .9rem; opacity: .8; }}
.tag {{ font-size: .65rem; font-weight: 400; text-transform: uppercase; letter-spacing: .05em; border: 1px solid #8886; border-radius: .7rem; padding: 0 .45rem; margin-left: .3rem; opacity: .8; vertical-align: .1em; }}
summary a {{ color: inherit; }}
.mono {{ font-family: ui-monospace, monospace; font-size: .9rem; word-break: break-all; }}
details p {{ margin: 0 0 .9rem; font-size: .95rem; opacity: .85; }}
@media (prefers-color-scheme: dark) {{ body {{ background: #111; color: #eee; }} }}
</style>
<h1>Cable #{number}</h1>
<p><strong>{title}</strong></p>
<p><small>Tap a line to see what it means.</small></p>
{rows}
<p><small>Values come from a tester: what the cable's chip reports, or an estimate from its wiring when it has no chip. They are not measured performance. Rows tagged <em>inferred</em> are worked out from the wiring and published USB rules, and rows under <em>Added by hand</em> were typed in by a person. {tool}</small></p>
</html>
"""

REPO_URL = guide.REPO_URL
TOOL_LINK = f'Made with <a href="{REPO_URL}">cable-labeller</a>, open source.'

HELP = {
    "Tested": "The date this cable was read with the tester (or, for a cable entered by hand, the date it was recorded).",
    "Reading": "The tester could not read this cable, for example because it is too short to reach both of "
               "the tester's ports. Everything about it on this page was written in by a person.",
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
    "Likely speed": "Worked out from which data wires the tester found. With only two or three wires "
                    "there is no data pair at all, so the cable can only charge. USB 2.0 wiring can't carry more "
                    "than 480 Mbit/s. A cable with the USB 3 wires can do 5 Gbit/s (USB 3.2 Gen 1) or "
                    "10 Gbit/s (Gen 2). Both use the same wires, so the tester can't tell them apart, and a "
                    "USB-A plug can't go faster than 10 Gbit/s.",
    "Likely power": "The USB Type-C rules require an A-to-C cable to tell the device on the C end to expect "
                    "only default USB power: 5 V at 0.5 A from a USB 2.0 port or 0.9 A from a USB 3 port, so "
                    "2.5 to 4.5 W. That is what the cable is designed to be offered, not what its wires could "
                    "carry, and the tester reports no rating for A-to-C cables.",
    "Power rating": "A-to-C readings carry no power rating, so any wattage on the label comes from the tester's screen.",
    "Vendor ID": "A four-character code registered to the cable's maker. "
                 "It's shown as reported and isn't looked up here.",
    "E-marker chip (none)": "This cable has no e-marker chip, so it reports no ratings. "
                            "Short or low-power cables often don't have one.",
    "Charging": "Without a chip the USB-C rules cap a cable at 3 A, which is 60 W at 20 V. "
                "That covers phones and most laptops.",
    "Data": "Estimated from how many wires the tester found connected. A cable with only a few "
            "wires is USB 2.0 class, at most 480 Mbps. Full wiring means the USB 3 wires are there, "
            "so it could carry 5 or 10 Gbit/s, but without a chip the speed can't be told.",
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
li a {{ display: flex; justify-content: space-between; gap: 1rem; padding: .8rem 0; color: inherit; text-decoration: none; }}
li a span:last-child {{ opacity: .7; white-space: nowrap; }}
@media (prefers-color-scheme: dark) {{ body {{ background: #111; color: #eee; }} }}
</style>
<h1>Cable inventory</h1>
<p><small>{count} cable(s) tested. Values are what each cable's chip reports to a tester, not measured performance.</small></p>
<ul>
{items}
</ul>
<p><small><a href="{guide}">How to test a cable that has no chip</a>. {tool}</small></p>
</html>
"""


def index(cables, prefix):
    """The home page: one link per cable, newest number last."""
    items = "\n".join(
        f'<li><a href="{escape(prefix)}/{escape(number)}/"><span>#{escape(number)} · {escape(record["title"])}</span>'
        f'<span>{escape(record["tested"])}</span></a></li>'
        for number, record in sorted(cables.items(), key=lambda item: int(item[0])))
    return INDEX.format(count=len(cables), items=items, guide=escape(prefix) + "/testing/", tool=TOOL_LINK)


HAND_SLOT = "@hand"  # where hand-added rows and photos go among the derived rows


def _chip(c):
    return c["emarker"]


def _adapter(c):
    return bool(c.get("adapter"))


def _manual(c):
    return bool(c.get("manual"))


def _tested(c):
    return not c.get("manual")


def _chipless(c):
    return not c["emarker"] and not c.get("adapter") and not c.get("manual")


def _any(c):
    return True


def _yes_no(flag):
    return "yes" if flag else "no"


def _blank(c, r):
    return ""


# One entry per row of the page, in page order: (when it applies, label, how to work out its value).
# A label starting "## " is a heading. To add a derived row, add one entry here, and give it a line
# in HELP. Rows written by hand are not listed here; they come from the cable's record.
DERIVED = [
    (_any, "Tested", lambda c, r: r["tested"]),
    # entered by hand because the tester could not read the cable
    (_manual, "Reading", lambda c, r: "none (entered by hand)"),
    # read through the tester's USB-A adapter (A-to-C cable)
    (_adapter, "Tested through", lambda c, r: "tester's USB-A adapter (A-to-C cable)"),
    (_adapter, "Cable chip", lambda c, r: "not readable through the adapter"),
    (_adapter, "Data", lambda c, r: {"basic": "USB 2.0 wiring (estimated)",
                                      "full": "full USB 3 wiring (estimated)",
                                      "power": "no data wires found (charge only, estimated)"}.get(
                                          c.get("wiring"), "partial wiring")),
    (_adapter, "Likely speed", lambda c, r: {
        "basic": "480 Mbit/s (USB 2.0)",
        "full": "5 to 10 Gbit/s (USB 3 wires; they don't show which)",
        "power": "none (no data wires found)"}.get(
            c.get("wiring"), "unclear (some data wires missing or not found)")),
    (_adapter, "Likely power", lambda c, r: "2.5 to 4.5 W (5 V, 0.5 to 0.9 A)"),
    (_adapter, "Power rating", lambda c, r: "not reported by the tester"),
    # a cable with an e-marker chip
    (_chip, "Speed (chip)", lambda c, r: c["speed"] or "unknown"),
    (_chip, "Power", lambda c, r: f"{c['watts']} W ({c['volts']} V, {c['amps']} A)" if c["watts"] else "unknown"),
    (_chip, "Length class", lambda c, r: c["length"] or "unknown"),
    (_chip, "Type", lambda c, r: "active" if c["active"] else "passive"),
    (_chip, "E-marker chip", lambda c, r: "yes"),
    (_chip, "Far-end connector", lambda c, r: c["plug"] or "unknown"),
    (_chip, "Extended power (240 W)", lambda c, r: _yes_no(c["epr"])),
    (_chip, "DisplayPort listed", lambda c, r: _yes_no(c["displayport"])),
    (_chip, "Other modes listed", lambda c, r: ", ".join(c["svids"]) if c["svids"] else "none"),
    (_chip, "## Cable identity", _blank),
    (_chip, "Vendor ID", lambda c, r: c["vendor_id"]),
    (_chip, "Product ID", lambda c, r: c.get("product_id") or "not given"),
    (_chip, "Device version", lambda c, r: c.get("device_version") or "not given"),
    (_chip, "Certification ID", lambda c, r: c.get("xid") or "none"),
    (_chip, "Hardware / firmware", lambda c, r: f"{c.get('hw_version', 0)} / {c.get('fw_version', 0)}"),
    (_chip, "USB communication", lambda c, r: ", ".join(
        name for name, on in (("host", c.get("usb_host")), ("device", c.get("usb_device"))) if on) or "none"),
    (_chip, "Alternate modes supported", lambda c, r: _yes_no(c.get("modal"))),
    # a cable with no chip
    (_chipless, "E-marker chip", lambda c, r: "none"),
    (_chipless, "Charging", lambda c, r: f"up to {decode.CHIPLESS_LIMIT_WATTS} W (limit without a chip)"),
    (_chipless, "Data", lambda c, r: {"basic": "USB 2.0 class (estimated)",
                                       "full": "USB 3 wiring (estimated)"}.get(c.get("wiring"), "unknown")),
    (_chipless, "Likely speed", lambda c, r: {"basic": "480 Mbit/s (USB 2.0)",
                                               "full": "5 to 10 Gbit/s (USB 3 wires; they don't show which)"}.get(
                                                   c.get("wiring"), "unclear")),
    # rows and photos added by hand
    (_any, HAND_SLOT, None),
    # what the tester sent
    (_tested, "## Raw tester data", _blank),
    (_tested, "Status word", lambda c, r: c["status_hex"]),
    (_tested, "Wires lit", lambda c, r: f"{c['wires']} of 19"),
    (_tested, "Wiring map", lambda c, r: c["wire_bits"]),
    (_tested, "Resistance reading", lambda c, r: f"{c['resistance_raw']} (raw)"),
    (_chip, "ID header", lambda c, r: c["id_header"]),
    (_chip, "Certification word", lambda c, r: c["cert_stat"]),
    (_chip, "Product word", lambda c, r: c["product_vdo"]),
    (_chip, "Cable word 1", lambda c, r: c["vdo1"]),
    (_chip, "Cable word 2", lambda c, r: c["vdo2"]),
    (_chip, "Alternate modes", lambda c, r: ", ".join(f"{svid}:{mode}" for svid, mode in c["modes"]) or "none"),
    (_tested, "Raw record", lambda c, r: c["raw"]),
]

MONO = {"Status word", "Wiring map", "ID header", "Certification word", "Product word",
        "Cable word 1", "Cable word 2", "Raw record", "Vendor ID", "Product ID", "Device version",
        "Certification ID", "Alternate modes"}
BY_HAND = "Written in by hand. The tester did not measure this."
PHOTOS = "<photos>"
# Rows worked out from the wiring and from published USB rules, not read from the cable or
# measured. The page tags each one and starts its help text with the same warning.
INFERRED = {"Data", "Likely speed", "Likely power", "Charging"}


def photos_html(record):
    figures = []
    for item in record.get("images", []):
        caption = item.get("caption") or ""
        figures.append(
            f'<figure><img src="img/{escape(item["file"])}" alt="{escape(caption or "Photo of the cable")}" '
            f'loading="lazy">' + (f"<figcaption>{escape(caption)}</figcaption>" if caption else "") + "</figure>")
    return "<h2>Photos</h2>\n" + "\n".join(figures)


def hand_items(record):
    items = []
    if record.get("info"):
        items.append(("## Added by hand", ""))
        items += [(row["label"], row["value"], BY_HAND, row.get("link")) for row in record["info"]]
    if record.get("images"):
        items.append((PHOTOS, photos_html(record)))
    return items


def rows(record):
    cable = record["cable"] if record["cable"].get("manual") else decode.decode(record["cable"]["raw"]) or record["cable"]
    items = []
    for applies, label, value in DERIVED:
        if not applies(cable):
            continue
        if label == HAND_SLOT:
            items += hand_items(record)
        else:
            items.append((label, value(cable, record)))

    def item(label, value, help_text=None, link=None):
        if label == PHOTOS:
            return value
        if label.startswith("## "):
            return f"<h2>{escape(label[3:])}</h2>"
        if help_text is None:
            key = "Type (active)" if label == "Type" and value == "active" else (
                "E-marker chip (none)" if label == "E-marker chip" and value == "none" else label)
            help_text = HELP.get(key, "")
        css = ' class="mono"' if label in MONO and help_text != BY_HAND else ""
        tag = ""
        if label in INFERRED:
            tag = ' <span class="tag">inferred</span>'
            help_text = "Inferred, not measured. " + help_text
        shown = escape(str(value))
        if link:
            shown = f'<a href="{escape(link)}">{shown}</a>'
        return (f"<details><summary><span>{escape(label)}{tag}</span><span{css}>{shown}</span></summary>"
                f"<p>{escape(help_text)}</p></details>")
    return "\n".join(item(*entry) for entry in items)


def build(cables, out):
    """Write each cable's page at both c/<n> and C/<n>.

    Paths are case-sensitive, and a label's QR code may use either form.
    """
    prefix = urlsplit(render.BASE_URL).path.strip("/")
    written = []
    for number, record in sorted(cables.items(), key=lambda item: int(item[0])):
        html = PAGE.format(number=escape(number), title=escape(record["title"]), rows=rows(record), tool=TOOL_LINK)
        for folder in dict.fromkeys((prefix, prefix.upper())):
            directory = out / folder / number
            directory.mkdir(parents=True, exist_ok=True)
            page = directory / "index.html"
            page.write_text(html)
            written.append(page)
            for item in record.get("images", []):
                source = photos.folder(number) / item["file"]
                if not source.exists():
                    raise FileNotFoundError(f"photo {item['file']} of cable #{number} is missing: {source}")
                (directory / "img").mkdir(exist_ok=True)
                shutil.copyfile(source, directory / "img" / item["file"])
                written.append(directory / "img" / item["file"])
    for folder in dict.fromkeys((prefix, prefix.upper())):
        (out / folder / "testing").mkdir(parents=True, exist_ok=True)
        (out / folder / "testing" / "index.html").write_text(guide.page())
        written.append(out / folder / "testing" / "index.html")
    home = out / "index.html"
    home.write_text(index(cables, "/" + prefix if prefix else ""))
    written.append(home)
    return written
