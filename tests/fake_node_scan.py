#!/usr/bin/env python3
"""A stand-in for node_scan.py: one JSON object, no USB or Bluetooth.

A Meshtastic node and a MeshCore companion on Bluetooth (with a kind each),
one USB board (no kind: the page asks), and a Bluetooth name the port can't
take. $FAKE_NODE_SCAN="<script>" answers with names that must not run on the page.
"""
import json
import os
import sys

ANSWER = {"usb": [{"port": "usb:1A2B3C4D5E6F7A8B", "device": "/dev/cu.usbmodem1101", "name": "HT-n5262",
                   "maker": "Heltec", "kind": None}],
          "ble": [{"port": "ble:NODEA_fd78", "name": "NODEA_fd78", "rssi": -41, "kind": "meshtastic"},
                  {"port": "ble:MeshCore-Ridge", "name": "MeshCore-Ridge", "rssi": -60, "kind": "meshcore"},
                  {"port": None, "name": "odd name!", "rssi": -90, "kind": "meshtastic"}],
          "errors": {}}
if os.environ.get("FAKE_NODE_SCAN") == "<script>":
    ANSWER["ble"][0]["name"] = "<img src=x onerror=alert(1)>"
    ANSWER["usb"][0]["name"] = "<script>alert(1)</script>"
sys.stdout.write(json.dumps(ANSWER) + "\n")
