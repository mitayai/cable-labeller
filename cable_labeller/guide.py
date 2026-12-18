# SPDX-License-Identifier: GPL-3.0-only
"""A reusable page on testing a cable that has no e-marker chip, with one section per feature.

Cable pages link to a section by anchor (../testing/#video). The text is general guidance written
by hand, not something the tester measured, and says so.
"""

REPO_URL = "https://github.com/mitayai/cable-labeller"

PAGE = """<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Testing a cable with no chip</title>
<style>
body {{ font: 1.05rem/1.55 system-ui, sans-serif; max-width: 36rem; margin: 1.5rem auto; padding: 0 1rem; }}
h2 {{ margin: 2.2rem 0 .3rem; padding-top: .6rem; border-top: 1px solid #8884; }}
h3 {{ font-size: .8rem; text-transform: uppercase; letter-spacing: .06em; opacity: .6; margin: 1.2rem 0 .2rem; }}
p, li {{ margin: .3rem 0; }}
code {{ font-family: ui-monospace, monospace; font-size: .9rem; background: #8882; padding: 0 .25rem; border-radius: .2rem; }}
pre {{ background: #8882; padding: .6rem .8rem; border-radius: .3rem; overflow-x: auto; font-size: .85rem; }}
nav a {{ margin-right: .8rem; }}
.note {{ opacity: .8; font-size: .95rem; }}
@media (prefers-color-scheme: dark) {{ body {{ background: #111; color: #eee; }} a {{ color: #8ab4f8; }} }}
</style>
<p><a href="/">&larr; All cables</a></p>
<h1>Testing a cable with no chip</h1>
<p class="note">General guidance written by hand. The cable tester did not measure any of this, and nothing here
has been checked against the standards documents, so treat it as a practical checklist rather than a rule book.</p>

<p>Most USB-C cables carry a small <em>e-marker</em> chip that tells devices what the cable can do. A cable
without one has nothing to report, so the tester can only count the wires inside it. What those wires
<em>could</em> carry is a guess until a real device has used the cable. These tests settle it.</p>

<p><strong>Always:</strong> run each test once with a cable you trust on the same ports, devices and settings.
If the trusted cable gets a better result, the cable under test is the limit. If both get the same result,
the port or the device is.</p>

<nav><a href="#data-speed">Data speed</a><a href="#video">Video</a><a href="#thunderbolt">Thunderbolt / USB4</a><a href="#charging">Charging power</a><a href="#record">Record it</a></nav>

<h2 id="data-speed">Data speed (5 or 10 Gbit/s)</h2>
<p>A cable with all its wires can carry USB 3 speeds, but the wiring does not say which: 5 Gbit/s
and 10 Gbit/s use the same wires.</p>
<h3>You need</h3>
<ul>
<li>A USB 3 drive that is fast enough to show the difference: an SSD rated for 10 Gbit/s (often sold as
&ldquo;USB 3.2 Gen 2&rdquo;), not a basic flash stick.</li>
<li>A computer port of the same speed. Check the computer's specs: a port marked <code>SS10</code> or
&ldquo;10 Gbit/s&rdquo; is a 10 Gbit/s port; a plain <code>SS</code> or 5 Gbit/s port limits the test to 5.</li>
</ul>
<h3>Steps</h3>
<ol>
<li>Plug the drive into the computer with the cable under test (a USB-C drive needs a C-to-C cable; for a
C-to-A cable use a USB-A port or drive).</li>
<li>Read the negotiated speed:
<ul>
<li>Linux: <pre>lsusb -t</pre> Look for the drive: <code>480M</code> is USB 2.0, <code>5000M</code> is 5 Gbit/s,
<code>10000M</code> is 10 Gbit/s.</li>
<li>macOS: Apple menu, About This Mac, System Report, USB. The drive shows its speed (&ldquo;Up to 5 Gb/s&rdquo; or
&ldquo;Up to 10 Gb/s&rdquo;).</li>
<li>Windows: copy a large file as below, or use a free viewer such as USB Device Tree Viewer.</li>
</ul></li>
<li>Copy a file of 2 GB or more and note the speed. Roughly: about 40 MB/s means USB 2.0, around 400 MB/s is
5 Gbit/s, and 800 MB/s or more is 10 Gbit/s (a fast drive is needed to reach this).</li>
</ol>
<h3>Reading it</h3>
<p>Whatever speed the drive reaches with this cable is the most the cable has been shown to carry. Repeat with
the plug twisted and gently wiggled: a speed that drops to USB 2.0 points to a poor connection or damaged
wire.</p>

<h2 id="video">Video (DisplayPort over USB-C)</h2>
<h3>You need</h3>
<ul>
<li>A USB-C monitor, or a dock or adapter with a video output.</li>
<li>A laptop or phone whose USB-C port can output video. Not all can: look for a DisplayPort logo by the port
or &ldquo;DisplayPort Alt Mode&rdquo; in the specifications.</li>
</ul>
<h3>Steps</h3>
<ol>
<li>Connect the display with the cable under test.</li>
<li>If a picture appears, the cable carries video. Open the display settings and set the highest resolution and
refresh rate the display offers (for example 4K at 60 Hz).</li>
<li>Watch for sparkling pixels, flicker or the picture dropping out for a few seconds.</li>
</ol>
<h3>Reading it</h3>
<p>No picture at all, or only a low resolution that the display can beat with the trusted cable, means the cable
is limiting it. A steady picture at the display's top setting is a good result. Higher resolutions need more
bandwidth, so a cable that works at 1080p may fail at 4K.</p>

<h2 id="thunderbolt">Thunderbolt and USB4 (40 Gbit/s)</h2>
<p>These cables are normally required to carry an e-marker chip so the computer knows they are safe to run at
full speed. A cable with no chip is therefore unlikely to link at Thunderbolt or USB4 speed, even if all its
wires are present. The test below shows what actually happens.</p>
<h3>You need</h3>
<ul>
<li>A computer with a Thunderbolt or USB4 port (a lightning-bolt symbol, or &ldquo;USB4&rdquo;/&ldquo;40Gbps&rdquo; in the specs).</li>
<li>A Thunderbolt or USB4 device: a dock, a Thunderbolt drive or another computer.</li>
</ul>
<h3>Steps</h3>
<ol>
<li>Connect the device with the cable under test.</li>
<li>Check the link the computer reports:
<ul>
<li>macOS: About This Mac, System Report, Thunderbolt/USB4. It lists the link speed (40 Gb/s or 20 Gb/s).</li>
<li>Linux: <pre>boltctl list</pre> shows the device and its generation and rx/tx speeds.</li>
<li>Windows: the Thunderbolt Control Center, or Settings, Bluetooth &amp; devices, USB.</li>
</ul></li>
<li>Repeat with a cable that is known to be Thunderbolt or USB4 rated.</li>
</ol>
<h3>Reading it</h3>
<p>If the device only appears as plain USB (5 or 10 Gbit/s) or the computer refuses to enable it, the cable is
not working as a Thunderbolt or USB4 cable. That is a normal result for a cable with no chip, and it still
tells you the cable's fastest dependable use.</p>

<h2 id="charging">Charging power</h2>
<p>Without a chip, a USB-C cable is expected to carry up to 3 A, which is 60 W at 20 V. Anything higher
(100 W and up) needs a chip.</p>
<h3>You need</h3>
<ul>
<li>An in-line USB-C power meter that shows volts, amps and watts.</li>
<li>A charger and a device that both support USB Power Delivery and draw 45 to 60 W under load, such as a
laptop that is not fully charged.</li>
</ul>
<h3>Steps</h3>
<ol>
<li>Connect: charger, then the meter, then the cable under test, then the device.</li>
<li>Let the device draw power (run it on battery first, or run something demanding).</li>
<li>Read the meter: note volts, amps and watts. For example 20 V at 3 A is 60 W.</li>
<li>Feel the cable and plugs after a few minutes. Warm is normal; hot is not. Stop if a plug is hot.</li>
</ol>
<h3>Reading it</h3>
<p>Seeing about 20 V and close to 3 A means the cable works at the no-chip limit. Watts well below what the
charger offers can mean the cable (or its resistance) is holding the charge back; compare with the trusted
cable. Do not try to push a no-chip cable past 3 A.</p>

<h2 id="record">Record what you find</h2>
<p>Add each result to the cable's page as a hand-written row, so the page says what has actually been seen:</p>
<pre>cable-label info 8 "Tested with=10 Gbit/s SSD: 5000M on lsusb"
cable-label add --skip-read 8 --yes --no-print</pre>
<p class="note">The first line saves the row (use your own label and result); the second republishes the
page. Rows added this way are marked as written by hand. The tool is open source:
<a href="{repo}">cable-labeller on GitHub</a>.</p>
</html>
"""


def page():
    return PAGE.format(repo=REPO_URL)
