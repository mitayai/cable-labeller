# SPDX-License-Identifier: GPL-3.0-only
"""Command line: read, watch, add, render, print, info, image, list, site."""
import argparse
import datetime
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from . import decode, photos, printer, publish, render, site, store, tester

SPEEDS = ["2.0", "5G", "10G", "20G", "40G", "80G"]


def current(cable):
    """A saved reading with every derived field, even if it was saved by an older version."""
    if cable.get("manual"):
        return cable
    return {**cable, **(decode.decode(cable["raw"]) or {})}


def describe(cable):
    cable = current(cable)
    if cable.get("manual"):
        return "entered by hand; the tester did not read it"
    if cable.get("adapter"):
        kind = {"basic": "USB 2.0 wiring", "full": "full USB 3 wiring",
                "power": "no data wires (charge only)"}
        return (f"read through the USB-A adapter; {kind.get(cable.get('wiring'), 'partial wiring')} "
                f"(estimated), {cable['wires']} wires; the tester gives no power rating")
    if not cable["emarker"]:
        kind = {"basic": "basic wiring (USB 2.0 class, estimated)", "full": "full wiring (USB 3 wires, estimated)"}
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


POOR_QUALITY = "maybe poor qual"  # printed in bold on a cable marked --suspect


def subtitle_parts(number, record):
    """The label's small print as (text, bold) pieces."""
    rate = decode.data_rate(record["title"])
    # A * in the title marks a figure taken from the maker's claims, not measured: say so in the small print.
    claim = "* maker's claim" if "*" in record["title"] else None
    # A cable the owner judges to be in poor condition says so in bold. It sits in the small print, which is
    # shorter than the title, so it costs no tape.
    # No date: it is on the page, and the label is as long as its widest line, so every character costs tape.
    items = [(rate, False), (POOR_QUALITY if record.get("suspect") else None, True), (claim, False),
             (f"#{number}", False)]
    items = [(text, bold) for text, bold in items if text]
    pieces = []
    for index, (text, bold) in enumerate(items):
        if index:
            pieces.append((" · ", False))
        pieces.append((text, bold))
    return pieces


def subtitle(number, record):
    return "".join(text for text, _bold in subtitle_parts(number, record))


def write_images(number, record, style, show, caps):
    printed = render.label(number, record["title"], subtitle_parts(number, record), style, caps)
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
    if number is not None:
        # A re-read replaces the tester data but keeps what was written or photographed by hand.
        old = store.get(number)
        record.update({key: old[key] for key in ("info", "images", "suspect") if key in old})
    number = store.put(record, number)
    print(f"cable #{number}: {describe(cable)}")
    write_images(number, record, args.style, args.open, args.caps)
    return number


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


def open_printer(bluetooth=None):
    """Bluetooth if asked for, else USB, else the Bluetooth address from the config file."""
    if not bluetooth:
        path = printer.usb_device()
        if path:
            return printer.UsbLink(path)
        bluetooth = publish.printer_bluetooth()
        if not bluetooth:
            raise printer.PrinterError("printer not found on USB (is it powered and plugged in?), "
                                       "and no Bluetooth address is set in the config file")
        print(f"(no USB printer found; using Bluetooth {bluetooth})", flush=True)
    address, _, channel = bluetooth.partition("/")
    return printer.BluetoothLink(address, int(channel or 2))


def check_printer(bluetooth=None):
    """Raise unless the printer answers, has no error and has tape it knows."""
    link = open_printer(bluetooth)
    try:
        state = printer.status(link)
    finally:
        link.close()
    if state["errors"]:
        raise printer.PrinterError("printer reports: " + ", ".join(state["errors"]))
    if state["tape_mm"] not in printer.TAPE_PIXELS:
        raise printer.PrinterError(f"unrecognised tape width {state['tape_mm']} mm")
    print(f"==> Printer ready ({state['tape_mm']} mm tape)", flush=True)


MAX_STRIP_MM = 250  # longer batches are split into several jobs


def use_site(name=None):
    """Point the saved-cable store at a site's data folder, when a config file names one."""
    config = publish.load_config(required=False)
    if config.get("sites"):
        target = publish.site_config(config, name)
        store.DATA = target["data"]
        render.BASE_URL = render.configured_url()


def queue_path():
    return store.DATA / "print-queue.json"


def queued():
    try:
        return [int(n) for n in json.loads(queue_path().read_text())]
    except FileNotFoundError:
        return []


def save_queue(numbers):
    queue_path().parent.mkdir(parents=True, exist_ok=True)
    queue_path().write_text(json.dumps(numbers))


def enqueue(number):
    numbers = queued()
    if number not in numbers:
        numbers.append(number)
        save_queue(numbers)
    return numbers


def print_queued(args, numbers):
    """Print saved cables' labels side by side; each job only wastes blank tape at its two ends."""
    if not numbers:
        print("nothing is queued")
        return 0
    faces = [render.label(n, store.get(n)["title"], subtitle_parts(n, store.get(n)), "strip", args.caps) for n in numbers]
    jobs, group = [], []
    for number, face in zip(numbers, faces):
        length = sum(f.width for _, f in group) + render.CUT_GAP * len(group) + face.width
        if group and render.millimetres(length) > MAX_STRIP_MM:
            jobs.append(group)
            group = []
        group.append((number, face))
    jobs.append(group)
    link = open_printer(args.bluetooth)
    try:
        for group in jobs:
            strip = render.join([face for _, face in group])
            labels = ", ".join(f"#{n}" for n, _ in group)
            if args.dry_run:
                state = printer.status(link)
                print(f"printer ready={not state['errors']}; would print {labels} as one "
                      f"{render.millimetres(strip.width):.0f} mm strip; nothing sent")
                continue
            state = printer.print_image(link, strip, 1)
            print(f"printed {labels} as one {render.millimetres(strip.width):.0f} mm strip on {state['tape_mm']} mm tape;"
                  " cut at the ticks", flush=True)
            save_queue([n for n in queued() if n not in {n for n, _ in group}])
    finally:
        link.close()
    return 0


def cmd_queue(args):
    use_site(args.site)
    numbers = queued()
    if args.clear:
        save_queue([])
        print("queue emptied")
    elif args.numbers:
        for number in args.numbers:
            store.get(number)
            numbers = enqueue(number)
        print("queued: " + ", ".join(f"#{n}" for n in numbers))
    elif args.print:
        return print_queued(args, numbers)
    else:
        print("queued: " + (", ".join(f"#{n}" for n in numbers) if numbers else "nothing"))
    return 0


def cmd_print(args):
    from PIL import Image
    if getattr(args, "queued", False):
        use_site(getattr(args, "site", None))
        return print_queued(args, queued())
    if args.image:
        image = Image.open(args.image).convert("1")
    elif args.number is not None:
        record = store.get(args.number)
        image = render.label(args.number, record["title"], subtitle_parts(args.number, record), args.style, args.caps)
    else:
        raise ValueError("give a cable number or --image FILE")
    link = open_printer(args.bluetooth)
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


def parse_info(pair):
    """Check one LABEL=VALUE[|LINK] and split it. Raises before anything is saved."""
    label, equals, value = pair.partition("=")
    label, value = label.strip(), value.strip()
    if not equals or not label or not value:
        raise ValueError(f"expected LABEL=VALUE, got {pair!r}")
    link = None
    if "|" in value:
        value, _, link = value.rpartition("|")
        value, link = value.strip(), link.strip()
        if not value or not link.startswith(("../", "./", "/", "https://")) or link.startswith("//"):
            raise ValueError(f"a link must follow the value as VALUE|../testing/ or VALUE|https://...: {pair[:60]!r}")
    if label[0] in "#<@" or len(label) > 40 or len(value) > 300:
        raise ValueError(f"label or value not allowed: {pair[:60]!r}")
    return label, value, link


def apply_info(number, items=(), remove=()):
    """Add, replace or delete hand-written rows. Returns (rows, changed)."""
    record = store.get(number)
    info = record.setdefault("info", [])
    changed = False
    for label in remove:
        kept = [row for row in info if row["label"].lower() != label.strip().lower()]
        if len(kept) == len(info):
            raise KeyError(f"cable #{number} has no info row '{label}'")
        info[:] = kept
        changed = True
    for pair in items:
        label, value, link = parse_info(pair)
        for row in info:
            if row["label"].lower() == label.lower():
                row.update(label=label, value=value)
                row.pop("link", None)
                if link:
                    row["link"] = link
                break
        else:
            info.append({"label": label, "value": value, **({"link": link} if link else {})})
        changed = True
    if changed:
        store.put(record, number)
    return info, changed


def apply_image(number, file=None, caption="", remove=None):
    """Add a cleaned photo and/or delete one. Returns (photos, changed)."""
    record = store.get(number)
    images = record.setdefault("images", [])
    changed = False
    if remove:
        kept = [item for item in images if item["file"] != remove]
        if len(kept) == len(images):
            raise KeyError(f"cable #{number} has no photo '{remove}'")
        photos.remove(number, remove)
        images[:] = kept
        changed = True
    if file:
        caption = (caption or "").strip()
        if len(caption) > 200:
            raise ValueError("caption is longer than 200 characters")
        name = photos.add(number, file, images)
        images.append({"file": name, "caption": caption})
        changed = True
    if changed:
        store.put(record, number)
    return images, changed


def cmd_info(args):
    info, changed = apply_info(args.number, args.items, args.remove or [])
    print(f"cable #{args.number} hand-added rows:" if info else f"cable #{args.number} has no hand-added rows")
    for row in info:
        print(f"  {row['label']}: {row['value']}")
    if changed:
        print("Not published. Rebuild the pages with: cable-label site")
    return 0


def cmd_image(args):
    images, changed = apply_image(args.number, args.file, args.caption, args.remove)
    print(f"cable #{args.number} photos:" if images else f"cable #{args.number} has no photos")
    for item in images:
        print(f"  {item['file']}  {item['caption']}")
    if changed:
        print("Not published. Rebuild the pages with: cable-label site")
    return 0


CLAIM_KEYS = ("power", "speed")


def short_figure(text):
    """'100 W' -> '100W', '10 Gbit/s' or '10Gbps' -> '10G', '480 Mbit/s' -> '480M'. Anything else is kept as typed."""
    match = re.fullmatch(r"\s*([\d.]+)\s*(w|g|gb|gbps|gbit/s|gbit|m|mb|mbps|mbit/s|mbit)\s*", text, re.I)
    if not match:
        return text.strip()
    number, unit = match.group(1), match.group(2).lower()
    return number + ("W" if unit == "w" else "G" if unit.startswith("g") else "M")


def brand_claims(args):
    """A hand-entered cable described by what its maker says: the label title (each claimed figure marked *)
    and the page rows (what is inferred, where it comes from, and a caveat)."""
    claims = {}
    for entry in args.claim or []:
        key, equals, value = entry.partition("=")
        key, value = key.strip().lower(), value.strip()
        if not equals or key not in CLAIM_KEYS or not value:
            raise ValueError(f"expected --claim power=VALUE or speed=VALUE, got {entry!r}")
        claims[key] = value
    if not args.brand or not claims:
        raise ValueError("--claim needs --brand and at least one of power=..., speed=...")
    sources = []
    for entry in args.source or []:
        name, bar, url = entry.rpartition("|")
        if not bar or not name.strip():
            raise ValueError(f"expected --source 'NAME|https://...', got {entry!r}")
        sources.append((name.strip(), url.strip()))
    if not sources:
        raise ValueError("--claim needs at least one --source 'NAME|https://...' so the page can link to it")
    figures = [short_figure(claims[key]) + "*" for key in CLAIM_KEYS if key in claims]
    title = " · ".join([f"{args.brand} {args.ends or ''}".strip(), *figures])
    said = " and ".join(claims[key] for key in CLAIM_KEYS if key in claims)
    rows = [f"Inferred from brand=Possibly {said}, if it matches {args.brand}'s claims. Not verified on this cable."]
    rows += [f"Source {n}={name}|{url}" if len(sources) > 1 else f"Source={name}|{url}"
             for n, (name, url) in enumerate(sources, 1)]
    rows.append("Caveat=The sources may describe a different model, and may not cover this length or say "
                "whether it has a chip.")
    return title, rows


def cmd_add(args):
    """Read a cable, build and publish its page, wait until it is live, print its label."""
    config = publish.load_config()
    target = publish.site_config(config, args.site)
    scratch = None
    if args.dry_run:
        # Work on a copy so a dry run never takes a cable number or changes a saved record.
        scratch = Path(tempfile.mkdtemp(prefix="cable-dry-run-"))
        if target["data"].exists():
            shutil.copytree(target["data"], scratch / "data",
                            ignore=shutil.ignore_patterns("site", "previews", "backups"))
        store.DATA = scratch / "data"
    else:
        store.DATA = target["data"]
    render.BASE_URL = render.configured_url()
    print(f"==> Site: {target['name']} ({render.BASE_URL})" + ("  [dry run]" if args.dry_run else ""), flush=True)

    # 1. Everything that can fail cheaply, before a cable is saved or anything is published.
    publish.check_site(target)
    printing = not args.no_print and not args.queue
    if printing:
        check_printer(args.bluetooth)

    # 2. Read the cable (or use one already saved, or enter one that cannot be read).
    if args.claim:
        if not args.manual:
            raise ValueError("--claim goes with --manual: it describes a cable the tester did not read")
        claim_title, claim_rows = brand_claims(args)
        args.title = args.title or claim_title
        args.info = [*claim_rows, *(args.info or [])]
    for pair in args.info or []:
        parse_info(pair)  # reject a bad row now, before a cable number is used
    if args.id is not None and args.skip_read is None:
        store.get(args.id)
    number = args.skip_read
    if number is not None:
        store.get(number)
    elif args.manual:
        if not args.title:
            raise ValueError("--manual needs --title, the main line of the label")
        number = keep({"manual": True, "raw": "", "emarker": False, "adapter": False}, args, args.id)
    else:
        source = readings(args)
        try:
            for cable in source:
                number = keep(cable, args, args.id)
                break
        finally:
            source.close()
        if number is None:
            raise ValueError("no cable was read")

    # 3. Hand-written rows and photos.
    if args.info or args.image:
        apply_info(number, args.info or [])
        for entry in args.image or []:
            path, _, caption = entry.partition("|")
            apply_image(number, path.strip(), caption)

    if args.suspect is not None:
        record = store.get(number)
        record["suspect"] = args.suspect or None
        record = {key: value for key, value in record.items() if value is not None}
        store.put(record, number)
    record = store.get(number)
    print(f"==> Cable #{number}: {record['title']}  ({describe(record['cable'])})", flush=True)

    # 4. Build the pages.
    built = store.DATA / "site"
    pages = site.build(store.load(), built)
    url = render.url_for(number) + "/"
    if args.dry_run:
        prefix = urlsplit(render.BASE_URL).path.strip("/")
        print(f"==> Dry run: would publish {url} and print label #{number}.")
        print(f"    page   {built / prefix / str(number) / 'index.html'}  ({len(pages)} files built)")
        print(f"    label  {store.DATA / 'previews' / f'{number}-{args.style}.png'}")
        print(f"    saved nothing; scratch copy in {scratch}")
        return 0
    if not args.yes:
        if not sys.stdin.isatty():
            raise ValueError("not a terminal: add --yes to publish without asking")
        if input(f"Publish {url} and print the label? [Y/n] ").strip().lower().startswith("n"):
            print(f"Stopped. The cable is saved; finish later with: cable-label add --skip-read {number}")
            return 0

    # 5. Publish, wait for the deploy, check the page really is up.
    publish.copy_pages(target, built)
    sha = publish.commit_and_push(target, number)
    if sha:
        if not target["workflow"]:
            print(f"==> Pushed. This site deploys by hand, so {url} is NOT live yet.\n"
                  f"    Deploy it, then finish with: cable-label add --site {target['name']} --skip-read {number}")
            return 0
        print("==> Pushed. Waiting for the deploy...", flush=True)
        publish.wait_for_deploy(target, sha)
    publish.wait_until_live(url)
    print(f"==> Live: {url}", flush=True)

    # 6. Print last, so a label never points at a page that is not there.
    if args.queue:
        waiting = enqueue(number)
        print(f"==> Label queued ({len(waiting)} waiting). Print them together with: cable-label print --queued")
    elif printing:
        cmd_print(argparse.Namespace(number=number, image=None, copies=1, dry_run=False,
                                     bluetooth=args.bluetooth, style=args.style, caps=args.caps))
    print(f"==> Done: cable #{number}")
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
    send.add_argument("--queued", action="store_true",
                      help="print every queued label as one strip (saves the blank tape at each job's ends)")
    send.add_argument("--copies", type=int, default=1)
    send.add_argument("--dry-run", action="store_true", help="check the printer, send nothing")
    send.add_argument("--bluetooth", metavar="ADDRESS[/CHANNEL]", help="use Bluetooth instead of USB")
    send.set_defaults(run=cmd_print)
    add = commands.add_parser("add", parents=[look, source],
                              help="read a cable, publish its page and print its label")
    add.add_argument("--site", help="which site in the config file (default: its default_site)")
    add.add_argument("--dry-run", action="store_true",
                     help="check everything and build the page and label locally; publish and print nothing")
    add.add_argument("--yes", action="store_true", help="publish without asking")
    add.add_argument("--no-print", action="store_true", help="stop once the page is live")
    add.add_argument("--queue", action="store_true",
                     help="queue the label instead of printing it; print several at once with print --queued")
    add.add_argument("--skip-read", type=int, metavar="N", help="use saved cable N instead of reading one")
    add.add_argument("--suspect", action=argparse.BooleanOptionalAction, default=None,
                     help="print 'maybe poor qual' in bold on the label (poor condition); --no-suspect clears it")
    add.add_argument("--brand", help="with --claim: the maker's name, for the title and the page")
    add.add_argument("--ends", metavar="C→C", help="with --claim: the connectors, for the title")
    add.add_argument("--claim", action="append", metavar="power|speed=VALUE",
                     help="what the maker says (repeatable, with --manual): marked * on the label, inferred on the page")
    add.add_argument("--source", action="append", metavar="NAME|URL",
                     help="where a claim comes from (repeatable); linked from the page")
    add.add_argument("--manual", action="store_true",
                     help="no tester reading (a cable too short or odd to test): needs --title, add facts with --info")
    add.add_argument("--id", type=int, help="re-read an existing cable number")
    add.add_argument("--info", action="append", metavar="LABEL=VALUE", help="add a hand-written row (repeatable)")
    add.add_argument("--image", action="append", metavar="FILE[|CAPTION]", help="add a photo (repeatable)")
    add.add_argument("--bluetooth", metavar="ADDRESS[/CHANNEL]", help="print over Bluetooth instead of USB")
    add.set_defaults(run=cmd_add)

    queue = commands.add_parser("queue", parents=[look], help="show, add to, print or empty the label queue")
    queue.add_argument("numbers", type=int, nargs="*", help="cable numbers to queue")
    queue.add_argument("--site", help="which site in the config file (default: its default_site)")
    queue.add_argument("--print", action="store_true", help="print the queue as one strip")
    queue.add_argument("--clear", action="store_true")
    queue.add_argument("--dry-run", action="store_true")
    queue.add_argument("--bluetooth", metavar="ADDRESS[/CHANNEL]", help="use Bluetooth instead of USB")
    queue.set_defaults(run=cmd_queue)

    info = commands.add_parser("info", help="add, change or remove hand-written rows on a cable's page")
    info.add_argument("number", type=int)
    info.add_argument("items", nargs="*", metavar="LABEL=VALUE", help="rows to add or replace")
    info.add_argument("--remove", action="append", metavar="LABEL", help="delete a row (repeatable)")
    info.set_defaults(run=cmd_info)

    image = commands.add_parser("image", help="add or remove a photo on a cable's page")
    image.add_argument("number", type=int)
    image.add_argument("file", nargs="?", help="photo to add; a cleaned, smaller copy is saved")
    image.add_argument("--caption", help="text under the photo")
    image.add_argument("--remove", metavar="NAME", help="delete a saved photo, e.g. 1.jpg")
    image.set_defaults(run=cmd_image)

    commands.add_parser("list", help="list saved cables").set_defaults(run=cmd_list)
    commands.add_parser("site", help="build the QR target pages").set_defaults(run=cmd_site)

    args = parser.parse_args(argv)
    try:
        return args.run(args)
    except (tester.TesterError, printer.PrinterError, publish.PublishError, KeyError, ValueError, OSError) as err:
        print(f"cable-label: {err.args[0] if isinstance(err, KeyError) else err}", file=sys.stderr)
        return 1
