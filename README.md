# Mesh Station

A browser page for your Meshtastic node. Plug the node into a Mac or a Linux
machine (or name it on Bluetooth or Wi-Fi), and any phone, tablet or laptop on
your network gets its channels, direct messages, node list, map, Health view
and settings. No app to install on each device; one node, shared by everyone
in the house.

![The demo: channels and DMs on the left, the conversation, the node list and map on the right](docs/images/demo.png)

```
node ──USB / Bluetooth / Wi-Fi──> this machine (Mesh Station) ──LAN──> browser(s)
```

It is the Mesh tab of [Ranch Radio](https://github.com/cvp1/ranch-radio) on its
own, for people who want the mesh without a ham radio station around it.

## Windows

Download `MeshStation-Setup-<version>.exe` and run it. No administrator
rights needed. It installs for you, adds Mesh Station to the Start menu, and
(by default) starts it with Windows, in the tray, so the node stays connected.

- **First run:** the window asks for your node. Plug it in with a USB cable (or
  pair it in Windows Bluetooth settings first), click **Look for nodes**, then
  **Use this**.
- **The tray icon:** Open; the address for phones and other computers; Start
  with Windows; Quit. Closing the window leaves the node connected.
- **Other devices:** the first time, Windows asks whether to let Mesh Station
  through the firewall. Allow it on **private networks**.
- **Start menu › Mesh Station (demo)** tries it with a simulated node.
- Some boards need a USB driver on Windows (CP210x or CH9102 for many Heltec
  and LilyGO boards); nRF52 boards (RAK4631, T114, T-Echo) need none.
- History is kept in `%LOCALAPPDATA%\MeshStation`, also after an uninstall.

Building it yourself: `app\windows\build.ps1` on Windows (Python 3.12+ and
Inno Setup 6). CI builds the installer on every push (`windows` job).

## macOS and Linux

You need Python 3.12 or newer.

```sh
./install.sh                    # makes .venv with aiohttp and meshtastic
./mesh-station --demo           # a simulated node: try the page with no hardware
```

Open `http://<this machine>:8740/` from any device on your network.

Then your own node: `./mesh-station` with no node opens on a picker that
looks for it. Or name it:

```sh
./mesh-station scan                           # what is in reach (opens nothing, sends nothing)
./mesh-station --node /dev/cu.usbmodem1101    # USB (Linux: /dev/ttyACM0, Windows: COM5)
./mesh-station --node usb:1A2B3C4D5E6F7A8B    # USB by serial number: survives a port change
./mesh-station --node ble:MyNode_1a2b         # Bluetooth (pair it first)
./mesh-station --node tcp:192.168.1.50        # a node on Wi-Fi
```

A node takes one client at a time. While Mesh Station holds it, the phone app
can't connect to it; **Switch off** on the page frees it.

## What you get

- **Messages.** Channels and direct messages, replies, emoji reactions,
  delivery ticks, a long text sent as parts, automatic resend when the mesh
  drops one (with Cancel), unread counts that agree on every device.
- **Nodes and map.** Every node the radio has heard, kept after the radio drops
  it from its own short list; who hears whom (NeighborInfo, traceroutes); a
  node's card to message it, trace it, ask for its position, telemetry or
  neighbours, favorite, ignore or remove it.
- **Health.** What the node hears: traffic per node and per minute, channel
  load over 24 hours, and what looks wrong (a chatty node, a relay doing
  all the work).
- **Settings.** The node's owner, role, LoRa, position and the rest, checked
  before they are written; risky ones ask first.
- **History.** Kept on this machine across restarts
  (`~/.local/state/mesh-station/`; Windows: `%LOCALAPPDATA%\MeshStation`). Private channels are stored in clear there,
  readable only by you.
- **Health check.** `GET /healthz` says `ok: false` when the node has been away
  for two minutes, or connected and silent for thirty.

## Config file

The command line covers one node. For more, a JSON file:

```json
{
  "name": "Ranch Mesh",
  "http_port": 8740,
  "auth": {"mode": "readonly-lan", "token_file": "~/.config/mesh-station/token"},
  "mesh": {
    "port": "usb:1A2B3C4D5E6F7A8B,ble:MyNode_1a2b",
    "label": "MediumFast",
    "keys": ["MyChannel=~/.config/mesh-station/keys/mychannel"],
    "radios": [{"label": "LongFast", "port": "/dev/cu.usbmodem2101"}]
  }
}
```

```sh
./mesh-station --config mesh-station.json
```

- `port`: comma-separate several to try in order (a cable first, else Bluetooth).
- `radios`: up to four more nodes, each with its own history; a switcher on the
  page picks one.
- `keys`: a private channel's key file, to show "key ✓" when the node's key
  matches. The key itself never reaches a page.
- `auth`: `open` (default) lets every page on the network operate. In
  `readonly-lan`, a page can watch but not send or change anything until it
  unlocks with the token (a file only you can read, at least 12 characters;
  the server will not start otherwise; on Windows, a file in your own profile).
- `feed`, `uplink`, `auto_trace`, `auto_resend`: as in Ranch Radio's Mesh
  add-on (see the top of `addons/mesh.py`). Automatic traceroutes are off by
  default: they transmit on their own.

## Run it all the time

macOS: a LaunchAgent running `/path/to/mesh-station --config /path/to/mesh-station.json`
with `KeepAlive`. Linux: a systemd user unit with the same `ExecStart` and
`Restart=always`. Watch `http://localhost:8740/healthz` from whatever monitors
your network.

## How it relates to Ranch Radio

The engine (`mesh.py` and its bridge), the page's Mesh panel and their tests
are Ranch Radio's files, unchanged. `VENDORED` records each one's hash and
the Ranch Radio commit it came from; `mesh_station.py`, `static/index.html`,
`static/shell.*`, `app/` and the tests not in `VENDORED` are this repo's own.

```sh
tools/vendor.py check     # nothing vendored was edited here (CI runs this)
tools/vendor.py diff      # what Ranch Radio has changed since
tools/vendor.py pull      # take it, then ./tests/run.sh
```

A fix to the engine goes to Ranch Radio first, then comes here with `pull`.

## Tests

```sh
./tests/run.sh            # the vendor check, the engine's tests, the full page test (needs Chrome), the host's
```

## License

MIT, as Ranch Radio.
