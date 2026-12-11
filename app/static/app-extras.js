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
const DOC_CSS = `body{font:15px/1.6 Inter,system-ui,sans-serif;color:#0f172a;max-width:720px;margin:32px auto;padding:0 24px}
h1{font-size:24px;margin:0 0 4px}h2{font-size:17px;margin:22px 0 6px}blockquote{margin:12px 0;padding:8px 14px;border-left:4px solid #0b63ce;background:#eef5ff;color:#334155}
ul{padding-left:20px}li{margin:4px 0}.foot{margin-top:28px;color:#64748b;font-size:12px}`;
function briefHtml() {
  const date = new Date().toLocaleDateString(undefined, { year: "numeric", month: "long", day: "numeric" });
  return `<!doctype html><html><head><meta charset="utf-8"><title>Project brief</title><style>${DOC_CSS}</style></head>
    <body>${md($("#brief").value)}<p class="foot">Draft prepared with Scopelight on ${esc(date)}. Filled fields quote the client's own words.</p></body></html>`;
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
  const mic = $("#mic");
  if (!SR) return;
  mic.hidden = false;
  let rec = null, base = "";
  mic.addEventListener("click", () => {
    if (rec) { rec.stop(); return; }
    rec = new SR();
    rec.continuous = true; rec.interimResults = true; rec.lang = navigator.language || "en-IN";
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
      toast("Listening… click the mic again to stop");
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
   ACCOUNTS (browser-only): profile menu, Save to My briefs, drawer, welcome
   ===================================================================== */
(() => {
  const A = window.ScopelightAccount;
  if (!A) return;
  const slot = $("#acct-slot");
  const here = encodeURIComponent(location.pathname + location.search);

  function renderNav() {
    const s = A.current();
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
      <button type="button" role="menuitem" id="m-briefs">📁 My briefs <span class="muted" style="margin-left:auto">${A.briefs().length}</span></button>
      <button type="button" role="menuitem" id="m-out">↩ Sign out</button></div>`);
    $("#avatar").setAttribute("aria-expanded", "true");
    $("#m-briefs").addEventListener("click", () => { toggleMenu(false); openDrawer(); });
    $("#m-out").addEventListener("click", () => { A.signOut(); toggleMenu(false); renderNav(); toast("Signed out"); });
    $("#m-briefs").focus();
  }
  document.addEventListener("click", (e) => { if (!e.target.closest(".acct")) toggleMenu(false); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") { toggleMenu(false); closeDrawer(); } });

  function openDrawer() {
    closeDrawer();
    const list = A.briefs();
    document.body.insertAdjacentHTML("beforeend", `<div class="drawer-backdrop" id="dr-bg"></div>
      <aside class="drawer" role="dialog" aria-modal="true" aria-labelledby="dr-h">
        <div class="drawer-head"><h2 id="dr-h" style="font-size:1.1rem">My briefs</h2><button type="button" class="icon-btn btn-ghost" id="dr-x" aria-label="Close">✕</button></div>
        <div class="drawer-body">${list.length ? list.map((b) => `
          <div class="brief-card" data-id="${esc(b.id)}">
            <span class="t">${esc(b.title)}</span>
            <span class="meta"><span class="mini-ring" style="--p:${Math.round((b.confirmed / 11) * 100)}"></span>${b.confirmed}/11 confirmed · ${esc(new Date(b.saved).toLocaleDateString())}</span>
            <span class="acts"><button type="button" class="chip primary" data-open>Open</button><button type="button" class="chip" data-del>Delete</button></span>
          </div>`).join("") : `<p class="muted">No saved briefs yet. Review a request, then press <b>☆ Save</b> in the Brief tab.</p>`}</div>
      </aside>`);
    $("#dr-bg").addEventListener("click", closeDrawer);
    $("#dr-x").addEventListener("click", closeDrawer);
    $("#dr-x").focus();
    document.querySelectorAll(".brief-card").forEach((c) => {
      const b = list.find((x) => x.id === c.dataset.id);
      c.querySelector("[data-open]").addEventListener("click", () => {
        closeDrawer(); req.value = b.text; updateCount(); run().then(() => { if (b.brief) $("#brief").value = b.brief; selectTab("tab-brief"); });
      });
      c.querySelector("[data-del]").addEventListener("click", () => { A.deleteBrief(b.id); openDrawer(); toast("Deleted"); });
    });
  }
  function closeDrawer() { $("#dr-bg")?.remove(); $(".drawer")?.remove(); }

  $("#save-brief").addEventListener("click", () => {
    if (!A.current()) { location.href = `/signup?next=${here}`; return; }
    if (!state.original) return;
    const first = state.original.split(REPLY_SEP)[0];
    A.saveBrief({ title: first.replace(/\s+/g, " ").trim().slice(0, 60) + (first.length > 60 ? "…" : ""),
      text: state.original, brief: $("#brief").value, confirmed: state.review?.counts.confirmed ?? 0 });
    $("#save-brief").textContent = "★ Saved";
    setTimeout(() => { $("#save-brief").textContent = "☆ Save"; }, 1800);
    toast("Saved to My briefs");
  });

  const p = new URLSearchParams(location.search);
  const s = A.current();
  if (p.get("welcome") === "1" && s) {
    const w = $("#welcome");
    w.hidden = false;
    w.innerHTML = `<span>👋 Welcome, <b>${esc(s.name.split(" ")[0])}</b>! Review a request, then press <b>☆ Save</b> to keep it in My briefs.</span><button type="button" class="chip" id="w-x">Got it</button>`;
    $("#w-x").addEventListener("click", () => { w.hidden = true; });
    history.replaceState(null, "", location.pathname + location.hash);
  }
  renderNav();
})();
