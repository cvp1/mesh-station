"""The BBS on Mesh Station: its settings from the page's form, and joining a
post-office hub, without hand-editing JSON (2026-12-13).

The BBS is Ranch Radio's add-on (addons/bbs.py, vendored), run on this
station's own node: "node": "mesh". There it answers only DMs that are a
whole BBS command (bbs_core is_command); a friend's ordinary message is
untouched and gets no reply. Its mail and key live in the state dir (on
Windows, under %LOCALAPPDATA%, inside the user's profile, which is what
bbs_seal trusts there instead of Unix modes).

Settings (STATE_DIR/bbs.json, written by the page; a config file's "bbs"
block wins over it and the page can't change it):
    {"name": "Ridge BBS", "info": "...", "sysops": ["!0000beef"],
     "post_office": {"name": "ridge", "hub": "hub1", "hub_addr": "hub.example.org:7470"}}
No Winlink: Mesh Station has no Pat, so a peer's "winlink" block is never
made here.

Post offices (Ranch Radio's hub model, SPEC 7.1): this one is always
dial-only. It opens no port; it dials its hub every minute, hands over its
mail and takes what waits for it. The hub's operator makes an invite code
(`ranch-radio post-office invite`); join() takes it, keeps the pair's key
in STATE_DIR/post-office/<hub>.key, and gives back a reply code for the hub
to finish with. The codes are Ranch Radio's own (ranch_radio/post_office.py,
RRPO1.), so either side can be either app: decode, _encode and _reply_tag
are copied from there and must stay the same.
"""

import base64
import hashlib
import hmac
import json
import os
import re

import bbs_core
import bbs_fed
import bbs_seal

SETTINGS_FILE = "bbs.json"
CODE_PREFIX = "RRPO1."
HOSTPORT = re.compile(r"^\[?[A-Za-z0-9.:_-]+\]?:\d{1,5}$")
NAME_MAX, INFO_MAX = 40, 200
SYSOPS_MAX = 20


class BbsError(ValueError):
    """Something the operator fixes on the form; the message says what."""


# --- the codes (ranch_radio/post_office.py: keep these the same)

def _encode(d):
    return CODE_PREFIX + base64.urlsafe_b64encode(json.dumps(d, separators=(",", ":")).encode()).decode().rstrip("=")


def decode(code):
    code = "".join(str(code).split())          # pasted with line breaks: fine
    if not code.startswith(CODE_PREFIX):
        raise BbsError("that isn't a post-office code (they start RRPO1.)")
    try:
        raw = code[len(CODE_PREFIX):]
        d = json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
    except ValueError:
        raise BbsError("that code is damaged; copy it again, whole") from None
    if not isinstance(d, dict) or d.get("v") != 1 or d.get("kind") not in ("invite", "reply"):
        raise BbsError("that code is from a newer or older version; ask for a new one")
    return d


def _reply_tag(key, iid, name, addr):
    return hmac.new(key, f"rrpo-reply|v1|{iid}|{name}|{addr or '-'}".encode(), hashlib.sha256).hexdigest()


def _addr_ok(v):
    return bool(v) and bool(HOSTPORT.match(str(v))) and 0 < int(str(v).rpartition(":")[2]) < 65536


# --- settings

def load(state_dir):
    """The page's saved settings, {} when there are none. One that can't be
    read is said (BbsError), never quietly replaced by a new BBS."""
    path = os.path.join(state_dir, SETTINGS_FILE)
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        raise BbsError(f"{path} can't be read ({e}); fix or move it aside") from None
    if not isinstance(d, dict):
        raise BbsError(f"{path} isn't a JSON object; fix or move it aside")
    return d


def save(state_dir, d):
    os.makedirs(state_dir, exist_ok=True)
    path = os.path.join(state_dir, SETTINGS_FILE)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1, sort_keys=True)
    os.replace(path + ".tmp", path)


def remove(state_dir):
    """The BBS off this station: its settings kept aside, never deleted (and
    its mailbox and key stay where they are, for a BBS set up again)."""
    path = os.path.join(state_dir, SETTINGS_FILE)
    if os.path.exists(path):
        os.replace(path, path + ".old")


def checked(values, old=None):
    """The form's VALUES as settings, checked; BbsError naming the field.
    The post office's hub stays as joined (only join() sets it)."""
    if not isinstance(values, dict):
        raise BbsError("settings: an object")
    out = {}
    name = " ".join(str(values.get("name") or "").split())
    if len(name) > NAME_MAX:
        raise BbsError(f"Name: at most {NAME_MAX} characters")
    if name:
        out["name"] = name
    info = " ".join(str(values.get("info") or "").split())
    if len(info.encode()) > INFO_MAX:
        raise BbsError(f"About: at most {INFO_MAX} bytes (one mesh message)")
    if info:
        out["info"] = info
    raw = values.get("sysops") or []
    if isinstance(raw, str):
        raw = raw.replace(",", " ").split()
    if not isinstance(raw, list) or len(raw) > SYSOPS_MAX:
        raise BbsError(f"Sysops: up to {SYSOPS_MAX} node ids")
    sysops = []
    for s in raw:
        s = str(s).strip().lower()
        if s and not s.startswith("!"):
            s = "!" + s
        if not bbs_core.NODE_ID.match(s):
            raise BbsError(f"Sysops: {str(s)[:20]!r} isn't a node id (like !0000beef)")
        if s not in sysops:
            sysops.append(s)
    if sysops:
        out["sysops"] = sysops
    po = str(values.get("po_name") or "").strip()
    old_po = dict((old or {}).get("post_office") or {})
    if po:
        if not bbs_fed.PO_NAME.match(po):
            raise BbsError("Post office name: up to 16 letters, digits, - or _ (e.g. ridge)")
        if old_po.get("hub") and po.lower() != str(old_po.get("name", "")).lower():
            raise BbsError("Post office name: the hub knows this post office by its name; leave the hub first")
        out["post_office"] = {**old_po, "name": po}
    elif old_po.get("hub"):
        raise BbsError("Post office name: needed while joined to a hub (leave the hub first)")
    return out


def block(settings, state_dir):
    """The add-on's block (addons/bbs.py) for SETTINGS on this station: the
    shared node, its files in STATE_DIR, a dial-only post office."""
    b = {"node": "mesh", "db": os.path.join(state_dir, "bbs.sqlite"),
         "key": os.path.join(state_dir, "bbs-mail.key")}
    for k in ("name", "info", "sysops"):
        if settings.get(k):
            b[k] = settings[k]
    po = settings.get("post_office") or {}
    if po.get("name"):
        b["post_office"] = {"name": po["name"], "peers": []}
        if po.get("hub"):
            b["post_office"]["peers"] = [{"name": po["hub"], "addr": po["hub_addr"],
                                          "key": key_path(state_dir, po["hub"])}]
            b["post_office"]["route"] = po["hub"]          # mail for any other post office goes by the hub
    return b


def key_path(state_dir, hub):
    return os.path.join(state_dir, "post-office", f"{hub}.key")


def view(settings, state_dir):
    """What the form shows: the settings, never a key."""
    po = settings.get("post_office") or {}
    return {"name": settings.get("name", ""), "info": settings.get("info", ""),
            "sysops": settings.get("sysops", []), "po_name": po.get("name", ""),
            "hub": po.get("hub"), "hub_addr": po.get("hub_addr")}


def join(settings, code, state_dir):
    """Take a hub's invite CODE: (new settings, reply code for the hub's
    operator). The pair's key is written before the settings change, and
    an existing key file for that hub with another key is refused."""
    po = dict(settings.get("post_office") or {})
    if not po.get("name"):
        raise BbsError("Name this post office first (Post office name), then join")
    d = decode(code)
    if d["kind"] != "invite":
        raise BbsError("that's a reply code: it goes to the hub that made the invite, not here")
    hub = str(d.get("po", ""))
    if not bbs_fed.PO_NAME.match(hub) or not re.fullmatch(r"[0-9a-f]{8}", str(d.get("id", ""))):
        raise BbsError("that code is damaged; copy it again, whole")
    if hub.lower() == po["name"].lower():
        raise BbsError(f"the hub is called {hub} too; rename this post office first")
    try:
        key = base64.b64decode(d["key"], validate=True)
    except (KeyError, ValueError, TypeError):
        raise BbsError("that code is damaged; copy it again, whole") from None
    if len(key) != bbs_seal.KEY_BYTES or not _addr_ok(d.get("addr")):
        raise BbsError("that code is damaged; copy it again, whole")
    if po.get("hub") and po["hub"].lower() != hub.lower():
        raise BbsError(f"this post office already uses the hub {po['hub']}; leave it first")
    path = key_path(state_dir, hub)
    try:
        have, _ = bbs_seal.store_key(path, key)
        if have != key or bbs_seal.load_key(path)[0] != key:
            raise BbsError(f"{path} already holds another key (an earlier link with {hub}); move it aside first")
    except bbs_seal.SealError as e:
        raise BbsError(str(e)) from None
    po.update(hub=hub, hub_addr=d["addr"])
    reply = _encode({"v": 1, "kind": "reply", "id": d["id"], "po": po["name"], "addr": None,
                     "tag": _reply_tag(key, d["id"], po["name"], None)})
    return {**settings, "post_office": po}, reply


def leave(settings, state_dir):
    """Off the hub: the peer goes from the settings; its key file is kept
    aside (renamed .old), so the hub's operator must invite again."""
    po = dict(settings.get("post_office") or {})
    hub = po.pop("hub", None)
    po.pop("hub_addr", None)
    if hub:
        path = key_path(state_dir, hub)
        if os.path.exists(path):
            os.replace(path, path + ".old")
    return {**settings, "post_office": po} if po.get("name") else {k: v for k, v in settings.items()
                                                                    if k != "post_office"}
