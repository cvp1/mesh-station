#!/usr/bin/env python3
"""node_scan.py's sorting of what Bluetooth hears (no radio, no bleak).

A Meshtastic node by its service, a MeshCore companion by its name, anything
else left out; one row a name, strongest first; a name the port can't take
has no port.

    python3 tests/node_scan_test.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import node_scan  # noqa: E402

fails = 0


def check(name, got, want):
    global fails
    ok = got == want
    fails += not ok
    print(f"{'ok  ' if ok else 'FAIL'}  {name:58} got {got!r}" + ("" if ok else f" want {want!r}"))


MT = node_scan.mesh_scan.SERVICE
NUS = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
check("Meshtastic: by its service", node_scan.classify("NODEA_fd78", [MT.upper()]), "meshtastic")
check("MeshCore: by its name", node_scan.classify("MeshCore-Ridge", [NUS]), "meshcore")
check("a UART that is not MeshCore (an RNode, say): not ours", node_scan.classify("RNode 3B87", [NUS]), None)
check("a phone: not ours", node_scan.classify("Pixel 9", []), None)
rows = node_scan.ble_rows([("MeshCore-Ridge", -80, [NUS]), ("NODEA_fd78", -41, [MT]), ("MeshCore-Ridge", -60, [NUS]),
                           ("Pixel 9", -30, []), ("odd name!", -50, [MT])])
check("one row a node, strongest first, phones left out",
      [(r["name"], r["rssi"], r["kind"]) for r in rows],
      [("NODEA_fd78", -41, "meshtastic"), ("odd name!", -50, "meshtastic"), ("MeshCore-Ridge", -60, "meshcore")])
check("  the ports", [r["port"] for r in rows], ["ble:NODEA_fd78", None, "ble:MeshCore-Ridge"])

print("\nPASS" if not fails else f"\n{fails} FAILED")
sys.exit(1 if fails else 0)
