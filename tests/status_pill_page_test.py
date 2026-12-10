#!/usr/bin/env python3
"""The pill top right says the NODE's state (headless Chromium).

Covers: no node picked: "No node yet"; a node that isn't there: "Connecting
to node · m:ss", counting, not green; a node that connects: "Node connected",
green; switched off: "Node switched off"; a MeshCore node: "Node connected".
Before 2026-12-10 it said "Connected" for the page's own link while the node
was still connecting.

    python3 tests/status_pill_page_test.py
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from cdp_browser import Browser  # noqa: E402
import testkit  # noqa: E402

CHROME = os.environ.get("CHROME") or shutil.which("chromium") or shutil.which("google-chrome")
TMP = tempfile.mkdtemp(prefix="meshpill-")
fails = 0
PILL = "(document.querySelector('#conn b')?.textContent || '')"
CLS = "document.querySelector('#conn').className"


def check(name, got, want):
    global fails
    ok = got == want
    fails += not ok
    print(f"{'ok  ' if ok else 'FAIL'}  {name:58} got {got!r}" + ("" if ok else f" want {want!r}"))


def start(port, conf, env=None):
    path = os.path.join(TMP, f"c{port}.json")
    with open(path, "w") as f:
        json.dump(conf, f)
    p = subprocess.Popen([sys.executable, "mesh_station.py", "--config", path, "--listen", "127.0.0.1",
                          "--http-port", str(port), "--state-dir", os.path.join(TMP, f"s{port}")], cwd=ROOT,
                         env=dict(os.environ, **(env or {})), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(300):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            return p
        except OSError:
            time.sleep(0.1)
    raise SystemExit("server did not start")


def stop(p):
    p.terminate()
    p.wait(10)


if not CHROME:
    raise SystemExit("no chromium found (set CHROME=)")
MT = {"python": sys.executable, "bridge": "tests/fake_mesh_bridge.py", "log": ""}
MC = {"python": sys.executable, "bridge": "tests/fake_meshcore_bridge.py", "log": ""}
absent = os.path.join(TMP, "absent")
with open(absent, "w") as f:
    f.write("null")                       # the fake finds no node on /dev/null

b = Browser(CHROME, testkit.free_port())
try:
    port = testkit.free_port()
    p = start(port, {"mesh": MT})
    try:
        b.goto(f"http://127.0.0.1:{port}/")
        check("no node picked: No node yet", b.wait(f"{PILL} === 'No node yet' && {PILL}"), "No node yet")
    finally:
        stop(p)

    port = testkit.free_port()
    p = start(port, {"mesh": {**MT, "port": "/dev/null"}}, env={"FAKE_MESH_ABSENT": absent, "MESH_RESTART_S": "1"})
    try:
        b.goto(f"http://127.0.0.1:{port}/")
        first = b.wait(f"{PILL}.startsWith('Connecting to node · ') && {PILL}")
        check("a node not there yet: Connecting to node, with a time", bool(first), True)
        check("  not green", "pill-ok" in b.js(CLS), False)
        time.sleep(2.2)
        check("  the time counts", b.js(PILL) != first, True)
        with open(absent, "w") as f:
            f.write("")                   # the node is plugged in
        check("it connects: Node connected", b.wait(f"{PILL} === 'Node connected' && {PILL}", 20), "Node connected")
        check("  green", "pill-ok" in b.js(CLS), True)
        b.js("window.confirm = () => true")
        b.js("document.querySelector('#mesh-power').click()")
        check("switched off: Node switched off", b.wait(f"{PILL} === 'Node switched off' && {PILL}"), "Node switched off")
    finally:
        stop(p)

    port = testkit.free_port()
    p = start(port, {"meshcore": {**MC, "port": "/dev/null"}})
    try:
        b.goto(f"http://127.0.0.1:{port}/")
        check("a MeshCore node: Node connected", b.wait(f"{PILL} === 'Node connected' && {PILL}"), "Node connected")
    finally:
        stop(p)
finally:
    b.close()
    shutil.rmtree(TMP, ignore_errors=True)

print("\nPASS" if not fails else f"\n{fails} FAILED")
sys.exit(1 if fails else 0)
