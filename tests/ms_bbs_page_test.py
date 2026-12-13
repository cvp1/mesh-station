#!/usr/bin/env python3
"""The BBS settings form on the page (static/bbs-settings.js), over the demo node.

Covers: the BBS button shows for a Meshtastic node; the form opens saying
there is no BBS yet; Save and start brings up the BBS panel (Ranch Radio's
static/addons/bbs.js) on the shared node, connected, mail sealed; with a
post-office name the hub section shows, not joined; Remove the BBS hides
its panel, and the Mesh panel stays.

    CHROME=/path/to/chrome python3 tests/ms_bbs_page_test.py
"""
import os
import shutil
import socket
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from cdp_browser import Browser  # noqa: E402
import testkit  # noqa: E402

CHROME = os.environ.get("CHROME") or shutil.which("chromium") or shutil.which("google-chrome")
TMP = tempfile.mkdtemp(prefix="msbbs-")
fails = 0


def check(name, got, want):
    global fails
    ok = got == want
    fails += not ok
    print(f"{'ok  ' if ok else 'FAIL'}  {name:58} got {got!r}" + ("" if ok else f" want {want!r}"))


if not CHROME:
    print("FAIL  no Chrome or Chromium (set CHROME=)")
    sys.exit(1)

port = testkit.free_port()
srv = subprocess.Popen([sys.executable, "mesh_station.py", "--demo", "--listen", "127.0.0.1", "--http-port", str(port),
                        "--state-dir", os.path.join(TMP, "state")], cwd=ROOT,
                       stdout=open(os.path.join(TMP, "server.log"), "w"), stderr=subprocess.STDOUT)
b = None
try:
    def up():
        try:
            socket.create_connection(("127.0.0.1", port), 0.5).close()
            return True
        except OSError:
            return False
    testkit.wait_for(up, 30)
    b = Browser(CHROME, testkit.free_port())
    b.goto(f"http://127.0.0.1:{port}/")
    q = "document.querySelector"
    check("the BBS button shows for a Meshtastic node", bool(b.wait(f"!{q}('#ms-bbs-btn').hidden", 30)), True)
    b.js(f"{q}('#ms-bbs-btn').click()")
    check("the form opens: no BBS yet",
          bool(b.wait(f"!{q}('#ms-bbs').hidden && {q}('#ms-bbs-note').textContent.includes('No BBS')", 15)), True)
    b.js(f"{q}('#ms-bbs-name').value = 'Ridge BBS'; {q}('#ms-bbs-po').value = 'ridge'; {q}('#ms-bbs-save').click()")
    check("saved: the BBS panel shows",
          bool(b.wait(f"!!{q}('#ms-addons [data-addon=bbs]') && !{q}('#ms-addons').hidden", 20)), True)
    check("... on the shared node, connected, mail sealed",
          bool(b.wait(f"(({q}('#ms-addons .bbs .stat') || {{}}).textContent || '').match(/connected .*mail sealed/)", 20)),
          True)
    check("... the hub section, not joined",
          bool(b.wait(f"!{q}('#ms-bbs-hub').hidden && {q}('#ms-bbs-hub-state').textContent.startsWith('Not joined')", 10)),
          True)
    b.js(f"window.confirm = () => true; {q}('#ms-bbs-remove').click()")
    check("removed: its panel hidden", bool(b.wait(f"{q}('#ms-addons [data-addon=bbs]').hidden", 20)), True)
    check("... the Mesh panel stays", b.js(f"!{q}('#mesh').hidden"), True)
finally:
    if b is not None:
        b.close()
    srv.terminate()
    try:
        srv.wait(5)
    except subprocess.TimeoutExpired:
        srv.kill()
    if fails:
        print(open(os.path.join(TMP, "server.log")).read()[-3000:])

print(f"\n{'all passed' if not fails else f'{fails} FAILED'}")
sys.exit(1 if fails else 0)
