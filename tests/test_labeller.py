# SPDX-License-Identifier: GPL-3.0-only
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import urlsplit
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image  # noqa: E402

from unittest import mock  # noqa: E402

from cable_labeller import cli, decode, printer, publish, render, site, store, tester  # noqa: E402

PAIRS = ",0000,00000000" * 5
# Records captured from the tester on 2026-11-27.
USB2 = ("00019801,0073,1C0005AC,00000A26,17810100,A1084050,00000000" + ",0000,00000000" + PAIRS)
USB4 = ("0001E7FF,0043,1C602BD3,00002B0F,00000000,000A2E44,00000000"
        ",0000,00000000,FF01,00030001" + ",0000,00000000" * 4)
DUAL = ("0001E7BF,0094,18002BD3,00000000,00000000,00084042,00000000" + ",0000,00000000" + PAIRS)
EMPTY = "00000000,0000,00000000,00000000,00000000,00000000,00000000" + ",0000,00000000" + PAIRS
FIXTURE = Path(__file__).parent / "usb4-and-dual.jsonl"
render.BASE_URL = "https://example.com/c"  # independent of any local setting


class DecodeTests(unittest.TestCase):
    def check(self, record, speed, watts, length, vendor):
        cable = decode.decode(record)
        self.assertEqual((cable["speed"], cable["watts"], cable["length"], cable["vendor_id"]),
                         (speed, watts, length, vendor))

    def test_captured_cables(self):
        self.check(USB2, "USB 2.0", 100, "~2 m", "05AC")
        self.check(USB4, "USB 80G", 240, "~1 m", "2BD3")
        self.check(DUAL, "USB 20G", 100, "~2 m", "2BD3")
        self.assertTrue(decode.decode(USB4)["displayport"])
        self.assertFalse(decode.decode(DUAL)["displayport"])

    def test_empty_means_no_cable(self):
        self.assertIsNone(decode.decode(EMPTY))

    def test_cable_without_chip(self):
        record = "00019801,0073" + ",00000000" * 5
        cable = decode.decode(record)
        self.assertEqual(decode.title(cable), "~USB 2.0 · 60W max")

    def test_truncated_record_is_rejected(self):
        with self.assertRaises(ValueError):
            decode.decode("00019801,0073")


class SettlerTests(unittest.TestCase):
    def test_reports_once_per_insertion_despite_jitter(self):
        settler = tester.Settler()
        jitter = USB2.replace(",0073,", ",0072,")
        seen = [settler.feed(r) for r in (USB2, jitter, USB2, USB2, EMPTY, DUAL, DUAL, DUAL)]
        self.assertEqual([i for i, cable in enumerate(seen) if cable], [2, 7])

    def test_replay_of_real_capture(self):
        titles = [decode.title(cable) for cable in tester.replay(FIXTURE)]
        self.assertEqual(titles, ["USB 80G · 240W", "USB 20G · 100W"])


class RenderTests(unittest.TestCase):
    def scan(self, image):
        with tempfile.NamedTemporaryFile(suffix=".png") as handle:
            render.preview(image).save(handle.name)
            result = subprocess.run(["zbarimg", "-q", "--raw", handle.name],
                                    capture_output=True, text=True, check=False)
        return result.stdout.split()

    def test_fits_tape_and_scans(self):
        for number in (1, 42, 999, 100000):
            image = render.label(number, "USB 40G · 240W", f"#{number} · 2026-11-27")
            self.assertEqual(image.height, render.PRINT_HEIGHT)
            self.assertEqual(self.scan(image), [render.qr_text(number)])

    def test_both_address_cases_fit(self):
        self.assertEqual(render.url_for(1), "https://example.com/c/1")
        self.assertEqual(render.qr_image(render.url_for(9999)).size, (75, 75))
        self.assertEqual(render.qr_image(render.qr_text(999, caps=True)).size, (63, 63))
        title = "USB 20G · 100W"
        self.assertEqual(self.scan(render.label(1, title, "#1")), ["HTTPS://EXAMPLE.COM/C/1"])
        self.assertEqual(self.scan(render.label(1, title, "#1", caps=False)),
                         ["https://example.com/c/1"])

    def test_flag_has_two_codes(self):
        image = render.label(7, "USB 20G · 100W", "#7 · 2026-11-27", "flag")
        self.assertEqual(self.scan(image), [render.qr_text(7)] * len(self.scan(image)))
        self.assertTrue(self.scan(image))


class PrinterTests(unittest.TestCase):
    def test_pixel_positions(self):
        image = Image.new("1", (3, 76), 1)
        image.putpixel((0, 75), 0)  # bottom row of the first column: pin 26
        image.putpixel((2, 0), 0)   # top row of the last column: pin 101
        lines = printer.encode_lines(image, 76)
        self.assertEqual(len(lines), 3)
        self.assertTrue(all(len(line) == 19 and line[:3] == b"\x47\x10\x00" for line in lines))
        first, last = lines[0][3:], lines[2][3:]
        self.assertEqual(first, bytes(12) + b"\x04" + bytes(3))   # byte 15 - 3, bit 2
        self.assertEqual(last, bytes(3) + b"\x20" + bytes(12))    # byte 15 - 12, bit 5
        self.assertEqual(lines[1][3:], bytes(16))

    def test_job_bytes(self):
        steps = dict(printer.job(Image.new("1", (300, 76), 1), 12, 76))
        self.assertEqual(steps["print info"], bytes.fromhex("1b697a00000c002c01000002"))
        self.assertEqual(steps["raster mode"], bytes.fromhex("1b696101"))
        self.assertEqual(steps["margin, no compression"], bytes.fromhex("1b6964010 04d00".replace(" ", "")))
        self.assertEqual(len(steps["raster data"]), 300 * 19)
        self.assertEqual(steps["print and feed"], b"\x1a")

    def test_oversize_image_is_refused(self):
        with self.assertRaises(printer.PrinterError):
            printer.encode_lines(Image.new("1", (10, 77), 1), 76)

    def test_status_parsing(self):
        raw = bytes.fromhex("802042307c300000001000000000000000000200000000000000000000000000")
        self.assertEqual(printer.parse_status(raw)["errors"], ["cover open"])
        ready = bytearray(raw)
        ready[9], ready[10], ready[11], ready[18] = 0, 12, 0x14, 0
        state = printer.parse_status(bytes(ready))
        self.assertEqual((state["errors"], state["tape_mm"]), ([], 12))
        with self.assertRaises(printer.PrinterError):
            printer.parse_status(b"junk")


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        original = store.DATA
        store.DATA = Path(self.folder.name)
        self.addCleanup(setattr, store, "DATA", original)

    def run_cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            return cli.main(list(args)), out.getvalue()

    def test_watch_render_site(self):
        code, _ = self.run_cli("watch", "--from", str(FIXTURE))
        self.assertEqual(code, 0)
        self.assertEqual(sorted(store.load()), ["1", "2"])
        code, _ = self.run_cli("render", "1", "--speed", "40G", "--style", "flag")
        self.assertEqual(code, 0)
        self.assertEqual(store.get(1)["title"], "USB 40G · 240W")
        self.assertTrue((store.DATA / "previews" / "1-flag.png").exists())
        pages = site.build(store.load(), store.DATA / "site")
        self.assertEqual([p.relative_to(store.DATA / "site").as_posix() for p in pages[:2]],
                         ["c/1/index.html", "C/1/index.html"])

    def test_chipless_cables_are_judged_by_wiring(self):
        from cable_labeller import decode
        zeros = ",".join(["00000000"] * 5 + ["0000", "00000000"] * 6 + ["0000"])
        plain = decode.decode(f"00058030,0078,{zeros}")      # 5 wires lit
        full = decode.decode(f"0001E7FF,0043,{zeros}")        # 15 wires lit
        self.assertEqual((plain["wires"], plain["wiring"]), (5, "basic"))
        self.assertEqual((full["wires"], full["wiring"]), (15, "full"))
        self.assertEqual(decode.title(plain), "~USB 2.0 · 60W max")
        self.assertEqual(decode.title(full), "~USB 3 · 60W max")
        # a speed the user measured is kept, with the power limit
        measured = decode.title({**plain, "emarker": True, "speed": "USB 5G"})
        self.assertEqual(measured, "USB 5G · 60W max")
        # the data rate goes in the small print, and only for USB 2.0
        plain_title = decode.title(plain)
        record = {"title": decode.title(plain), "tested": "2026-01-01"}
        self.assertEqual(cli.subtitle(2, record), "480 Mbps · #2")
        self.assertEqual(cli.subtitle(2, {"title": decode.title(full), "tested": "2026-01-01"}), "5-10 Gbps · #2")
        self.assertEqual(cli.subtitle(2, {"title": measured, "tested": "2026-01-01"}), "#2")
        self.assertEqual(cli.subtitle(9, {"title": "Lauco C→C · 100W* · 10G*"}), "* maker's claim · #9")
        self.assertEqual(cli.subtitle(3, {"title": plain_title, "suspect": True}), "480 Mbps · maybe poor qual · #3")
        self.assertIn(("maybe poor qual", True), cli.subtitle_parts(3, {"title": plain_title, "suspect": True}))
        self.assertEqual(cli.subtitle(3, {"title": plain_title, "suspect": None}), "480 Mbps · #3")

    def test_adapter_readings_drop_the_adapters_identity(self):
        from cable_labeller import decode
        tail = ",".join(["00000000", "0000"] * 6 + ["00000000"])
        words = "2820CABE,00000000,{product},FF080000,00000000,0000"
        alone = decode.decode(f"00000000,0000,{words.format(product='00000000')},{tail}")
        self.assertIsNone(alone)                      # adapter with no cable is not a reading
        usb2 = decode.decode(f"00011809,0159,{words.format(product='FFFF0000')},{tail}")   # 5 wires
        usb3 = decode.decode(f"00017C0F,0138,{words.format(product='FFFF0000')},{tail}")   # 10 wires
        for cable in (usb2, usb3):
            self.assertTrue(cable["adapter"])
            self.assertFalse(cable["emarker"])
            self.assertIsNone(cable["vendor_id"])
            self.assertIsNone(cable["speed"])
            self.assertIsNone(cable["watts"])
        charge = decode.decode(f"00010008,0393,{words.format(product='FFFF0000')},{tail}")   # 2 wires
        self.assertEqual((charge["wires"], charge["wiring"]), (2, "power"))
        self.assertEqual(decode.title(charge), "A→C · charge only · ~4.5W")
        self.assertEqual(decode.data_rate(decode.title(charge)), "no data")
        self.assertIn("none (no data wires found)", site.rows({"cable": charge, "title": "x", "tested": "2026-01-01"}))
        self.assertEqual((usb2["wires"], usb2["wiring"]), (5, "basic"))
        self.assertEqual((usb3["wires"], usb3["wiring"]), (10, "full"))
        self.assertEqual(decode.title(usb2), "A→C · ~USB 2.0 · ~4.5W")
        self.assertEqual(decode.title(usb3), "A→C · ~USB 3 · ~4.5W")
        self.assertEqual(decode.data_rate(decode.title(usb2)), "480 Mbps")
        self.assertEqual(decode.data_rate(decode.title(usb3)), "5-10 Gbps")
        record = {"cable": usb2, "title": decode.title(usb2), "tested": "2026-01-01"}
        page = site.rows(record)
        self.assertIn("Tested through", page)
        self.assertNotIn("Vendor ID", page)
        self.assertIn("480 Mbit/s (USB 2.0)", page)
        full_page = site.rows({**record, "cable": usb3})
        self.assertIn("5 to 10 Gbit/s", full_page)
        self.assertIn("2.5 to 4.5 W", page)
        self.assertIn('<span class="tag">inferred</span>', page)
        self.assertIn("Inferred, not measured.", page)
        self.assertNotIn("CABE", page.replace(usb2["raw"], ""))

    def test_hand_added_rows_and_photos(self):
        self.run_cli("watch", "--from", str(FIXTURE))
        code, out = self.run_cli("info", "1", "Tester screen=0.48 Gbit/s · 10 W", "Brand=Acme")
        self.assertEqual(code, 0)
        self.run_cli("info", "1", "tester screen=0.48 Gbit/s · 12 W")        # same label replaces
        self.assertEqual([r["value"] for r in store.get(1)["info"]], ["0.48 Gbit/s · 12 W", "Acme"])
        self.assertEqual(self.run_cli("info", "1", "nonsense")[0], 1)          # needs LABEL=VALUE
        self.assertEqual(self.run_cli("info", "1", "## x=y")[0], 1)            # headings are reserved
        # a photo with location and device metadata
        source = Path(self.folder.name) / "phone.jpg"
        exif = Image.Exif()
        exif[0x010F] = "PhoneMaker"                                              # make
        exif[0x8825] = {1: "N", 2: (47.0, 0.0, 0.0), 3: "E", 4: (9.0, 0.0, 0.0)}  # GPS
        Image.new("RGB", (3000, 2000), "red").save(source, exif=exif)
        with Image.open(source) as before:
            self.assertTrue(len(before.getexif()) > 0)
        code, _ = self.run_cli("image", "1", str(source), "--caption", "Tester screen")
        self.assertEqual(code, 0)
        with Image.open(store.DATA / "images" / "1" / "1.jpg") as saved:
            self.assertEqual(max(saved.size), 1200)
            self.assertEqual(len(saved.getexif()), 0)                           # location etc. gone
        self.assertEqual(self.run_cli("image", "1", str(Path(self.folder.name) / "missing.jpg"))[0], 1)
        # a re-read keeps both
        self.run_cli("read", "--from", str(FIXTURE), "--id", "1")
        self.assertEqual(len(store.get(1)["info"]), 2)
        self.assertEqual(len(store.get(1)["images"]), 1)
        # the page shows them, with the photo copied beside it
        site.build(store.load(), store.DATA / "site")
        page = (store.DATA / "site" / "c" / "1" / "index.html").read_text()
        self.assertIn("Added by hand", page)
        self.assertIn("Written in by hand", page)
        self.assertIn('<img src="img/1.jpg" alt="Tester screen"', page)
        for folder in ("c", "C"):
            self.assertTrue((store.DATA / "site" / folder / "1" / "img" / "1.jpg").exists())
        # removing takes them off the page and the disk
        self.run_cli("info", "1", "--remove", "Brand")
        self.run_cli("image", "1", "--remove", "1.jpg")
        self.assertFalse((store.DATA / "images" / "1" / "1.jpg").exists())
        site.build(store.load(), store.DATA / "site")
        page = (store.DATA / "site" / "c" / "1" / "index.html").read_text()
        self.assertNotIn("Photos", page)
        self.assertNotIn("Brand", page)

    def test_unknown_number(self):
        code, out = self.run_cli("render", "9")
        self.assertEqual(code, 1)
        self.assertIn("no cable #9", out)


class AddTests(CommandTests):
    """`add` against a throwaway git remote, with the printer and the web faked."""

    def setUp(self):
        super().setUp()
        base = Path(self.folder.name)
        self.remote = base / "remote.git"
        identity = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
                    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
        patcher = mock.patch.dict(os.environ, identity)
        patcher.start()
        self.addCleanup(patcher.stop)
        repo = base / "site-repo"
        for command in (["init", "-q", "--bare", str(self.remote)], ["clone", "-q", str(self.remote), str(repo)]):
            subprocess.run(["git", *command], check=True, capture_output=True)
        (repo / "README").write_text("site")
        for command in (["add", "."], ["commit", "-q", "-m", "init"], ["push", "-q", "origin", "HEAD"]):
            subprocess.run(["git", "-C", str(repo), *command], check=True, capture_output=True)
        self.data = base / "cabledata"
        self.data.mkdir()
        (self.data / "base-url").write_text("https://example.com/c")
        self.config = {"printer": {"bluetooth": "AA:BB:CC:DD:EE:FF/2"}, "default_site": "main",
                       "sites": {"main": {"data": str(self.data), "repo": str(repo), "dir": "cables/web"}}}
        self.write_config()
        original_url = render.BASE_URL
        self.addCleanup(setattr, render, "BASE_URL", original_url)
        self.printed = []
        self.live = []
        for target, replacement in (
                ("cable_labeller.cli.check_printer", mock.Mock()),
                ("cable_labeller.cli.cmd_print", lambda args: self.printed.append(args.number) or 0),
                ("cable_labeller.publish.wait_until_live", self.live.append)):
            patcher = mock.patch(target, replacement)
            patcher.start()
            self.addCleanup(patcher.stop)

    def write_config(self):
        path = Path(self.folder.name) / "config.json"
        path.write_text(json.dumps(self.config))
        patcher = mock.patch.object(publish, "CONFIG_PATH", path)
        patcher.start()
        self.addCleanup(patcher.stop)

    def remote_commits(self):
        return int(subprocess.run(["git", "--git-dir", str(self.remote), "rev-list", "--count", "HEAD"],
                                  check=True, capture_output=True, text=True).stdout)

    def test_dry_run_saves_nothing(self):
        code, out = self.run_cli("add", "--dry-run", "--from", str(FIXTURE))
        self.assertEqual(code, 0, out)
        self.assertIn("dry run", out.lower())
        self.assertFalse((self.data / "cables.json").exists())
        self.assertEqual(self.remote_commits(), 1)
        self.assertEqual((self.printed, self.live), ([], []))
        cli.check_printer.assert_called_once()

    def test_full_run_publishes_then_prints(self):
        self.config["sites"]["main"]["deploy_workflow"] = "deploy.yml"
        self.write_config()
        with mock.patch.object(publish, "check_site"), mock.patch.object(publish, "wait_for_deploy") as deploy:
            code, out = self.run_cli("add", "--yes", "--from", str(FIXTURE), "--info", "Brand=Acme")
        self.assertEqual(code, 0, out)
        self.assertEqual(sorted(json.loads((self.data / "cables.json").read_text())), ["1"])
        page = subprocess.run(["git", "--git-dir", str(self.remote), "show", "HEAD:cables/web/c/1/index.html"],
                              check=True, capture_output=True, text=True).stdout
        self.assertIn("Acme", page)
        deploy.assert_called_once()
        self.assertEqual(self.live, ["https://example.com/c/1/"])
        self.assertEqual(self.printed, [1])

    def test_site_that_deploys_by_hand_stops_before_printing(self):
        code, out = self.run_cli("add", "--yes", "--from", str(FIXTURE))
        self.assertEqual(code, 0, out)
        self.assertIn("deploys by hand", out)
        self.assertEqual((self.remote_commits(), self.printed, self.live), (2, [], []))

    def test_queue_flag_publishes_but_waits_to_print(self):
        self.config["sites"]["main"]["deploy_workflow"] = "deploy.yml"
        self.write_config()
        with mock.patch.object(publish, "check_site"), mock.patch.object(publish, "wait_for_deploy"):
            code, out = self.run_cli("add", "--yes", "--queue", "--from", str(FIXTURE))
        self.assertEqual(code, 0, out)
        self.assertEqual(self.printed, [])
        cli.check_printer.assert_not_called()
        self.assertEqual(cli.queued(), [1])
        self.assertEqual(self.live, ["https://example.com/c/1/"])

    def test_queued_labels_print_as_one_strip_and_clear(self):
        store.DATA = self.data  # the queue commands use the configured site's data folder
        self.run_cli("watch", "--from", str(FIXTURE))
        link = mock.Mock()
        sent = []
        with mock.patch.object(cli, "open_printer", return_value=link), \
                mock.patch.object(printer, "print_image", side_effect=lambda l, image, copies: sent.append(image) or {"tape_mm": 12}):
            self.assertEqual(self.run_cli("queue", "1", "2", "2")[0], 0)
            self.assertEqual(cli.queued(), [1, 2])
            code, out = self.run_cli("queue", "--print")
        self.assertEqual(code, 0, out)
        self.assertEqual(len(sent), 1)
        faces = [render.label(n, store.get(n)["title"], cli.subtitle(n, store.get(n)), "strip", True).width for n in (1, 2)]
        self.assertEqual(sent[0].width, sum(faces) + render.CUT_GAP)
        self.assertEqual(cli.queued(), [])

    def test_hand_row_links_and_the_test_guide_page(self):
        self.run_cli("watch", "--from", str(FIXTURE))
        code, out = self.run_cli("info", "1", "Test: video=How to test|../testing/#video")
        self.assertEqual(code, 0, out)
        self.assertEqual(store.get(1)["info"][0]["link"], "../testing/#video")
        for bad in ("X=how|javascript:alert(1)", "X=how|//evil.example/", "X=|../testing/"):
            self.assertEqual(self.run_cli("info", "1", bad)[0], 1, bad)
        built = store.DATA / "site"
        site.build(store.load(), built)
        prefix = urlsplit(render.BASE_URL).path.strip("/")
        self.assertIn('<a href="../testing/#video">How to test</a>', (built / prefix / "1" / "index.html").read_text())
        guide_page = (built / prefix / "testing" / "index.html").read_text()
        self.assertIn('href="/"', guide_page)
        self.assertIn(site.REPO_URL, guide_page)
        self.assertIn(site.REPO_URL, (built / prefix / "1" / "index.html").read_text())
        self.assertIn(site.REPO_URL, (built / "index.html").read_text())
        self.assertIn(f'href="/{prefix}/testing/"', (built / "index.html").read_text())
        self.assertNotIn("{{", guide_page)  # the CSS braces were un-doubled
        for anchor in ("data-speed", "video", "thunderbolt", "charging"):
            self.assertIn(f'id="{anchor}"', guide_page)
        self.assertEqual(self.run_cli("info", "1", "Test: video=No link")[0], 0)
        self.assertNotIn("link", store.get(1)["info"][0])

    def test_manual_cable_is_recorded_without_a_reading(self):
        self.config["sites"]["main"]["deploy_workflow"] = "deploy.yml"
        self.write_config()
        self.assertEqual(self.run_cli("add", "--manual", "--yes", "--queue")[0], 1)  # needs a title
        with mock.patch.object(publish, "check_site"), mock.patch.object(publish, "wait_for_deploy"):
            code, out = self.run_cli("add", "--manual", "--title", "C→C · short", "--yes", "--queue",
                                     "--info", "Brand=Acme")
        self.assertEqual(code, 0, out)
        record = json.loads((self.data / "cables.json").read_text())["1"]
        self.assertTrue(record["cable"]["manual"])
        page = subprocess.run(["git", "--git-dir", str(self.remote), "show", "HEAD:cables/web/c/1/index.html"],
                              check=True, capture_output=True, text=True).stdout
        for wanted in ("Acme", "none (entered by hand)", "C→C · short"):
            self.assertIn(wanted, page)
        for unwanted in ("Raw tester data", "Status word", "E-marker chip", "Charging"):
            self.assertNotIn(unwanted, page)
        self.assertEqual(cli.queued(), [1])
        self.assertEqual(self.run_cli("list")[0], 0)

    def test_brand_claims_make_a_starred_title_and_linked_rows(self):
        self.assertEqual([cli.short_figure(t) for t in ("100 W", "10 Gbit/s", "10Gbps", "480 Mbit/s", "USB4")],
                         ["100W", "10G", "10G", "480M", "USB4"])
        self.config["sites"]["main"]["deploy_workflow"] = "deploy.yml"
        self.write_config()
        args = ["add", "--manual", "--yes", "--queue", "--brand", "Acme", "--ends", "C→C",
                "--claim", "power=100 W", "--claim", "speed=10 Gbit/s",
                "--source", "Maker page|https://example.com/acme", "--source", "Review|https://example.com/review"]
        for bad in (["--brand", "Acme", "--claim", "power=1 W"],                       # no source
                    ["--claim", "colour=red", "--source", "A|https://x.example/"],      # unknown key
                    ["--claim", "power=1 W", "--source", "A|javascript:alert(1)", "--brand", "B"]):
            self.assertEqual(self.run_cli("add", "--manual", "--yes", "--queue", *bad)[0], 1, bad)
        self.assertFalse((self.data / "cables.json").exists())  # a rejected row saved nothing
        self.assertEqual(self.run_cli("add", "--yes", "--queue", "--brand", "A", "--claim", "power=1 W",
                                      "--source", "A|https://x.example/")[0], 1)  # needs --manual
        with mock.patch.object(publish, "check_site"), mock.patch.object(publish, "wait_for_deploy"):
            code, out = self.run_cli(*args)
        self.assertEqual(code, 0, out)
        record = json.loads((self.data / "cables.json").read_text())["1"]
        self.assertEqual(record["title"], "Acme C→C · 100W* · 10G*")
        self.assertEqual(cli.subtitle(1, record), "* maker's claim · #1")
        page = subprocess.run(["git", "--git-dir", str(self.remote), "show", "HEAD:cables/web/c/1/index.html"],
                              check=True, capture_output=True, text=True).stdout
        for wanted in ("Inferred from brand", "Possibly 100 W and 10 Gbit/s", 'href="https://example.com/acme"',
                       'href="https://example.com/review"', "Caveat"):
            self.assertIn(wanted, page)

    def test_printer_problem_stops_before_anything_is_saved(self):
        cli.check_printer.side_effect = printer.PrinterError("printer reports: cover open")
        code, out = self.run_cli("add", "--yes", "--from", str(FIXTURE))
        self.assertEqual(code, 1)
        self.assertIn("cover open", out)
        self.assertFalse((self.data / "cables.json").exists())
        self.assertEqual(self.remote_commits(), 1)

    def test_missing_config_explains_itself(self):
        with mock.patch.object(publish, "CONFIG_PATH", Path(self.folder.name) / "nope.json"):
            code, out = self.run_cli("add", "--dry-run", "--from", str(FIXTURE))
        self.assertEqual(code, 1)
        self.assertIn("Create it like this", out)


if __name__ == "__main__":
    os.chdir(Path(__file__).parent)
    unittest.main()
