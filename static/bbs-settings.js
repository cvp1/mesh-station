"use strict";

// The BBS's settings form (mesh_station.py _bbs_command, ms_bbs.py): name,
// about line, sysops, post-office name, and joining a hub by invite code.
// The server answers every bbs_* with {"t": "bbs_settings", values, set,
// fixed, reply}; shell.js hands that to show(). Nothing here holds a key:
// the invite code goes to the server, and only the reply code comes back.
// Uses common.js ($, esc) and shell.js (send).

(() => {
  const box = $("#ms-bbs"), btn = $("#ms-bbs-btn");

  function open(on) {
    box.hidden = !on;
    btn.setAttribute("aria-expanded", String(on));
    if (on) send({ t: "bbs_get" });
  }
  btn.onclick = () => open(box.hidden);
  $("#ms-bbs-close").onclick = () => open(false);

  function show(m) {
    const v = m.values || {};
    $("#ms-bbs-name").value = v.name || "";
    $("#ms-bbs-info").value = v.info || "";
    $("#ms-bbs-sysops").value = (v.sysops || []).join(" ");
    $("#ms-bbs-po").value = v.po_name || "";
    $("#ms-bbs-fixed").hidden = !m.fixed;
    for (const el of box.querySelectorAll("input, button[type=submit], #ms-bbs-remove, #ms-bbs-leave")) {
      el.disabled = !!m.fixed;
    }
    $("#ms-bbs-save").textContent = m.set ? "Save" : "Save and start";
    $("#ms-bbs-remove").hidden = !m.set;
    $("#ms-bbs-note").textContent = m.set ? "" : "No BBS on this node yet.";
    $("#ms-bbs-hub").hidden = !m.set || !v.po_name;
    $("#ms-bbs-hub-state").textContent = v.hub
      ? `Joined to ${v.hub} (${v.hub_addr}). This post office dials it every minute; nobody dials in.`
      : "Not joined. Ask a hub's operator for an invite code, then paste it here.";
    $("#ms-bbs-join-form").hidden = !!v.hub;
    $("#ms-bbs-leave").hidden = !v.hub;
    $("#ms-bbs-reply").hidden = !m.reply;
    if (m.reply) $("#ms-bbs-reply-code").value = m.reply;
  }

  $("#ms-bbs-form").onsubmit = (e) => {
    e.preventDefault();
    send({ t: "bbs_save", values: { name: $("#ms-bbs-name").value, info: $("#ms-bbs-info").value,
                                     sysops: $("#ms-bbs-sysops").value, po_name: $("#ms-bbs-po").value } });
  };
  $("#ms-bbs-remove").onclick = () => {
    if (confirm("Remove the BBS from this node? Its mail and key are kept in the Mesh Station folder.")) {
      send({ t: "bbs_remove" });
    }
  };
  $("#ms-bbs-join-form").onsubmit = (e) => {
    e.preventDefault();
    const code = $("#ms-bbs-code").value.trim();
    if (code) send({ t: "bbs_join", code });
    $("#ms-bbs-code").value = "";
  };
  $("#ms-bbs-leave").onclick = () => {
    if (confirm("Leave the hub? Mail to other post offices stops until a hub invites you again.")) {
      send({ t: "bbs_leave" });
    }
  };

  window.bbsSettings = { show };
})();
