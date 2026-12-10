#!/usr/bin/env python3
"""Mesh Station: a Meshtastic node on a browser page, on its own.

The Mesh tab of Ranch Radio (github.com/cvp1/ranch-radio) without the radio
station around it. Plug a Meshtastic node into this machine (USB), or name
one on Bluetooth or Wi-Fi, and any phone, tablet or laptop on the LAN gets
its channels, direct messages, node list, map, Health view and settings.

    mesh-station --node /dev/cu.usbmodem1101         # USB
    mesh-station --node ble:MyNode_1a2b              # Bluetooth
    mesh-station --node tcp:192.168.1.50             # a node on Wi-Fi
    mesh-station --demo                              # no node: a simulated one
    mesh-station --config mesh-station.json          # everything in a file

The engine (mesh.py and its bridge) is Ranch Radio's, byte for byte; see
VENDORED and tools/vendor.py. This file is only the host: the web server,
the page's WebSocket, /healthz and the operator lock. It gives the engine
the three things a Ranch Radio station gives it: notice(), _send() and
_broadcast().

Config file (JSON; every field optional except mesh.port, which --node or
--demo can supply):
    {"name": "Ranch Mesh", "listen": "0.0.0.0", "http_port": 8740,
     "auth": {"mode": "open" | "readonly-lan", "token_file": "~/.config/mesh-station/token"},
     "allow_host": ["mesh.local"],
     "mesh": {"port": "...", "keys": ["MyChan=~/.config/mesh-station/keys/mychan"], ...}}
"mesh" takes everything Ranch Radio's station.json "mesh" block takes (see
addons/mesh.py): several nodes ("radios"), the MQTT feed and uplink,
auto_trace, auto_resend.
"""

import argparse
import asyncio
import json
import logging
import os
import pathlib
import sys
import time

from aiohttp import WSMsgType, web

import webguard
from addons import Addons

HERE = pathlib.Path(__file__).resolve().parent
STATE_DIR = "~/.local/state/mesh-station"
DEFAULT_HTTP_PORT = 8740
log = logging.getLogger("mesh-station")


class Host:
    """What the Mesh engine and its add-on see as their station."""

    # What a read-only page (auth readonly-lan) may send: nothing that changes
    # anything. A mesh_select only reads (one node's snapshot, to that page).
    READONLY_OK = frozenset({"ping", "mesh_select"})

    def __init__(self, cfg, state_dir):
        self.cfg = cfg
        self.clients = set()
        a = cfg.get("auth") or {}
        # Fails closed at start (a missing or open token file): webguard.AuthPolicy.
        self.auth = webguard.AuthPolicy.from_config(a.get("mode"), a.get("token_file"))
        state_dir = os.path.expanduser(state_dir)
        mesh = dict(cfg["mesh"])
        # This app's own files, never Ranch Radio's (two apps must not share a log).
        mesh.setdefault("log", os.path.join(state_dir, "mesh.jsonl"))
        mesh.setdefault("python", sys.executable)
        self.addons = Addons(self, {"mesh": mesh}, os.path.join(state_dir, "state.json"))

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
        return {"name": self.cfg.get("name", "Mesh Station"), "mesh": bool(self.addons.get("mesh")),
                "addons": self.addons.describe(), "error": self.addons.items["mesh"]["error"]}

    async def handle(self, ws):
        self.clients.add(ws)
        await ws.send_str(json.dumps({"t": "hello", "config": self.config(),
                                      "role": getattr(ws, "rr_role", "operator"),
                                      "mesh": self.addons.own_snapshot("mesh"),
                                      "addons": self.addons.snapshot()}))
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
        if t == "addon" or self.addons.route(t):
            await self.addons.command(ws, m)
        else:
            self.notice(f"Unknown command {t[:32]!r}.", "warn", ws)

    async def start(self):
        await self.addons.start()

    async def stop(self):
        await self.addons.stop()


def make_app(host, args):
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
        mesh = host.addons.get("mesh")
        radios = mesh.radios() if mesh else []
        return ({"nodes": radios, "on": host.addons.is_on("mesh"), "error": host.addons.items["mesh"]["error"]},
                host.addons.degraded() + ([f"mesh: {host.addons.items['mesh']['error']}"]
                                          if host.addons.items["mesh"]["error"] else []))

    r = app.router
    r.add_get("/", index)
    # Degraded: a node away for minutes, or connected and silent (addons/mesh.py
    # degraded), so a monitor on "ok" hears of it.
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
    """The config file (if any) with the command line over it. Raises
    SystemExit naming the problem: a half-understood config must not start."""
    cfg = {}
    if args.config:
        try:
            with open(os.path.expanduser(args.config)) as f:
                cfg = json.load(f)
        except (OSError, ValueError) as e:
            raise SystemExit(f"mesh-station: {args.config}: {e}") from e
        if not isinstance(cfg, dict):
            raise SystemExit(f"mesh-station: {args.config}: not a JSON object")
    mesh = dict(cfg.get("mesh") or {})
    if args.demo:
        # A simulated node (tests/fake_mesh_bridge.py, Ranch Radio's own stand-in):
        # same protocol, nothing on the air.
        mesh.update({"port": "demo", "bridge": str(HERE / "tests" / "fake_mesh_bridge.py"),
                     "scan": str(HERE / "tests" / "fake_mesh_scan.py"), "python": sys.executable})
        mesh.setdefault("log", os.path.join(os.path.expanduser(args.state_dir), "demo", "mesh.jsonl"))
        cfg.setdefault("name", "Mesh Station (demo)")
    if args.node:
        mesh["port"] = args.node
    for k in args.key:
        mesh.setdefault("keys", []).append(k)
    if args.python:
        mesh["python"] = args.python
    if not mesh.get("port"):
        raise SystemExit("mesh-station: no node. Name one with --node (a serial device, usb:SERIAL, "
                         "ble:NAME or tcp:HOST), or try --demo. `mesh-station scan` lists what is in reach.")
    cfg["mesh"] = mesh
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


def scan(args):
    """List the Meshtastic nodes in reach (USB and Bluetooth): opens nothing, sends nothing."""
    py = args.python or sys.executable
    os.execv(py, [py, str(HERE / "mesh_scan.py"), "--ble-seconds=8"])


def main(argv=None):
    p = argparse.ArgumentParser(prog="mesh-station", description=__doc__.split("\n\n")[0])
    p.add_argument("command", nargs="?", choices=("serve", "scan"), default="serve",
                   help="serve (default): run the page; scan: list nodes in reach and exit")
    p.add_argument("--config", help="a JSON config file (see the module docstring)")
    p.add_argument("--node", help="the node: /dev/..., usb:SERIAL, ble:NAME or tcp:HOST[:PORT]; comma-separate to try in order")
    p.add_argument("--demo", action="store_true", help="a simulated node: try the page with no hardware")
    p.add_argument("--key", action="append", default=[], metavar="NAME=FILE",
                   help="a private channel's key file, to check the node's key against (never sent to a page)")
    p.add_argument("--name", help="the station's name on the page")
    p.add_argument("--listen", help="address to listen on (default 0.0.0.0: the LAN)")
    p.add_argument("--http-port", type=int, help=f"web port (default {DEFAULT_HTTP_PORT})")
    p.add_argument("--auth", choices=webguard.AUTH_MODES, help="open (default) or readonly-lan")
    p.add_argument("--token-file", help="the operator token for readonly-lan (a file only you can read)")
    p.add_argument("--allow-host", action="append", default=[], help="another host name the page is reached by")
    p.add_argument("--python", help="the Python with the meshtastic package (default: this one)")
    p.add_argument("--state-dir", default=STATE_DIR, help=f"where history and choices are kept (default {STATE_DIR})")
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(name)s %(levelname)s %(message)s")
    if args.command == "scan":
        return scan(args)
    cfg = load_config(args)
    try:
        host = Host(cfg, args.state_dir)
    except webguard.AuthError as e:
        raise SystemExit(f"mesh-station: {e}") from e
    if host.addons.items["mesh"]["error"]:
        raise SystemExit(f"mesh-station: {host.addons.items['mesh']['error']}")
    log.info("Mesh Station on http://%s:%d/ (node %s)", args.listen, args.http_port, cfg["mesh"]["port"])
    web.run_app(make_app(host, args), host=args.listen, port=args.http_port, print=None)


if __name__ == "__main__":
    main()
