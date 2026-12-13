# PyInstaller spec: Mesh Station as one folder with MeshStation.exe (build.ps1 runs it).
# The engine's scripts go in as files, not frozen modules: the app runs them as its own
# children (mesh_station.child_script), as `python mesh_bridge.py` would.
import os
import sys
from PyInstaller.utils.hooks import collect_all

ROOT = os.path.abspath(os.path.join(SPECPATH, "..", ".."))
WIN = sys.platform == "win32"

datas = [(os.path.join(ROOT, "static"), "static")]
for f in ("mesh_bridge.py", "mesh_scan.py", "mesh_feed.py", "mesh_uplink.py", "meshcore_bridge.py", "node_scan.py"):
    datas.append((os.path.join(ROOT, f), "."))
for f in ("fake_mesh_bridge.py", "fake_mesh_scan.py", "fake_meshcore_bridge.py", "fake_node_scan.py"):
    datas.append((os.path.join(ROOT, "tests", f), "tests"))
binaries, hidden = [], ["mesh", "mesh_convs", "mesh_stats", "webguard", "addons", "addons.mesh", "addons.meshcore",
                       # The BBS (2026-12-13): the add-on is imported by name (addons.bbs), so analysis misses it
                       "addons.bbs", "ms_bbs", "bbs_core", "bbs_seal", "bbs_fed", "bbs_rf", "listen_plan"]
# What the bridges and the scan import (not seen by analysis: they run from files).
for pkg in ["meshtastic", "meshcore", "bleak", "serial", "serial_asyncio_fast", "pycayennelpp", "Crypto",
            "pubsub", "google.protobuf", "yaml", "tabulate", "packaging"] + \
           (["winrt", "pystray", "PIL"] if WIN else []):
    try:
        d, b, h = collect_all(pkg)
    except Exception:
        continue
    datas += d; binaries += b; hidden += h

a = Analysis([os.path.join(SPECPATH, "mesh_station_app.py")], pathex=[ROOT], binaries=binaries, datas=datas,
             hiddenimports=hidden, excludes=["tkinter"] + ([] if WIN else ["pystray"]))
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="MeshStation",
          console=not WIN,            # Windows: a windowed app, so neither it nor its children open a console
          icon=os.path.join(SPECPATH, "MeshStation.ico") if WIN and os.path.exists(os.path.join(SPECPATH, "MeshStation.ico")) else None)
coll = COLLECT(exe, a.binaries, a.datas, name="MeshStation")
