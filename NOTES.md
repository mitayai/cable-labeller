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

## Not yet verified

- Units of the second value (possibly milliohms) and the meaning of the status bits.
- Records for A-to-C cables, active cables and cables with no e-marker chip.

## Labels

- 12 mm tape at 180 dpi gives 76 printable pixels.
- An upper-case address fits a version 1 QR code at 3 px per module (63 px).
- A fold-over flag is about 132 mm of tape; a single strip is about half that.
- The upstream `ptouch-print` project lists the PT-D610BT (USB `04f9:20e1`,
  128 px head). Not installed or tried yet:
  <https://git.familie-radermacher.ch/linux/ptouch-print.git>

## Storage ideas

One spare cable per zip bag, bins sorted by connector type, hook-and-loop ties
rather than zip ties, and a pegboard for cables in daily use.

## Tools

- `tools/gatt_read.py MAC`: list services and read values.
- `tools/gatt_capture.py MAC SECONDS OUT.jsonl`: log notifications.
- `tools/summarize.py OUT.jsonl`: collapse a log into distinct messages.
