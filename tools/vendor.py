#!/usr/bin/env python3
"""Keep Mesh Station's copy of Ranch Radio's Mesh code in step with Ranch Radio.

Mesh Station is Ranch Radio's Mesh tab on its own. The engine, its bridge,
the page's Mesh panel and their tests are Ranch Radio's files: VENDORED
lists them, each with the sha256 it was copied at and the Ranch Radio
commit. Nothing here edits them; a fix goes to Ranch Radio first and comes
back with `pull`. A few are "patched": copied, then a named replacement
applied (the page test starts this server, not Ranch Radio's), and every
replacement must still find its text, or the pull stops and says which.

    tools/vendor.py check              every vendored file still matches its recorded hash (CI; no network)
    tools/vendor.py diff  [RR]         which files Ranch Radio has changed since the copy
    tools/vendor.py pull  [RR]         copy them again from a Ranch Radio checkout and record the new hashes

RR defaults to $RANCH_RADIO or ~/ranch-radio.
"""
import hashlib
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = os.path.join(ROOT, "VENDORED")

# Copied byte for byte.
FILES = [
    "mesh.py", "mesh_convs.py", "mesh_stats.py", "mesh_bridge.py", "mesh_feed.py", "mesh_uplink.py",
    "mesh_scan.py", "webguard.py", "addons/__init__.py", "addons/mesh.py",
    "static/common.js", "static/theme.js", "static/themes.css", "static/app.css", "static/station.css",
    "static/chat.css", "static/chat.js", "static/basemaps.js", "static/meshmap.js", "static/mesh.js",
    "static/auth.js",
    "tests/fake_mesh_bridge.py", "tests/fake_mesh_scan.py", "tests/testkit.py", "tests/cdp_browser.py",
    "tests/mesh_convs_test.py", "tests/mesh_stats_test.py", "tests/mesh_names_test.py",
    "tests/mesh_kept_nodes_test.py", "tests/mesh_resend_test.py", "tests/mesh_auto_trace_test.py",
    "tests/mesh_scan_test.py",
    # MeshCore (2026-12-10): Ranch Radio's MeshCore tab is an add-on panel (static/addons.js)
    "meshcore_bridge.py", "addons/meshcore.py", "static/addons.js", "static/addons/meshcore.js",
    "static/addons/meshcore.css",
    "tests/fake_meshcore_bridge.py", "tests/meshcore_bridge_logic_test.py", "tests/meshcore_bridge_test.py",
    "tests/meshcore_wifi_first_test.py", "tests/meshcore_wifi_test.py", "tools/meshcore_wifi.py",
    # The BBS (2026-12-13): Ranch Radio's BBS add-on on this station's own node ("node": "mesh").
    # bbs_rf.py and listen_plan.py are imported by addons/bbs.py; their Winlink path never runs here (no Pat).
    "bbs_core.py", "bbs_seal.py", "bbs_fed.py", "bbs_rf.py", "listen_plan.py", "addons/bbs.py",
    "static/addons/bbs.js", "static/addons/bbs.css",
    "tests/fake_bbs_bridge.py", "tests/bbs_shared_node_test.py", "tests/bbs_seal_windows_test.py",
    "tests/bbs_core_test.py", "tests/bbs_fed_test.py",
]

# Copied, then each (old, new) replaced exactly once.
_START_OLD = '''    args = [sys.executable, "server.py", "--sim", "--no-audio", "--listen", str(WEB), "--rigctl-port", "0",
            "--addons-state", os.path.join(TMP, "addons.json")]   # never the real ~/.local/state one
    if mesh:
        adds = os.path.join(TMP, "addons.json")
        with open(adds, "w") as f:                 # Mesh is an add-on: the server takes it from a file
            json.dump({"mesh": {"port": "/dev/null", "python": sys.executable, "bridge": "tests/fake_mesh_bridge.py",
                                "keys": [f"HomeNet={KEY}"], "log": ""}}, f)
        args += ["--addons", adds]
'''
_START_NEW = '''    # Mesh Station (tools/vendor.py patch): this server, its node from a config file;
    # without one (mesh=False) it starts on the node picker.
    conf = os.path.join(TMP, "mesh-station.json")
    with open(conf, "w") as f:
        json.dump({"mesh": {"port": "/dev/null", "python": sys.executable, "bridge": "tests/fake_mesh_bridge.py",
                            "keys": [f"HomeNet={KEY}"], "log": ""}} if mesh else {}, f)
    args = [sys.executable, "mesh_station.py", "--config", conf, "--listen", "127.0.0.1", "--http-port", str(WEB),
            "--state-dir", os.path.join(TMP, "state" if mesh else "state-none")]   # never the real state dir
'''
_NOMESH_OLD = '''        b.wait("document.querySelector('#conn b')?.textContent === 'Connected'")
        check("no mesh on the server: no panel", b.js(f"({VISIBLE})('#mesh')"), False)
'''
_NOMESH_NEW = '''        b.wait("document.querySelector('#conn b')?.textContent === 'No node yet'")   # the pill says the node's state
        check("no mesh on the server: no panel", b.js(f"({VISIBLE})('#mesh')"), False)
        check("  the node picker instead (Mesh Station)", bool(b.wait(f"({VISIBLE})('#ms-setup')")), True)
'''
# The MeshCore tests start Ranch Radio's radio server with the add-on; here, this server
# with the same {"meshcore": {...}} file as its config.
_MC_PAGE_OLD = '''server = subprocess.Popen([sys.executable, "server.py", "--sim", "--no-audio", "--listen", str(web),
                           "--rigctl-port", "0", "--addons", CFG, "--addons-state", os.path.join(TMP, "state.json")],'''
_MC_PAGE_NEW = '''server = subprocess.Popen([sys.executable, "mesh_station.py", "--config", CFG, "--listen", "127.0.0.1",
                           "--http-port", str(web), "--state-dir", TMP],   # Mesh Station (tools/vendor.py patch)'''
_MC_ADDON_OLD = '''    p = subprocess.Popen([sys.executable, "server.py", "--sim", "--no-audio", "--listen", str(WEB),
                          "--rigctl-port", "0", "--addons", CFG, "--addons-state", STATE],'''
_MC_ADDON_NEW = '''    p = subprocess.Popen([sys.executable, "mesh_station.py", "--config", CFG, "--listen", "127.0.0.1",
                          "--http-port", str(WEB), "--state-dir", os.path.dirname(STATE)],   # Mesh Station (vendor.py patch)'''
PATCHED = {
    "tests/mesh_page_test.py": [(_START_OLD, _START_NEW), (_NOMESH_OLD, _NOMESH_NEW)],
    "tests/meshcore_page_test.py": [(_MC_PAGE_OLD, _MC_PAGE_NEW)],
    "tests/meshcore_addon_test.py": [(_MC_ADDON_OLD, _MC_ADDON_NEW)],
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def rr_dir(argv):
    d = os.path.expanduser(argv[0] if argv else os.environ.get("RANCH_RADIO", "~/ranch-radio"))
    if not os.path.isfile(os.path.join(d, "mesh.py")):
        raise SystemExit(f"vendor: {d} is not a Ranch Radio checkout (no mesh.py)")
    return d


def build(rr, rel):
    """The bytes this repo should hold for rel, from Ranch Radio's copy."""
    with open(os.path.join(rr, rel), "rb") as f:
        data = f.read()
    for old, new in PATCHED.get(rel, []):
        text = data.decode()
        if text.count(old) != 1:
            raise SystemExit(f"vendor: {rel}: a patch's text is no longer in Ranch Radio's copy "
                             f"(found {text.count(old)} times); update PATCHED in tools/vendor.py:\n{old[:200]}")
        data = text.replace(old, new).encode()
    return data


def load():
    try:
        with open(MANIFEST) as f:
            return json.load(f)
    except FileNotFoundError:
        return {"ranch_radio_commit": None, "files": {}}


def check():
    m, bad = load(), []
    for rel in FILES + list(PATCHED):
        want = m["files"].get(rel)
        try:
            with open(os.path.join(ROOT, rel), "rb") as f:
                got = sha(f.read())
        except FileNotFoundError:
            got = None
        if got != want:
            bad.append(rel)
    if bad:
        print("Vendored files edited here (fix in Ranch Radio, then `tools/vendor.py pull`):")
        for b in bad:
            print("  " + b)
        return 1
    print(f"ok: {len(FILES) + len(PATCHED)} vendored files match Ranch Radio {m['ranch_radio_commit']}")
    return 0


def diff(rr):
    m, changed = load(), []
    for rel in FILES + list(PATCHED):
        if sha(build(rr, rel)) != m["files"].get(rel):
            changed.append(rel)
    print("\n".join(changed) if changed else "nothing changed in Ranch Radio's Mesh files")
    return 0


def pull(rr):
    m = load()
    for rel in FILES + list(PATCHED):
        data = build(rr, rel)
        path = os.path.join(ROOT, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        m["files"][rel] = sha(data)
    m["ranch_radio_commit"] = subprocess.run(["git", "-C", rr, "rev-parse", "HEAD"], capture_output=True,
                                             text=True).stdout.strip() or None
    m["files"] = dict(sorted(m["files"].items()))
    with open(MANIFEST, "w") as f:
        json.dump(m, f, indent=1)
        f.write("\n")
    print(f"pulled {len(m['files'])} files from Ranch Radio {m['ranch_radio_commit']}")
    return 0


def main(argv):
    if not argv or argv[0] not in ("check", "diff", "pull"):
        raise SystemExit(__doc__)
    if argv[0] == "check":
        return check()
    rr = rr_dir(argv[1:])
    return diff(rr) if argv[0] == "diff" else pull(rr)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
