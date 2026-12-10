#!/usr/bin/env python3
"""mesh_station.py, the host (the engine has its own tests, vendored from Ranch Radio).

Covers: /healthz ok with a node, degraded with the node away; the page's
hello; an unknown command; readonly-lan (a page without the token watches and
may pick a node, but cannot send; the token's Bearer can; a token file others
can read stops the start, fail closed); a WebSocket from another site refused;
--demo's files kept in the state dir, never Ranch Radio's.

    python3 tests/station_test.py
"""
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

import aiohttp

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import testkit  # noqa: E402

TMP = tempfile.mkdtemp(prefix="meshstation-")
CMD_LOG = os.path.join(TMP, "commands.jsonl")
fails = 0


def check(name, got, want):
    global fails
    ok = got == want
    fails += not ok
    print(f"{'ok  ' if ok else 'FAIL'}  {name:62} got {got!r}" + ("" if ok else f" want {want!r}"))


def start(port, *extra, env=None, conf=None):
    path = os.path.join(TMP, f"conf-{port}.json")
    with open(path, "w") as f:
        json.dump(conf or {"mesh": {"port": "/dev/null", "python": sys.executable,
                                    "bridge": "tests/fake_mesh_bridge.py", "log": ""}}, f)
    p = subprocess.Popen([sys.executable, "mesh_station.py", "--config", path, "--listen", "127.0.0.1",
                          "--http-port", str(port), "--state-dir", os.path.join(TMP, f"state-{port}"), *extra],
                         cwd=ROOT, env=dict(os.environ, FAKE_MESH_LOG=CMD_LOG, **(env or {})),
                         stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    _wait(port, p)
    return p


def _wait(port, p):
    import socket
    for _ in range(300):
        if p.poll() is not None:
            raise SystemExit(f"server exited: {p.stderr.read()}")
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            return
        except OSError:
            time.sleep(0.1)
    raise SystemExit("server did not start")


def stop(p):
    p.terminate()
    try:
        p.wait(10)
    except subprocess.TimeoutExpired:
        p.kill()


def commands():
    try:
        with open(CMD_LOG) as f:
            return [json.loads(x) for x in f if x.strip()]
    except OSError:
        return []


async def sent(text, timeout=10):
    """Whether the node (the fake's command log) got a send of text."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if any(c.get("text") == text for c in commands()):
            return True
        await asyncio.sleep(0.1)
    return False


async def connected(port, timeout=30):
    """Wait until the node is connected (/healthz), so a send is not refused for being early."""
    end = time.monotonic() + timeout
    async with aiohttp.ClientSession() as s:
        while time.monotonic() < end:
            async with s.get(f"http://127.0.0.1:{port}/healthz") as r:
                h = await r.json()
            if h["nodes"] and h["nodes"][0]["connected"]:
                return True
            await asyncio.sleep(0.2)
    return False


async def ws_session(port, headers=None):
    s = aiohttp.ClientSession()
    h = {"Origin": f"http://127.0.0.1:{port}", **(headers or {})}
    ws = await s.ws_connect(f"http://127.0.0.1:{port}/ws", headers=h)
    return s, ws


async def until(ws, pred, timeout=10):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            m = await ws.receive_json(timeout=end - time.monotonic())
        except (asyncio.TimeoutError, TypeError):
            return None
        if pred(m):
            return m
    return None


async def main():
    # --- open mode: health, hello, a send, an unknown command, cross-site
    port = testkit.free_port()
    p = start(port)
    try:
        async with aiohttp.ClientSession() as s:
            h = None
            for _ in range(50):
                async with s.get(f"http://127.0.0.1:{port}/healthz") as r:
                    h = await r.json()
                if h["nodes"] and h["nodes"][0]["connected"]:
                    break
                await asyncio.sleep(0.2)
            check("healthz: ok with the node connected", (h["ok"], h["role"], h["nodes"][0]["connected"]),
                  (True, "mesh-station", True))
            async with s.ws_connect(f"http://127.0.0.1:{port}/ws", headers={"Origin": "http://evil.example"}) as _:
                pass
    except aiohttp.WSServerHandshakeError as e:
        check("a WebSocket from another site is refused", e.status, 403)
    else:
        check("a WebSocket from another site is refused", "accepted", 403)
    try:
        s, ws = await ws_session(port)
        hello = await ws.receive_json(timeout=10)
        check("hello: config and the node's snapshot", (hello["t"], hello["config"]["mesh"], "messages" in hello["mesh"]),
              ("hello", True, True))
        await ws.send_json({"t": "mesh_send", "text": "hello from the station test", "ch": 0})
        await until(ws, lambda m: m.get("t") == "mesh" and (m.get("msg") or {}).get("text") == "hello from the station test")
        check("mesh_send reaches the node", await sent("hello from the station test"), True)
        await ws.send_json({"t": "rig_tune", "hz": 14074000})
        n = await until(ws, lambda m: m.get("t") == "notice")
        check("an unknown command: a notice, nothing sent", (n or {}).get("msg", "").startswith("Unknown command"), True)
        await s.close()
    finally:
        stop(p)

    # --- the node away: degraded
    port = testkit.free_port()
    absent = os.path.join(TMP, "absent")
    with open(absent, "w") as f:
        f.write("null")                                    # the fake's port file name for /dev/null
    p = start(port, env={"FAKE_MESH_ABSENT": absent, "MESH_DOWN_GRACE_S": "1", "MESH_RESTART_S": "0.5"})
    try:
        await asyncio.sleep(2.5)
        async with aiohttp.ClientSession() as s, s.get(f"http://127.0.0.1:{port}/healthz") as r:
            h = await r.json()
        check("healthz: degraded with the node away", (h["ok"], bool(h["degraded"]) and "not connected" in h["degraded"][0]),
              (False, True))
    finally:
        stop(p)

    # --- readonly-lan
    tok = os.path.join(TMP, "token")
    with open(tok, "w") as f:
        f.write("a-test-token-0123456789")
    port = testkit.free_port()
    path = os.path.join(TMP, "bad.json")
    with open(path, "w") as f:
        json.dump({"mesh": {"port": "/dev/null", "python": sys.executable, "bridge": "tests/fake_mesh_bridge.py", "log": ""}}, f)
    if os.name == "nt":
        # No Unix modes on Windows: a token file outside the user's own profile is refused instead.
        bad = os.path.join(os.environ.get("SystemDrive", "C:") + "\\", f"meshstation-token-{port}")
        with open(bad, "w") as f:
            f.write("a-test-token-0123456789")
        want_word = "must be under"
    else:
        bad = tok
        os.chmod(tok, 0o644)
        want_word = "chmod 600"
    r = subprocess.run([sys.executable, "mesh_station.py", "--config", path, "--http-port", str(port), "--auth", "readonly-lan",
                        "--token-file", bad, "--state-dir", TMP], cwd=ROOT, capture_output=True, text=True, timeout=60)
    check("readonly-lan with a token file others can read: no start", (r.returncode != 0, want_word in r.stderr), (True, True))
    if os.name == "nt":
        os.remove(bad)
    else:
        os.chmod(tok, 0o600)
    p = start(port, "--auth", "readonly-lan", "--token-file", tok)
    try:
        await connected(port)
        before = len(commands())
        s, ws = await ws_session(port)
        hello = await ws.receive_json(timeout=10)
        check("read-only page: the hello says so", hello["role"], "readonly")
        await ws.send_json({"t": "mesh_send", "text": "should not go", "ch": 0})
        n = await until(ws, lambda m: m.get("t") == "notice")
        check("  a send is refused", (n or {}).get("msg"), "Read-only: unlock to operate.")
        await ws.send_json({"t": "mesh_select"})
        sel = await until(ws, lambda m: m.get("t") == "mesh" and "select" in m)
        check("  picking a node's view is allowed", sel is not None, True)
        await ws.send_json({"t": "setup_change"})
        n = await until(ws, lambda m: m.get("t") == "notice")
        check("  changing the node is refused", (n or {}).get("msg"), "Read-only: unlock to operate.")
        await ws.send_json({"t": "addon", "addon": "mesh", "do": "power", "on": False})
        n = await until(ws, lambda m: m.get("t") == "notice")
        check("  switching the node off is refused", (n or {}).get("msg"), "Read-only: unlock to operate.")
        await s.close()
        s, ws = await ws_session(port, {"Authorization": "Bearer a-test-token-0123456789"})
        hello = await ws.receive_json(timeout=10)
        check("the token's Bearer: operator", hello["role"], "operator")
        await ws.send_json({"t": "mesh_send", "text": "operator send", "ch": 0})
        await until(ws, lambda m: m.get("t") == "mesh" and (m.get("msg") or {}).get("text") == "operator send")
        got = await sent("operator send")
        texts = [c.get("text") for c in commands()[before:]]
        check("  its send reaches the node, the read-only one's never did", (got, "should not go" in texts), (True, False))
        await s.close()
    finally:
        stop(p)

    # --- --demo keeps its files in the state dir
    port = testkit.free_port()
    state = os.path.join(TMP, "demo-state")
    p = subprocess.Popen([sys.executable, "mesh_station.py", "--demo", "--listen", "127.0.0.1", "--http-port", str(port),
                          "--state-dir", state], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    try:
        _wait(port, p)
        await connected(port)
        s, ws = await ws_session(port)
        await ws.receive_json(timeout=10)
        await ws.send_json({"t": "mesh_send", "text": "demo", "ch": 0})
        await until(ws, lambda m: m.get("t") == "mesh" and (m.get("msg") or {}).get("text") == "demo")
        await s.close()
        check("--demo: history under the state dir", os.path.exists(os.path.join(state, "demo", "mesh.jsonl")), True)
    finally:
        stop(p)


try:
    asyncio.run(main())
finally:
    shutil.rmtree(TMP, ignore_errors=True)
print("\nPASS" if not fails else f"\n{fails} FAILED")
sys.exit(1 if fails else 0)
