"use strict";
// Round 3: WhatsApp chat + voice-note import, document/screenshot intake with page citations,
// and proposals with client sign-off. Uses app.js / app-pro.js globals.

const MAX_FILE = 15 * 1024 * 1024;
const PROP_KEY = "scopelight-proposals";

/* ---------- link codec: deflate + base64url when the browser supports it ---------- */
const b64url = (bytes) => { let s = ""; for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, ""); };
async function packLink(obj) {
  const raw = new TextEncoder().encode(JSON.stringify(obj));
  if (typeof CompressionStream === "undefined") return "j" + b64url(raw);
  const buf = await new Response(new Blob([raw]).stream().pipeThrough(new CompressionStream("deflate-raw"))).arrayBuffer();
  return "z" + b64url(new Uint8Array(buf));
}
// sorted-key JSON: the same proposal always gives the same string
const canon = (v) => Array.isArray(v) ? `[${v.map(canon).join(",")}]`
  : v && typeof v === "object" ? `{${Object.keys(v).sort().map((k) => `${JSON.stringify(k)}:${canon(v[k])}`).join(",")}}` : JSON.stringify(v);

function fileToB64(file) {
  return new Promise((res, rej) => {
    const fr = new FileReader();
    fr.onload = () => res(String(fr.result).split(",", 2)[1] || "");
    fr.onerror = () => rej(new Error("Could not read the file"));
    fr.readAsDataURL(file);
  });
}

/* =========================================================================
   Import: chat or document
   ========================================================================= */
state.source = null;

async function importFile(file, kind) {
  if (!file) return;
  if (file.size > MAX_FILE) { toast("That file is over 15 MB"); return; }
  kind = kind || (/\.(zip)$/i.test(file.name) ? "chat"
    : /\.(opus|ogg|m4a|mp3|wav|aac|amr|webm)$/i.test(file.name) || (file.type || "").startsWith("audio/") ? "voice"
    : /\.(pdf|docx|png|jpe?g|webp)$/i.test(file.name) ? "doc" : null);
  if (!kind) {  // a .txt: chat export or plain text?
    const head = await file.slice(0, 4000).text();
    kind = /^\[?\d{1,4}[/.\-]\d{1,2}[/.\-]\d{1,4},?\s+\d{1,2}:\d{2}/m.test(head) ? "chat" : "doc";
  }
  const go = $("#go");
  go.disabled = true;
  go.innerHTML = `<span class="spin" aria-hidden="true"></span> ${kind === "chat" ? "Reading chat…" : kind === "voice" ? "Transcribing voice…" : "Reading document…"}`;
  try {
    const data_b64 = await fileToB64(file);
    const use_llm = $("#use-llm").checked;
    const r = kind === "chat"
      ? await api("/api/chat-import", { filename: file.name, data_b64, use_llm })
      : kind === "voice"
        ? await api("/api/voice-note", { filename: file.name, data_b64, use_llm })
        : await api("/api/document", { filename: file.name, data_b64, use_llm });
    state.source = { kind: kind === "chat" ? "chat" : "doc", file: { name: file.name, data_b64 }, data: r };
    showImported(r.review);
    toast(kind === "chat" ? `Chat imported: ${r.client}'s messages reviewed`
      : kind === "voice" ? `${file.name} transcribed & reviewed`
      : `${file.name} reviewed`);
  } catch (e) { toast(e.message); }
  finally { go.disabled = false; go.textContent = "Review request"; }
}

function showImported(review) {
  req.value = review.original.slice(0, 20000); req.dispatchEvent(new Event("input"));
  state.original = review.original;
  $("#reply").value = ""; $("#diff").innerHTML = "";
  render(review);
  $("#empty").hidden = true; $("#results").hidden = false;
  selectTab("tab-review");
  $("#results").scrollIntoView({ behavior: reduceMotion() ? "auto" : "smooth", block: "start" });
}

$("#imp-chat").addEventListener("change", (e) => { importFile(e.target.files[0], "chat"); e.target.value = ""; });
$("#imp-doc").addEventListener("change", (e) => { importFile(e.target.files[0], null); e.target.value = ""; });
$("#imp-voice")?.addEventListener("change", (e) => { importFile(e.target.files[0], "voice"); e.target.value = ""; });
const composer = document.querySelector(".composer");
["dragenter", "dragover"].forEach((t) => composer.addEventListener(t, (e) => {
  if ([...(e.dataTransfer?.types || [])].includes("Files")) { e.preventDefault(); composer.classList.add("dropping"); } }));
["dragleave", "drop"].forEach((t) => composer.addEventListener(t, () => composer.classList.remove("dropping")));
composer.addEventListener("drop", (e) => {
  const f = e.dataTransfer?.files?.[0];
  if (f) { e.preventDefault(); importFile(f, null); }
});
req.addEventListener("paste", (e) => {
  const item = [...(e.clipboardData?.items || [])].find((it) => it.kind === "file" && it.type.startsWith("image/"));
  const file = item?.getAsFile();
  if (!file) return;
  e.preventDefault();
  const ext = (file.type.split("/")[1] || "png").replace("jpeg", "jpg");
  importFile(new File([file], file.name || `screenshot.${ext}`, { type: file.type }), "doc");
});
window.importIntakeFile = importFile;

/* ---------- provenance: source card, markers in the original, tags on items ---------- */
const _renderBeforeIntake = render;
render = function (r) {  // eslint-disable-line no-global-assign
  _renderBeforeIntake(r);
  if (state.proposal && state.proposal._src !== r.original) {
    state.proposal = null;
    $("#pr-out").innerHTML = "";
  }
  const src = state.source && state.source.data.review.original === r.original ? state.source : null;
  if (!src) { if (state.source) state.source = null; $("#source").hidden = true; $("#orig-h").textContent = "Original request"; return; }
  if (src.kind === "chat") decorateChat(r, src.data); else decorateDoc(r, src.data);
};

function insertMarkers(markers) {  // [{pos, html}] at character offsets of #original's text
  const box = $("#original");
  const walker = document.createTreeWalker(box, NodeFilter.SHOW_TEXT);
  const nodes = []; let n, off = 0;
  while ((n = walker.nextNode())) { nodes.push([n, off]); off += n.nodeValue.length; }
  markers.sort((a, b) => b.pos - a.pos).forEach((m) => {  // last first, so earlier offsets stay valid
    const el = document.createElement("span"); el.className = "src-mark"; el.innerHTML = m.html;
    if (m.id) el.id = m.id;
    const hit = nodes.find(([node, o]) => m.pos >= o && m.pos < o + node.nodeValue.length);
    if (!hit) { box.appendChild(el); return; }
    const [node, o] = hit;
    if (node.parentNode === box) box.insertBefore(el, m.pos > o ? node.splitText(m.pos - o) : node);
    else box.insertBefore(el, node.parentNode);  // inside a highlight: put the marker before it
  });
}

function tagItems(label) {  // label(item) -> {text, target}
  document.querySelectorAll("#p-review .item").forEach((b) => {
    const it = state.review.items.find((i) => i.id === b.dataset.id);
    const t = it && label(it);
    if (!t) return;
    const top = b.querySelector(".top-line");
    top.insertAdjacentHTML("beforeend", `<span class="label prov">${esc(t)}</span>`);
  });
}

function decorateChat(r, d) {
  const msgs = d.messages;
  const mixed = msgs.some((m) => m.channel === "email");
  $("#orig-h").textContent = state.source.project ? `Synced conversation (${mixed ? "email + WhatsApp" : "WhatsApp"})` : "WhatsApp chat (client's messages)";
  const fromClient = msgs.filter((m) => m.from_client && m.start != null);
  const voice = msgs.filter((m) => m.kind === "voice");
  $("#source").hidden = false;
  $("#source").innerHTML = `
    <div class="src-top"><span class="src-ic" aria-hidden="true">${state.source.project ? "🔗" : "💬"}</span>
      <div><b>${esc(state.source.file.name)}</b>${state.source.project ? ` <button type="button" class="chip" id="src-sync">Sync now</button>` : ""}<p class="small muted">${msgs.length} messages · ${fromClient.length} from the client${voice.length ? ` · ${voice.length} voice note${voice.length > 1 ? "s" : ""} (${voice.filter((m) => m.text).length} transcribed)` : ""}</p></div>
      <label class="small src-who">Client is
        <select id="src-client">${d.participants.map((p) => `<option ${p === d.client ? "selected" : ""}>${esc(p)}</option>`).join("")}</select></label></div>
    ${d.superseded.length ? `<details class="src-sup" open><summary class="small"><b>${d.superseded.length}</b> earlier statement${d.superseded.length > 1 ? "s" : ""} replaced by later messages</summary>
      <ul>${d.superseded.map((s) => `<li class="small"><span class="label excluded">${esc(s.label)}</span> <s>${esc(s.value)}</s> <span class="muted">· ${esc(msgs[s.message]?.time || "")} · ${esc(s.reason)}</span></li>`).join("")}</ul></details>` : ""}`;
  $("#src-sync")?.addEventListener("click", () => window.syncProjectNow?.(state.source.project));
  $("#src-client").addEventListener("change", async (e) => {
    if (state.source.project) { window.reviewSyncedProject(state.source.project, e.target.value).catch((err) => toast(err.message)); return; }
    try {
      const nd = await api("/api/chat-import", { filename: state.source.file.name, data_b64: state.source.file.data_b64,
        client: e.target.value, use_llm: $("#use-llm").checked });
      state.source.data = nd; showImported(nd.review);
    } catch (err) { toast(err.message); }
  });
  const icon = (m) => (m.channel === "email" ? "📧 " : m.kind === "voice" ? "🎤 " : m.kind === "image" ? "🖼️ " : "");
  insertMarkers(fromClient.map((m) => ({ pos: m.start, id: `msg-${m.i}`, html: `${icon(m)}${esc(m.sender)} · ${esc(m.time)}` })));
  tagItems((it) => { const m = msgs[d.item_message[it.id]]; return m ? `${icon(m)}${m.time}` : null; });
}

function decorateDoc(r, d) {
  $("#orig-h").textContent = d.kind === "image" ? "Screenshot text" : d.kind === "voice" ? "Voice note transcript" : "Document";
  const pageOf = (it) => { const s = it.evidence ? it.evidence.start : it.value_span?.start;
    return d.pages.find((p) => s >= p.start && s <= p.end + 1); };
  $("#source").hidden = false;
  const sub = d.kind === "voice"
    ? "VOICE NOTE · transcribed by AI (check quotes against the audio)"
    : `${d.kind.toUpperCase()} · ${d.pages.length} ${d.kind === "docx" ? "section" : d.kind === "pdf" ? "page" : "part"}${d.pages.length > 1 ? "s" : ""}${d.ocr ? " · text read by AI (check it)" : ""}`;
  $("#source").innerHTML = `
    <div class="src-top"><span class="src-ic" aria-hidden="true">${d.kind === "image" ? "🖼️" : d.kind === "voice" ? "🎤" : "📄"}</span>
      <div><b>${esc(d.filename)}</b><p class="small muted">${sub}</p></div></div>
    ${d.pages.length > 1 ? `<div class="src-pages" role="group" aria-label="Jump to page">${d.pages.map((p) => {
      const n = r.items.filter((i) => pageOf(i)?.n === p.n).length;
      return `<button type="button" class="chip" data-page="${p.n}">${esc(p.label)}${n ? ` <b>${n}</b>` : ""}</button>`; }).join("")}</div>` : ""}`;
  $("#source").querySelectorAll("[data-page]").forEach((b) => b.addEventListener("click", () => {
    const el = document.getElementById(`page-${b.dataset.page}`);
    if (el) { const box = $("#original"); box.scrollTop = el.offsetTop - box.offsetTop - 8; el.classList.remove("flash"); void el.offsetWidth; el.classList.add("flash"); }
  }));
  if (d.pages.length > 1 || d.kind !== "text") insertMarkers(d.pages.map((p) => ({ pos: p.start, id: `page-${p.n}`, html: esc(p.label) })));
  tagItems((it) => pageOf(it)?.label);
}

/* =========================================================================
   Proposal and sign-off
   ========================================================================= */
(() => {
  const d = new Date(Date.now() + 3 * 864e5);
  $("#pr-start").value = d.toISOString().slice(0, 10);
  const me = (() => { try { return localStorage.getItem("scopelight-me") || ""; } catch { return ""; } })();
  $("#pr-me").value = me;
})();
$("#pr-form").addEventListener("submit", (e) => { e.preventDefault(); buildProposal(); });

async function buildProposal() {
  if (!state.review) { toast("Review a request first"); return; }
  const rate = Number($("#est-rate").value) || 800, currency = $("#est-cur").value, hpw = Number($("#est-hpw").value) || 30;
  const price = Number($("#pr-price").value) || null;
  if ($("#pr-price").value && !(price > 0)) { toast("Price must be above 0"); return; }
  const btn = $("#pr-go"); btn.disabled = true;
  $("#pr-out").innerHTML = `<div class="skel" aria-busy="true"></div>`;
  try { localStorage.setItem("scopelight-me", $("#pr-me").value.trim()); } catch {}
  try {
    const p = await api("/api/proposal", { text: state.original, rate, currency, hours_per_week: hpw, price,
      start: $("#pr-start").value || null, freelancer: $("#pr-me").value.trim(), client: $("#pr-client").value.trim(),
      use_llm: $("#use-llm").checked, overrides: state.overrides || [] });
    p._src = state.original;
    state.proposal = p; renderProposal(p);
  } catch (err) { $("#pr-out").innerHTML = ""; toast(err.message); }
  finally { btn.disabled = false; }
}

function proposalBody(p) {
  const m = (v) => money(v, p.currency);
  return `
    <div class="pp-head"><h3>${esc(p.title)}</h3>
      <p class="pp-price">${m(p.price)}</p><p class="small muted">${esc(p.start)} → ${esc(p.end)}${p.freelancer ? ` · from ${esc(p.freelancer)}` : ""}${p.client ? ` · to ${esc(p.client)}` : ""}</p></div>
    <h4>Deliverables</h4>
    <ul class="pp-deliv">${p.deliverables.map((d) => `<li><b>${esc(d.name)}</b><span class="small">Done when ${esc(d.done_when)}.</span>${d.quote ? `<q class="small">${esc(d.quote)}</q>` : ""}</li>`).join("") || "<li>To be confirmed</li>"}</ul>
    <h4>Milestones</h4>
    <ol class="pp-ms">${p.milestones.map((x) => `<li><div class="pp-ms-top"><b>${esc(x.name)}</b><span>${esc(x.due)}</span><span class="pp-amt">${x.percent}% · ${m(x.amount)}</span></div>
      <span class="small muted">${x.items.map(esc).join(", ")}</span></li>`).join("")}</ol>
    ${p.out_of_scope.length ? `<h4>Not included</h4><ul class="pp-list">${p.out_of_scope.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
    <h4>Terms</h4><ul class="pp-list">${p.terms.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
    ${p.assumptions.length ? `<h4>Assumptions</h4><ul class="pp-list">${p.assumptions.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}`;
}

function renderProposal(p) {
  const addons = p.optional_addons || [];
  const sym = SYM[p.currency] || "";
  const addonsHtml = addons.length ? `<div class="addon-cfg">
    <h4>Optional add-ons for the client <span class="muted small" style="font-weight:400">(tick any you want the client to be able to add before signing)</span></h4>
    <div class="addon-rows">${addons.map((a, idx) => `<label class="addon-row">
      <input type="checkbox" class="pr-addon-on" data-idx="${idx}" checked>
      <span class="addon-name"><b>${esc(a.name)}</b> <span class="small muted">${a.low_h}–${a.high_h} h</span></span>
      <span class="addon-price-in">${sym}<input type="number" class="pr-addon-price" data-idx="${idx}" min="0" step="50" value="${Math.round(a.price)}" aria-label="Price for ${esc(a.name)}"></span>
    </label>`).join("")}</div></div>` : "";
  $("#pr-out").innerHTML = `
    ${p.warnings.map((w) => `<p class="pp-warn">⚠ ${esc(w)}</p>`).join("")}
    <div class="pp">${proposalBody(p)}</div>
    ${addonsHtml}
    <div class="panel-bar" style="margin-top:14px"><p>Send it for sign-off, lock it for Scope guard, or export it.</p>
      <div class="row" style="gap:8px; flex-wrap:wrap"><button type="button" id="pr-md">.md</button>
        <button type="button" id="pr-print">Print / PDF</button>
        <button type="button" id="pr-lock">🔒 Lock as baseline</button>
        <button type="button" class="primary" id="pr-send">Send for sign-off</button></div></div>
    <div id="pr-link"></div>`;
  const chosenAddons = () => [...document.querySelectorAll(".pr-addon-on:checked")].map((cb) => {
    const idx = Number(cb.dataset.idx);
    const a = addons[idx];
    const customPrice = Math.max(0, Number(document.querySelector(`.pr-addon-price[data-idx="${idx}"]`)?.value ?? a.price) || 0);
    return { ...a, price: customPrice };
  });
  $("#pr-md").addEventListener("click", () => download(p.markdown, "proposal.md"));
  let viewHash = null;
  const viewPack = packLink({ p: strip(p) }).then((h) => { viewHash = h; return h; });
  $("#pr-print").addEventListener("click", async () => {
    const h = viewHash || await viewPack;
    window.open(`/proposal#v=${h}`, "_blank", "noopener");
  });
  $("#pr-lock").addEventListener("click", () => {
    window.lockScopeBaseline?.({
      label: p.title || "Locked proposal",
      price: p.price,
      currency: p.currency,
      rate: p.rate || Number($("#est-rate").value) || 800,
    });
    selectTab("tab-scope");
  });
  $("#pr-send").addEventListener("click", async () => {
    const body = strip(p);
    const offeredAddons = chosenAddons();
    const id = Math.random().toString(36).slice(2, 10);
    const store_ = (() => { try { return JSON.parse(localStorage.getItem(PROP_KEY)) || {}; } catch { return {}; } })();
    store_[id] = { canon: canon(body), base: body, addons: offeredAddons, at: Date.now() };
    const keep = Object.entries(store_).sort((a, b) => b[1].at - a[1].at).slice(0, 20);
    try { localStorage.setItem(PROP_KEY, JSON.stringify(Object.fromEntries(keep))); } catch {}
    const payload = offeredAddons.length ? { id, p: body, addons: offeredAddons } : { id, p: body };
    const url = `${location.origin}/proposal#p=${await packLink(payload)}`;
    window.syncActiveProject?.({ stage: "proposal", client: $("#pr-client").value.trim(), proposalSummary: { price: p.price, currency: p.currency, url } });
    const msg = `Hi${p.client ? " " + p.client : ""}! Here is the proposal for your project. You can review it and accept it here: ${url}`;
    $("#pr-link").innerHTML = `<div class="form-card">
      <p><b>Sign-off link ready.</b>${offeredAddons.length ? ` Includes ${offeredAddons.length} optional add-on${offeredAddons.length > 1 ? "s" : ""} the client can tick before signing.` : ""} The client reviews the proposal, types their name to accept, and sends you back a sealed copy.</p>
      <div class="link-row"><input readonly value="${esc(url)}" aria-label="Sign-off link"><button type="button" class="primary" id="pl-copy">Copy link</button></div>
      <div class="row" style="gap:8px; flex-wrap:wrap">
        <a class="btn" target="_blank" rel="noopener" href="https://wa.me/?text=${encodeURIComponent(msg)}">Share on WhatsApp</a>
        <a class="btn" href="mailto:?subject=${encodeURIComponent(p.title)}&body=${encodeURIComponent(msg)}">Email</a>
        <a class="btn" target="_blank" rel="noopener" href="${esc(url)}">Preview as client</a></div></div>`;
    $("#pl-copy").addEventListener("click", () => copy(url, "Sign-off link"));
  });
}
const strip = (p) => { const { markdown, warnings, optional_addons, rate, _src, ...rest } = p; return rest; };  // eslint-disable-line no-unused-vars
