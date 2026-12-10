#!/usr/bin/env python3
"""mesh_station.py's pure parts, on any OS (Windows' own paths faked here).

Covers: what the node picker accepts as a node (and refuses); on Windows a
bare COMn becomes usb:SERIAL (the bridge can't see COMn as a file) and one
with no serial number is refused, saying so; elsewhere ports pass unchanged;
the packaged app runs only its own bundled scripts as children; the state
dir on Windows is under LOCALAPPDATA.

    python3 tests/host_unit_test.py
"""
import os
import sys
from types import SimpleNamespace
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import mesh_station as ms  # noqa: E402

fails = 0


def check(name, got, want):
    global fails
    ok = got == want
    fails += not ok
    print(f"{'ok  ' if ok else 'FAIL'}  {name:62} got {got!r}" + ("" if ok else f" want {want!r}"))


ok = lambda s: bool(ms.PORT_SPEC.fullmatch(s))   # noqa: E731
for s in ("COM5", "/dev/ttyACM0", "/dev/cu.usbmodem1101", "usb:1A2B3C4D5E6F7A8B", "ble:MyNode_1a2b",
          "tcp:192.168.1.50", "tcp:mesh.local:4403", "usb:1A2B3C4D5E6F7A8B,ble:MyNode_1a2b"):
    check(f"a node: {s}", ok(s), True)
for s in ("", "rm -rf /", "ble:has space", "/dev/../etc/passwd x", "tcp:", "COM5;calc", "a,b,c,d,e",
          "ble:A,ble:B,ble:C,ble:D,ble:E", "http://x"):
    check(f"not a node: {s!r}", ok(s), False)

ports = [SimpleNamespace(device="COM5", serial_number="1A2B3C4D5E6F7A8B"),
         SimpleNamespace(device="COM7", serial_number=None)]
fake_lp = SimpleNamespace(comports=lambda: ports)
with mock.patch.object(ms, "WINDOWS", True), mock.patch.dict(sys.modules, {"serial.tools.list_ports": fake_lp,
                                                                            "serial.tools": SimpleNamespace(list_ports=fake_lp)}):
    check("Windows: COM5 becomes its usb:SERIAL", ms.windows_ports("COM5"), "usb:1A2B3C4D5E6F7A8B")
    check("  case and a Bluetooth fallback kept", ms.windows_ports("com5,ble:NODE_1"), "usb:1A2B3C4D5E6F7A8B,ble:NODE_1")
    try:
        ms.windows_ports("COM7")
        check("  a COM port with no serial number: refused", "accepted", "ValueError")
    except ValueError as e:
        check("  a COM port with no serial number: refused, saying why", "no USB serial number" in str(e), True)
    try:
        ms.windows_ports("COM9")
        check("  a COM port not plugged in: refused", "accepted", "ValueError")
    except ValueError as e:
        check("  a COM port not plugged in: refused", "plugged in" in str(e), True)
    with mock.patch.dict(os.environ, {"LOCALAPPDATA": r"C:\Users\x\AppData\Local"}):
        check("Windows: state under LOCALAPPDATA", ms.default_state_dir(), os.path.join(r"C:\Users\x\AppData\Local", "MeshStation"))
with mock.patch.object(ms, "WINDOWS", False):
    check("elsewhere: ports unchanged", ms.windows_ports("/dev/ttyACM0,ble:N"), "/dev/ttyACM0,ble:N")

ran = []
with mock.patch.object(ms, "FROZEN", True), mock.patch("runpy.run_path", lambda p, run_name: ran.append(p)), \
        mock.patch.object(sys, "argv", list(sys.argv)), mock.patch.object(sys, "path", list(sys.path)):
    check("packaged: its bridge runs as a child", ms.child_script(["app", str(ms.HERE / "mesh_bridge.py"), "COM5"]), True)
    check("  with the bridge's own arguments", sys.argv[1:], ["COM5"])
    check("  a script outside the bundle: not run", ms.child_script(["app", "/tmp/evil.py"]), False)
    check("  a bundled file that is not a child script: not run", ms.child_script(["app", str(ms.HERE / "mesh_station.py")]),
          False)
    check("  an ordinary option: not a script", ms.child_script(["app", "--demo"]), False)
    check("  only the bridge ran", [os.path.basename(p) for p in ran], ["mesh_bridge.py"])
check("not packaged: never a child script", ms.child_script(["python", str(ms.HERE / "mesh_bridge.py")]), False)

print("\nPASS" if not fails else f"\n{fails} FAILED")
sys.exit(1 if fails else 0)
