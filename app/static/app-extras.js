"use strict";
// Workspace extras: intake agent, guided demo, export (PDF/Word), share links, history, voice.
// Uses helpers from app.js ($, api, esc, toast, copy, run, render, selectTab, state, req, updateCount, SAMPLES).

/* ---------- tiny markdown -> HTML (escape first; only what our briefs/answers use) ---------- */
function md(src) {
  const inline = (t) => esc(t).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  const out = [];
  let list = null, quote = null;
  const flush = () => {
    if (list) { out.push(`<ul>${list.map((l) => `<li>${inline(l)}</li>`).join("")}</ul>`); list = null; }
    if (quote) { out.push(`<blockquote>${quote.map((l) => (l ? inline(l) : "")).join("<br>")}</blockquote>`); quote = null; }
  };
  for (const line of String(src).split("\n")) {
    if (/^- /.test(line)) { if (quote) flush(); (list ||= []).push(line.slice(2)); continue; }
    if (/^>/.test(line)) { if (list) flush(); (quote ||= []).push(line.replace(/^> ?/, "")); continue; }
    flush();
    if (/^# /.test(line)) out.push(`<h1>${inline(line.slice(2))}</h1>`);
    else if (/^## /.test(line)) out.push(`<h2>${inline(line.slice(3))}</h2>`);
    else if (line.trim()) out.push(`<p>${inline(line)}</p>`);
  }
  flush();
  return out.join("\n");
}

/* =====================================================================
   INTAKE AGENT
   ===================================================================== */
const TOOL_META = {
  review_request: ["Review request", "M4 6h16M4 12h10M4 18h7"],
  check_readiness: ["Check readiness", "M20 6L9 17l-5-5"],
  list_scope_risks: ["List scope risks", "M12 9v4M12 17h.01M10.3 3.9L1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"],
  explain_field: ["Explain field", "M11 18a7 7 0 1 1 0-14 7 7 0 0 1 0 14zM21 21l-4.3-4.3"],
  draft_client_message: ["Draft client message", "M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"],
  apply_client_reply: ["Apply client reply", "M3 12h13M11 6l6 6-6 6M21 5v14"],
};
const wait = (ms) => new Promise((r) => setTimeout(r, reduceMotion() ? 0 : ms));

async function runAgent(goal) {
  if (!state.original) { toast("Review a request first"); return; }
  const out = $("#agent-out"), btn = $("#agent-run");
  btn.disabled = true; btn.innerHTML = '<span class="spin" aria-hidden="true"></span> Thinking…';
  out.innerHTML = `<ol class="trace" aria-label="Agent steps"></ol>`;
  try {
    const r = await api("/api/agent", { text: state.original, goal, questions: state.review?.questions || [],
      use_llm: $("#use-llm").checked });
    const trace = out.querySelector(".trace");
    for (const s of r.steps) {
      const [label, icon] = TOOL_META[s.tool] || [s.tool, "M12 12h.01"];
      const args = Object.entries(s.args).map(([k, v]) => `${k}=${v}`).join(", ");
      trace.insertAdjacentHTML("beforeend", `<li class="step">
        <span class="step-ic" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="${icon}"/></svg></span>
        <div><div class="step-top"><b>${esc(label)}</b><code>${esc(s.tool)}(${esc(args)})</code><span class="muted small">${s.ms} ms</span></div>
        <div class="step-sum">${esc(s.summary)}</div></div></li>`);
      await wait(380);
    }
    const modeLabel = { "planner": "Built-in planner", "llm": "AI agent (verified)", "llm (answer replaced)": "AI agent: answer replaced",
      "planner (AI fallback)": "AI failed, planner used" }[r.mode] || r.mode;
    out.insertAdjacentHTML("beforeend", `<div class="answer card">
      <div class="answer-head"><span class="badge ${r.mode.includes("fallback") || r.mode.includes("replaced") ? "warn" : "ok"}">${esc(modeLabel)}</span>
      <span class="badge">${r.steps.length} tool call${r.steps.length === 1 ? "" : "s"}</span>
      <button type="button" class="chip" id="agent-copy">Copy answer</button></div>
      ${r.warnings.length ? `<ul class="warnings">${r.warnings.map((w) => `<li>${esc(w)}</li>`).join("")}</ul>` : ""}
      <div class="answer-body">${md(r.answer)}</div></div>`);
    $("#agent-copy").addEventListener("click", () => copy(r.answer.replace(/\*\*/g, ""), "Answer"));
  } catch (e) { out.innerHTML = `<p class="warnings">${esc(e.message)}</p>`; }
  finally { btn.disabled = false; btn.textContent = "Run agent"; }
}
$("#agent-form").addEventListener("submit", (e) => { e.preventDefault(); runAgent($("#goal").value.trim()); });
document.querySelectorAll("[data-goal]").forEach((b) => b.addEventListener("click", () => {
  $("#goal").value = b.dataset.goal; runAgent(b.dataset.goal);
}));

/* =====================================================================
   EXPORT: PDF (print) and Word (.doc)
   ===================================================================== */
const DOC_CSS = `body{font:14.5px/1.6 Inter,system-ui,sans-serif;color:#18181b;max-width:740px;margin:28px auto;padding:0 24px}
.b-head{display:flex;justify-content:space-between;align-items:flex-end;gap:12px;border-bottom:2px solid #18181b;padding-bottom:12px;margin-bottom:16px}
.b-brand{font-weight:800;font-size:18px}.b-meta{font-size:12px;color:#52525b}
.b-stats{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px}
.b-pill{font-size:11.5px;font-weight:700;padding:3px 9px;border-radius:999px;border:1px solid #cbd5e1}
.b-pill.ok{background:#d3f9d8;color:#1e5628}.b-pill.warn{background:#fff3bf;color:#7a4f01}.b-pill.miss{background:#ffe3e3;color:#9c1f1f}
h1{font-size:22px;margin:0 0 4px}h2{font-size:16px;margin:20px 0 6px}
blockquote{margin:10px 0;padding:8px 14px;border-left:4px solid #1864ab;background:#eef5ff;color:#334155}
ul{padding-left:20px}li{margin:4px 0}.foot{margin-top:26px;color:#64748b;font-size:11.5px;border-top:1px dashed #cbd5e1;padding-top:10px}
@media print{@page{margin:16mm}}`;
function briefHtml() {
  const date = new Date().toLocaleDateString(undefined, { year: "numeric", month: "long", day: "numeric" });
  const c = state.review?.counts;
  const clientName = $("#pr-client")?.value.trim();
  const meName = $("#pr-me")?.value.trim();
  const meta = [clientName && `Client: ${esc(clientName)}`, meName && `Prepared by: ${esc(meName)}`, `Date: ${esc(date)}`].filter(Boolean).join(" · ");
  const pills = c ? `<div class="b-stats">
    <span class="b-pill ok">${c.confirmed}/11 Confirmed</span>
    <span class="b-pill warn">${c.unclear} Unclear</span>
    <span class="b-pill miss">${c.missing} Missing</span>
  </div>` : "";
  return `<!doctype html><html><head><meta charset="utf-8"><title>Project brief · Scopelight</title><style>${DOC_CSS}</style></head>
    <body>
      <div class="b-head"><div><div class="b-brand">Scopelight · Project Brief</div><div class="b-meta">${meta}</div></div></div>
      ${pills}
      ${md($("#brief").value)}
      <p class="foot">Draft prepared with Scopelight on ${esc(date)}. Confirmed fields use the client's own words or noted call confirmations.</p>
    </body></html>`;
}
$("#export-pdf").addEventListener("click", () => {
  const f = Object.assign(document.createElement("iframe"), { title: "print", style: "position:fixed;width:0;height:0;border:0;right:0;bottom:0" });
  document.body.appendChild(f);
  f.srcdoc = briefHtml();
  f.onload = () => { f.contentWindow.focus(); f.contentWindow.print(); setTimeout(() => f.remove(), 1500); };
  toast("Choose “Save as PDF” in the print dialog");
});
$("#export-doc").addEventListener("click", () => {
  const html = briefHtml().replace("<html>", '<html xmlns:o="urn:schemas-microsoft-com:office:office" xmlns:w="urn:schemas-microsoft-com:office:word">');
  const blob = new Blob(["﻿", html], { type: "application/msword" });
  const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: "project-brief.doc" });
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  toast("Word document downloaded");
});

/* =====================================================================
   SHARE LINK: the request text lives in the URL fragment (never sent to the server)
   ===================================================================== */
const b64u = (bytes) => { let s = ""; for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, ""); };
const unb64u = (s) => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
async function encodeShare(text) {
  const bytes = new TextEncoder().encode(text);
  if ("CompressionStream" in window) {
    const stream = new Blob([bytes]).stream().pipeThrough(new CompressionStream("deflate-raw"));
    return "z" + b64u(new Uint8Array(await new Response(stream).arrayBuffer()));
  }
  return "b" + b64u(bytes);
}
async function decodeShare(code) {
  const bytes = unb64u(code.slice(1));
  if (code[0] === "z") {
    const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("deflate-raw"));
    return new TextDecoder().decode(await new Response(stream).arrayBuffer());
  }
  return new TextDecoder().decode(bytes);
}
$("#share-btn").addEventListener("click", async () => {
  if (!state.original) return;
  const url = `${location.origin}/app#r=${await encodeShare(state.original)}`;
  copy(url, "Share link");
  setTimeout(() => toast("Link copied. It contains the request text, so share it with care"), 1900);
});

/* =====================================================================
   HISTORY: last 8 reviews, in this browser only
   ===================================================================== */
const HKEY = "scopelight-history";
const loadHist = () => { try { return JSON.parse(localStorage.getItem(HKEY) || "[]"); } catch { return []; } };
const saveHist = (h) => { try { localStorage.setItem(HKEY, JSON.stringify(h)); } catch {} };
function renderHist() {
  const h = loadHist();
  $("#recent").hidden = !h.length;
  $("#recent-list").innerHTML = h.map((x, n) => `<button type="button" class="chip recent-item" data-n="${n}" title="${esc(new Date(x.t).toLocaleString())}">
    <span class="mini-ring" style="--p:${Math.round((x.c / 11) * 100)}" aria-hidden="true"></span>${esc(x.title)}<span class="muted">${x.c}/11</span></button>`).join("");
  $("#recent-list").querySelectorAll(".recent-item").forEach((b) => b.addEventListener("click", () => {
    req.value = loadHist()[+b.dataset.n].text; updateCount(); run();
  }));
}
window.onReviewed = (r, text) => {
  if (demo.active) return; // keep the demo out of the user's history
  const title = text.replace(/\s+/g, " ").trim().slice(0, 42) + (text.length > 42 ? "…" : "");
  const h = loadHist().filter((x) => x.text !== text);
  h.unshift({ t: Date.now(), text, title, c: r.counts.confirmed });
  saveHist(h.slice(0, 8)); renderHist();
};
$("#recent-clear").addEventListener("click", () => { try { localStorage.removeItem(HKEY); } catch {} renderHist(); });
renderHist();

/* =====================================================================
   VOICE INPUT (Web Speech API, where the browser supports it)
   ===================================================================== */
(() => {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const mic = $("#mic"), langSel = $("#mic-lang");
  if (!SR) return;
  mic.hidden = false;
  if (langSel) {
    langSel.hidden = false;
    try { const saved = localStorage.getItem("scopelight-mic-lang"); if (saved) langSel.value = saved; } catch {}
    langSel.addEventListener("change", () => { try { localStorage.setItem("scopelight-mic-lang", langSel.value); } catch {} });
  }
  let rec = null, base = "";
  mic.addEventListener("click", () => {
    if (rec) { rec.stop(); return; }
    rec = new SR();
    const lang = langSel?.value || "en-IN";
    rec.continuous = true; rec.interimResults = true; rec.lang = lang;
    base = req.value;
    let finalText = "";
    rec.onresult = (e) => {
      let interim = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        if (e.results[i].isFinal) finalText += e.results[i][0].transcript + " ";
        else interim += e.results[i][0].transcript;
      }
      req.value = (base && !/\s$/.test(base) ? base + " " : base) + finalText + interim;
      updateCount();
    };
    rec.onerror = (e) => toast(e.error === "not-allowed" ? "Microphone permission was denied" : "Voice input stopped");
    rec.onend = () => { rec = null; mic.classList.remove("listening"); mic.setAttribute("aria-pressed", "false"); };
    try {
      rec.start();
      mic.classList.add("listening"); mic.setAttribute("aria-pressed", "true");
      toast(`Listening (${lang === "hi-IN" ? "हिन्दी / Hinglish" : lang === "en-IN" ? "En-IN / Hinglish" : lang})… click mic to stop`);
    } catch {
      rec = null;
      toast("Voice input couldn't start here");
    }
  });
})();

/* =====================================================================
   GUIDED DEMO
   ===================================================================== */
const demo = { active: false, cancelled: false };
const DEMO_STEPS = 7;
function dwait(ms) {
  const target = reduceMotion() ? Math.min(ms, 450) : ms;
  return new Promise((res, rej) => {
    const t0 = Date.now();
    const tick = () => { if (demo.cancelled) return rej(new Error("cancelled")); if (Date.now() - t0 >= target) return res(); setTimeout(tick, 80); };
    tick();
  });
}
function dstep(n, text) {
  if (demo.cancelled) throw new Error("cancelled");
  $("#demo-count").textContent = `${n} / ${DEMO_STEPS}`;
  $("#demo-text").textContent = text;
  $("#demo-prog").style.width = `${(n / DEMO_STEPS) * 100}%`;
}
function focusOn(sel) {
  document.querySelectorAll(".demo-focus").forEach((e) => e.classList.remove("demo-focus"));
  const el = typeof sel === "string" ? $(sel) : sel;
  if (!el) return;
  el.classList.add("demo-focus");
  el.scrollIntoView({ block: "center", behavior: reduceMotion() ? "auto" : "smooth" });
}
async function typeInto(el, text, cps = 70) {
  el.value = "";
  if (reduceMotion()) { el.value = text; el.dispatchEvent(new Event("input")); return; }
  for (let i = 0; i < text.length; i++) {
    if (demo.cancelled) throw new Error("cancelled");
    el.value += text[i]; el.dispatchEvent(new Event("input"));
    if (i % 2 === 0) await new Promise((r) => setTimeout(r, 1000 / cps));
  }
}
function waitFor(sel, timeout = 8000) {
  return new Promise((res, rej) => {
    const t0 = Date.now();
    const tick = () => { if ($(sel)) return res($(sel)); if (demo.cancelled || Date.now() - t0 > timeout) return rej(new Error("timeout")); setTimeout(tick, 80); };
    tick();
  });
}
async function playDemo() {
  if (demo.active) return;
  Object.assign(demo, { active: true, cancelled: false });
  $("#demo-bar").hidden = false;
  document.body.classList.add("demo-on");
  try {
    dstep(1, "A client sends a vague WhatsApp message…");
    focusOn(".composer");
    await typeInto(req, SAMPLES.vague);
    await dwait(500);

    dstep(2, "Scopelight checks every phrase against 11 fields: confirmed, unclear or missing");
    await run();
    focusOn(".overview");
    await dwait(4200);

    dstep(3, "Every label is traced to the client's exact words. Click any item to see its source");
    selectTab("tab-review");
    focusOn(".pane-left");
    $("#p-review .item.unclear")?.click();
    await dwait(4000);

    dstep(4, "It writes prioritised questions, ready to send");
    selectTab("tab-questions");
    focusOn("#p-questions");
    await dwait(4000);

    dstep(5, "The client replies, and the brief updates itself");
    selectTab("tab-reply");
    focusOn("#p-reply");
    const qs = state.review.questions;
    const answer = { pages: "Home, Classes, Schedule, Contact", features: "Yes, online booking is a must",
      deadline: "Live by 10 February 2027", budget: "Budget is Rs. 30,000", content: "We will provide the photos and logo" };
    const lines = qs.map((q, n) => (answer[q.slot] ? `${n + 1}. ${answer[q.slot]}` : null)).filter(Boolean);
    await typeInto($("#reply"), lines.join("\n"), 110);
    $("#update").click();
    await waitFor("#diff .diff");
    await dwait(4500);

    dstep(6, "Ask the AI agent: is it ready to quote? It plans tool calls and shows its work");
    selectTab("tab-agent");
    focusOn("#p-agent");
    $("#goal").value = "Is this ready to quote?";
    await runAgent("Is this ready to quote?");
    await dwait(5500);

    dstep(7, "Your turn: paste a real client request above");
    focusOn(".composer");
    await dwait(3500);
  } catch { /* exited */ }
  finally {
    Object.assign(demo, { active: false });
    $("#demo-bar").hidden = true;
    document.body.classList.remove("demo-on");
    document.querySelectorAll(".demo-focus").forEach((e) => e.classList.remove("demo-focus"));
  }
}
$("#demo-btn").addEventListener("click", playDemo);
$("#demo-exit").addEventListener("click", () => { demo.cancelled = true; });
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && demo.active) demo.cancelled = true; });

/* ---------- entry points: ?demo=1, #r=<shared request> ---------- */
(async () => {
  const p = new URLSearchParams(location.search);
  if (p.get("demo") === "1") { setTimeout(playDemo, 600); return; }
  const m = location.hash.match(/^#r=([zb][\w-]+)$/);
  if (m) {
    try { req.value = (await decodeShare(m[1])).slice(0, 20000); updateCount(); run(); }
    catch { toast("That share link is damaged"); }
  }
})();

/* =====================================================================
   UNIFIED CLIENT WORKSPACE (My projects), STAGE TRACKING & ENCRYPTED VAULT
   ===================================================================== */
(() => {
  const A = window.ScopelightAccount;
  if (!A) return;
  const slot = $("#acct-slot");
  const here = encodeURIComponent(location.pathname + location.search);
  const STAGES = [
    ["intake", "Intake"],
    ["questions", "Questions sent"],
    ["estimated", "Estimated"],
    ["proposal", "Proposal sent"],
    ["signed", "Signed"],
    ["active", "In progress"],
  ];
  const STAGE_LABEL = Object.fromEntries(STAGES);
  let activeFilter = "all";

  function updateProjectBadge() {
    const n = A.projects().length;
    const badge = $("#proj-count");
    if (badge) badge.textContent = n ? `(${n})` : "";
  }

  function renderNav() {
    const s = A.current();
    updateProjectBadge();
    if (!s) {
      slot.innerHTML = `<a href="/login?next=${here}">Log in</a><a class="btn btn-primary" href="/signup?next=${here}" style="padding:7px 14px">Sign up</a>`;
      return;
    }
    slot.innerHTML = `<div class="acct"><button type="button" class="avatar-btn" id="avatar" aria-haspopup="true" aria-expanded="false" aria-label="Account menu for ${esc(s.name)}">${esc(A.initials(s.name))}</button></div>`;
    $("#avatar").addEventListener("click", (e) => { e.stopPropagation(); toggleMenu(); });
  }
  function toggleMenu(force) {
    const open = $(".acct-menu");
    if (open || force === false) { open?.remove(); $("#avatar")?.setAttribute("aria-expanded", "false"); return; }
    const s = A.current();
    $(".acct").insertAdjacentHTML("beforeend", `<div class="acct-menu" role="menu">
      <div class="who"><b>${esc(s.name)}</b><span class="small muted">${esc(s.email)}</span></div>
      <button type="button" role="menuitem" id="m-briefs">📁 My projects <span class="muted" style="margin-left:auto">${A.projects().length}</span></button>
      <button type="button" role="menuitem" id="m-vault">🔐 Encrypted backup</button>
      <button type="button" role="menuitem" id="m-out">↩ Sign out</button></div>`);
    $("#avatar").setAttribute("aria-expanded", "true");
    $("#m-briefs").addEventListener("click", () => { toggleMenu(false); openDrawer(); });
    $("#m-vault").addEventListener("click", () => { toggleMenu(false); openVaultDialog("export"); });
    $("#m-out").addEventListener("click", () => { A.signOut(); toggleMenu(false); renderNav(); toast("Signed out"); });
    $("#m-briefs").focus();
  }
  document.addEventListener("click", (e) => { if (!e.target.closest(".acct")) toggleMenu(false); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") { toggleMenu(false); closeDrawer(); closeVaultDialog(); } });

  function saveCurrentProject(extraPatch = {}) {
    if (!state.original) return null;
    const first = state.original.split(REPLY_SEP)[0];
    const client = $("#pr-client")?.value.trim() || "";
    const rec = A.saveProject({
      ...(state.activeProjectId ? { id: state.activeProjectId } : {}),
      title: (client ? `${client} · ` : "") + first.replace(/\s+/g, " ").trim().slice(0, 56) + (first.length > 56 ? "…" : ""),
      client,
      text: state.original,
      brief: $("#brief").value,
      confirmed: state.review?.counts.confirmed ?? 0,
      overrides: state.overrides || [],
      baseline: state.baseline || null,
      syncProjectId: state.source?.project || undefined,
      ...extraPatch,
    });
    if (rec) state.activeProjectId = rec.id;
    updateProjectBadge();
    return rec;
  }

  window.syncActiveProject = (patch = {}) => {
    if (!state.activeProjectId) return null;
    const updated = A.updateProject(state.activeProjectId, {
      text: state.original,
      brief: $("#brief")?.value || "",
      confirmed: state.review?.counts.confirmed ?? 0,
      overrides: state.overrides || [],
      baseline: state.baseline ?? undefined,
      client: $("#pr-client")?.value.trim() || "",
      ...patch,
    });
    updateProjectBadge();
    return updated;
  };

  function openDrawer() {
    closeDrawer();
    const all = A.projects();
    const stageCounts = STAGES.reduce((acc, [k]) => { acc[k] = all.filter((x) => (x.stage || "intake") === k).length; return acc; }, {});
    if (activeFilter !== "all" && !stageCounts[activeFilter]) activeFilter = "all";
    const list = activeFilter === "all" ? all : all.filter((b) => (b.stage || "intake") === activeFilter);
    const isGuest = !A.current();
    document.body.insertAdjacentHTML("beforeend", `<div class="drawer-backdrop" id="dr-bg"></div>
      <aside class="drawer" role="dialog" aria-modal="true" aria-labelledby="dr-h">
        <div class="drawer-head">
          <div><h2 id="dr-h" style="font-size:1.1rem">My projects</h2>
            <p class="small muted">${isGuest ? "Saved in this browser (guest mode)." : esc(A.current().email)}</p></div>
          <button type="button" class="icon-btn btn-ghost" id="dr-x" aria-label="Close">✕</button>
        </div>
        <div class="dr-filters" role="group" aria-label="Filter by stage">
          <button type="button" class="chip${activeFilter === "all" ? " primary" : ""}" data-stage-filter="all">All ${all.length}</button>
          ${STAGES.filter(([k]) => stageCounts[k]).map(([k, lbl]) =>
            `<button type="button" class="chip${activeFilter === k ? " primary" : ""}" data-stage-filter="${k}">${lbl} ${stageCounts[k]}</button>`).join("")}
        </div>
        <div class="drawer-body">${list.length ? list.map((b) => {
          const st = b.stage || "intake";
          const priceTxt = b.proposalSummary?.price ? `${money(b.proposalSummary.price, b.proposalSummary.currency || "INR")}` : b.baseline?.price ? `${money(b.baseline.price, b.baseline.currency || "INR")}` : "";
          return `<div class="brief-card${state.activeProjectId === b.id ? " active" : ""}" data-id="${esc(b.id)}">
            <div class="bc-top">
              <span class="t">${esc(b.title)}</span>
              <select class="stage-sel st-${esc(st)}" data-stage-pick aria-label="Project stage">
                ${STAGES.map(([k, lbl]) => `<option value="${k}" ${st === k ? "selected" : ""}>${lbl}</option>`).join("")}
              </select>
            </div>
            <span class="meta">
              <span class="mini-ring" style="--p:${Math.round(((b.confirmed || 0) / 11) * 100)}"></span>${b.confirmed || 0}/11 confirmed
              ${priceTxt ? ` · <b>${esc(priceTxt)}</b>` : ""}
              ${b.baseline?.sealed ? ` · <span class="vpill ok">Signed</span>` : b.baseline ? ` · <span class="vpill">Locked</span>` : ""}
              ${b.overrides?.length ? ` · ${b.overrides.length} note${b.overrides.length > 1 ? "s" : ""}` : ""}
              · ${esc(new Date(b.updated || b.saved).toLocaleDateString())}
            </span>
            <span class="acts">
              <button type="button" class="chip primary" data-open>Open</button>
              <button type="button" class="chip" data-del>Delete</button>
            </span>
          </div>`;
        }).join("") : `<p class="muted">${all.length ? `No projects in “${esc(STAGE_LABEL[activeFilter] || activeFilter)}”.` : "No saved projects yet. Review a request, then press <b>💾 Save project</b> in the Brief tab."}</p>`}</div>
        <div class="drawer-foot">
          <button type="button" class="chip" id="dr-export">⬇ Export backup</button>
          <button type="button" class="chip" id="dr-import">⬆ Import backup</button>
        </div>
      </aside>`);
    $("#dr-bg").addEventListener("click", closeDrawer);
    $("#dr-x").addEventListener("click", closeDrawer);
    $("#dr-export").addEventListener("click", () => { closeDrawer(); openVaultDialog("export"); });
    $("#dr-import").addEventListener("click", () => { closeDrawer(); openVaultDialog("import"); });
    $("#dr-x").focus();
    document.querySelectorAll("[data-stage-filter]").forEach((btn) => {
      btn.addEventListener("click", () => { activeFilter = btn.dataset.stageFilter; openDrawer(); });
    });
    document.querySelectorAll(".brief-card").forEach((c) => {
      const b = all.find((x) => x.id === c.dataset.id);
      c.querySelector("[data-stage-pick]").addEventListener("change", (e) => {
        A.updateProject(b.id, { stage: e.target.value });
        openDrawer();
      });
      c.querySelector("[data-open]").addEventListener("click", async () => {
        closeDrawer();
        req.value = b.text;
        updateCount();
        state.activeProjectId = b.id;
        state.overrides = Array.isArray(b.overrides) ? JSON.parse(JSON.stringify(b.overrides)) : [];
        state.baseline = b.baseline ? JSON.parse(JSON.stringify(b.baseline)) : null;
        if (b.client && $("#pr-client")) $("#pr-client").value = b.client;
        await run({ keepOverrides: true });
        if (b.brief) $("#brief").value = b.brief;
        window.renderBaselineBar?.();
        selectTab("tab-brief");
      });
      c.querySelector("[data-del]").addEventListener("click", () => {
        if (state.activeProjectId === b.id) state.activeProjectId = null;
        A.deleteProject(b.id);
        updateProjectBadge();
        openDrawer();
        toast("Project deleted");
      });
    });
  }
  function closeDrawer() { $("#dr-bg")?.remove(); $(".drawer")?.remove(); }

  /* ---------- Encrypted cross-device vault dialog ---------- */
  function closeVaultDialog() { const d = $("#vault-dlg"); if (d?.open) d.close(); d?.remove(); }
  function openVaultDialog(tab = "export") {
    closeVaultDialog();
    const dlg = document.createElement("dialog");
    dlg.id = "vault-dlg"; dlg.className = "vault-dlg"; dlg.setAttribute("aria-labelledby", "vd-h");
    dlg.innerHTML = `<div class="sync-in">
      <div class="sync-top"><h2 id="vd-h">🔐 Encrypted backup (.scopelight)</h2><button type="button" class="icon-btn" id="vd-x" aria-label="Close">✕</button></div>
      <p class="small muted">Move all your accounts, saved projects, call notes, rates, and baselines to another browser or device. Everything stays encrypted with your passphrase—nothing touches the server.</p>
      <div class="vault-tabs"><button type="button" class="chip${tab === "export" ? " primary" : ""}" id="vd-t-exp">Export backup</button><button type="button" class="chip${tab === "import" ? " primary" : ""}" id="vd-t-imp">Import backup</button></div>
      <form id="vd-form" class="sync-new" style="margin-top:4px">
        ${tab === "import" ? `<label>Backup file (<code>.scopelight</code>)<input type="file" id="vd-file" accept=".scopelight,application/json" required></label>` : ""}
        <label>${tab === "export" ? "Choose a passphrase (4+ characters)" : "Enter the backup passphrase"}<input type="password" id="vd-pass" minlength="4" required autocomplete="off" placeholder="Passphrase"></label>
        <p id="vd-err" class="auth-error" hidden role="alert"></p>
        <button type="submit" class="primary">${tab === "export" ? "Download encrypted backup" : "Decrypt & restore projects"}</button>
      </form>
    </div>`;
    document.body.appendChild(dlg);
    dlg.showModal();
    dlg.addEventListener("click", (e) => { if (e.target === dlg) closeVaultDialog(); });
    $("#vd-x").addEventListener("click", closeVaultDialog);
    $("#vd-t-exp").addEventListener("click", () => openVaultDialog("export"));
    $("#vd-t-imp").addEventListener("click", () => openVaultDialog("import"));
    $("#vd-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const err = $("#vd-err"); err.hidden = true;
      const pass = $("#vd-pass").value;
      try {
        if (tab === "export") {
          const cipher = await A.exportVault(pass);
          const a = Object.assign(document.createElement("a"), {
            href: URL.createObjectURL(new Blob([cipher], { type: "application/json" })),
            download: `scopelight-backup-${new Date().toISOString().slice(0, 10)}.scopelight`,
          });
          document.body.appendChild(a); a.click(); a.remove();
          setTimeout(() => URL.revokeObjectURL(a.href), 1000);
          closeVaultDialog();
          toast("Encrypted backup downloaded");
        } else {
          const f = $("#vd-file").files[0];
          if (!f) { err.textContent = "Pick a .scopelight file first."; err.hidden = false; return; }
          const res = await A.importVault(await f.text(), pass);
          closeVaultDialog();
          activeFilter = "all";
          renderNav();
          toast(`Restored ${res.projectsAdded} project(s) and ${res.accountsAdded} account(s)`);
          openDrawer();
        }
      } catch (ex) { err.textContent = ex.message || "Operation failed"; err.hidden = false; }
    });
  }

  $("#open-projects")?.addEventListener("click", openDrawer);

  $("#save-brief").addEventListener("click", () => {
    if (!state.original) return;
    saveCurrentProject();
    $("#save-brief").textContent = "★ Saved";
    setTimeout(() => { $("#save-brief").textContent = "💾 Save project"; }, 1800);
    toast("Saved to My projects");
  });

  const p = new URLSearchParams(location.search);
  const s = A.current();
  if (p.get("welcome") === "1" && s) {
    const w = $("#welcome");
    w.hidden = false;
    w.innerHTML = `<span>👋 Welcome, <b>${esc(s.name.split(" ")[0])}</b>! Review a request, then press <b>💾 Save project</b> to track it in My projects.</span><button type="button" class="chip" id="w-x">Got it</button>`;
    $("#w-x").addEventListener("click", () => { w.hidden = true; });
    history.replaceState(null, "", location.pathname + location.hash);
  }
  renderNav();
})();
