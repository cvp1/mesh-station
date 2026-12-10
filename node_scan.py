#!/usr/bin/env python3
"""The node picker's scan: Meshtastic and MeshCore nodes in USB and Bluetooth reach.

    node_scan.py [--ble-seconds N]

One JSON object on stdout, as mesh_scan.py (Ranch Radio's, Meshtastic only)
prints, each row with a "kind":
    {"usb": [{"port", "device", "name", "maker", "kind": null}],
     "ble": [{"port", "name", "rssi", "kind": "meshtastic" | "meshcore"}],
     "errors": {"usb"|"ble": "why"}}
Bluetooth tells the two apart: a Meshtastic node advertises its own service,
a MeshCore companion its name, "MeshCore-<name>". USB can't: both are the
same chip on the cable, so a USB row's kind is null and the page asks.
Lists and listens only; nothing is opened, connected or sent.
"""
import argparse
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mesh_scan  # noqa: E402  (Ranch Radio's: its USB rows and name rules)

MESHCORE_PREFIX = "MeshCore-"


def classify(name, uuids):
    """"meshtastic", "meshcore" or None (not a node we drive)."""
    if mesh_scan.SERVICE in {str(u).lower() for u in uuids or ()}:
        return "meshtastic"
    if (name or "").startswith(MESHCORE_PREFIX):
        return "meshcore"
    return None


def ble_rows(found):
    """[(name, rssi, uuids)] as heard -> one row a node, strongest first."""
    best = {}
    for name, rssi, uuids in found:
        kind = classify(name, uuids)
        name = mesh_scan.text(name)
        if kind and name and (name not in best or (rssi or -999) > (best[name][0] or -999)):
            best[name] = (rssi, kind)
    rows = []
    for n, (r, kind) in sorted(best.items(), key=lambda x: (-(x[1][0] or -999), x[0])):
        rows.append({"port": f"ble:{n}" if mesh_scan.BLE_NAME.fullmatch(n) else None, "name": n, "rssi": r,
                     "kind": kind})
    return rows


async def scan_ble(seconds):
    try:
        from bleak import BleakScanner
    except ImportError:
        raise RuntimeError("bleak is not installed in this Python")
    found = await BleakScanner.discover(timeout=seconds, return_adv=True)
    return ble_rows((adv.local_name or dev.name, adv.rssi, adv.service_uuids) for dev, adv in found.values())


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--ble-seconds", type=float, default=8.0, help="how long to listen for Bluetooth advertisements")
    args = p.parse_args()
    out = {"usb": [], "ble": [], "errors": {}}
    try:
        out["usb"] = [{**r, "kind": None} for r in mesh_scan.scan_usb()]
    except Exception as e:
        out["errors"]["usb"] = mesh_scan.text(e) or type(e).__name__
    try:
        out["ble"] = asyncio.run(scan_ble(min(max(args.ble_seconds, 1.0), 30.0)))
    except Exception as e:                    # no adapter, Bluetooth off, no permission: said, never raised
        out["errors"]["ble"] = mesh_scan.text(e) or type(e).__name__
    sys.stdout.write(json.dumps(out) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
