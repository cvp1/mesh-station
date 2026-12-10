#!/usr/bin/env python3
"""The node picker (headless Chromium): first run, a restart, Change node.

Covers: no node named: the picker, not the Mesh panel, and /healthz says so;
Look for nodes lists what the scan found (Bluetooth with a usable name and
its firmware, then USB, which asks Meshtastic or MeshCore) with names escaped;
Use this on a MeshCore companion opens the MeshCore panel on that node; a
restart comes back on the same node, and kind, without asking; Change node
asks, then returns to the picker; a USB board picked as Meshtastic opens the
Mesh panel; a typed entry that is not a node is refused and said; a typed one
that is, is used, as the kind chosen beside it.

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
    json.dump({"mesh": {"python": sys.executable, "bridge": "tests/fake_mesh_bridge.py", "log": ""},
               "meshcore": {"python": sys.executable, "bridge": "tests/fake_meshcore_bridge.py", "log": ""}}, f)
fails = 0


def check(name, got, want):
    global fails
    ok = got == want
    fails += not ok
    print(f"{'ok  ' if ok else 'FAIL'}  {name:62} got {got!r}" + ("" if ok else f" want {want!r}"))


def start(env=None):
    p = subprocess.Popen([sys.executable, "mesh_station.py", "--config", CONF, "--listen", "127.0.0.1",
                          "--http-port", str(WEB), "--state-dir", STATE], cwd=ROOT,
                         env=dict(os.environ, MESH_STATION_SCAN=os.path.join(ROOT, "tests", "fake_node_scan.py"),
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
    server = start(env={"FAKE_NODE_SCAN": "<script>"})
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
        check("Look for nodes: the scan's rows", bool(b.wait(f"{ROWS}.length === 3")), True)
        check("  Bluetooth with its firmware, then USB; a name the port can't take is left out",
              b.js(f"{ROWS}.map((r) => r.querySelector('.ms-kind').innerHTML.replace('<br>', ' ') + ' ' + r.querySelector('b').textContent)"),
              ["Bluetooth Meshtastic NODEA_fd78", "Bluetooth MeshCore MeshCore-Ridge", "USB HT-n5262"])
        check("  USB asks which firmware", b.js(f"[...{ROWS}[2].querySelectorAll('[data-use]')].map((x) => x.textContent)"),
              ["Meshtastic", "MeshCore"])
        check("  says how many", b.js(f"({TEXT})('#ms-scan-note')"), "3 found")
        if SHOT:
            b.screenshot(SHOT)
        b.js(f"{ROWS}[1].querySelector('[data-use]').click()")
        MC = "document.querySelector('#ms-addons .addon-meshcore')"
        check("Use this on a MeshCore companion: the MeshCore panel, on that node",
              b.wait(f"{MC}?.querySelector('.mc-name')?.textContent === 'TestNode' && 'yes'"), "yes")
        check("  in view, the Mesh panel and the picker not", (b.js(f"({VISIBLE})('#ms-addons')"), b.js(f"({VISIBLE})('#mesh')"),
                                                           b.js(f"({VISIBLE})('#ms-setup')")), (True, False, False))
        check("  Change node is offered", b.js(f"({VISIBLE})('#ms-change')"), True)
        check("  kept for next time, with its kind", json.load(open(os.path.join(STATE, "node.json"))),
              {"port": "ble:MeshCore-Ridge", "name": "MeshCore-Ridge", "kind": "meshcore"})
        h = health()
        check("  /healthz ok, a MeshCore node", (h["ok"], h["kind"], h["nodes"][0]["connected"]), (True, "meshcore", True))
    finally:
        stop(server)

    server = start()
    try:
        b.goto(URL)
        check("a restart: the same MeshCore node, no picker",
              b.wait("document.querySelector('#ms-addons .addon-meshcore .mc-name')?.textContent === 'TestNode' && 'yes'"), "yes")
        b.js("window.confirm = () => true")
        b.js("document.querySelector('#ms-change').click()")
        check("Change node: back to the picker", bool(b.wait(f"({VISIBLE})('#ms-setup')")), True)
        check("  the MeshCore panel hidden", b.js(f"({VISIBLE})('#ms-addons')"), False)
        b.js("document.querySelector('#ms-scan').click()")
        b.wait(f"{ROWS}.length === 3")
        b.js(f"{ROWS}[2].querySelector('[data-kind=meshtastic]').click()")
        check("a USB board picked as Meshtastic: the Mesh panel", b.wait(f"({TEXT})('#mesh-state') === 'Connected' && 'Connected'"),
              "Connected")
        check("  kept as Meshtastic", json.load(open(os.path.join(STATE, "node.json")))["kind"], "meshtastic")
    finally:
        stop(server)

    server = start()
    try:
        b.goto(URL)
        check("a restart: the same Meshtastic node, no picker", b.wait(f"({TEXT})('#mesh-state') === 'Connected' && 'Connected'"),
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
        b.js("document.querySelector('#ms-kind').value = 'meshcore'")
        b.js("document.querySelector('#ms-port').value = 'tcp:192.168.1.50:5000'")
        b.js("document.querySelector('#ms-manual-form').requestSubmit()")
        check("a typed one that is: used, as the kind beside it",
              b.wait("document.querySelector('#ms-addons .addon-meshcore .mc-name')?.textContent === 'TestNode' && 'yes'"), "yes")
    finally:
        stop(server)
finally:
    b.close()
    shutil.rmtree(TMP, ignore_errors=True)

print("\nPASS" if not fails else f"\n{fails} FAILED")
sys.exit(1 if fails else 0)
