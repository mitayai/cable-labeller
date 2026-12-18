# SPDX-License-Identifier: GPL-3.0-only
"""Command line: read, watch, render, list, site."""
import argparse
import datetime
import subprocess
import sys

from . import decode, printer, render, site, store, tester

SPEEDS = ["2.0", "5G", "10G", "20G", "40G", "80G"]


def current(cable):
    """A saved reading with every derived field, even if it was saved by an older version."""
    return {**cable, **(decode.decode(cable["raw"]) or {})}


def describe(cable):
    cable = current(cable)
    if cable.get("adapter"):
        kind = {"basic": "USB 2.0 wiring", "full": "full USB 3 wiring"}
        return (f"read through the USB-A adapter; {kind.get(cable.get('wiring'), 'partial wiring')} "
                f"(estimated), {cable['wires']} wires; the tester gives no power rating")
    if not cable["emarker"]:
        kind = {"basic": "basic wiring (USB 2.0 class, estimated)", "full": "full wiring, speed unknown"}
        return f"no e-marker chip; {kind.get(cable.get('wiring'), 'partial wiring')}, {cable['wires']} wires, 60 W max"
    parts = [cable["speed"], cable["watts"] and f"{cable['watts']}W", cable["length"],
             "active" if cable["active"] else "passive",
             cable["displayport"] and "DisplayPort", f"vendor {cable['vendor_id']}"]
    return ", ".join(str(part) for part in parts if part)


def label_title(cable, args):
    cable = current(cable)
    if args.title:
        return args.title
    if args.speed:
        speed = "USB 2.0" if args.speed == "2.0" else f"USB {args.speed}"
        return decode.title({**cable, "emarker": True, "speed": speed})
    return decode.title(cable)


def subtitle(number, record):
    rate = decode.data_rate(record["title"])
    return " · ".join(part for part in (rate, f"#{number}", record["tested"]) if part)


def write_images(number, record, style, show, caps):
    printed = render.label(number, record["title"], subtitle(number, record), style, caps)
    folder = store.DATA / "previews"
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{number}-{style}" + ("" if caps else "-lower")
    exact = folder / f"{name}-print.png"
    big = folder / f"{name}.png"
    printed.save(exact)
    render.preview(printed).save(big)
    print(f"  label   {record['title']}  |  {subtitle(number, record)}")
    print(f"  QR      {render.qr_text(number, caps)}")
    print(f"  length  {render.millimetres(printed.width):.0f} mm ({style})")
    print(f"  preview {big}")
    if show:
        subprocess.Popen(["xdg-open", str(big)])


def keep(cable, args, number=None):
    record = {"tested": datetime.date.today().isoformat(),
              "title": label_title(cable, args), "cable": cable}
    number = store.put(record, number)
    print(f"cable #{number}: {describe(cable)}")
    write_images(number, record, args.style, args.open, args.caps)


def readings(args):
    if args.from_file:
        return tester.replay(args.from_file)
    return tester.live(args.timeout, on_ready=lambda: print(
        "Connected. Plug a cable into ports I and II.", flush=True))


def cmd_read(args):
    if args.id is not None:
        store.get(args.id)  # fail before connecting
    source = readings(args)
    try:
        for cable in source:
            keep(cable, args, args.id)
            return 0
    finally:
        source.close()
    print("No cable was read.", file=sys.stderr)
    return 1


def cmd_watch(args):
    count = 0
    try:
        for cable in readings(args):
            keep(cable, args)
            count += 1
            print("Unplug it, then plug in the next one. Ctrl+C to finish.", flush=True)
    except KeyboardInterrupt:
        print()
    print(f"{count} cable(s) saved.")
    return 0


def cmd_render(args):
    record = store.get(args.number)
    if args.speed or args.title or args.refresh:
        record["title"] = label_title(record["cable"], args)
        store.put(record, args.number)
    write_images(args.number, record, args.style, args.open, args.caps)
    return 0


def cmd_print(args):
    from PIL import Image
    if args.image:
        image = Image.open(args.image).convert("1")
    elif args.number is not None:
        record = store.get(args.number)
        image = render.label(args.number, record["title"], subtitle(args.number, record), args.style, args.caps)
    else:
        raise ValueError("give a cable number or --image FILE")
    if args.bluetooth:
        address, _, channel = args.bluetooth.partition("/")
        link = printer.BluetoothLink(address, int(channel or 2))
    else:
        path = printer.usb_device()
        if not path:
            raise printer.PrinterError("printer not found on USB (is it powered and plugged in?)")
        link = printer.UsbLink(path)
    try:
        if args.dry_run:
            state = printer.status(link)
            print(f"printer ready={not state['errors']} errors={state['errors'] or 'none'} "
                  f"tape={state['tape_mm']} mm; image {image.width} x {image.height} px "
                  f"({render.millimetres(image.width):.0f} mm long); nothing sent")
            return 0
        state = printer.print_image(link, image, args.copies)
        print(f"printed {args.copies} copy(ies) on {state['tape_mm']} mm tape")
    finally:
        link.close()
    return 0


def cmd_list(_args):
    for number, record in sorted(store.load().items(), key=lambda item: int(item[0])):
        print(f"#{number:<4} {record['tested']}  {record['title']:<22} {describe(record['cable'])}")
    return 0


def cmd_site(_args):
    pages = site.build(store.load(), store.DATA / "site")
    print(f"{len(pages)} file(s) written under {store.DATA / 'site'} (not uploaded)")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="cable-label", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    look = argparse.ArgumentParser(add_help=False)
    look.add_argument("--style", choices=render.STYLES, default="strip")
    look.add_argument("--open", action="store_true", help="show the preview")
    look.add_argument("--caps", action=argparse.BooleanOptionalAction, default=True,
                      help="capital-letter QR address, smaller code (default)")
    words = look.add_mutually_exclusive_group()
    words.add_argument("--speed", choices=SPEEDS, help="override the speed the chip reports")
    words.add_argument("--title", help="replace the main label line")

    source = argparse.ArgumentParser(add_help=False)
    source.add_argument("--timeout", type=int, default=120, help="seconds to wait for a cable")
    source.add_argument("--from", dest="from_file", help="replay a saved capture instead")

    read = commands.add_parser("read", parents=[look, source], help="read one cable")
    read.add_argument("--id", type=int, help="re-test an existing cable number")
    read.set_defaults(run=cmd_read)
    watch = commands.add_parser("watch", parents=[look, source], help="read cable after cable")
    watch.set_defaults(run=cmd_watch)
    again = commands.add_parser("render", parents=[look], help="redraw a saved cable's label")
    again.add_argument("number", type=int)
    again.add_argument("--refresh", action="store_true",
                       help="work the label title out again from the saved reading")
    again.set_defaults(run=cmd_render)
    send = commands.add_parser("print", parents=[look], help="print a saved cable's label")
    send.add_argument("number", type=int, nargs="?")
    send.add_argument("--image", help="print a 76 px tall PNG instead")
    send.add_argument("--copies", type=int, default=1)
    send.add_argument("--dry-run", action="store_true", help="check the printer, send nothing")
    send.add_argument("--bluetooth", metavar="ADDRESS[/CHANNEL]", help="use Bluetooth instead of USB")
    send.set_defaults(run=cmd_print)
    commands.add_parser("list", help="list saved cables").set_defaults(run=cmd_list)
    commands.add_parser("site", help="build the QR target pages").set_defaults(run=cmd_site)

    args = parser.parse_args(argv)
    try:
        return args.run(args)
    except (tester.TesterError, printer.PrinterError, KeyError, ValueError, OSError) as err:
        print(f"cable-label: {err.args[0] if isinstance(err, KeyError) else err}", file=sys.stderr)
        return 1
