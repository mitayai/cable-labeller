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
body {{ font: 1.05rem/1.5 system-ui, sans-serif; max-width: 32rem; margin: 2rem auto; padding: 0 1rem; }}
th {{ text-align: left; padding-right: 1.5rem; vertical-align: top; }}
@media (prefers-color-scheme: dark) {{ body {{ background: #111; color: #eee; }} }}
</style>
<h1>Cable #{number}</h1>
<p><strong>{title}</strong></p>
<table>
{rows}
</table>
<p><small>Values are what the cable's chip reports to a tester, not measured performance.</small></p>
</html>
"""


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
        items.append(("Chip", "none reported"))
    return "\n".join(f"<tr><th>{escape(k)}</th><td>{escape(str(v))}</td></tr>" for k, v in items)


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
    return written
