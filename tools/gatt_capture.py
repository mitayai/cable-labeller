# SPDX-License-Identifier: GPL-3.0-only
"""Subscribe to the tester's notify characteristics and log every packet. No other writes, no pairing.

Usage: gatt_capture.py MAC SECONDS OUT.jsonl
"""
import json
import signal
import subprocess
import sys
import time

from gi.repository import Gio, GLib

MAC, SECONDS, OUT = sys.argv[1], int(sys.argv[2]), sys.argv[3]
DEV = "/org/bluez/hci0/dev_" + MAC.replace(":", "_")
CHRC = "org.bluez.GattCharacteristic1"
bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
loop = GLib.MainLoop()
chars = {}
count = 0


def call(path, iface, method, args=None, timeout=30000):
    return bus.call_sync("org.bluez", path, iface, method, args, None,
                         Gio.DBusCallFlags.NONE, timeout, None).unpack()


def objects():
    return call("/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")[0]


def on_changed(_bus, _sender, path, _iface, _signal, params):
    global count
    iface, changed, _ = params.unpack()
    if path == DEV and changed.get("Connected") is False:
        print("tester disconnected", flush=True)
        loop.quit()
    if path in chars and "Value" in changed:
        raw = bytes(changed["Value"])
        count += 1
        rec = {"t": round(time.time(), 3), "char": chars[path][:8], "len": len(raw), "hex": raw.hex()}
        log.write(json.dumps(rec) + "\n")
        log.flush()
        text = "".join(chr(b) if 32 <= b < 127 else "." for b in raw)
        print(f"{time.strftime('%H:%M:%S')} {rec['char']} {len(raw):3d}B {raw.hex()} |{text}|", flush=True)


if DEV not in objects():
    subprocess.run(["bluetoothctl", "--timeout", "15", "scan", "le"], stdout=subprocess.DEVNULL)
if DEV not in objects():
    sys.exit("ERROR tester not found in scan")

log = open(OUT, "a")
bus.signal_subscribe("org.bluez", "org.freedesktop.DBus.Properties", "PropertiesChanged",
                     None, None, Gio.DBusSignalFlags.NONE, on_changed)
for sig in (signal.SIGINT, signal.SIGTERM):
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, loop.quit)
try:
    call(DEV, "org.bluez.Device1", "Connect")
    for _ in range(60):
        if objects()[DEV]["org.bluez.Device1"].get("ServicesResolved"):
            break
        time.sleep(0.5)
    for path, ifaces in objects().items():
        props = ifaces.get(CHRC)
        if path.startswith(DEV + "/service0028/") and props and "notify" in props["Flags"]:
            chars[path] = props["UUID"]
    if not chars:
        sys.exit("ERROR no notify characteristics found")
    for path, uuid in sorted(chars.items()):
        call(path, CHRC, "StartNotify")
        print("subscribed", uuid, flush=True)
    print("READY", flush=True)
    GLib.timeout_add_seconds(SECONDS, loop.quit)
    loop.run()
finally:
    for path in chars:
        try:
            call(path, CHRC, "StopNotify", timeout=5000)
        except GLib.Error:
            pass
    try:
        call(DEV, "org.bluez.Device1", "Disconnect")
    except GLib.Error as err:
        print("disconnect error:", err.message)
    print(f"DONE packets={count}", flush=True)
