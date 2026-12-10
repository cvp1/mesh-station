"""Mesh Station for Windows: the server in the background, an icon in the
tray, and the page in a window of its own.

What the packaged app (MeshStation.exe, built by app/windows/build.ps1) runs.
  - The server is mesh_station.py's, in a thread of this process, on the LAN
    (port 8740), so phones and other computers in the house reach it too.
  - The window is Microsoft Edge in app mode (on every Windows 10 and 11):
    no tabs or address bar, its own taskbar entry, its own profile. Without
    Edge, the default browser.
  - The tray icon: Open, the address for other devices, Start with Windows,
    Quit. Closing the window leaves the node connected; Quit lets it go.
  - Started again while running (the Start menu, a second click), it opens
    the window of the one already running.
  - Packaged, the app is also its own Python: given the bridge's script it
    runs that (mesh_station.child_script), as the engine asks.

    MeshStation.exe                 open (the node picker on first run)
    MeshStation.exe --demo          a simulated node
    MeshStation.exe --hidden        start in the tray only (Start with Windows uses this)
    MeshStation.exe --no-tray --no-window   the server alone (the build's smoke test)

Every other mesh_station.py option passes through (--http-port, --config, ...).
Runs on macOS and Linux too, for development, where the tray needs pystray's
own requirements.
"""

import asyncio
import json
import logging
import logging.handlers
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if not getattr(sys, "frozen", False) and ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import mesh_station  # noqa: E402

APP = "Mesh Station"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "MeshStation"
LOG_BYTES, LOG_KEEP = 1 << 20, 3
log = logging.getLogger("mesh-station-app")
STARTED = time.monotonic()


def own_flags(argv):
    """(flags, the rest): this app's own switches, and what mesh_station.py takes."""
    mine = {"--hidden", "--no-tray", "--no-window"}
    return {a for a in argv if a in mine}, [a for a in argv if a not in mine]


def setup_logging(state_dir):
    os.makedirs(state_dir, exist_ok=True)
    h = logging.handlers.RotatingFileHandler(os.path.join(state_dir, "mesh-station.log"),
                                             maxBytes=LOG_BYTES, backupCount=LOG_KEEP, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(name)s %(levelname)s %(message)s"))
    handlers = [h]
    if sys.stderr is not None:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, handlers=handlers)


def message(text, error=False):
    """A dialog on Windows; elsewhere, stderr."""
    if os.name == "nt":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, APP, 0x10 if error else 0x40)
    else:
        print(f"{APP}: {text}", file=sys.stderr)


def running(port):
    """True when a Mesh Station already answers on this port."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=1.5) as r:
            return json.load(r).get("role") == "mesh-station"
    except Exception:          # noqa: BLE001 - nothing there, or something else: not ours
        return False


def lan_address():
    """This computer's address on the LAN (the route out), or its name."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))          # TEST-NET: nothing is sent; it only picks the interface
            return s.getsockname()[0]
    except OSError:
        return socket.gethostname()


def edge():
    """msedge.exe, or None."""
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        if base:
            p = os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe")
            if os.path.isfile(p):
                return p
    return None


def open_window(url, state_dir):
    """The page in a window of its own (Edge app mode), else the default browser."""
    exe = edge() if os.name == "nt" else None
    if exe:
        profile = os.path.join(state_dir, "window")
        try:
            subprocess.Popen([exe, f"--app={url}", f"--user-data-dir={profile}", "--no-first-run",
                              "--window-size=1400,900"], close_fds=True)
            return
        except OSError as e:
            log.warning("Edge did not start (%s); the default browser instead", e)
    webbrowser.open(url)


# ---------------------------------------------------------------- start with Windows

def autostart_on():
    if os.name != "nt":
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, RUN_NAME)
            return True
    except OSError:
        return False


def autostart_set(on):
    if os.name != "nt":
        return
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, f'"{sys.executable}" --hidden')
        else:
            try:
                winreg.DeleteValue(k, RUN_NAME)
            except FileNotFoundError:
                pass


# ---------------------------------------------------------------- the server, in a thread

class Server:
    """mesh_station's host and app on an event loop of their own."""

    def __init__(self, argv):
        self.host, self.app, self.args = mesh_station.build(argv)   # SystemExit on a config that can't start
        self.loop = asyncio.new_event_loop()      # Windows: the proactor loop, which runs the bridge as a child
        self.runner = None
        self.ready = threading.Event()
        self.error = None
        self.thread = threading.Thread(target=self._run, name="mesh-station", daemon=True)

    def _run(self):
        from aiohttp import web
        asyncio.set_event_loop(self.loop)
        try:
            self.runner = web.AppRunner(self.app)
            self.loop.run_until_complete(self.runner.setup())
            site = web.TCPSite(self.runner, self.args.listen, self.args.http_port)
            self.loop.run_until_complete(site.start())
        except Exception as e:                    # noqa: BLE001 - said to the user, not raised in a thread
            self.error = e
            self.ready.set()
            return
        self.ready.set()
        self.loop.run_forever()

    def start(self, timeout=30):
        self.thread.start()
        self.ready.wait(timeout)
        if self.error:
            raise self.error

    def stop(self):
        """Close every page and let the node go (the bridge closes it cleanly), then end."""
        if self.runner is not None:
            fut = asyncio.run_coroutine_threadsafe(self.runner.cleanup(), self.loop)
            try:
                fut.result(15)
            except Exception as e:                # noqa: BLE001
                log.warning("stop: %s", e)
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join(5)


# ---------------------------------------------------------------- the tray

def icon_image():
    from PIL import Image
    for p in (os.path.join(mesh_station.HERE, "static", "icons", "icon-192.png"),):
        if os.path.isfile(p):
            return Image.open(p)
    return Image.new("RGB", (64, 64), (7, 9, 13))


def tray(server, url, lan_url, state_dir):
    import pystray

    def on_open(icon, item):
        open_window(url, state_dir)

    def on_lan(icon, item):
        message(f"On a phone, tablet or another computer in the house, open:\n\n{lan_url}\n\n"
                f"If it doesn't load, allow {APP} through Windows Firewall on private networks.")

    def on_autostart(icon, item):
        try:
            autostart_set(not autostart_on())
        except OSError as e:
            message(f"Couldn't change Start with Windows: {e}", error=True)

    def on_quit(icon, item):
        icon.visible = False
        server.stop()
        icon.stop()

    menu = pystray.Menu(
        pystray.MenuItem(f"Open {APP}", on_open, default=True),
        pystray.MenuItem("Open on another device…", on_lan),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Start with Windows", on_autostart, checked=lambda item: autostart_on(),
                         visible=os.name == "nt"),
        pystray.MenuItem("Quit (disconnect the node)", on_quit),
    )
    pystray.Icon(RUN_NAME, icon_image(), APP, menu).run()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if mesh_station.child_script([sys.argv[0], *argv]):     # the bridge or the scan, as the engine's child
        return 0
    flags, rest = own_flags(argv)
    args = mesh_station.parser().parse_args(rest)
    if args.command == "scan":                    # list what is in reach and exit: no server, no window
        out = asyncio.run(mesh_station.run_scan(args.python or sys.executable))
        if sys.stdout is not None:
            print(json.dumps(out, indent=1))
        return 0
    state_dir = os.path.expanduser(args.state_dir)
    setup_logging(state_dir)
    port = args.http_port or mesh_station.DEFAULT_HTTP_PORT
    url = f"http://127.0.0.1:{port}/"
    if running(port):
        log.info("already running on %d: opening its window", port)
        if "--no-window" not in flags:
            open_window(url, state_dir)
        return 0
    try:
        server = Server(rest)
        server.start()
    except SystemExit as e:
        message(str(e.code if e.code is not None else "did not start"), error=True)
        return 1
    except OSError as e:
        message(f"Port {port} is in use by another program ({e.strerror}). "
                f"Close it, or start {APP} with --http-port.", error=True)
        return 1
    log.info("page ready %.1f s after launch", time.monotonic() - STARTED)   # the node's own connect is logged by the engine
    lan_url = f"http://{lan_address()}:{server.args.http_port}/"
    url = f"http://127.0.0.1:{server.args.http_port}/"
    log.info("%s on %s (LAN %s)", APP, url, lan_url)
    if "--no-window" not in flags and "--hidden" not in flags:
        open_window(url, state_dir)
    if "--no-tray" in flags:
        try:
            while server.thread.is_alive():
                time.sleep(0.5)
        except KeyboardInterrupt:
            server.stop()
        return 0
    try:
        tray(server, url, lan_url, state_dir)
    except Exception as e:                        # noqa: BLE001 - no tray (a missing desktop): keep serving
        log.warning("no tray icon (%s): serving until stopped", e)
        while server.thread.is_alive():
            time.sleep(0.5)
    return 0


if __name__ == "__main__":
    sys.exit(main())
