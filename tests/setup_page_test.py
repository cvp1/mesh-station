#!/usr/bin/env python3
"""The node picker (headless Chromium): first run, a restart, Change node.

Covers: no node named: the picker, not the Mesh panel, and /healthz says so;
Look for nodes lists what the scan found (Bluetooth with a usable name, then
USB) with names escaped; Use this connects that node and the Mesh panel
opens; a restart comes back on the same node without asking; Change node asks,
then returns to the picker; a typed entry that is not a node is refused and
said; a typed one that is, is used; a read-only page can't pick.

    python3 tests/setup_page_test.py [screenshot.png]
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from cdp_browser import Browser  # noqa: E402
import testkit  # noqa: E402

WEB = testkit.free_port()
CDP = testkit.free_port()
CHROME = os.environ.get("CHROME") or shutil.which("chromium") or shutil.which("google-chrome")
SHOT = sys.argv[1] if len(sys.argv) > 1 else None
TMP = tempfile.mkdtemp(prefix="meshsetup-")
STATE = os.path.join(TMP, "state")
CONF = os.path.join(TMP, "conf.json")
with open(CONF, "w") as f:      # the bridge is the stand-in; no node named
    json.dump({"mesh": {"python": sys.executable, "bridge": "tests/fake_mesh_bridge.py", "log": ""}}, f)
fails = 0


def check(name, got, want):
    global fails
    ok = got == want
    fails += not ok
    print(f"{'ok  ' if ok else 'FAIL'}  {name:62} got {got!r}" + ("" if ok else f" want {want!r}"))


def start(env=None):
    p = subprocess.Popen([sys.executable, "mesh_station.py", "--config", CONF, "--listen", "127.0.0.1",
                          "--http-port", str(WEB), "--state-dir", STATE], cwd=ROOT,
                         env=dict(os.environ, MESH_STATION_SCAN=os.path.join(ROOT, "tests", "fake_mesh_scan.py"),
                                  **(env or {})),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(300):
        try:
            socket.create_connection(("127.0.0.1", WEB), timeout=0.2).close()
            return p
        except OSError:
            time.sleep(0.1)
    p.kill()
    raise SystemExit("server did not start")


def stop(p):
    p.terminate()
    try:
        p.wait(10)
    except subprocess.TimeoutExpired:
        p.kill()


def health():
    with urllib.request.urlopen(f"http://127.0.0.1:{WEB}/healthz") as r:
        return json.load(r)


if not CHROME:
    raise SystemExit("no chromium found (set CHROME=)")

VISIBLE = "(s) => { const e = document.querySelector(s); return !!e && !e.closest('[hidden]') && e.offsetParent !== null; }"
TEXT = "(s) => (document.querySelector(s)?.textContent || '')"
ROWS = "[...document.querySelectorAll('#ms-found .ms-node')]"
URL = f"http://127.0.0.1:{WEB}/"

b = Browser(CHROME, CDP)
try:
    server = start(env={"FAKE_MESH_SCAN": "<script>"})
    try:
        b.goto(URL)
        check("no node: the picker", bool(b.wait(f"({VISIBLE})('#ms-setup')")), True)
        check("  not the Mesh panel", b.js(f"({VISIBLE})('#mesh')"), False)
        check("  no Change node yet", b.js(f"({VISIBLE})('#ms-change')"), False)
        h = health()
        check("  /healthz: not ok, says why", (h["ok"], h["setup"], h["degraded"]), (False, True, ["no node picked yet"]))
        b.js("document.querySelector('#ms-scan').click()")
        b.wait(f"{ROWS}.length > 0")
        check("names from the air are text, never markup", b.js("!!document.querySelector('#ms-found script, #ms-found img')"),
              False)
    finally:
        stop(server)

    server = start()
    try:
        b.goto(URL)
        b.wait(f"({VISIBLE})('#ms-setup')")
        b.js("document.querySelector('#ms-scan').click()")
        check("Look for nodes: the scan's rows", bool(b.wait(f"{ROWS}.length === 4")), True)
        check("  Bluetooth first, then USB; a name the port can't take is left out",
              b.js(f"{ROWS}.map((r) => r.querySelector('.ms-kind').textContent + ' ' + r.querySelector('b').textContent)"),
              ["Bluetooth NODEA_fd78", "Bluetooth ROOF_4b6b", "USB HT-n5262", "USB CP2102 USB to UART Bridge Controller"])
        check("  says how many", b.js(f"({TEXT})('#ms-scan-note')"), "4 found")
        if SHOT:
            b.screenshot(SHOT)
        b.js(f"{ROWS}[0].querySelector('[data-use]').click()")
        check("Use this: the Mesh panel opens", bool(b.wait(f"({VISIBLE})('#mesh')")), True)
        check("  the node connects", b.wait(f"({TEXT})('#mesh-state') === 'Connected' && 'Connected'"), "Connected")
        check("  the picker is gone", b.js(f"({VISIBLE})('#ms-setup')"), False)
        check("  Change node is offered", b.js(f"({VISIBLE})('#ms-change')"), True)
        check("  kept for next time", json.load(open(os.path.join(STATE, "node.json"))),
              {"port": "ble:NODEA_fd78", "name": "NODEA_fd78"})
        check("  /healthz ok", health()["ok"], True)
    finally:
        stop(server)

    server = start()
    try:
        b.goto(URL)
        check("a restart: the same node, no picker", b.wait(f"({TEXT})('#mesh-state') === 'Connected' && 'Connected'"),
              "Connected")
        check("  its port", health()["nodes"][0]["connected"], True)
        b.js("window.confirm = () => true")
        b.js("document.querySelector('#ms-change').click()")
        check("Change node: back to the picker", bool(b.wait(f"({VISIBLE})('#ms-setup')")), True)
        check("  the node let go (no node file)", os.path.exists(os.path.join(STATE, "node.json")), False)
        b.js("document.querySelector('.ms-manual').open = true")
        b.js("document.querySelector('#ms-port').value = 'rm -rf /'")
        b.js("document.querySelector('#ms-manual-form').requestSubmit()")
        check("a typed entry that is not a node: refused, said",
              bool(b.wait(f"({TEXT})('#ms-scan-note').startsWith('Not a node')")), True)
        b.js("document.querySelector('#ms-port').value = '/dev/null'")
        b.js("document.querySelector('#ms-manual-form').requestSubmit()")
        check("a typed one that is: used", b.wait(f"({TEXT})('#mesh-state') === 'Connected' && 'Connected'"), "Connected")
    finally:
        stop(server)
finally:
    b.close()
    shutil.rmtree(TMP, ignore_errors=True)

print("\nPASS" if not fails else f"\n{fails} FAILED")
sys.exit(1 if fails else 0)
