# SPDX-License-Identifier: GPL-3.0-only
"""Talk to the tester over Bluetooth LE through BlueZ (system python3 with gi).

The only write made is switching notifications on. Nothing is paired.
"""
import json
import signal
import subprocess
import time

from . import decode

DEVICE_NAME = "BLE caberQU"
RESULT_CHAR = "c71d20bd-166f-40bd-ae2c-23987630dccb"
DEVICE = "org.bluez.Device1"
CHAR = "org.bluez.GattCharacteristic1"
STABLE_READINGS = 3


class TesterError(Exception):
    pass


class Settler:
    """Report each insertion once, after the same cable has been seen several times."""

    def __init__(self, needed=STABLE_READINGS):
        self.needed = needed
        self.last = None
        self.count = 0
        self.reported = False

    def feed(self, record):
        cable = decode.decode(record)
        if cable is None:
            self.last, self.count, self.reported = None, 0, False
            return None
        if self.last is not None and decode.same_cable(cable, self.last):
            self.count += 1
        else:
            self.count, self.reported = 1, False
        self.last = cable
        if self.count >= self.needed and not self.reported:
            self.reported = True
            return cable
        return None


def replay(path):
    """Yield cables from a saved capture file (one JSON packet per line)."""
    settler = Settler()
    with open(path) as handle:
        for line in handle:
            packet = json.loads(line)
            if packet["char"] != RESULT_CHAR[:8]:
                continue
            cable = settler.feed(bytes.fromhex(packet["hex"]).decode("ascii"))
            if cable:
                yield cable


def live(timeout, on_ready=None):
    """Yield each newly inserted cable until `timeout` seconds pass without one."""
    from gi.repository import Gio, GLib

    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)

    def call(path, iface, method, wait=30000):
        return bus.call_sync("org.bluez", path, iface, method, None, None,
                             Gio.DBusCallFlags.NONE, wait, None).unpack()

    def objects():
        return call("/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")[0]

    def find_device():
        for path, ifaces in objects().items():
            if ifaces.get(DEVICE, {}).get("Name") == DEVICE_NAME:
                return path
        return None

    device = find_device()
    if not device:
        subprocess.run(["bluetoothctl", "--timeout", "15", "scan", "le"],
                       stdout=subprocess.DEVNULL, check=False)
        device = find_device()
    if not device:
        raise TesterError("tester not found: power it, enable its Bluetooth, close the phone app")

    queue = []
    context = GLib.MainContext.default()
    characteristic = None

    def changed(_bus, _sender, path, _iface, _signal, params):
        _name, props, _ = params.unpack()
        if path == characteristic and "Value" in props:
            queue.append(bytes(props["Value"]).decode("ascii", "replace"))

    # A flag, not KeyboardInterrupt: an exception raised inside a GLib callback is
    # swallowed, and leaving the loop normally lets the disconnect below run.
    stop = []
    handlers = {number: signal.signal(number, lambda *_: stop.append(True))
                for number in (signal.SIGINT, signal.SIGTERM)}
    subscription = bus.signal_subscribe(
        "org.bluez", "org.freedesktop.DBus.Properties", "PropertiesChanged",
        None, None, Gio.DBusSignalFlags.NONE, changed)
    try:
        try:
            call(device, DEVICE, "Connect")
        except GLib.Error as err:
            # A cached device that has gone away fails here.
            raise TesterError(f"could not connect: {err.message}") from err
        for _ in range(60):
            if objects()[device][DEVICE].get("ServicesResolved"):
                break
            time.sleep(0.5)
        for path, ifaces in objects().items():
            if path.startswith(device + "/") and ifaces.get(CHAR, {}).get("UUID") == RESULT_CHAR:
                characteristic = path
        if not characteristic:
            raise TesterError("the tester does not offer the expected result channel")
        call(characteristic, CHAR, "StartNotify")
        if on_ready:
            on_ready()
        settler = Settler()
        deadline = time.monotonic() + timeout
        heard = time.monotonic()
        # A one-second tick keeps the blocking iteration from waiting forever.
        tick = GLib.timeout_add_seconds(1, lambda: True)
        try:
            while not stop and time.monotonic() < deadline:
                context.iteration(True)
                while queue and not stop:
                    heard = time.monotonic()
                    try:
                        cable = settler.feed(queue.pop(0))
                    except ValueError as err:
                        raise TesterError(f"unexpected data from the tester: {err}") from err
                    if cable:
                        yield cable
                        deadline = time.monotonic() + timeout
                if time.monotonic() - heard > 10:
                    raise TesterError("the tester stopped sending data")
        finally:
            GLib.source_remove(tick)
    finally:
        bus.signal_unsubscribe(subscription)
        for path, iface, method in ((characteristic, CHAR, "StopNotify"), (device, DEVICE, "Disconnect")):
            if path:
                try:
                    call(path, iface, method, 5000)
                except GLib.Error:
                    pass
        for number, handler in handlers.items():
            signal.signal(number, handler)
