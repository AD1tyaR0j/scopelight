"use strict";
// Conversation sync: one project = one client conversation (emails + WhatsApp), nothing else.
// Keys are made and kept in this browser; the server only ever holds ciphertext it cannot read.

const SYNC_DB = "scopelight-sync";
const syncState = { config: null, projects: [], open: null, timer: 0, busy: new Set() };

/* ---------- tiny IndexedDB helpers (CryptoKey objects can be stored, private keys stay non-extractable) ---------- */
function idb(name, store) {
  return new Promise((res, rej) => {
    const o = indexedDB.open(name, 1);
    o.onupgradeneeded = () => o.result.createObjectStore(store);
    o.onsuccess = () => res(o.result); o.onerror = () => rej(o.error);
  });
}
async function idbAll() {
  const db = await idb(SYNC_DB, "projects");
  return new Promise((res, rej) => { const r = db.transaction("projects").objectStore("projects").getAll(); r.onsuccess = () => res(r.result || []); r.onerror = () => rej(r.error); });
}
async function idbPut(p) {
  const db = await idb(SYNC_DB, "projects");
  return new Promise((res, rej) => { const tx = db.transaction("projects", "readwrite"); tx.objectStore("projects").put(p, p.id); tx.oncomplete = res; tx.onerror = () => rej(tx.error); });
}
async function idbDel(id) {
  const db = await idb(SYNC_DB, "projects");
  return new Promise((res) => { const tx = db.transaction("projects", "readwrite"); tx.objectStore("projects").delete(id); tx.oncomplete = res; });
}

/* ---------- crypto ---------- */
const hex = (buf) => [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
const b64 = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf)));
const unb64s = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
function randomId(n = 26) {
  const a = "abcdefghijklmnopqrstuvwxyz0123456789", r = crypto.getRandomValues(new Uint8Array(n));
  return [...r].map((x) => a[x % 36]).join("");
}
async function newKeys() {
  const pair = await crypto.subtle.generateKey({ name: "RSA-OAEP", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: "SHA-256" },
    false, ["encrypt", "decrypt"]);  // the private key can never be exported from this browser
  return { privateKey: pair.privateKey, publicKey: b64(await crypto.subtle.exportKey("spki", pair.publicKey)) };
}
async function openEnvelope(priv, env) {
  const raw = await crypto.subtle.decrypt({ name: "RSA-OAEP" }, priv, unb64s(env.k));
  const key = await crypto.subtle.importKey("raw", raw, "AES-GCM", false, ["decrypt"]);
  const pt = await crypto.subtle.decrypt({ name: "AES-GCM", iv: unb64s(env.iv) }, key, unb64s(env.ct));
  return JSON.parse(new TextDecoder().decode(pt));
}
const sha = async (s) => hex(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)));

/* ---------- server calls ---------- */
async function register(p) {
  const r = await api("/api/sync/projects", { id: p.id, public_key: p.publicKey, key_hash: await sha(p.syncKey) });
  if (r.address && r.address !== p.address) { p.address = r.address; await idbPut(p); }
}

const msgKey = (m) => `${m.channel}|${m.iso || m.time}|${m.sender}|${m.text.slice(0, 200)}`;
async function addMessages(p, msgs) {
  const have = new Set(p.messages.map(msgKey));
  let added = 0;
  for (const m of msgs) { const k = msgKey(m); if (!have.has(k) && m.text.trim()) { p.messages.push(m); have.add(k); added++; } }
  p.messages.sort((a, b) => (a.iso || "").localeCompare(b.iso || ""));
  if (p.messages.length > 3000) p.messages = p.messages.slice(-3000);
  return added;
}

async function syncProject(p, { quiet = false } = {}) {
  if (!syncState.config?.enabled || syncState.busy.has(p.id)) return 0;
  syncState.busy.add(p.id);
  try {
    await register(p);  // idempotent; heals a server that restarted
    const { messages } = await api(`/api/sync/projects/${p.id}/fetch`, { sync_key: p.syncKey });
    const done = [], fresh = [];
    for (const m of messages) {
      try {
        const mail = await openEnvelope(p.privateKey, m.envelope);
        if (/forwarding-noreply@google\.com/i.test(mail.email || "")) {  // Gmail asks to confirm auto-forwarding
          const full = mail.messages.map((x) => x.text).join(" ");
          const code = (full.match(/confirmation code[:\s#]*(\d{6,12})/i) || [])[1];
          const url = (full.match(/https:\/\/[\w.-]*\.google\.com\/[^\s<>"]+/i) || [])[0];
          p.notice = code
            ? `Gmail forwarding confirmation code: ${code}. Paste it in Gmail to finish setting up the filter.`
            : "Gmail sent a forwarding confirmation: approve it in Gmail's forwarding settings.";
          if (url) p.noticeUrl = url;
        } else {
          for (const x of mail.messages) {
            if (x.forwarder && x.email && !p.myEmails.includes(x.email)) p.myEmails.push(x.email);  // you forwarded it: that address is yours
            fresh.push({ channel: "email", sender: x.sender, email: x.email, iso: x.iso || mail.date, time: fmtTime(x.iso || mail.date),
              text: x.text, subject: mail.subject, kind: "text" });
          }
        }
        done.push(m.id);
      } catch { /* not for this key: leave it */ }
    }
    const added = await addMessages(p, fresh);
    p.lastSync = Date.now(); p.unread = (p.unread || 0) + added;
    await idbPut(p);
    if (done.length) await api(`/api/sync/projects/${p.id}/ack`, { sync_key: p.syncKey, ids: done });
    if (added && state.source?.project === p.id) { await reviewProject(p.id); toast(`${added} new message${added > 1 ? "s" : ""} synced: brief updated`); }
    else if (added && !quiet) toast(`${added} new message${added > 1 ? "s" : ""} in ${p.name}`);
    return added;
  } catch (e) { if (!quiet) toast(e.message); return 0; }
  finally { syncState.busy.delete(p.id); renderSync(); }
}
const fmtTime = (iso) => { try { return new Date(iso).toLocaleString([], { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }); } catch { return iso || ""; } };

/* ---------- WhatsApp into a project ---------- */
async function addWhatsApp(p, file) {
  if (file.size > 15 * 1024 * 1024) { toast("That file is over 15 MB"); return; }
  const data_b64 = await fileToB64(file);
  const r = await api("/api/chat-import", { filename: file.name, data_b64, use_llm: $("#use-llm").checked });
  const added = await addMessages(p, r.messages.filter((m) => m.text).map((m) => ({ channel: "whatsapp", sender: m.sender, iso: m.iso, time: m.time, text: m.text, kind: m.kind })));
  if (!p.whatsappName && r.client) p.whatsappName = r.client;
  await idbPut(p); renderSync();
  toast(added ? `${added} WhatsApp message${added > 1 ? "s" : ""} added to ${p.name}` : "No new WhatsApp messages");
  if (state.source?.project === p.id || added) await reviewProject(p.id);
}

/* ---------- review the whole conversation ---------- */
async function reviewProject(id, client) {
  const p = syncState.projects.find((x) => x.id === id);
  if (!p) return;
  const theirs = p.messages.filter((m) => !(m.email && p.myEmails.includes(m.email)));
  if (!theirs.length) { toast("No client messages yet: sync or add the WhatsApp chat first"); return; }
  if (!client) {  // the client: whoever (not you) wrote most
    const n = {}; theirs.forEach((m) => { n[m.sender] = (n[m.sender] || 0) + 1; });
    client = p.client && n[p.client] ? p.client : Object.keys(n).sort((a, b) => n[b] - n[a])[0];
  }
  const r = await api("/api/conversation", { client, use_llm: $("#use-llm").checked,
    messages: p.messages.map((m) => ({ sender: m.sender, time: m.time || fmtTime(m.iso), iso: m.iso, text: m.text.slice(0, 20000), kind: m.kind || "text", channel: m.channel })) });
  p.client = r.client; p.unread = 0; await idbPut(p);
  state.source = { kind: "chat", project: p.id, file: { name: p.name }, data: r };
  showImported(r.review);
  closeSync();
}
window.reviewSyncedProject = reviewProject;
window.syncProjectNow = async (id) => { const p = syncState.projects.find((x) => x.id === id); if (!p) return;
  if (!syncState.config?.enabled) { toast("Email sync is not set up on this server"); return; }
  const n = await syncProject(p); if (!n) toast("No new messages"); };

/* =========================================================================
   UI: dialog with project list and project detail
   ========================================================================= */
const dlg = document.createElement("dialog");
dlg.className = "sync-dlg"; dlg.setAttribute("aria-labelledby", "sync-h");
document.body.appendChild(dlg);
dlg.addEventListener("click", (e) => { if (e.target === dlg) closeSync(); });
function closeSync() { if (dlg.open) dlg.close(); }

async function openSync(projectId) {
  syncState.open = projectId || null;
  renderSync({ force: true });
  if (!dlg.open) dlg.showModal();
  syncState.projects.forEach((p) => syncProject(p, { quiet: true }));
}

function renderSync({ force = false } = {}) {
  if (!dlg.open && !dlg.dataset.ready) { dlg.dataset.ready = "1"; }
  if (!force && !dlg.open) return;
  if (!force && dlg.contains(document.activeElement) && document.activeElement.matches("input, textarea, select")) return;
  const p = syncState.projects.find((x) => x.id === syncState.open);
  dlg.innerHTML = `<div class="sync-in">
    <div class="sync-top"><h2 id="sync-h">${p ? `<button type="button" class="chip" id="sy-back">←</button> ${esc(p.name)}` : "Synced conversations"}</h2>
      <button type="button" class="icon-btn" id="sy-x" aria-label="Close">✕</button></div>
    ${p ? projectView(p) : listView()}</div>`;
  dlg.querySelector("#sy-x").onclick = closeSync;
  dlg.querySelector("#sy-back")?.addEventListener("click", () => { syncState.open = null; renderSync({ force: true }); });
  wire(p);
}

function listView() {
  const off = !syncState.config?.enabled;
  return `
    <p class="small muted">Each project syncs <b>one conversation</b>: only the emails you send to its private address and the WhatsApp chat you add. Scopelight never signs in to your email or WhatsApp. Messages are encrypted for this browser before they are stored.</p>
    ${off ? `<p class="sync-warn">Email sync is not set up on this server yet, so projects can hold WhatsApp chats only. (Server: set INBOUND_ADDRESS and INBOUND_SECRET.)</p>` : ""}
    <ul class="sync-list">${syncState.projects.map((p) => {
      const e = p.messages.filter((m) => m.channel === "email").length, w = p.messages.length - e;
      return `<li><button type="button" class="sync-row" data-open="${p.id}">
        <span class="sync-av" aria-hidden="true">${esc((p.name[0] || "?").toUpperCase())}</span>
        <span class="sync-meta"><b>${esc(p.name)}</b><span class="small muted">📧 ${e} · 💬 ${w} · ${p.lastSync ? "synced " + ago(p.lastSync) : "not synced yet"}</span></span>
        ${p.unread ? `<span class="sync-badge">${p.unread} new</span>` : ""}${syncState.busy.has(p.id) ? `<span class="spin" aria-label="Syncing"></span>` : ""}</button></li>`;
    }).join("") || `<li class="muted small">No projects yet.</li>`}</ul>
    <form id="sy-new" class="sync-new">
      <h3>New project</h3>
      <label>Client or project name<input id="sy-name" required maxlength="60" placeholder="e.g. Meera, yoga studio site"></label>
      <label>Your email address <span class="muted">(optional: tells your messages apart)</span><input id="sy-me" type="email" maxlength="120" placeholder="you@example.com"></label>
      <button type="submit" class="primary">Create project</button>
    </form>`;
}

function projectView(p) {
  const on = syncState.config?.enabled;
  const last = p.messages.slice(-40).reverse();
  return `
    ${p.notice ? `<p class="sync-warn">🔔 ${esc(p.notice)}${p.noticeUrl ? ` <a href="${esc(p.noticeUrl)}" target="_blank" rel="noopener">Confirm ↗</a>` : ""} <button type="button" class="chip" id="sy-dismiss">Done</button></p>` : ""}
    <div class="sync-ways">
      <section class="sync-way"><h3>📧 Email</h3>${on ? `
        <p class="small">This project's private address. Only mail sent to it is synced:</p>
        <div class="link-row"><input readonly value="${esc(p.address || "registering…")}" aria-label="Project address"><button type="button" class="primary" id="sy-copy">Copy</button></div>
        <details open><summary class="small"><b>Three ways to use it</b> (pick one)</summary><ol class="small sync-steps">
          <li><b>BCC it</b> on every email you send the client. Their replies come back when they reply to all, or forward them.</li>
          <li><b>Forward the thread</b> to it (Gmail: ⋮ → Forward all). Each email in the thread becomes its own message.</li>
          <li><b>Auto-forward only this client</b>: Gmail → Settings → Filters → From: <i>client@email</i> → Forward to this address. Gmail sends a confirmation code; it shows up here.</li>
        </ol></details>` : `<p class="small muted">Email sync is not set up on this server yet.</p>`}
      </section>
      <section class="sync-way"><h3>💬 WhatsApp</h3>
        <p class="small">WhatsApp → the chat → ⋮ → More → <b>Export chat</b>.</p>
        <ul class="small sync-steps"><li><b>Android:</b> install Scopelight (browser menu → Install app), then choose <b>Scopelight</b> in the share sheet.</li>
          <li><b>Any device:</b> save the file and add it here. Re-add it later: only new messages are merged.</li></ul>
        <label class="imp-btn"><input type="file" id="sy-wa" accept=".txt,.zip,text/plain,application/zip" hidden>💬 Add WhatsApp chat</label>
      </section>
    </div>
    <div class="sync-actions">
      <button type="button" class="primary" id="sy-review" ${p.messages.length ? "" : "disabled"}>Review this conversation (${p.messages.length})</button>
      ${on ? `<button type="button" id="sy-now">${syncState.busy.has(p.id) ? "Syncing…" : "Sync now"}</button>` : ""}
      <button type="button" class="chip" id="sy-del">Delete project</button>
    </div>
    <h3 class="sync-h3">Conversation <span class="muted small">${p.lastSync ? "· synced " + ago(p.lastSync) : ""}</span></h3>
    <ol class="sync-tl">${last.map((m) => `<li class="${m.email && p.myEmails.includes(m.email) ? "me" : ""}">
      <span class="sync-ch" title="${m.channel}">${m.channel === "email" ? "📧" : m.kind === "voice" ? "🎤" : m.kind === "image" ? "🖼️" : "💬"}</span>
      <div><span class="small muted"><b>${esc(m.sender)}</b> · ${esc(m.time || fmtTime(m.iso))}${m.subject ? ` · ${esc(m.subject)}` : ""}</span>
      <p>${esc(m.text.length > 280 ? m.text.slice(0, 280) + "…" : m.text)}</p></div></li>`).join("") || `<li class="muted small">Nothing yet. Send an email to the address above or add the WhatsApp chat.</li>`}</ol>`;
}
const ago = (t) => { const s = Math.round((Date.now() - t) / 1000); return s < 60 ? "just now" : s < 3600 ? `${Math.round(s / 60)} min ago` : s < 86400 ? `${Math.round(s / 3600)} h ago` : new Date(t).toLocaleDateString(); };

function wire(p) {
  dlg.querySelectorAll("[data-open]").forEach((b) => b.addEventListener("click", () => { syncState.open = b.dataset.open; renderSync({ force: true }); }));
  dlg.querySelector("#sy-new")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const name = $("#sy-name").value.trim(), me = $("#sy-me").value.trim().toLowerCase();
    if (!name) return;
    const keys = await newKeys();
    const np = { id: randomId(), name, myEmails: me ? [me] : [], privateKey: keys.privateKey, publicKey: keys.publicKey,
      syncKey: hex(crypto.getRandomValues(new Uint8Array(32))), messages: [], created: Date.now(), address: "" };
    await idbPut(np); syncState.projects.push(np); syncState.open = np.id; renderSync({ force: true });
    if (syncState.config?.enabled) { try { await register(np); renderSync({ force: true }); } catch (err) { toast(err.message); } }
    if (pendingShare) { const f = pendingShare; pendingShare = null; await addWhatsApp(np, f); }
  });
  if (!p) return;
  dlg.querySelector("#sy-copy")?.addEventListener("click", () => copy(p.address, "Address"));
  dlg.querySelector("#sy-now")?.addEventListener("click", () => syncProject(p));
  dlg.querySelector("#sy-review")?.addEventListener("click", () => reviewProject(p.id).catch((e) => toast(e.message)));
  dlg.querySelector("#sy-dismiss")?.addEventListener("click", async () => { p.notice = ""; p.noticeUrl = ""; await idbPut(p); renderSync({ force: true }); });
  dlg.querySelector("#sy-wa")?.addEventListener("change", (e) => { const f = e.target.files[0]; e.target.value = ""; if (f) addWhatsApp(p, f).catch((err) => toast(err.message)); });
  dlg.querySelector("#sy-del")?.addEventListener("click", async () => {
    if (!confirm(`Delete “${p.name}”? Its messages are removed from this browser and its address stops working.`)) return;
    try { if (syncState.config?.enabled) await api(`/api/sync/projects/${p.id}/delete`, { sync_key: p.syncKey }); } catch {}
    await idbDel(p.id); syncState.projects = syncState.projects.filter((x) => x.id !== p.id); syncState.open = null;
    if (state.source?.project === p.id) state.source.project = null;
    renderSync({ force: true });
  });
}

/* ---------- entry points ---------- */
const syncBtn = document.createElement("button");
syncBtn.type = "button"; syncBtn.className = "imp-btn"; syncBtn.id = "imp-sync";
syncBtn.innerHTML = `<span class="imp-ic" aria-hidden="true">🔗</span> Synced conversations <span class="sync-dot" hidden></span>`;
syncBtn.title = "Keep one client conversation (emails + WhatsApp) in sync with its brief";
document.querySelector(".import-row")?.insertBefore(syncBtn, document.querySelector(".import-row .hide-sm"));
syncBtn.addEventListener("click", () => openSync());

let pendingShare = null;
(async () => {
  try { syncState.config = await api("/api/sync/config"); } catch { syncState.config = { enabled: false }; }
  syncState.projects = await idbAll().catch(() => []);
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => {});

  const q = new URLSearchParams(location.search);
  if (q.get("shared")) {  // a WhatsApp chat shared from the phone's share sheet
    history.replaceState(null, "", "/app");
    if (q.get("shared") === "failed") toast("Sharing didn't reach Scopelight: open the app once, then share again");
    else {
      const rec = await new Promise((res) => { const o = indexedDB.open("scopelight-share", 1); o.onupgradeneeded = () => o.result.createObjectStore("files");
        o.onsuccess = () => { const r = o.result.transaction("files", "readwrite").objectStore("files"); const g = r.get("latest"); g.onsuccess = () => { r.delete("latest"); res(g.result); }; g.onerror = () => res(null); };
        o.onerror = () => res(null); });
      if (rec?.file) {
        const fname = (rec.name || rec.file.name || "").toLowerCase();
        const isMedia = /\.(opus|ogg|m4a|mp3|wav|aac|amr|webm|png|jpe?g|webp|pdf|docx)$/i.test(fname)
          || /^(audio|image)\//.test(rec.file.type || "");
        if (isMedia && window.importIntakeFile) {
          window.importIntakeFile(rec.file, null);
        } else {
          pendingShare = rec.file;
          await openSync();
          dlg.querySelector(".sync-in").insertAdjacentHTML("afterbegin", `<p class="sync-warn">💬 <b>${esc(rec.name)}</b> received. Pick the project it belongs to, or create one.</p>`);
          dlg.querySelectorAll("[data-open]").forEach((b) => b.addEventListener("click", async () => {
            const pr = syncState.projects.find((x) => x.id === b.dataset.open); const f = pendingShare; pendingShare = null;
            if (pr && f) await addWhatsApp(pr, f).catch((e) => toast(e.message));
          }, { once: true }));
        }
      }
    }
  }
  // keep projects fresh while the app is open
  const tick = async () => {
    if (document.hidden || !syncState.config?.enabled) return;
    for (const p of syncState.projects) await syncProject(p, { quiet: true });
    const unread = syncState.projects.reduce((n, p) => n + (p.unread || 0), 0);
    syncBtn.querySelector(".sync-dot").hidden = !unread;
  };
  tick(); setInterval(tick, 45000);
})();
