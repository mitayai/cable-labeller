# SPDX-License-Identifier: GPL-3.0-only
"""Read-only GATT dump of one BLE device through BlueZ. No writes, no pairing, no notifications.

Usage: gatt_read.py MAC
"""
import subprocess
import sys
import time

from gi.repository import Gio, GLib

MAC = sys.argv[1]
DEV = "/org/bluez/hci0/dev_" + MAC.replace(":", "_")
bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)


def call(path, iface, method, args=None, timeout=30000):
    return bus.call_sync("org.bluez", path, iface, method, args, None,
                         Gio.DBusCallFlags.NONE, timeout, None).unpack()


def objects():
    return call("/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")[0]


if DEV not in objects():
    subprocess.run(["bluetoothctl", "--timeout", "15", "scan", "le"], stdout=subprocess.DEVNULL)
if DEV not in objects():
    sys.exit("tester not found in scan")

try:
    call(DEV, "org.bluez.Device1", "Connect")
    for _ in range(60):
        if objects()[DEV]["org.bluez.Device1"].get("ServicesResolved"):
            break
        time.sleep(0.5)
    objs = objects()
    print("services resolved:", objs[DEV]["org.bluez.Device1"].get("ServicesResolved"))
    for path in sorted(p for p in objs if p.startswith(DEV + "/")):
        for iface, props in objs[path].items():
            if not iface.startswith("org.bluez.Gatt"):
                continue
            kind = iface.split(".")[-1]
            flags = props.get("Flags", [])
            print(f"{kind} {path[len(DEV):]} {props.get('UUID')} {flags}")
            readable = "read" in flags or kind == "GattDescriptor1"
            if kind != "GattService1" and readable:
                try:
                    raw = bytes(call(path, iface, "ReadValue", GLib.Variant("(a{sv})", ({},)), 10000)[0])
                    print(f"    {len(raw)} bytes hex={raw.hex()} text={raw.decode('ascii', 'replace')!r}")
                except GLib.Error as err:
                    print("    read failed:", err.message)
finally:
    try:
        call(DEV, "org.bluez.Device1", "Disconnect")
    except GLib.Error as err:
        print("disconnect error:", err.message)
    time.sleep(2)
    dev = objects().get(DEV, {}).get("org.bluez.Device1", {})
    print("connected after:", dev.get("Connected"), "paired:", dev.get("Paired"))
