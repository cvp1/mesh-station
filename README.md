<p align="center">
  <img src="docs/images/banner.svg" alt="Mesh Station: your Meshtastic or MeshCore node on every screen in the house" width="100%">
</p>

<p align="center">
  <a href="https://github.com/cvp1/mesh-station/releases"><b>Download for Windows</b></a> ·
  <a href="#macos">macOS</a> ·
  <a href="#linux">Linux</a> ·
  <a href="#a-beginners-guide">Beginner's guide</a> ·
  <a href="#meshcore">MeshCore</a> ·
  <a href="#when-something-isnt-working">Help</a>
</p>

Mesh Station puts your [Meshtastic](https://meshtastic.org) or [MeshCore](https://meshcore.io) node on a web page.
Plug the node into one computer, and every phone, tablet and laptop in the house
can read the mesh, send messages, see who's out there on a map, and check how
the mesh is doing, all from a browser. There's nothing to install on each device,
and everyone shares one radio.

![Mesh Station: conversations on the left, the chat in the middle, the nodes and the map on the right](docs/images/hero.png)

<table>
<tr>
<td width="50%"><img src="docs/images/picker.png" alt="First run: Mesh Station looks for your node and you pick it"><br><b>It finds your node.</b> Plug it in, click <i>Look for nodes</i>, pick yours. No port names to type.</td>
<td width="50%"><img src="docs/images/map.png" alt="The map: each node, who hears whom, and how well"><br><b>See the mesh.</b> Every node you've heard, who hears whom, and how strongly, on a topo map.</td>
</tr>
<tr>
<td width="50%"><img src="docs/images/health.png" alt="Health: traffic, channel load, and what looks wrong"><br><b>Know what's wrong.</b> Health counts the traffic and calls out a chatty node, or a single relay everything depends on.</td>
<td width="50%" align="center"><img src="docs/images/phone.png" alt="Mesh Station on a phone" width="45%"><br><b>On your phone too.</b> Open the same address on any device on your Wi-Fi.</td>
</tr>
</table>

## What you get

- **Messages.** Channels and direct messages, replies and emoji reactions.
  Delivery ticks show what arrived. A long message goes out in parts, a dropped
  one is sent again by itself, and unread counts agree on every device.
- **Nodes and map.** Every node your radio has heard, even after the radio
  forgets it. Tap one to message it, trace the route to it, or ask for its
  position, battery or neighbours.
- **Health.** Traffic per node and per minute, how busy the channel is over 24
  hours, and plain-English findings.
- **Settings.** Your node's name, role, region, radio and position settings,
  checked before they're saved. Risky changes ask first.
- **History.** Kept on the computer, so a page opened tomorrow still shows
  today's conversation.

## A beginner's guide

New to Meshtastic? Here's the whole path, from a node in a box to messages on
your phone.

### 1. What you need

- **A Meshtastic node.** A small LoRa radio board, such as a Heltec, LilyGO,
  RAK WisBlock or Seeed device. Here's the [list of supported devices](https://meshtastic.org/docs/hardware/devices/).
- **A USB data cable.** Many cables only charge. If your computer doesn't see
  the node, try a different cable first.
- **A computer that stays on:** Windows 10 or 11, a Mac, or Linux (a Raspberry Pi
  works). Mesh Station runs here.
- **Your home Wi-Fi.** Phones and tablets reach Mesh Station over it.

### 2. Get the node ready

If the node is brand new:

1. Open the [Meshtastic Web Flasher](https://flasher.meshtastic.org) in Chrome
   or Edge, plug in the node, and install the latest firmware.
2. Set your **region** before anything else. A new node won't transmit until
   it knows where it is (US, EU_868, and so on). You can do this later in Mesh
   Station: **Settings › LoRa › Region**.

Already using the node with the Meshtastic phone app? Fine, but close that app
(or switch off its Bluetooth) first. A node talks to one app at a time.

### 3. Install Mesh Station

<a id="windows"></a>
**Windows**

1. Download `MeshStation-Setup-….exe` from the [latest release](https://github.com/cvp1/mesh-station/releases).
2. Run it. You don't need administrator rights. Windows may say *"Windows
   protected your PC"* because the installer isn't signed yet: click **More
   info**, then **Run anyway**.
3. Leave **Start with Windows** ticked if this computer will host the node. Mesh
   Station then waits in the tray (by the clock) and keeps the node connected.

<a id="macos"></a>
**macOS**

1. Install Python 3.12 or newer from [python.org](https://www.python.org/downloads/)
   (or `brew install python`).
2. In Terminal:
   ```sh
   git clone https://github.com/cvp1/mesh-station.git
   cd mesh-station
   ./install.sh
   ./mesh-station
   ```
3. If you'll use Bluetooth, allow Terminal to use Bluetooth when macOS asks.

<a id="linux"></a>
**Linux** (Debian, Ubuntu, Raspberry Pi OS)

```sh
sudo apt install -y git python3 python3-venv
sudo usermod -aG dialout $USER     # lets you use the USB port; log out and back in once
git clone https://github.com/cvp1/mesh-station.git
cd mesh-station
./install.sh
./mesh-station
```

### 4. Connect your node

Mesh Station opens on **Connect your Meshtastic node**. (On a Mac or Linux,
open <http://localhost:8740> in your browser.)

1. Plug the node in with the USB cable. For Bluetooth, pair it first in your
   computer's Bluetooth settings. The PIN is shown on the node's screen, or
   it's `123456` on nodes without one.
2. Click **Look for nodes**.
3. Click **Use this** next to your node.

In a few seconds the header says **Connected** and your node's name. Mesh
Station remembers it, so next time it connects by itself. To use a different
node later, click **Change node** at the top.

### 5. Send your first message

Pick **LongFast** (the default public channel) on the left, type a message and
press **Send**. Then watch the ticks:

| Tick | Means |
|---|---|
| ✓? | Sent, waiting to hear back |
| ✓ | Another node passed it on |
| ✓✓ | Delivered (direct messages) |
| ✗ | Not delivered. Mesh Station often tries again by itself (a countdown shows); otherwise press **Retry** |

### 6. Open it on your phone

On any phone, tablet or laptop on the same Wi-Fi, open:

```
http://<the computer's name or address>:8740
```

- **Windows:** right-click the tray icon › **Open on another device…** shows
  the exact address. The first time, Windows asks whether to let Mesh Station
  through the firewall: allow it on **private networks**.
- **Mac:** the name is in System Settings › General › Sharing (it ends in
  `.local`), e.g. `http://my-mac.local:8740`.

Tip: on a phone, use **Add to Home Screen** to get an app icon.

### Try it without a node

Start menu › **Mesh Station (demo)** on Windows, or `./mesh-station --demo` on a
Mac or Linux. It runs a simulated node, and nothing goes on the air.

<a id="meshcore"></a>
## MeshCore

[MeshCore](https://meshcore.io) is a different LoRa mesh from Meshtastic.
The two don't hear each other, so you pick the one your friends and neighbours
use. Mesh Station drives either kind of node, one at a time.

![A MeshCore companion in Mesh Station: its channels, the nodes it has heard, repeaters, and the map](docs/images/meshcore.png)

**What you need:** a node running MeshCore's **companion** firmware (the kind
that pairs with a phone app, not a repeater or room server). Install it with the
[MeshCore Flasher](https://meshcore.io/flasher) in Chrome or Edge. Choose
the **USB** companion to use the cable, or the **Bluetooth** one for Bluetooth,
and Wi-Fi on boards that have it.

**Connect it:**

1. Close the MeshCore phone app, or turn off its Bluetooth. Like Meshtastic, a
   companion talks to one app at a time.
2. In Mesh Station, click **Look for nodes**.
   - **Bluetooth:** your node shows as **MeshCore-*its name***, marked
     *MeshCore*. Click **Use this**. Pair it in your computer's Bluetooth
     settings first if it asks for a PIN.
   - **USB:** USB can't tell which firmware a board runs, so the row asks. Click
     **MeshCore**.
   - **Wi-Fi:** open **Enter it yourself**, choose **MeshCore**, and type
     `tcp:` plus its address and port 5000, e.g. `tcp:192.168.1.50:5000`.
3. The MeshCore panel opens on your node. Next time Mesh Station connects to it
   by itself. **Change node** switches back to a Meshtastic node, or to another
   MeshCore one.

**What you get:** channels and direct messages, every node your companion has
heard, a map, and an **Advert** button that announces you to the mesh. For
repeaters and room servers: log in, then check their status, battery,
neighbours and clock, or send them commands. **Settings** has the node's name,
location and radio, with the recommended USA/Canada preset one click away.

## A BBS on your node

Your Meshtastic node can also be a small **BBS**: a mailbox and bulletin board
that people on the mesh use by sending your node a direct message from any
Meshtastic app. Click **BBS** at the top, give it a name, and click **Save and
start**. That's all it needs.

- It answers **only** messages that are a whole BBS command (`?` lists them).
  A friend's ordinary DM stays in your chat and gets no reply.
- Commands and the BBS's answers stay out of your chat.
- Mail is sealed in the Mesh Station folder. Back up `bbs-mail.key` there:
  without it, the mail kept so far can't be read.
- The BBS panel shows who has mail (counts, never the words), the bulletins,
  and what was asked of it lately. **Switch off** in its Settings stops it.

**Mail to other BBSes (optional).** Give your BBS a **Post office name**, save,
then paste an invite code from a post-office hub's operator and click **Join**.
Send the reply code it shows back to them. Your post office dials the hub every
minute; it opens no port on your network.

The BBS is Ranch Radio's (see `addons/bbs.py`). Mesh Station runs it without
Winlink, so mail between post offices goes over the internet only.

## When something isn't working

| What you see | What to do |
|---|---|
| *Look for nodes* finds nothing on USB | Try another cable (many only charge) and another USB port. On Windows, some boards need a USB driver: CP210x (Silicon Labs) or CH9102/CH340 (WCH). On Linux, check you're in the `dialout` group and have logged out and back in. |
| It takes a minute to connect | Normal for the first connection, especially over Bluetooth: a Meshtastic node sends its settings and every node it knows before it's ready. The pill at the top right counts the seconds. Over a USB cable it's usually faster. If it still says **Node not connected** after two minutes, check the rows below. |
| *Not connected: port busy* | Another program has the node. Close the Meshtastic app, the web client, or any serial monitor. |
| Bluetooth node found, but it never connects | Pair it in your computer's Bluetooth settings first, and turn off Bluetooth on your phone's Meshtastic app. |
| The phone can't open the page | Make sure the phone is on the same Wi-Fi (not a guest network). On Windows, allow Mesh Station through the firewall on private networks. |
| Messages show ✗ | No other node heard you. Check **Settings › LoRa › Region**, raise the antenna, or move the node near a window. Health shows what your node hears. |
| I want the phone app back | Click **Switch off** in Mesh Station. That frees the node until you switch it on again. |
| A MeshCore node on USB never connects | It needs the **USB** companion firmware. The Bluetooth build doesn't talk over the cable. Reflash it with the USB companion, or connect over Bluetooth. |
| I picked the wrong firmware for a USB node | Click **Change node**, then pick the same board with the other button. |

Still stuck? [Open an issue](https://github.com/cvp1/mesh-station/issues) and
say what you see.

---

## For tinkerers

### Naming the node yourself

```sh
./mesh-station scan                           # what is in reach (opens nothing, sends nothing)
./mesh-station --node /dev/cu.usbmodem1101    # USB (Linux: /dev/ttyACM0, Windows: COM5)
./mesh-station --node usb:1A2B3C4D5E6F7A8B    # USB by serial number: survives a port change
./mesh-station --node ble:MyNode_1a2b         # Bluetooth
./mesh-station --node tcp:192.168.1.50        # a node on Wi-Fi
```

### Config file

For more than one node, a lock, or MQTT, use a JSON file:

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
- `radios`: up to four more nodes, each with its own history. A switcher on the
  page picks one.
- `keys`: a private channel's key file, to show "key ✓" when the node's key
  matches. The key itself never reaches a page.
- `auth`: `open` (default) lets every page on the network operate. In
  `readonly-lan`, a page can watch but can't send or change anything until it
  unlocks with the token. The token is a file only you can read, at least 12
  characters, and the server won't start otherwise. On Windows, the file must
  be in your own user profile.
- `bbs`: a BBS block, as Ranch Radio's (the top of `addons/bbs.py`), in place of
  the page's BBS settings. It always runs on this node (`"node": "mesh"`), with its
  mailbox and key in the state folder unless the block names others. A node with a
  `feed` can't host it: the feed would publish the commands' words.
- `feed`, `uplink`, `auto_trace`, `auto_resend`: as in Ranch Radio's Mesh add-on
  (see the top of `addons/mesh.py`). Automatic traceroutes are off by default,
  because they transmit on their own.

### MeshCore in a config file

```json
{"meshcore": {"port": "tcp:192.168.1.50:5000,ble:MeshCore-Ridge",
              "presets": [{"label": "Local", "freq": 910.525, "bw": 62.5, "sf": 7, "cr": 5}],
              "logins": {"a1b2c3d4e5f6": "~/.config/mesh-station/repeater-password"}}}
```

`port` tries Wi-Fi first and falls back to Bluetooth. `logins` keeps a
repeater's password in a file, read only when you log in. Or use
`./mesh-station --kind meshcore --node /dev/ttyUSB0`, and
`./mesh-station --demo --kind meshcore` for a simulated companion. A config
names one kind of node: a `mesh` block (Meshtastic) or a `meshcore` block, not both.

`tools/meshcore_wifi.py /dev/ttyUSB0` puts a companion with Wi-Fi on your
network from its USB port, without showing the password. Note that its TCP
port has no login, so use a network you trust.

### Where things are kept

`~/.local/state/mesh-station/` (Windows: `%LOCALAPPDATA%\MeshStation`): the
message history, the node you picked, the log, and the BBS's sealed mailbox,
its key (`bbs-mail.key`) and settings. Private channels' messages
are stored there unencrypted, in files only you can read. They stay after an
uninstall.

### Run it all the time

On Windows, use the installer's **Start with Windows**. On macOS, a LaunchAgent
running `/path/to/mesh-station` with `KeepAlive`. On Linux, a systemd user unit
with the same `ExecStart` and `Restart=always`. `GET /healthz` says `ok: false`
when the node has been away for two minutes, or connected and silent for
thirty, so a monitor can tell you.

### How it relates to Ranch Radio

Mesh Station is the Mesh and MeshCore tabs of [Ranch Radio](https://github.com/cvp1/ranch-radio)
(a browser control panel for ham radio transceivers) on its own, for people who
want the mesh without a radio station around it. The engine, the page's Mesh
panel and their tests are Ranch Radio's files, unchanged: `VENDORED` records each
one's hash and the commit it came from. `mesh_station.py`, `static/index.html`,
`static/shell.*`, `app/` and the tests not listed in `VENDORED` are this repo's own.

```sh
tools/vendor.py check     # nothing vendored was edited here (CI runs this)
tools/vendor.py diff      # what Ranch Radio has changed since
tools/vendor.py pull      # take it, then ./tests/run.sh
```

A fix to the engine goes to Ranch Radio first, then comes here with `pull`.

### Building and testing

```sh
./tests/run.sh                       # every test; the page tests need Chrome or Chromium
tools/screenshots.py docs/images     # this README's pictures, from the demo
```

Windows: `app\windows\build.ps1` builds `MeshStation.exe` and the installer
(Python 3.12+ and Inno Setup 6). CI builds and smoke-tests it on every push.

## License

MIT. Meshtastic® is a registered trademark of Meshtastic LLC. Mesh Station is
an independent project, not affiliated with Meshtastic or MeshCore.
