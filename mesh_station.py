#!/usr/bin/env python3
"""Mesh Station: a Meshtastic or MeshCore node on a browser page, on its own.

The Mesh and MeshCore tabs of Ranch Radio (github.com/cvp1/ranch-radio)
without the radio station around them. Plug a node into this machine (USB),
or name one on Bluetooth or Wi-Fi, and any phone, tablet or laptop on the
LAN gets its channels, direct messages, node list, map and settings.

    mesh-station                                     # the page asks which node (first run)
    mesh-station --node /dev/cu.usbmodem1101         # USB (Windows: COM5)
    mesh-station --node usb:1A2B3C4D5E6F7A8B         # USB by serial number
    mesh-station --node ble:MyNode_1a2b              # Bluetooth
    mesh-station --node tcp:192.168.1.50             # a node on Wi-Fi
    mesh-station --kind meshcore --node tcp:192.168.1.50:5000   # a MeshCore companion on Wi-Fi
    mesh-station --demo [--kind meshcore]            # no node: a simulated one
    mesh-station --config mesh-station.json          # everything in a file

The engines (mesh.py, addons/meshcore.py and their bridges) are Ranch Radio's, byte for byte; see
VENDORED and tools/vendor.py. This file is only the host: the web server,
the page's WebSocket, /healthz, the operator lock and the first-run node
picker. It gives the engine the three things a Ranch Radio station gives
it: notice(), _send() and _broadcast().

Which node, first found wins: --demo, --node (with --kind), the config
file's mesh.port or meshcore.port, then the one picked on the page (kept in
the state dir as node.json, with its kind). With none, the page opens on the
picker. One node, of one kind, at a time.

Config file (JSON; every field optional):
    {"name": "Ranch Mesh", "listen": "0.0.0.0", "http_port": 8740,
     "auth": {"mode": "open" | "readonly-lan", "token_file": "~/.config/mesh-station/token"},
     "allow_host": ["mesh.local"],
     "mesh": {"port": "...", "keys": ["MyChan=~/.config/mesh-station/keys/mychan"], ...}}
"mesh" takes everything Ranch Radio's station.json "mesh" block takes (see
addons/mesh.py): several nodes ("radios"), the MQTT feed and uplink,
auto_trace, auto_resend. A MeshCore node is a "meshcore" block instead, as
Ranch Radio's add-on takes it (addons/meshcore.py): port, presets, logins.

The BBS (ms_bbs.py, 2026-12-13): Ranch Radio's BBS add-on on this node
("node": "mesh"), set up on the page's form or by a config "bbs" block; it
answers only DMs that are a whole BBS command.

Runs on macOS, Linux and Windows (on Windows also as the packaged app,
app/windows/: there sys.executable is the app itself, and it runs the
bridge and the scan when given their script, see child_script()).
"""

import argparse
import asyncio
import importlib
import json
import logging
import os
import pathlib
import re
import sys
import time

from aiohttp import WSMsgType, web

import ms_bbs

WINDOWS = os.name == "nt"
FROZEN = bool(getattr(sys, "frozen", False))
# Where the code and the page are: the bundle's own directory when packaged.
HERE = pathlib.Path(getattr(sys, "_MEIPASS", None) or pathlib.Path(__file__).resolve().parent)
# The scripts the packaged app runs as its own children (the engine starts the
# bridge as [python, script, ...], and the app is its own python).
CHILD_SCRIPTS = ("mesh_bridge.py", "mesh_scan.py", "meshcore_bridge.py", "node_scan.py", "tests/fake_mesh_bridge.py",
                 "tests/fake_mesh_scan.py", "tests/fake_meshcore_bridge.py", "tests/fake_node_scan.py")
# The two kinds of node: the config block (and add-on) each is, its bridge, its history file.
# Meshtastic is Ranch Radio's Mesh tab (addons/mesh.py); MeshCore its MeshCore tab (addons/meshcore.py).
KINDS = {"meshtastic": {"block": "mesh", "bridge": "mesh_bridge.py", "log": "mesh.jsonl", "label": "Meshtastic"},
         "meshcore": {"block": "meshcore", "bridge": "meshcore_bridge.py", "log": "meshcore.jsonl", "label": "MeshCore"}}
DEFAULT_HTTP_PORT = 8740
NODE_FILE = "node.json"         # the node picked on the page: {"port", "name", "kind"}
SCAN_WAIT_S = 30
PORT_MAX = 200
# One node spec: a device path, COMn, usb:SERIAL, ble:NAME or tcp:HOST[:PORT]; comma-separated.
_ONE = r"(/dev/[A-Za-z0-9._/-]+|COM\d{1,3}|usb:[A-Za-z0-9]{1,40}|ble:[A-Za-z0-9_-]{1,40}|tcp:[A-Za-z0-9.:\[\]-]{1,100})"
PORT_SPEC = re.compile(rf"{_ONE}(,{_ONE}){{0,3}}")
log = logging.getLogger("mesh-station")


def node_kind(cfg):
    """The kind of node the config names (its block has a port), or None."""
    for kind, k in KINDS.items():
        if ((cfg.get(k["block"]) or {}) if isinstance(cfg.get(k["block"]), dict) else {}).get("port"):
            return kind
    return None


def default_state_dir():
    if WINDOWS:
        return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "MeshStation")
    return "~/.local/state/mesh-station"


def child_script(argv):
    """Packaged, the app is its own Python: [app, <bundled script>, args...]
    runs that script, as python would. Returns True when it ran one."""
    if not FROZEN or len(argv) < 2:
        return False
    try:
        rel = pathlib.Path(argv[1]).resolve().relative_to(HERE).as_posix()
    except (ValueError, OSError):
        return False
    if rel not in CHILD_SCRIPTS:
        return False
    import runpy
    # A windowed app may start with no sys.std*: the bridge talks JSON lines on them.
    for name, fd, mode in (("stdin", 0, "r"), ("stdout", 1, "w"), ("stderr", 2, "w")):
        if getattr(sys, name) is None:
            try:
                setattr(sys, name, open(fd, mode, encoding="utf-8", buffering=1 if mode == "w" else -1, closefd=False))
            except OSError:
                setattr(sys, name, open(os.devnull, mode))
    sys.argv = [str(HERE / rel), *argv[2:]]
    sys.path.insert(0, str((HERE / rel).parent))
    runpy.run_path(str(HERE / rel), run_name="__main__")
    return True


def windows_ports(spec):
    """On Windows a bare COMn is not a file, and the bridge skips a serial
    port it can't see as one: name it by its USB serial number instead
    (usb:SERIAL, which the bridge looks up). Elsewhere, spec unchanged."""
    if not WINDOWS:
        return spec
    out = []
    for p in spec.split(","):
        if re.fullmatch(r"COM\d{1,3}", p.strip(), re.I):
            from serial.tools import list_ports
            hit = next((x for x in list_ports.comports() if x.device.upper() == p.strip().upper()), None)
            serial = (getattr(hit, "serial_number", None) or "").strip()
            if not re.fullmatch(r"[A-Za-z0-9]{1,40}", serial):
                raise ValueError(f"{p.strip()} has no USB serial number to find it by; "
                                 f"is the node plugged in? (`mesh-station scan` lists what is)")
            p = f"usb:{serial}"
        out.append(p.strip())
    return ",".join(out)


def auth_policy(a):
    """webguard's policy, from the config's auth block. On Windows a file has
    no Unix mode to check (every file reads as 0666), so the token file is
    read here: it must be in the user's own profile, where Windows keeps
    other users out."""
    import webguard
    mode, token_file = a.get("mode"), a.get("token_file")
    if not WINDOWS or not token_file:
        return webguard.AuthPolicy.from_config(mode, token_file)
    p = os.path.realpath(os.path.expanduser(token_file))
    home = os.path.realpath(os.path.expanduser("~"))
    try:        # another drive (D:\ against C:\Users\you) raises; names match whatever their case (2026-12-13)
        inside = os.path.normcase(os.path.commonpath([p, home])) == os.path.normcase(home)
    except ValueError:
        inside = False
    if not inside:
        raise webguard.AuthError(f"auth.token_file {token_file} must be under {home} (fail closed)")
    try:
        token = open(p, encoding="utf-8").read().strip()
    except OSError as e:
        raise webguard.AuthError(f"auth.token_file {token_file}: {e.strerror} (fail closed)") from e
    if len(token) < 12:
        raise webguard.AuthError(f"auth.token_file {token_file}: the token is shorter than 12 characters (fail closed)")
    return webguard.AuthPolicy(mode or "open", os.environ.get("RANCH_RADIO_TOKEN") or token)


async def run_scan(python, script=None):
    """mesh_scan.py's answer: {"usb", "ble", "errors"}; a failure is said in errors, never raised."""
    out = {"usb": [], "ble": [], "errors": {}}
    proc = None
    try:
        proc = await asyncio.create_subprocess_exec(
            python, script or str(HERE / "node_scan.py"), "--ble-seconds=8", stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        raw, _ = await asyncio.wait_for(proc.communicate(), SCAN_WAIT_S)
        d = json.loads(raw)
        for k in ("usb", "ble"):
            out[k] = [r for r in d.get(k) or [] if isinstance(r, dict)][:50]
        out["errors"] = {str(k)[:16]: str(v)[:200] for k, v in (d.get("errors") or {}).items()}
    except TimeoutError:
        proc.kill()
        out["errors"]["scan"] = f"no answer in {SCAN_WAIT_S} s"
    except (OSError, ValueError, AttributeError) as e:
        out["errors"]["scan"] = f"{type(e).__name__}: {e}"[:200]
    return out


class Host:
    """What the Mesh engine and its add-on see as their station. With no node
    named yet (setup), there is no engine: the page shows the node picker."""

    # What a read-only page (auth readonly-lan) may send: nothing that changes
    # anything. A mesh_select only reads (one node's snapshot, to that page).
    READONLY_OK = frozenset({"ping", "mesh_select"})

    def __init__(self, cfg, state_dir, python=None, demo_bridge=None):
        self.cfg = cfg
        self.clients = set()
        self.state_dir = os.path.expanduser(state_dir)
        self.python = python or sys.executable
        self.auth = auth_policy(cfg.get("auth") or {})   # fails closed at start (webguard.AuthError)
        self.addons = None
        self.picked = False           # the node came from the page's picker (node.json), so the page may change it
        self._scanning = False
        self._starting = asyncio.Lock()
        self.kind = None              # "meshtastic" or "meshcore" once a node is loaded
        # The BBS (ms_bbs.py): a config file's "bbs" block, or the page's settings (bbs.json).
        self.bbs_fixed = isinstance(cfg.get("bbs"), dict)
        self._bbs_lock = asyncio.Lock()
        # Each kind's config block without its node: what a node picked on the page runs with.
        self.base = {k: {x: v for x, v in (cfg.get(d["block"]) or {}).items() if x != "port"} for k, d in KINDS.items()}
        self.scan_script = os.environ.get("MESH_STATION_SCAN") or str(HERE / "node_scan.py")   # tests: a stand-in
        kind = node_kind(cfg)
        if kind:
            self._load(kind, cfg[KINDS[kind]["block"]])

    @property
    def block(self):
        """The add-on's name (and config block): "mesh" or "meshcore"; None before a node."""
        return KINDS[self.kind]["block"] if self.kind else None

    def _load(self, kind, opts):
        from addons import Addons
        k = KINDS[kind]
        opts = dict(opts)
        if kind == "meshtastic":
            opts["port"] = windows_ports(opts["port"])
            opts.setdefault("scan", str(HERE / "mesh_scan.py"))
        # This app's own files, never Ranch Radio's (two apps must not share a log).
        opts.setdefault("log", os.path.join(self.state_dir, k["log"]))
        opts.setdefault("python", self.python)
        opts.setdefault("bridge", str(HERE / k["bridge"]))
        for other in KINDS.values():
            self.cfg.pop(other["block"], None)
        self.cfg[k["block"]] = opts
        self.kind = kind
        blocks = {k["block"]: opts}
        bbs = self._bbs_block() if kind == "meshtastic" else None
        if bbs is not None:
            blocks["bbs"] = bbs           # after the Mesh add-on: it shares that node
        self.addons = Addons(self, blocks, os.path.join(self.state_dir, "state.json"))

    # --- the BBS on this node (ms_bbs.py; Ranch Radio's addons/bbs.py)

    def _bbs_settings(self):
        """The page's saved BBS settings, or None (none, or unreadable: said in the log)."""
        try:
            return ms_bbs.load(self.state_dir) or None
        except ms_bbs.BbsError as e:
            log.error("BBS: %s", e)
            return None

    def _bbs_block(self):
        """The BBS add-on's block, or None when there is no BBS here."""
        if self.bbs_fixed:
            b = {"node": "mesh", "db": os.path.join(self.state_dir, "bbs.sqlite"),
                 "key": os.path.join(self.state_dir, "bbs-mail.key"), **self.cfg["bbs"]}
            return b
        s = self._bbs_settings()
        return ms_bbs.block(s, self.state_dir) if s else None

    async def _bbs_apply(self):
        """The BBS made again from the settings, alone: the Mesh add-on (and
        the node's link) is never restarted for it. Its on/off is kept."""
        from addons import Addon
        if self.addons is None or self.kind != "meshtastic":
            return
        rec = self.addons.items.get("bbs")
        if rec and rec["running"]:
            await self.addons._stop("bbs", rec)
        block = self._bbs_block()
        if block is None:
            self.addons.items.pop("bbs", None)
            return
        opts = {k: v for k, v in block.items() if k != "enabled"}
        new = {"addon": None, "on": rec["on"] if rec else bool(block.get("enabled", True)), "error": None,
               "running": False}
        try:
            mod = importlib.import_module("addons.bbs")
            if not (isinstance(mod.ADDON, type) and issubclass(mod.ADDON, Addon)):
                raise TypeError("ADDON is not an Addon subclass")
            new["addon"] = mod.ADDON(self, opts)
            new["addon"].state_dir = self.state_dir
        except Exception as e:            # noqa: BLE001 - as the registry: a broken add-on stays local
            log.error("add-on bbs not loaded: %s: %s", type(e).__name__, e)
            new["error"], new["on"] = f"not loaded: {type(e).__name__}: {e}", False
        self.addons.items["bbs"] = new
        if new["on"] and new["addon"]:
            await self.addons._start("bbs", new)

    async def _bbs_command(self, ws, t, m):
        """The page's BBS form: bbs_get (its settings), bbs_save, bbs_join,
        bbs_leave, bbs_remove. Operator-only (not in READONLY_OK)."""
        if self.kind != "meshtastic" or self.addons is None:
            self.notice("The BBS runs on a Meshtastic node: pick one first.", "warn", ws)
            return
        if t != "bbs_get" and self.bbs_fixed:
            self.notice("The BBS is set in the config file; change it there.", "warn", ws)
            return
        reply = None
        async with self._bbs_lock:
            try:
                old = ms_bbs.load(self.state_dir)
                if t == "bbs_get":
                    pass
                elif t == "bbs_save":
                    ms_bbs.save(self.state_dir, {**{k: v for k, v in old.items() if k == "post_office"},
                                                 **ms_bbs.checked(m.get("values"), old)})
                elif t == "bbs_join":
                    new, reply = ms_bbs.join(old, m.get("code", ""), self.state_dir)
                    ms_bbs.save(self.state_dir, new)
                elif t == "bbs_leave":
                    ms_bbs.save(self.state_dir, ms_bbs.leave(old, self.state_dir))
                elif t == "bbs_remove":
                    ms_bbs.remove(self.state_dir)
            except ms_bbs.BbsError as e:
                self.notice(f"BBS: {e}", "warn", ws)
                return
            except OSError as e:
                self.notice(f"BBS: settings not saved: {e}", "warn", ws)
                return
            if t != "bbs_get":
                await self._bbs_apply()
        await self._send(ws, json.dumps({"t": "bbs_settings", "fixed": self.bbs_fixed, "reply": reply,
                                         "values": ms_bbs.view(self._bbs_settings() or {}, self.state_dir),
                                         "set": self._bbs_block() is not None}))
        if t != "bbs_get":
            for c in list(self.clients):
                await self._send(c, self.hello(c))
            if t == "bbs_remove":
                self.notice("BBS removed. Its mail and key stay in the state folder.", "info", ws)
            elif t == "bbs_join":
                self.notice("Joined. Send the reply code to the hub's operator.", "info", ws)
            else:
                self.notice("BBS settings saved.", "info", ws)

    @property
    def error(self):
        return self.addons.items[self.block]["error"] if self.addons else None

    def node_changed(self):
        """When the node last connected or dropped (epoch s), for the page's
        "connecting for N s"; None when this side doesn't know (MeshCore)."""
        a = self.addons.get(self.block) if self.addons else None
        e = getattr(a, "engine", None)
        return getattr(e, "changed", None)

    def nodes(self):
        """[{id, label, connected, error}] for /healthz, whichever kind."""
        a = self.addons.get(self.block) if self.addons else None
        if a is None:
            return []
        if hasattr(a, "radios"):
            return a.radios()
        return [{"id": "", "label": KINDS[self.kind]["label"], "connected": bool(getattr(a, "connected", False)),
                 "error": getattr(a, "error", None)}]

    # --- the engine's three calls

    def _broadcast(self, msg):
        for ws in list(self.clients):
            if not ws.closed:
                asyncio.ensure_future(self._send(ws, msg))

    async def _send(self, ws, msg):
        try:
            await ws.send_str(msg)
        except (ConnectionResetError, RuntimeError):
            pass

    def notice(self, msg, level="info", ws=None):
        payload = json.dumps({"t": "notice", "level": level, "msg": msg})
        if ws is not None:
            asyncio.ensure_future(self._send(ws, payload))
        else:
            self._broadcast(payload)

    # --- the page

    def config(self):
        return {"name": self.cfg.get("name", "Mesh Station"),
                "mesh": bool(self.kind == "meshtastic" and self.addons.get("mesh")), "kind": self.kind,
                "setup": self.addons is None, "picked": self.picked,
                "port": (self.cfg.get(self.block) or {}).get("port") if self.block else None, "error": self.error,
                "addons": self.addons.describe() if self.addons else [],     # MeshCore's panel, or the BBS's
                "bbs_fixed": self.bbs_fixed,
                "node_changed": self.node_changed(),
                "platform": sys.platform, "app": FROZEN}

    def hello(self, ws):
        return json.dumps({"t": "hello", "config": self.config(),
                           "role": getattr(ws, "rr_role", "operator"),
                           "mesh": self.addons.own_snapshot("mesh") if self.kind == "meshtastic" else None,
                           "addons": self.addons.snapshot() if self.addons else {}})

    async def handle(self, ws):
        self.clients.add(ws)
        await ws.send_str(self.hello(ws))
        try:
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    continue
                try:
                    await self._command(ws, json.loads(msg.data))
                except (ValueError, KeyError, TypeError) as e:
                    self.notice(f"Rejected: {e}", "warn", ws)
        finally:
            self.clients.discard(ws)

    async def _command(self, ws, m):
        t = m["t"]
        if not isinstance(t, str):
            raise TypeError("the message type must be a string")
        if getattr(ws, "rr_expiry", None) and time.time() >= ws.rr_expiry:
            ws.rr_role = "readonly"
        if getattr(ws, "rr_role", "operator") == "readonly" and t not in self.READONLY_OK:
            log.info("refused %r from a read-only page", t)
            self.notice("Read-only: unlock to operate.", "warn", ws)
            return
        if t == "ping":
            return
        if t == "setup_scan":
            await self._setup_scan(ws)
        elif t == "setup_use":
            await self._setup_use(ws, m)
        elif t == "setup_change":
            await self._setup_change(ws)
        elif self.addons is None:
            self.notice("No node yet: pick one first.", "warn", ws)
        elif t in ("bbs_get", "bbs_save", "bbs_join", "bbs_leave", "bbs_remove"):
            await self._bbs_command(ws, t, m)
        elif t == "addon" or self.addons.route(t):
            await self.addons.command(ws, m)
        else:
            self.notice(f"Unknown command {t[:32]!r}.", "warn", ws)

    # --- the node picker

    async def _setup_scan(self, ws):
        if self._scanning:
            self.notice("Already looking for nodes.", "info", ws)
            return
        self._scanning = True
        try:
            out = await run_scan(self.python, self.scan_script)
        finally:
            self._scanning = False
        await self._send(ws, json.dumps({"t": "setup", "scan": out}))

    async def _setup_use(self, ws, m):
        port = str(m.get("port") or "").strip()
        name = str(m.get("name") or "").strip()[:40]
        kind = m.get("kind") or "meshtastic"
        if kind not in KINDS:
            self.notice("Not a kind of node: Meshtastic or MeshCore.", "warn", ws)
            return
        if self.addons is not None:
            self.notice("A node is already in use; change it first.", "warn", ws)
            return
        if len(port) > PORT_MAX or not PORT_SPEC.fullmatch(port):
            self.notice("Not a node: a serial port (COM5, /dev/...), usb:SERIAL, ble:NAME or tcp:HOST.", "warn", ws)
            return
        async with self._starting:
            try:
                self._load(kind, {**self.base[kind], "port": port})
            except ValueError as e:
                self.addons, self.kind = None, None
                self.notice(str(e), "warn", ws)
                return
            if self.error:
                err, self.addons, self.kind = self.error, None, None
                self.notice(f"That node did not load: {err}", "warn", ws)
                return
            self.picked = True
            self._save_node({"port": port, "name": name, "kind": kind})
            await self.addons.start()
        for c in list(self.clients):
            await self._send(c, self.hello(c))

    async def _setup_change(self, ws):
        if self.addons is not None and not self.picked:
            self.notice("This node was named on the command line or in the config file; change it there.", "warn", ws)
            return
        async with self._starting:
            if self.addons is not None:
                await self.addons.stop()
            if self.block:
                self.cfg.pop(self.block, None)
            self.addons, self.picked, self.kind = None, False, None
            self._save_node(None)
        for c in list(self.clients):
            await self._send(c, self.hello(c))

    def _save_node(self, d):
        path = os.path.join(self.state_dir, NODE_FILE)
        try:
            os.makedirs(self.state_dir, exist_ok=True)
            if d is None:
                if os.path.exists(path):
                    os.replace(path, path + ".old")     # kept, not deleted: the last pick
                return
            with open(path + ".tmp", "w") as f:
                json.dump(d, f)
            os.replace(path + ".tmp", path)
        except OSError as e:
            log.warning("%s not written: %s", path, e)

    async def start(self):
        if self.addons is not None:
            await self.addons.start()

    async def stop(self):
        if self.addons is not None:
            await self.addons.stop()


def make_app(host, args):
    import webguard
    app = web.Application(client_max_size=1 << 20,
                          middlewares=[webguard.cross_site_guard(webguard.allowed_names(args), log),
                                       webguard.auth_guard(host.auth)])
    webguard.add_security_headers(app)
    webguard.add_auth_routes(app, host.auth)
    sockets = set()

    async def index(request):
        return web.FileResponse(HERE / "static" / "index.html", headers={"Cache-Control": "no-cache"})

    async def ws_control(request):
        ws = web.WebSocketResponse(heartbeat=5, max_msg_size=1 << 16)
        await ws.prepare(request)
        ws.rr_role = request.get("rr_role", "operator")
        ws.rr_expiry = host.auth.session_expiry(request) or None
        sockets.add(ws)
        try:
            await host.handle(ws)
        finally:
            sockets.discard(ws)
        return ws

    def facts():
        if host.addons is None:
            return {"nodes": [], "on": False, "setup": True, "error": None}, ["no node picked yet"]
        return ({"nodes": host.nodes(), "kind": host.kind, "on": host.addons.is_on(host.block), "setup": False,
                 "error": host.error},
                host.addons.degraded() + ([f"{host.block}: {host.error}"] if host.error else []))

    r = app.router
    r.add_get("/", index)
    # Degraded: a node away for minutes, or connected and silent (addons/mesh.py
    # degraded), so a monitor on "ok" hears of it; and no node picked yet.
    r.add_get("/healthz", webguard.healthz("mesh-station", facts))
    r.add_get("/ws", ws_control)
    r.add_static("/static", HERE / "static")

    @web.middleware
    async def no_cache(request, handler):
        resp = await handler(request)
        if request.path.startswith("/static") or request.path == "/":
            resp.headers["Cache-Control"] = "no-cache"
        return resp
    app.middlewares.append(no_cache)

    async def on_startup(app):
        await host.start()

    async def on_shutdown(app):
        closes = [ws.close() for ws in list(sockets) if not ws.closed]
        if closes:
            await asyncio.wait([asyncio.ensure_future(c) for c in closes], timeout=1.0)
        await host.stop()

    app.on_startup.append(on_startup)
    app.on_shutdown.append(on_shutdown)
    return app


def load_config(args):
    """The config file (if any) with the command line over it, and the node
    picked on the page last time when nothing else names one. Raises
    SystemExit naming the problem: a half-understood config must not start."""
    cfg = {}
    state_dir = os.path.expanduser(args.state_dir)
    if args.config:
        try:
            with open(os.path.expanduser(args.config)) as f:
                cfg = json.load(f)
        except (OSError, ValueError) as e:
            raise SystemExit(f"mesh-station: {args.config}: {e}") from e
        if not isinstance(cfg, dict):
            raise SystemExit(f"mesh-station: {args.config}: not a JSON object")
    for k in KINDS.values():
        if cfg.get(k["block"]) is not None and not isinstance(cfg[k["block"]], dict):
            raise SystemExit(f"mesh-station: {args.config}: \"{k['block']}\" is not an object")
    if sum(bool((cfg.get(k["block"]) or {}).get("port")) for k in KINDS.values()) > 1:
        raise SystemExit("mesh-station: the config names a Meshtastic node (\"mesh\") and a MeshCore node "
                         "(\"meshcore\"); one node kind at a time")
    kind = args.kind or node_kind(cfg) or "meshtastic"
    block = KINDS[kind]["block"]
    node = dict(cfg.get(block) or {})
    args.picked = False
    if args.demo:
        # A simulated node (Ranch Radio's own stand-ins, tests/fake_*_bridge.py): same protocol, nothing on the air.
        node.update({"port": "demo", "bridge": str(HERE / "tests" / ("fake_" + KINDS[kind]["bridge"]))})
        if kind == "meshtastic":
            node["scan"] = str(HERE / "tests" / "fake_mesh_scan.py")
        node.setdefault("log", os.path.join(state_dir, "demo", KINDS[kind]["log"]))
        cfg.setdefault("name", "Mesh Station (demo)")
    elif args.node:
        node["port"] = args.node
    elif not node_kind(cfg):
        try:
            with open(os.path.join(state_dir, NODE_FILE)) as f:
                saved = json.load(f)
            if (isinstance(saved, dict) and PORT_SPEC.fullmatch(str(saved.get("port", "")))
                    and saved.get("kind", "meshtastic") in KINDS):
                kind = saved.get("kind", "meshtastic")       # a pick from before MeshCore was offered is Meshtastic
                block = KINDS[kind]["block"]
                node = {**(cfg.get(block) or {}), "port": saved["port"]}
                args.picked = True
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as e:
            log.warning("%s not read (%s): the page will ask for the node", NODE_FILE, e)
    if args.key:
        if kind != "meshtastic":
            raise SystemExit("mesh-station: --key is for a Meshtastic node's channel keys")
        node.setdefault("keys", []).extend(args.key)
    for k in KINDS.values():
        if k["block"] != block and (cfg.get(k["block"]) or {}).get("port"):
            cfg[k["block"]] = {x: v for x, v in cfg[k["block"]].items() if x != "port"}
    if node:
        cfg[block] = node
    if args.name:
        cfg["name"] = args.name
    if args.auth:
        cfg.setdefault("auth", {})["mode"] = args.auth
    if args.token_file:
        cfg.setdefault("auth", {})["token_file"] = args.token_file
    args.allow_host = list(args.allow_host) + list(cfg.get("allow_host") or [])
    args.tls_name = []
    args.listen = args.listen or cfg.get("listen") or "0.0.0.0"
    args.http_port = args.http_port or int(cfg.get("http_port") or DEFAULT_HTTP_PORT)
    return cfg


def parser():
    p = argparse.ArgumentParser(prog="mesh-station", description=__doc__.split("\n\n")[0])
    p.add_argument("command", nargs="?", choices=("serve", "scan"), default="serve",
                   help="serve (default): run the page; scan: list nodes in reach and exit")
    p.add_argument("--config", help="a JSON config file (see the module docstring)")
    p.add_argument("--node", help="the node: a serial port, usb:SERIAL, ble:NAME or tcp:HOST[:PORT]; "
                                  "comma-separate to try in order. None: the page asks")
    p.add_argument("--kind", choices=tuple(KINDS), help="the node's firmware: meshtastic (default) or meshcore")
    p.add_argument("--demo", action="store_true", help="a simulated node: try the page with no hardware")
    p.add_argument("--key", action="append", default=[], metavar="NAME=FILE",
                   help="a private channel's key file, to check the node's key against (never sent to a page)")
    p.add_argument("--name", help="the station's name on the page")
    p.add_argument("--listen", help="address to listen on (default 0.0.0.0: the LAN)")
    p.add_argument("--http-port", type=int, help=f"web port (default {DEFAULT_HTTP_PORT})")
    p.add_argument("--auth", choices=("open", "readonly-lan"), help="open (default) or readonly-lan")
    p.add_argument("--token-file", help="the operator token for readonly-lan (a file only you can read)")
    p.add_argument("--allow-host", action="append", default=[], help="another host name the page is reached by")
    p.add_argument("--python", help="the Python with the meshtastic package (default: this one)")
    p.add_argument("--state-dir", default=default_state_dir(), help="where history and choices are kept")
    p.add_argument("-v", "--verbose", action="store_true")
    return p


def build(argv=None):
    """(host, app, args) from the command line; SystemExit on a config that can't start."""
    import webguard
    args = parser().parse_args(argv)
    cfg = load_config(args)
    try:
        host = Host(cfg, args.state_dir, python=args.python)
    except webguard.AuthError as e:
        raise SystemExit(f"mesh-station: {e}") from e
    except ValueError as e:              # a COM port with no serial number to find it by (Windows)
        raise SystemExit(f"mesh-station: {e}") from e
    host.picked = args.picked
    if host.error:
        raise SystemExit(f"mesh-station: {host.error}")
    return host, make_app(host, args), args


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if child_script([sys.argv[0], *argv]):
        return
    args = parser().parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(name)s %(levelname)s %(message)s")
    if args.command == "scan":
        out = asyncio.run(run_scan(args.python or sys.executable))
        print(json.dumps(out, indent=1))
        return
    host, app, args = build(argv)
    node = ((host.cfg.get(host.block) or {}).get("port") if host.block else None) or "none yet: pick one on the page"
    log.info("Mesh Station on http://%s:%d/ (node %s)", args.listen, args.http_port, node)
    web.run_app(app, host=args.listen, port=args.http_port, print=None)


if __name__ == "__main__":
    main()
