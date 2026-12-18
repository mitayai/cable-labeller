# cable-labeller

Plug a USB-C cable into a cable tester, and get a numbered tape label saying what
the cable can do, with a QR code linking to a page of details.

[![Example label preview](docs/label-preview.png)](c/1/README.md)

Scan the code, or click the picture, to see the [example cable page](c/1/README.md).
Its address is long, so this example uses a denser code than a short domain would.
It was made in lower case because GitHub paths are case-sensitive:

    CABLE_LABELLER_URL=https://github.com/mitayai/cable-labeller/tree/main/c \
        ./cable-label render 1 --no-caps

**Status:** reading the tester (including A-to-C cables through its USB-A adapter), drawing
labels, publishing the pages and printing the labels over USB or Bluetooth all work, in one
command (`cable-label add`).

## Hardware

| Part | Model |
|---|---|
| Cable tester | BLE caberQU X-RAY (hardware v4.6, firmware X10_1026) |
| Tester extras | hard shell case, screen protector |
| Reference cable | USB4, 40 Gbit/s, 240 W |
| A-to-C testing | the tester's active USB-A adapter |
| Reference cable | USB 3.2 Gen 2x2 dual USB-A / USB-C cable |
| Label printer | PT-D610BT |
| Label tape | TZe-FX231, 12 mm flexible ID tape |

The computer is an Ubuntu desktop with Bluetooth LE.

## Requirements

Ubuntu packages `python3-gi`, `python3-pil`, `python3-qrcode`, `fonts-dejavu-core`
and BlueZ. The tests also use `zbar-tools`.

## Use

Power the tester **through its top PWR port only**, close the tester's phone app,
then:

    ./cable-label read              # one cable
    ./cable-label watch             # cable after cable; Ctrl+C, or 2 minutes idle, ends it
    ./cable-label list
    ./cable-label render 3 --speed 40G --style flag --open
    ./cable-label read --id 3       # re-test cable 3, keeping its number
    ./cable-label print 3 --style flag   # print cable 3's label (USB)
    ./cable-label print --image label.png --dry-run   # check the printer only
    ./cable-label site              # build the pages the QR codes point at

Use `--style flag` on cables: it prints both halves of a fold-over flag, so the
code stays flat enough to scan.

Records, previews and pages go in `data/` (not committed). `*-print.png` is the
exact 76 px image to print; the other PNG is an enlarged preview on tape.

## One command: read, publish, print

    ./cable-label add                  # scan, publish the page, wait until it is live, print the label
    ./cable-label add --dry-run        # check everything, build the page and label, publish nothing
    ./cable-label add --yes --info "Tester screen=0.48 Gbit/s, 10 W" --image "photo.jpg|Tester screen"
    ./cable-label add --skip-read 3    # publish and print an already-saved cable
    ./cable-label add --id 3           # re-read cable 3 and publish it again

In order, `add` checks the site repository and the printer first, so a problem shows up before
anything is saved or published. It then reads the cable, adds any hand-written rows and photos,
builds the pages, copies them into your site repository, commits and pushes, waits for the
deploy, checks the page really answers, and prints the label last, so a label never points at a
page that is not there. `--dry-run` works on a scratch copy and saves nothing.

It needs a config file, `~/.config/cable-labeller/config.json` (or the path in
`CABLE_LABELLER_CONFIG`). Nothing about your setup is in the code:

    {
      "printer": {"bluetooth": "AA:BB:CC:DD:EE:FF/2"},
      "default_site": "main",
      "sites": {
        "main": {
          "data": "~/cable-data/main",
          "repo": "~/projects/my-site",
          "dir": "cables/web",
          "deploy_workflow": "deploy.yml"
        }
      }
    }

- `data`: the folder with `cables.json` and a `base-url` file (see QR address below).
- `repo`: a git checkout whose pushes publish your site. `dir`: the folder in it that receives the pages.
- `deploy_workflow`: optional. A GitHub Actions workflow to wait for (needs the `gh` CLI). Leave it out
  if you deploy by hand; `add` then stops after the push and tells you how to finish.
- `printer.bluetooth`: used when no USB printer is found. Pair the printer once first.
- Several sites can share one config; choose with `--site NAME`.

### Printing several labels at once

The printer leaves a stretch of blank tape (about 25 mm, estimated from one photo) before and after every
print job, so a label printed alone wastes roughly 50 mm. Labels printed in one job share those two ends.

```
cable-label add --yes --queue     # read, publish and wait until live, but queue the label
cable-label queue                 # show what is waiting
cable-label print --queued        # print everything queued as one strip, then empty the queue
```

Labels on the strip are 8 mm apart, with a small tick at the top and bottom of each gap to cut along.
Strips longer than 400 mm are split into several jobs. `queue N ...` adds saved cables by hand,
`queue --clear` empties it, and `--dry-run` checks the printer without sending anything. The queue is
saved next to the cable data, per site, so it survives between sessions.

### Hand-written rows and photos

The tester cannot know a cable's brand or what its own screen showed. Add them at any time:

    ./cable-label info 3 "Brand=Acme" "Tester screen=0.48 Gbit/s, 10 W"   # --remove LABEL deletes one
    ./cable-label image 3 photo.jpg --caption "Plug end"                  # --remove 1.jpg deletes one

Rows appear under "Added by hand" and say so when tapped, and photos in their own section. Photos
are shrunk to 1200 px and re-saved without any metadata (phone photos carry location and device
details). Check what is in the picture itself before publishing. A re-read keeps them.

### Cables with no chip: the test guide

A cable with no e-marker chip reports nothing, so its page can only say what its wires could carry. The
site gets one shared page, `testing/` (for example `/c/testing/`), with a section each for data speed, video,
Thunderbolt/USB4 and charging power, and a way to record what you find. Link to a section from any cable's
page with a hand-written row whose value ends in `|LINK`:

```
cable-label info 8 "Test: video=How to test|../testing/#video"
```

Links may be relative (`../`, `./`, `/`) or `https://`. The guide is general advice written by hand and has
not been checked against the USB or Thunderbolt specifications.

### Cables that look unhealthy

If a cable's own screen or behaviour makes you doubt it, add `--suspect` when you scan it (or `render N --suspect`
is not needed: use `add --skip-read N --suspect`). The label's small print then reads **maybe poor qual** in bold. It
goes on the line under the title, which is normally shorter than the title, so it costs no tape. `--no-suspect`
clears it. Nothing about it goes on the cable's web page.

### Cables the tester cannot read

A cable too short to reach both tester ports, or one the tester cannot use, can still get a page and a label:

```
cable-label add --manual --title "C→C · data OK" --info "Brand=Acme" --info "Length=About 20 cm" --yes --queue
```

When all you have is what the maker says, let the tool do the inferring and mark it as such:

```
cable-label add --manual --yes --queue --brand Lauco --ends "C→C" \
  --claim "power=100 W" --claim "speed=10 Gbit/s" \
  --source "Maker's page|https://example.com/lauco" --source "Review|https://example.com/review"
```

This makes the title `Lauco C→C · 100W* · 10G*` and adds "* maker's claim" to the label's small print. The page gets an
"Inferred from brand" row, a link per source, and a caveat that the sources may describe another model. You must
give at least one `--source`, and `--claim` accepts `power` and `speed`. Nothing here is measured, and the page says so.

`--title` is the label's main line. The page has no tester rows (no wiring, chip or raw data) and a "Reading:
none (entered by hand)" row, and everything it says comes from your `--info` rows, marked as written by hand.

### A-to-C cables

A cable plugged in through the tester's USB-A adapter is recognised automatically, because the
adapter announces a fixed identity of its own (ID header `2820CABE`, cable word `FF080000`), even
with no cable attached. That identity is thrown away, since it is not the cable's. What is left is
the status word and the resistance reading. From those, the page infers (and tags as *inferred*):

- data speed, from which data wires are present: 5 lit wires is USB 2.0 (480 Mbit/s), 10 is USB 3
  wiring, which means 5 or 10 Gbit/s because both use the same wires;
- power, from the USB Type-C rule that an A-to-C cable only advertises default USB power:
  5 V at 0.5 to 0.9 A, so 2.5 to 4.5 W. That is what the cable is designed to be offered. It is not
  the most its wires could carry, and the tester reports no rating for these cables.

The wire-count thresholds rest on a few captures; treat them as estimates.

## Printing

Plug the printer into USB (or pair it over Bluetooth and put its address in the config file)
with the 12 mm tape loaded and the cover closed. It
shows up as `/dev/usb/lpN`, which normal users cannot open. Copying
`udev/70-pt-d610bt.rules` to `/etc/udev/rules.d/` and reloading udev
(`sudo udevadm control --reload && sudo udevadm trigger --subsystem-match=usbmisc`)
gives your logged-in account access.

`print` reads the printer's status first and refuses to print if it reports an
error such as an open cover or no tape. `--bluetooth ADDRESS/CHANNEL` sends the
same bytes over a paired Bluetooth serial link (channel 2 on the PT-D610BT; find
yours with `sdptool search --bdaddr ADDRESS SP`).

## QR address

Set where your codes point, either with `CABLE_LABELLER_URL` or by putting one
line in `data/base-url`:

    mkdir -p data
    echo https://your.domain/c > data/base-url

Without it the codes point at `https://example.com/c`. Keep the address short.
`site` only writes static files to `data/site/`; upload them to your own host.
Pages are generated at both `c/<number>/` and `C/<number>/`.

By default the address in the code is in capitals, giving a smaller 63 px code.
`--no-caps` writes it in lower case, which needs 75 of the 76 printable pixels and
leaves a thinner blank border than the QR standard asks for.

## Limits

- The data layout was inferred from captures of one tester; there is no published
  protocol. See [NOTES.md](NOTES.md). This project is unofficial.
- Speed and power are what the cable's chip claims. Compare with the tester's
  screen and override with `--speed` or `--title`.
- `USB 5G` and `USB 20G` assume a full-featured C-to-C cable.
- The status and resistance values are stored raw and not interpreted.
- A-to-C readings carry no chip data and no power rating. Speed and power on their pages are
  inferences from the wiring and the USB rules, and are tagged as such.
- Identical cables report identical data, so each `read` makes a new number.
- One printed label has been checked by eye and by phone; only 12 mm tape and one
  printer have been tried.

## Test

    python3 tests/test_labeller.py

## Licence

GPL-3.0-only; see [LICENSE](LICENSE). It comes with no warranty.
