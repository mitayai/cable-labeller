# cable-labeller

Plug a USB-C cable into a cable tester, and get a numbered tape label saying what
the cable can do, with a QR code linking to a page of details.

[![Example label preview](docs/label-preview.png)](c/1/README.md)

Scan the code, or click the picture, to see the [example cable page](c/1/README.md).
Its address is long, so this example uses a denser code than a short domain would.
It was made in lower case because GitHub paths are case-sensitive:

    CABLE_LABELLER_URL=https://github.com/mitayai/cable-labeller/tree/main/c \
        ./cable-label render 1 --no-caps

**Status:** reading the tester, drawing labels and printing them over USB work.
Bluetooth printing is written but untested.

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

## Printing

Plug the printer into USB with the 12 mm tape loaded and the cover closed. It
shows up as `/dev/usb/lpN`, which normal users cannot open. Copying
`udev/70-pt-d610bt.rules` to `/etc/udev/rules.d/` and reloading udev
(`sudo udevadm control --reload && sudo udevadm trigger --subsystem-match=usbmisc`)
gives your logged-in account access.

`print` reads the printer's status first and refuses to print if it reports an
error such as an open cover or no tape. `--bluetooth ADDRESS/CHANNEL` sends the
same bytes over a paired Bluetooth serial link (untested; find the channel with
`sdptool search --bdaddr ADDRESS SP`).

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
- A-to-C testing with the USB-A adapter has not been tried.
- Identical cables report identical data, so each `read` makes a new number.
- One printed label has been checked by eye and by phone; only 12 mm tape and one
  printer have been tried.

## Test

    python3 tests/test_labeller.py

## Licence

GPL-3.0-only; see [LICENSE](LICENSE). It comes with no warranty.
