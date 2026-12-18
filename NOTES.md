# Cable-labelling notes

Working notes from 27 November 2026.

## Tester basics

- Supply 5 V (500 mA or more) to the top PWR port. Never power ports I or II.
- Put both ends of a USB-C cable into ports I and II.
- The screen shows maximum speed, maximum power and a health percentage, then
  specification and raw-detail screens.

## Bluetooth LE

The tester advertises as `BLE caberQU`. Connecting and reading needed no pairing.

Vendor service `9b476e89-c72b-4f5b-808f-109a5b8f17b0`:

| Characteristic | Access | Content seen |
|---|---|---|
| `39c95846-03ca-4333-89cd-48d1e0f60319` | read | device ID, firmware string |
| `c0ced596-b437-4f17-bbe6-a53b4ac5980f` | notify | status, resistance?, third value |
| `bf2e8a5f-2d69-4ff5-92e8-662756712684` | notify | cable VDO, ID header VDO |
| `c71d20bd-166f-40bd-ae2c-23987630dccb` | notify | full record (used by this project) |

Notifications arrive about once a second as ASCII, comma-separated hex. With no
cable connected every value is zero. Switching notifications on is the only write
this project makes.

Full record:

    status, resistance?, ID header, cert stat, product, cable VDO 1, cable VDO 2, (SVID, mode)...

The ID header and cable VDO decode as USB Power Delivery Discover Identity
objects. Bits used from cable VDO 1: speed 2..0, current 6..5, maximum voltage
10..9, latency 16..13.

## Captured cables

| Cable | Status | Resistance? | Cable VDO 1 | Decoded |
|---|---|---|---|---|
| a USB 2.0 charge cable | `00019801` | `0073` | `A1084050` | USB 2.0, 20 V 5 A, about 2 m |
| USB4 reference cable | `0001E7FF` | `0043` | `000A2E44` | USB4 Gen4 code, 50 V 5 A, about 1 m, DisplayPort listed |
| dual reference cable, C to C | `0001E7BF` | `0094` | `00084042` | USB 3.2 / USB4 Gen2, 20 V 5 A |

- The dual cable's result agrees with its 20 Gbit/s, 100 W rating.
- The USB4 cable is rated 40 Gbit/s but its chip gives the Gen4 (80 Gbit/s class)
  code. Not yet compared with the tester's screen.

### Cables with no e-marker chip

The status word keeps working without a chip. One bit per internal wire connection
(19 bits), so counting set bits gives a rough picture of the cable's wiring:

| Cable | Status | Wires lit |
|---|---|---|
| USB 2.0 charge cable (with chip) | `00019801` | 5 |
| plain cable, no chip | `00058030` | 5 |
| dual reference cable | `0001E7BF` | 14 |
| USB4 reference cable | `0001E7FF` | 15 |

Fewer than 8 wires is treated as a basic USB 2.0-class cable, 12 or more as full
wiring. Which bit is which wire is not known; the split is calibrated on these four
captures and is an estimate. Without a chip the USB-C limit of 3 A applies (60 W).

## A-to-C cables through the USB-A adapter

The tester's USB-A adapter reports a fixed identity of its own, with or without a cable on it.
Captured 2026-12-18:

| State | Status | Resistance (raw) | ID header | Product word | Cable word 1 |
|---|---|---|---|---|---|
| adapter alone, no cable | `00000000` | `0000` | `2820CABE` | `00000000` | `FF080000` |
| adapter + a USB 2.0 A-to-C cable | `00011809` | `0159` | `2820CABE` | `FFFF0000` | `FF080000` |
| adapter + a USB 3.2 Gen 2x2 dual A/C cable | `00017C0F` | `0138` | `2820CABE` | `FFFF0000` | `FF080000` |

- ID header `2820CABE` (vendor code CABE) and cable word `FF080000` are constant, so they are the
  adapter's, not the cable's. The product word `FFFF0000` appears once a cable is attached and was
  identical for two different cables, so it is not the cable's either.
- Only the status word and the resistance describe the cable. The same dual cable lit 14 wires
  tested C to C and 10 through the adapter, because a USB-A plug has fewer contacts. A USB 2.0
  A-to-C cable lit 5. Which bit is which wire is still unknown.
- The manual says the tester measures only cables with a Vbus resistance below 1000 milliohms, but
  raw readings through the adapter went well past 1000 (2166 and 1379 on two cables), so the raw
  unit is not confirmed as milliohms. The same cable read 345, 337 and 337 on rescans. A 2-wire
  cable read 915 to 921 and another 1379.
- The tester's own screen showed 0.48 Gbit/s and 10 W for the USB 2.0 A-to-C cable. The 10 W is not
  in the data. The Type-C rules give an A-to-C cable default power (5 V, 0.5 to 0.9 A), so the pages
  say 2.5 to 4.5 W and tag it as inferred. The health percentage is also not sent over Bluetooth.
- The adapter's manual link (a QR code on its label) leads to a page that no longer exists.

## Not yet verified

- Units of the second value (possibly milliohms) and the meaning of the status bits.
- Records for A-to-C cables, active cables and cables with no e-marker chip.

## Labels

- 12 mm tape at 180 dpi gives 76 printable pixels.
- An upper-case address fits a version 1 QR code at 3 px per module (63 px).
- A fold-over flag is about 132 mm of tape; a single strip is about half that.
- The upstream `ptouch-print` project lists the PT-D610BT (USB `04f9:20e1`,
  128 px head) but speaks USB only, and is not packaged for Ubuntu:
  <https://git.familie-radermacher.ch/linux/ptouch-print.git>
  This project sends the same bytes itself, through the kernel's `usblp` device.

## Printer protocol (as used here)

The printer enumerates as a USB printer-class device (`/dev/usb/lpN`) and as a
Bluetooth serial port (RFCOMM channel 2, not 1). Sequence for one label:

1. 100 zero bytes, `1B 40` (initialise), `1B 69 53` (status request); read 32 bytes.
   Byte 8-9 are error flags (byte 9 bit 4 = cover open, byte 8 bit 0 = no tape),
   byte 10 the tape width in mm, byte 11 the tape type (`0x14` flexible ID).
2. `1B 69 61 01` (raster mode); the printer answers with a status, ignored.
3. `1B 69 7A 00 00 <width mm> 00 <columns, 4 bytes little-endian> 02` (print info).
4. `1B 69 64 01 00 4D 00` (one-dot margin, no compression).
5. One `47 10 00` plus 16 bytes per image column, left to right. Pin `p` is bit
   `p & 7` of byte `15 - (p >> 3)`; the image's bottom row is the lowest pin and
   the image is centred on the 128-pin head.
6. `1A` (print and feed). A status with type 1 follows when printing finishes.

With no tape or an open cover the printer reports `cover open` and tape width 0.

## Storage ideas

One spare cable per zip bag, bins sorted by connector type, hook-and-loop ties
rather than zip ties, and a pegboard for cables in daily use.

## Tools

- `tools/gatt_read.py MAC`: list services and read values.
- `tools/gatt_capture.py MAC SECONDS OUT.jsonl`: log notifications.
- `tools/summarize.py OUT.jsonl`: collapse a log into distinct messages.
