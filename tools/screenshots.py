#!/usr/bin/env python3
"""The README's pictures, taken from --demo in headless Chrome (nothing real on them).

    CHROME=/path/to/chrome .venv/bin/python tools/screenshots.py [docs/images]

Writes hero.png (the page), picker.png (first run), phone.png, health.png,
map.png and meshcore.png.
"""
import base64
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

OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "docs", "images"))
CHROME = os.environ.get("CHROME") or shutil.which("chromium") or shutil.which("google-chrome")
TMP = tempfile.mkdtemp(prefix="meshshots-")
WEB, CDP = testkit.free_port(), testkit.free_port()
ENV = dict(os.environ, FAKE_MESH_BURST="1", MESH_HEALTH_EVERY_S="0.3", MESH_ACK_WAIT_S="2",
           MESH_SELF_NEIGHBORS_FIRST_S="3600", MESH_STATION_SCAN=os.path.join(ROOT, "tests", "fake_node_scan.py"))


def start(*args):
    p = subprocess.Popen([sys.executable, "mesh_station.py", "--listen", "127.0.0.1", "--http-port", str(WEB), *args],
                         cwd=ROOT, env=ENV, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(300):
        try:
            socket.create_connection(("127.0.0.1", WEB), timeout=0.2).close()
            return p
        except OSError:
            time.sleep(0.1)
    raise SystemExit("server did not start")


def stop(p):
    p.terminate()
    p.wait(10)


def shot(b, name, w, h, mobile=False):
    b.call("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=2 if mobile else 1, mobile=mobile)
    time.sleep(1.2)
    data = b.call("Page.captureScreenshot", format="png")["result"]["data"]
    with open(os.path.join(OUT, name), "wb") as f:
        f.write(base64.b64decode(data))
    print("wrote", name)


def click(b, sel):
    b.js(f"document.querySelector({json.dumps(sel)})?.click()")


os.makedirs(OUT, exist_ok=True)
b = Browser(CHROME, CDP)
try:
    p = start("--state-dir", os.path.join(TMP, "picker"))
    try:
        b.goto(f"http://127.0.0.1:{WEB}/")
        b.wait("!document.querySelector('#ms-setup').hidden")
        click(b, "#ms-scan")
        b.wait("document.querySelectorAll('#ms-found .ms-node').length > 0")
        shot(b, "picker.png", 1200, 760)
    finally:
        stop(p)

    p = start("--demo", "--name", "Mesh Station", "--state-dir", os.path.join(TMP, "demo"))
    try:
        url = f"http://127.0.0.1:{WEB}/"
        b.goto(url)
        b.wait("document.querySelector('#mesh-state')?.textContent === 'Connected'")
        time.sleep(2)
        # A conversation worth showing: a few messages of ours on LongFast.
        b.js("[...document.querySelectorAll('#mesh-tabs .chat-conv')].find((x) => x.querySelector('b')?.textContent === 'LongFast')?.click()")
        b.wait("document.querySelector('#mesh-chat-head')?.textContent.includes('LongFast')")
        for t in ("Anyone up on the ridge tonight?", "Heading out at 6, back by dark", "react to me"):
            b.js(f"(() => {{ const i = document.querySelector('#mesh-text'); i.value = {json.dumps(t)}; "
                 "i.dispatchEvent(new Event('input')); document.querySelector('#mesh-send').click(); })()")
            time.sleep(0.8)
        time.sleep(2.5)
        shot(b, "hero.png", 1440, 900)

        click(b, "#mesh-health-btn")
        b.wait("!document.querySelector('#mesh-health').hidden")
        time.sleep(1.5)
        shot(b, "health.png", 1440, 900)
        click(b, "#mesh-health-btn")

        click(b, "#mesh-map [data-big]")
        time.sleep(1.5)
        shot(b, "map.png", 1440, 900)
        click(b, "#mesh-map [data-big]")

        b.goto(url)
        b.wait("document.querySelector('#mesh-state')?.textContent === 'Connected'")
        shot(b, "phone.png", 390, 844, mobile=True)
    finally:
        stop(p)

    p = start("--demo", "--kind", "meshcore", "--name", "Mesh Station", "--state-dir", os.path.join(TMP, "mc"))
    try:
        b.goto(f"http://127.0.0.1:{WEB}/")
        b.wait("document.querySelector('#ms-addons .addon-meshcore .mc-name')?.textContent === 'TestNode'")
        time.sleep(2)
        shot(b, "meshcore.png", 1440, 900)
    finally:
        stop(p)
finally:
    b.close()
    shutil.rmtree(TMP, ignore_errors=True)
