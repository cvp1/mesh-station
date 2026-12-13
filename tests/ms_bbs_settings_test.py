#!/usr/bin/env python3
"""The BBS on Mesh Station: the page's settings form (ms_bbs.py) and the
host that runs it on this station's own node (mesh_station.py), any OS.

Covers:
  - the form's values checked: name, about (one mesh message), sysops (ids,
    with or without "!", deduped; junk refused), post-office name; nothing
    else (no Winlink) gets into the add-on's block
  - the block: the shared node ("node": "mesh"), its mailbox and key in the
    state dir, a dial-only post office routed through its hub
  - joining a hub with a Ranch Radio invite code: the pair's key written in
    the state dir, a reply code whose tag the hub can check (HMAC, no key in
    it); a reply code, a damaged code, a second hub, and a key file that
    holds another key are refused; leaving keeps the key aside
  - the host, over the demo node: bbs_save starts the BBS on the Mesh node
    without restarting the Mesh engine; the page's hello lists its panel;
    saving again rebuilds only the BBS; bbs_remove takes it off (settings
    kept aside); a read-only page can't save; a config-file "bbs" block is
    used and the page can't change it
  - the token-file check (Windows) treats another drive as outside the
    profile instead of raising

    python3 tests/ms_bbs_settings_test.py
"""
import asyncio
import base64
import hashlib
import hmac
import json
import os
import sys
import tempfile
import time
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
import mesh_station as ms  # noqa: E402
import ms_bbs  # noqa: E402

fails = 0


def check(name, got, want):
    global fails
    ok = got == want
    fails += not ok
    print(f"{'ok  ' if ok else 'FAIL'}  {name}" + ("" if ok else f"\n      got:  {got!r}\n      want: {want!r}"))


def refused(fn):
    try:
        fn()
        return None
    except ms_bbs.BbsError as e:
        return str(e)


# --- the form
s = ms_bbs.checked({"name": "  Ridge   BBS ", "info": "Mail for the ridge", "sysops": "0000BEEF, !0000cafe !0000beef",
                    "po_name": "ridge", "winlink": {"call": "N0CALL"}})
check("checked: name, about, sysops (ids, deduped), post office; nothing else",
      s, {"name": "Ridge BBS", "info": "Mail for the ridge", "sysops": ["!0000beef", "!0000cafe"],
          "post_office": {"name": "ridge"}})
for what, values, says in [("a sysop that isn't an id", {"sysops": "bob"}, "Sysops"),
                           ("about over one message", {"info": "x" * 201}, "About"),
                           ("a post-office name with a space", {"po_name": "my ridge"}, "Post office"),
                           ("a long name", {"name": "x" * 41}, "Name")]:
    check(f"checked refuses {what}", (refused(lambda: ms_bbs.checked(values)) or "").startswith(says), True)

state = tempfile.mkdtemp()
b = ms_bbs.block(s, state)
check("block: the shared node, files in the state dir",
      (b["node"], b["db"], b["key"]), ("mesh", os.path.join(state, "bbs.sqlite"), os.path.join(state, "bbs-mail.key")))
check("block: a post office with no hub yet: no peers, no listener", b["post_office"], {"name": "ridge", "peers": []})
check("block: no Winlink, no port", ("winlink" in json.dumps(b), "port" in b), (False, False))

# --- joining a hub (a Ranch Radio invite: ranch_radio/post_office.py invite())
KEY = bytes(range(32))


def code(d):
    return ms_bbs.CODE_PREFIX + base64.urlsafe_b64encode(json.dumps(d, separators=(",", ":")).encode()).decode().rstrip("=")


INVITE = code({"v": 1, "kind": "invite", "id": "0123abcd", "po": "hub1", "addr": "hub.example.org:7470",
               "relay": True, "key": base64.b64encode(KEY).decode()})
check("join needs a post-office name first", (refused(lambda: ms_bbs.join({}, INVITE, state)) or "")[:4], "Name")
s2, reply = ms_bbs.join(s, "\n".join([INVITE[:30], INVITE[30:]]), state)    # pasted with a line break
check("joined: the hub and its address", (s2["post_office"]["hub"], s2["post_office"]["hub_addr"]),
      ("hub1", "hub.example.org:7470"))
r = ms_bbs.decode(reply)
check("the reply: dial-only (no address), our name, the invite's id", (r["kind"], r["po"], r["addr"], r["id"]),
      ("reply", "ridge", None, "0123abcd"))
check("the reply's tag is the hub's check (HMAC of id, name, '-')", r["tag"],
      hmac.new(KEY, b"rrpo-reply|v1|0123abcd|ridge|-", hashlib.sha256).hexdigest())
check("the reply holds no key", base64.b64encode(KEY).decode() in json.dumps(r), False)
check("the pair's key, in the state dir", open(ms_bbs.key_path(state, "hub1")).read().strip(), KEY.hex())
b = ms_bbs.block(s2, state)
check("block: the hub a peer we dial (no listener), mail routed by it",
      (b["post_office"].get("listen"), b["post_office"]["route"], [p["name"] for p in b["post_office"]["peers"]]),
      (None, "hub1", ["hub1"]))
check("view: never the key", "key" in json.dumps(ms_bbs.view(s2, state)), False)
check("a reply code is refused here", "reply code" in (refused(lambda: ms_bbs.join(s, reply, state)) or ""), True)
check("a damaged code is refused", "damaged" in (refused(lambda: ms_bbs.join(s, INVITE[:-6] + "!!!!!!", state)) or ""),
      True)
OTHER = code({"v": 1, "kind": "invite", "id": "0123abce", "po": "hub2", "addr": "hub2.example.org:7470",
              "key": base64.b64encode(bytes(32)).decode()})
check("a second hub is refused while joined", "already uses the hub" in (refused(lambda: ms_bbs.join(s2, OTHER, state)) or ""),
      True)
AGAIN = code({"v": 1, "kind": "invite", "id": "0123abcf", "po": "hub1", "addr": "hub.example.org:7470",
              "key": base64.b64encode(bytes(32)).decode()})
check("the same hub with another key: refused, the key kept",
      ("another key" in (refused(lambda: ms_bbs.join(s, AGAIN, state)) or ""),
       open(ms_bbs.key_path(state, "hub1")).read().strip()), (True, KEY.hex()))
check("renaming while joined is refused", "leave the hub" in (refused(lambda: ms_bbs.checked({"po_name": "x"}, s2)) or ""),
      True)
s3 = ms_bbs.leave(s2, state)
check("leave: no hub, the key kept aside", ("hub" in s3["post_office"], os.path.exists(ms_bbs.key_path(state, "hub1")),
                                           os.path.exists(ms_bbs.key_path(state, "hub1") + ".old")), (False, False, True))


# --- the host, over the demo node
class WS:
    def __init__(self, role="operator"):
        self.got, self.closed, self.rr_role = [], False, role

    async def send_str(self, s):
        self.got.append(json.loads(s))

    def last(self, t):
        return next((m for m in reversed(self.got) if m.get("t") == t), None)


async def until(pred, timeout=8.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return True
        await asyncio.sleep(0.05)
    return bool(pred())


async def host_run():
    sd = tempfile.mkdtemp()
    cfg = {"mesh": {"port": "demo", "python": sys.executable, "bridge": os.path.join(ROOT, "tests", "fake_mesh_bridge.py"),
                    "log": os.path.join(sd, "mesh.jsonl")}}
    h = ms.Host(cfg, sd)
    await h.start()
    ws, ro = WS(), WS("readonly")
    h.clients |= {ws, ro}
    eng = h.addons.get("mesh").engine
    check("host: no BBS until the form saves one", ("bbs" in h.addons.items, h.config()["addons"]), (False, []))
    await h._command(ws, {"t": "bbs_get"})
    check("bbs_get: the empty form", (ws.last("bbs_settings")["set"], ws.last("bbs_settings")["values"]["name"]), (False, ""))
    await h._command(ro, {"t": "bbs_save", "values": {"name": "X"}})
    check("a read-only page can't save", ("bbs" in h.addons.items, ro.last("bbs_settings")), (False, None))
    await h._command(ws, {"t": "bbs_save", "values": {"name": "Ridge BBS", "sysops": "!0000beef"}})
    a = h.addons.get("bbs")
    check("saved: the BBS runs, on the Mesh node", (h.addons.items["bbs"]["running"], a.shared), (True, True))
    check("... the Mesh engine was not restarted", h.addons.get("mesh").engine is eng, True)
    check("... tapped it", await until(lambda: a._tap in eng.taps), True)
    check("... its mailbox and key in the state dir", await until(
        lambda: os.path.exists(os.path.join(sd, "bbs.sqlite")) and os.path.exists(os.path.join(sd, "bbs-mail.key"))), True)
    check("... the page's hello lists its panel", [d["name"] for d in json.loads(h.hello(ws))["config"]["addons"]], ["bbs"])
    check("... the form says so", (ws.last("bbs_settings")["set"], ws.last("bbs_settings")["values"]["sysops"]),
          (True, ["!0000beef"]))
    await h._command(ws, {"t": "bbs_save", "values": {"name": "Ridge BBS 2"}})
    a2 = h.addons.get("bbs")
    check("saved again: a new BBS, the old tap gone, the Mesh engine kept",
          (a2 is not a, a._tap in eng.taps, h.addons.get("mesh").engine is eng, a2.cfg["name"]),
          (True, False, True, "Ridge BBS 2"))
    await h._command(ws, {"t": "bbs_save", "values": {"sysops": "nope"}})
    check("bad values: a notice, the running BBS untouched",
          (await until(lambda: any("Sysops" in m.get("msg", "") for m in ws.got if m.get("t") == "notice")),
           h.addons.get("bbs") is a2), (True, True))
    await h._command(ws, {"t": "bbs_remove"})
    check("removed: no BBS, its tap gone, settings kept aside",
          ("bbs" in h.addons.items, a2._tap in eng.taps, os.path.exists(os.path.join(sd, "bbs.json.old"))),
          (False, False, True))
    check("... the Mesh engine still the same", h.addons.get("mesh").engine is eng, True)
    await h.stop()

    sd2 = tempfile.mkdtemp()
    h2 = ms.Host({**cfg, "mesh": {**cfg["mesh"], "log": os.path.join(sd2, "mesh.jsonl")}, "bbs": {"name": "Fixed"}}, sd2)
    await h2.start()
    ws2 = WS()
    h2.clients.add(ws2)
    check("a config-file bbs block: the BBS runs, shared", (h2.addons.items["bbs"]["running"], h2.addons.get("bbs").shared),
          (True, True))
    await h2._command(ws2, {"t": "bbs_save", "values": {"name": "Changed"}})
    check("... and the page can't change it", (h2.addons.get("bbs").cfg["name"],
                                                await until(lambda: any("config file" in m.get("msg", "") for m in ws2.got))),
          ("Fixed", True))
    await h2.stop()


asyncio.run(host_run())

# --- the token file on Windows: another drive is outside the profile, not a crash
with mock.patch.object(ms, "WINDOWS", True), mock.patch("os.path.commonpath", side_effect=ValueError("different drives")):
    try:
        ms.auth_policy({"mode": "readonly-lan", "token_file": "D:/token"})
        got = "accepted"
    except (Exception, SystemExit) as e:      # noqa: BLE001 - webguard.AuthError stops the start
        got = type(e).__name__ + (": outside" if "must be under" in str(e) else "")
check("Windows token file on another drive: refused (fail closed), no ValueError", got, "AuthError: outside")

print(f"\n{'all passed' if not fails else f'{fails} FAILED'}")
sys.exit(1 if fails else 0)
