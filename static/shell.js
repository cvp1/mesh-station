"use strict";

// Mesh Station's page shell: the one WebSocket, and the few things a Ranch
// Radio station page gives the Mesh panel (mesh.js): send(), the hello, the
// mesh events, the on/off switch and the notices. Also the node picker
// (first run, or after Change node). Everything else is mesh.js's.

let ws = null;
function send(m) { if (ws && ws.readyState === 1) ws.send(JSON.stringify(m)); }

(() => {
  let backoff = 500;
  let unread = 0;
  let scanning = false;
  const KIND = { meshtastic: "Meshtastic", meshcore: "MeshCore" };
  const baseTitle = document.title;

  // The pill top right: the NODE's state, as the operator means "connected"
  // (2026-12-10: it said Connected, meaning this page's link to Mesh Station,
  // while the node itself was still connecting). While a node connects it
  // counts the seconds: a Meshtastic node sends its settings and its whole
  // node list first, which over Bluetooth can take a minute.
  let linkUp = false, cfgNow = {}, meshOff = false, downSince = null, tick = null;
  const SLOW_S = 120;

  function nodeState() {
    if (cfgNow.setup) return "setup";
    if (cfgNow.kind === "meshcore") {
      const d = addons.list().find((x) => x.name === "meshcore");
      if (!d || !d.on) return "off";
      return addons.tab("meshcore")?.dot === "ok" ? "up" : "down";
    }
    if (meshOff) return "off";
    return mesh.connected() ? "up" : "down";
  }

  function status() {
    const c = $("#conn");
    let cls = "pill-wait", text, title;
    const st = linkUp ? nodeState() : null;
    if (st === "down" && downSince == null) downSince = Date.now() / 1000;
    if (st !== "down") downSince = null;
    if (!linkUp) { text = "Reconnecting"; title = "This page has lost Mesh Station; it is trying again"; }
    else if (st === "setup") { text = "No node yet"; title = "Pick your node below"; }
    else if (st === "up") { cls = "pill-ok"; text = "Node connected"; title = "The node is connected and passing traffic to this page"; }
    else if (st === "off") { cls = "pill-bad"; text = "Node switched off"; title = "Switched off: the node is free for other apps"; }
    else {
      const s = Math.max(0, Math.round(Date.now() / 1000 - downSince));
      const mmss = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
      if (s < SLOW_S) {
        text = `Connecting to node · ${mmss}`;
        title = "A Meshtastic node sends its settings and node list first; over Bluetooth that can take a minute";
      } else {
        cls = "pill-bad";
        text = `Node not connected · ${mmss}`;
        title = "Check the cable or Bluetooth, and that no other app has the node (see the message beside the node's name)";
      }
    }
    c.className = `pill ${cls}`;
    c.querySelector("b").textContent = text;
    c.title = title;
    clearInterval(tick);
    tick = st === "down" ? setInterval(status, 1000) : null;
  }

  function setConn(ok) { linkUp = ok; status(); }

  // A node the station could not start with: say so on the page rather
  // than leave an empty screen.
  function problem(msg) {
    const el = $("#ms-problem");
    el.hidden = !msg;
    el.textContent = msg ? `Mesh: ${msg}` : "";
  }

  function title() { document.title = unread ? `(${unread}) ${baseTitle}` : baseTitle; }
  document.addEventListener("visibilitychange", () => { if (!document.hidden) { unread = 0; title(); } });

  // ---------- the node picker

  function setup(cfg) {
    const on = !!cfg.setup;
    $("#ms-setup").hidden = !on;
    $("#ms-change").hidden = on || !cfg.picked;
    $("#ms-addons").hidden = on || !(cfg.addons || []).length;
    $("#ms-bbs-btn").hidden = on || cfg.kind !== "meshtastic";
    if (on || cfg.kind !== "meshtastic") $("#ms-bbs").hidden = true;
    // A panel the station no longer runs (the BBS removed): hidden, not left stale.
    const names = new Set((cfg.addons || []).map((d) => d.name));
    for (const p of document.querySelectorAll("#ms-addons [data-addon]")) p.hidden = !names.has(p.dataset.addon);
    if (on) {
      $("#mesh").hidden = true;
      if (cfg.app) $("#ms-foot").textContent = "No node yet? Start menu › Mesh Station (demo) tries it with a simulated one.";
      if (cfg.platform === "win32") $("#ms-port").placeholder = "COM5, ble:MyNode_1a2b or tcp:192.168.1.50";
    }
  }

  function scanAnswer(out) {
    scanning = false;
    $("#ms-scan").disabled = false;
    $("#ms-scan").textContent = "Look again";
    // Bluetooth says which firmware a node runs (node_scan.py); a row from an
    // older scan without a kind is Meshtastic. USB can't tell: the row asks.
    const rows = [
      ...(out.ble || []).filter((r) => r.port).map((r) => ({ link: "Bluetooth", port: r.port, name: r.name,
        kind: r.kind || "meshtastic", detail: r.rssi != null ? `signal ${r.rssi} dBm` : "" })),
      ...(out.usb || []).map((r) => ({ link: "USB", port: r.port, name: r.name || r.device, kind: r.kind || null,
        detail: [r.maker, r.device].filter(Boolean).join(" · ") })),
    ];
    const errs = Object.entries(out.errors || {}).map(([k, v]) => `${k}: ${v}`);
    $("#ms-scan-note").textContent = rows.length
      ? `${rows.length} found${errs.length ? ` (${errs.join("; ")})` : ""}`
      : `Nothing found.${errs.length ? ` ${errs.join("; ")}.` : ""} Check the cable or that Bluetooth is on, then look again.`;
    const buttons = (r, i) => (r.kind
      ? `<button class="chip on" type="button" data-use="${i}" data-kind="${esc(r.kind)}">Use this</button>`
      : `<span class="ms-ask">Its firmware:</span>` + Object.entries(KIND).map(([k, label]) =>
        `<button class="chip on" type="button" data-use="${i}" data-kind="${k}" title="Use it as a ${label} node">${label}</button>`).join(""));
    $("#ms-found").innerHTML = rows.map((r, i) =>
      `<div class="ms-node"><span class="ms-kind">${esc(r.link)}${r.kind ? `<br>${esc(KIND[r.kind] || r.kind)}` : ""}</span>` +
      `<span class="ms-what"><b>${esc(r.name || r.port)}</b><span>${esc(r.detail)}</span></span>` +
      buttons(r, i) + `</div>`).join("");
    for (const b of document.querySelectorAll("#ms-found [data-use]")) {
      const r = rows[+b.dataset.use];
      b.onclick = () => use(r.port, r.name, b.dataset.kind);
    }
  }

  function use(port, name, kind) {
    $("#ms-scan-note").textContent = `Connecting to ${name || port}…`;
    send({ t: "setup_use", port, name: name || "", kind: kind || "meshtastic" });
  }

  $("#ms-scan").onclick = () => {
    if (scanning) return;
    scanning = true;
    $("#ms-scan").disabled = true;
    $("#ms-scan-note").textContent = "Looking (about 10 seconds)…";
    $("#ms-found").innerHTML = "";
    send({ t: "setup_scan" });
  };
  $("#ms-manual-form").onsubmit = (e) => {
    e.preventDefault();
    const v = $("#ms-port").value.trim();
    if (v) use(v, "", $("#ms-kind").value);
  };
  $("#ms-change").onclick = () => {
    if (confirm("Disconnect this node and pick another?")) send({ t: "setup_change" });
  };

  // ---------- the socket

  function connect() {
    ws = new WebSocket(withToken("ws"));
    ws.onopen = () => { backoff = 500; setConn(true); };
    ws.onmessage = (e) => {
      const m = JSON.parse(e.data);
      if (m.t === "hello") {
        const cfg = m.config || {};
        cfgNow = cfg;
        meshOff = !!m.mesh?.off;
        downSince = cfg.node_changed && !m.mesh?.status?.connected ? cfg.node_changed : null;
        $("#st-name").textContent = cfg.name || "Mesh Station";
        problem(cfg.error);
        setup(cfg);
        if (!cfg.setup) mesh.hello(m.mesh, cfg);           // a MeshCore node: cfg.mesh is false, the Mesh panel hides
        if (!cfg.setup) addons.hello(cfg.addons, m.addons);   // MeshCore's panel, or the BBS's
        status();
      } else if (m.t === "bbs_settings") {
        window.bbsSettings?.show(m);
      } else if (m.t === "setup") {
        if (m.scan) scanAnswer(m.scan);
      } else if (m.t === "mesh") {
        mesh.event(m);
        if (m.status || m.select) status();
        if (m.msg && !m.msg.mine && !m.msg.emoji && document.hidden) { unread++; title(); }
      } else if (m.t === "addon" && m.addon === "mesh") {
        mesh.power(m);
        if ("on" in m) meshOff = !m.on;
        problem(m.error);
        status();
      } else if (m.t === "addon") {
        addons.event(m);                                    // MeshCore's panel or the BBS's (static/addons/)
        if ("on" in m && m.addon === "meshcore") problem(m.error);   // the BBS's says so in its own panel
        status();
      } else if (m.t === "notice") {
        toast(m.msg, m.level);
        if (m.level === "warn" && !$("#ms-setup").hidden) $("#ms-scan-note").textContent = m.msg;
      }
    };
    ws.onclose = () => {
      setConn(false);
      setTimeout(connect, backoff);
      backoff = Math.min(backoff * 2, 8000);
    };
  }
  addons.setHost({ place: (name, panel) => $("#ms-addons").append(panel), changed: () => {} });
  connect();
})();
