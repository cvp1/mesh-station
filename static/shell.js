"use strict";

// Mesh Station's page shell: the one WebSocket, and the few things a Ranch
// Radio station page gives the Mesh panel (mesh.js): send(), the hello, the
// mesh events, the on/off switch and the notices. Everything else is mesh.js's.

let ws = null;
function send(m) { if (ws && ws.readyState === 1) ws.send(JSON.stringify(m)); }

(() => {
  let backoff = 500;
  let unread = 0;
  const baseTitle = document.title;

  function setConn(ok) {
    const c = $("#conn");
    c.className = `pill ${ok ? "pill-ok" : "pill-wait"}`;
    c.querySelector("b").textContent = c.title = ok ? "Connected" : "Reconnecting";
  }

  // A config the station could not start with (the node's add-on broken):
  // say so on the page rather than leave an empty screen.
  function problem(msg) {
    const el = $("#ms-problem");
    el.hidden = !msg;
    el.textContent = msg ? `Mesh: ${msg}` : "";
  }

  function title() { document.title = unread ? `(${unread}) ${baseTitle}` : baseTitle; }
  document.addEventListener("visibilitychange", () => { if (!document.hidden) { unread = 0; title(); } });

  function connect() {
    ws = new WebSocket(withToken("ws"));
    ws.onopen = () => { backoff = 500; setConn(true); };
    ws.onmessage = (e) => {
      const m = JSON.parse(e.data);
      if (m.t === "hello") {
        const cfg = m.config || {};
        $("#st-name").textContent = cfg.name || "Mesh Station";
        problem(cfg.error);
        mesh.hello(m.mesh, cfg);
      } else if (m.t === "mesh") {
        mesh.event(m);
        if (m.msg && !m.msg.mine && !m.msg.emoji && document.hidden) { unread++; title(); }
      } else if (m.t === "addon" && m.addon === "mesh") {
        mesh.power(m);
        problem(m.error);
      } else if (m.t === "notice") {
        toast(m.msg, m.level);
      }
    };
    ws.onclose = () => {
      setConn(false);
      setTimeout(connect, backoff);
      backoff = Math.min(backoff * 2, 8000);
    };
  }
  connect();
})();
