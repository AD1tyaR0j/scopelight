"use strict";
// Round 3 features: Estimate & quote builder, Scope guard, client answer form links.
// Relies on app.js globals: $, state, esc, api, toast, copy, selectTab, req, run.

const SYM = { INR: "₹", USD: "$", EUR: "€", GBP: "£" };
const PKEY = "scopelight-rate";
const FKEY = "scopelight-forms";
const money = (v, cur) => `${SYM[cur] || ""}${Math.round(v).toLocaleString(cur === "INR" ? "en-IN" : "en-US")}`;
const hrs = (lo, hi) => (lo < 0 || hi < 0 ? `−${Math.abs(lo)} to −${Math.abs(hi)} h` : `${lo}–${hi} h`);

/* ---------- base64url helpers (UTF-8 safe) ---------- */
function b64e(obj) {
  const bytes = new TextEncoder().encode(JSON.stringify(obj));
  let s = ""; bytes.forEach((b) => { s += String.fromCharCode(b); });
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}
function b64d(code) {
  const s = atob(code.replace(/-/g, "+").replace(/_/g, "/"));
  return JSON.parse(new TextDecoder().decode(Uint8Array.from(s, (c) => c.charCodeAt(0))));
}
const store = {
  get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} },
};

/* ---------- reset the new panels whenever a new review is rendered ---------- */
const _baseRender = render;
render = function (r) {  // eslint-disable-line no-global-assign
  _baseRender(r);
  $("#est-out").innerHTML = ""; $("#scope-out").innerHTML = ""; $("#form-out").hidden = true;
  state.estStale = true;
  renderBaselineBar();
  if (!$("#p-estimate").hidden) runEstimate();
};

/* =========================================================================
   1. Estimate & quote builder
   ========================================================================= */
(() => {
  const p = store.get(PKEY, null);
  if (p) { $("#est-rate").value = p.rate; $("#est-cur").value = p.currency; $("#est-hpw").value = p.hpw; }
})();
$("#est-form").addEventListener("submit", (e) => { e.preventDefault(); runEstimate(); });
$("#tab-estimate").addEventListener("click", () => { if (state.estStale !== false && state.review) runEstimate(); });

async function runEstimate() {
  if (!state.review) return;
  const rate = Number($("#est-rate").value), hpw = Number($("#est-hpw").value), currency = $("#est-cur").value;
  if (!(rate > 0) || !(hpw > 0 && hpw <= 100)) { toast("Enter a rate above 0 and 1–100 hours a week"); return; }
  store.set(PKEY, { rate, currency, hpw });
  const btn = $("#est-go"); btn.disabled = true;
  $("#est-out").innerHTML = `<div class="skel" aria-busy="true"></div>`;
  try {
    const e = await api("/api/estimate", { text: state.original, rate, currency, hours_per_week: hpw,
      use_llm: $("#use-llm").checked, overrides: state.overrides || [] });
    state.estimate = e; state.estStale = false;
    window.syncActiveProject?.({ stage: "estimated" });
    renderEstimate(e);
  } catch (err) { $("#est-out").innerHTML = ""; toast(err.message); }
  finally { btn.disabled = false; }
}

const VERDICT = {
  fits: ["ok", "Fits"], tight: ["warn", "Tight"], below: ["bad", "Below estimate"], too_short: ["bad", "Too short"],
  unknown: ["", "Can't compare"],
};
function renderEstimate(e) {
  const max = Math.max(...e.lines.map((l) => Math.abs(l.high_h)), 1);
  const conf = { high: ["ok", "High confidence", 3], medium: ["warn", "Medium confidence", 2], low: ["bad", "Low confidence", 1] }[e.confidence];
  const b = e.budget, t = e.timeline;
  const pill = (v) => `<span class="vpill ${VERDICT[v][0]}">${VERDICT[v][1]}</span>`;
  $("#est-out").innerHTML = `
    <div class="est-hero">
      <div><p class="eyebrow-s">Estimated price</p>
        <p class="est-range">${money(e.cost_low, e.currency)} <span>–</span> ${money(e.cost_high, e.currency)}</p>
        <p class="muted small">${e.low_h}–${e.high_h} hours · about ${t.weeks_low}–${t.weeks_high} weeks at ${t.hours_per_week} h/week</p></div>
      <div class="conf ${conf[0]}" title="Based on how many fields are confirmed">
        <span class="bars">${[1, 2, 3].map((n) => `<i class="${n <= conf[2] ? "on" : ""}"></i>`).join("")}</span>${conf[1]}</div>
    </div>
    <div class="est-checks">
      <div class="echeck"><b>Budget</b>${b ? `${pill(b.verdict)}<span>${esc(b.text)}</span><q>${esc(b.quote || "")}</q>`
        : `<span class="vpill">Not given</span><span>Ask for a budget range before quoting.</span>`}</div>
      <div class="echeck"><b>Deadline</b>${t.verdict ? `${pill(t.verdict)}<span>${t.weeks_available} weeks until ${esc(t.deadline)}; the work needs ${t.weeks_low}–${t.weeks_high}.</span><q>${esc(t.quote || "")}</q>`
        : `<span class="vpill">No date</span><span>No confirmed launch date to check against.</span>`}</div>
    </div>
    <h3 class="est-h">Breakdown</h3>
    <ul class="est-lines">${e.lines.map((l) => `
      <li class="${l.assumption ? "assumed" : ""} k-${l.kind}">
        <div class="el-top"><span class="el-label">${esc(l.label)}</span><span class="el-h">${hrs(l.low_h, l.high_h)}</span></div>
        <div class="el-bar" aria-hidden="true"><span style="left:${(Math.max(0, Math.min(l.low_h, l.high_h)) / max) * 100}%;width:${Math.max(2, (Math.abs(l.high_h - l.low_h) || 0.5) / max * 100)}%"></span></div>
        <div class="el-basis small muted">${l.quote ? `<q>${esc(l.quote)}</q> · ` : l.assumption ? `<span class="tagx">assumption</span> ` : ""}${esc(l.basis)}</div>
      </li>`).join("")}</ul>
    ${e.assumptions.length ? `<div class="est-narrow"><h3 class="est-h">How to narrow the range</h3>
      <ul>${e.assumptions.map((a) => `<li>${esc(a)}</li>`).join("")}</ul>
      <button type="button" class="chip" id="est-ask">Ask the client these questions →</button></div>` : ""}
    <div class="panel-bar" style="margin-top:16px"><p>Quote draft with the assumptions written in.</p>
      <div class="row" style="gap:8px"><button type="button" id="est-dl">.md</button>
      <button type="button" class="primary" id="est-copy">Copy quote</button></div></div>
    <textarea id="est-quote" rows="12" aria-label="Quote draft">${esc(e.quote_markdown)}</textarea>`;
  $("#est-copy").addEventListener("click", () => copy($("#est-quote").value, "Quote"));
  $("#est-dl").addEventListener("click", () => download($("#est-quote").value, "estimate.md"));
  $("#est-ask")?.addEventListener("click", () => selectTab("tab-questions"));
}
function download(text, name) {
  const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(new Blob([text], { type: "text/markdown" })), download: name });
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

/* =========================================================================
   2. Scope guard
   ========================================================================= */
const SCOPE_SAMPLE = "Hey, one more thing! Can you also add online payments with Razorpay and a careers page? Also customers should be able to log in. And can we launch two weeks earlier, by 1 March 2027? Also a small popup for offers would be nice.";
const KIND = {
  new: ["bad", "New"], changed: ["warn", "Changed"], possible: ["warn", "Possible extra"], confirm: ["warn", "Was a maybe"],
  removed: ["muted", "Removed"], info: ["info", "New info"], in_scope: ["ok", "In scope"],
};

function renderBaselineBar() {
  const bar = $("#sg-baseline");
  if (!bar) return;
  const b = state.baseline;
  if (b) {
    bar.innerHTML = `<span class="vpill ok">${b.sealed ? "Signed baseline" : "Locked baseline"}</span>
      <span class="small">${esc(b.label)}${b.price ? ` · ${money(b.price, b.currency || "INR")}` : ""}</span>
      <button type="button" class="chip" id="sg-unlock" style="margin-left:auto">Use current draft</button>`;
    $("#sg-unlock")?.addEventListener("click", () => {
      state.baseline = null;
      window.syncActiveProject?.({ baseline: null });
      renderBaselineBar();
      toast("Comparing against current draft");
    });
  } else {
    bar.innerHTML = `<span class="vpill">Current draft</span>
      <span class="small muted">Comparing against your current workspace brief.</span>
      <button type="button" class="chip" id="sg-lock-now" style="margin-left:auto">🔒 Lock as baseline</button>`;
    $("#sg-lock-now")?.addEventListener("click", () => {
      if (!state.original) { toast("Review a request first"); return; }
      window.lockScopeBaseline({
        label: $("#pr-client")?.value.trim() ? `Brief for ${$("#pr-client").value.trim()}` : "Locked brief baseline",
        price: state.proposal?.price || null,
        currency: $("#est-cur")?.value || "INR",
        rate: Number($("#est-rate")?.value) || 800,
      });
    });
  }
}
window.renderBaselineBar = renderBaselineBar;

window.lockScopeBaseline = function (opts = {}) {
  if (!state.original) return;
  state.baseline = {
    text: opts.text || state.original,
    overrides: opts.overrides ? JSON.parse(JSON.stringify(opts.overrides)) : JSON.parse(JSON.stringify(state.overrides || [])),
    label: opts.label || "Locked proposal baseline",
    price: opts.price || null,
    currency: opts.currency || $("#est-cur")?.value || "INR",
    rate: opts.rate || Number($("#est-rate")?.value) || 800,
    lockedAt: Date.now(),
    signedAt: opts.signedAt || null,
    sealed: Boolean(opts.sealed),
  };
  window.syncActiveProject?.({
    baseline: state.baseline,
    stage: state.baseline.sealed ? "signed" : undefined,
  });
  renderBaselineBar();
  toast(state.baseline.sealed ? "Signed proposal verified & locked as baseline" : "Scope baseline locked");
};

async function unpackFrag(code) {
  const s = code.slice(1).replace(/-/g, "+").replace(/_/g, "/");
  const bytes = Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
  if (code[0] === "j") return JSON.parse(new TextDecoder().decode(bytes));
  if (code[0] === "z" && "DecompressionStream" in window) {
    const buf = await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("deflate-raw"))).arrayBuffer();
    return JSON.parse(new TextDecoder().decode(buf));
  }
  throw new Error("Unsupported link format");
}

$("#sg-import-signed")?.addEventListener("click", () => {
  const box = $("#sg-signed-box");
  box.hidden = !box.hidden;
  if (!box.hidden) $("#sg-signed-input").focus();
});
$("#sg-signed-cancel")?.addEventListener("click", () => { $("#sg-signed-box").hidden = true; });
$("#sg-signed-apply")?.addEventListener("click", async () => {
  const raw = ($("#sg-signed-input")?.value || "").trim();
  const m = raw.match(/#s=([\w-]+)/);
  if (!m) { toast("Paste a valid signed proposal link containing #s=..."); return; }
  try {
    const data = await unpackFrag(m[1]);
    if (!data?.p || !data?.sig) throw new Error("Missing signed proposal payload");
    const chk = await api("/api/proposal/verify", { proposal: data.p, ...data.sig });
    if (!chk.valid) { toast("Seal check failed: proposal was altered after signing"); return; }
    window.lockScopeBaseline({
      label: `${data.p.title || "Proposal"} · Signed by ${data.sig.signer}`,
      price: data.p.price,
      currency: data.p.currency,
      rate: data.p.rate || Number($("#est-rate")?.value) || 800,
      signedAt: data.sig.signed_at,
      sealed: true,
    });
    $("#sg-signed-box").hidden = true;
    $("#sg-signed-input").value = "";
  } catch (e) { toast(e.message || "Could not read signed link"); }
});

$("#scope-sample").addEventListener("click", () => { $("#scope-msg").value = SCOPE_SAMPLE; $("#scope-msg").focus(); });
$("#scope-go").addEventListener("click", async () => {
  const message = $("#scope-msg").value;
  if (!state.review) { toast("Review a request first"); return; }
  if (!message.trim()) { toast("Paste the client's new message first"); $("#scope-msg").focus(); return; }
  const btn = $("#scope-go"); btn.disabled = true; btn.innerHTML = '<span class="spin" aria-hidden="true"></span> Checking…';
  const base = state.baseline;
  const agreedText = base ? base.text : state.original;
  const agreedOverrides = base ? (base.overrides || []) : (state.overrides || []);
  try { renderScope(await api("/api/scope-check", { agreed: agreedText, message, agreed_overrides: agreedOverrides }), message); }
  catch (e) { toast(e.message); }
  finally { btn.disabled = false; btn.textContent = "Check scope"; }
});

function markText(text, changes) {
  const spans = changes.filter((c) => c.start != null && c.kind !== "in_scope").sort((a, b) => a.start - b.start);
  let out = "", pos = 0;
  for (const c of spans) {
    if (c.start < pos) continue;
    out += esc(text.slice(pos, c.start)) + `<mark class="sg ${KIND[c.kind][0]}">${esc(text.slice(c.start, c.end))}</mark>`;
    pos = c.end;
  }
  return out + esc(text.slice(pos));
}
function scopePrintHtml(r, message, extraTxt) {
  const date = new Date().toLocaleDateString(undefined, { year: "numeric", month: "long", day: "numeric" });
  const baseLabel = state.baseline ? `${state.baseline.label}` : "Agreed project brief";
  const clientName = $("#pr-client")?.value.trim();
  const meName = $("#pr-me")?.value.trim();
  const meta = [clientName && `Client: ${esc(clientName)}`, meName && `Prepared by: ${esc(meName)}`, `Date: ${esc(date)}`].filter(Boolean).join(" · ");
  return `<!doctype html><html><head><meta charset="utf-8"><title>Scope Change Request</title>
    <style>
      body{font:14px/1.6 Inter,system-ui,sans-serif;color:#18181b;max-width:740px;margin:28px auto;padding:0 24px}
      .hdr{border-bottom:2px solid #18181b;padding-bottom:12px;margin-bottom:18px;display:flex;justify-content:space-between;align-items:flex-end;gap:12px}
      .brand{font-weight:800;font-size:18px}.sub{font-size:12px;color:#52525b}
      .pill{display:inline-block;padding:4px 10px;border-radius:999px;font-weight:700;font-size:12px;background:${r.verdict === "in_scope" ? "#d3f9d8" : "#ffe3e3"};color:${r.verdict === "in_scope" ? "#1e5628" : "#9c1f1f"}}
      .box{padding:12px 14px;border:1px solid #cbd5e1;border-radius:10px;background:#f8fafc;margin:12px 0;white-space:pre-wrap}
      ul{padding-left:18px}li{margin:6px 0}
      .draft{padding:14px;border-left:4px solid #1864ab;background:#f1f5f9;white-space:pre-wrap;font-size:13.5px}
      .foot{margin-top:26px;font-size:11.5px;color:#64748b;border-top:1px dashed #cbd5e1;padding-top:10px}
    </style></head><body>
    <div class="hdr"><div><div class="brand">Scopelight · Scope Check</div><div class="sub">${meta}</div></div>
      <span class="pill">${r.verdict === "in_scope" ? "Within scope" : "Change request needed"}</span></div>
    <p><b>Baseline:</b> ${esc(baseLabel)}</p>
    <p><b>Summary:</b> ${esc(r.summary)}${esc(extraTxt)}</p>
    <h3>Client message</h3><div class="box">${esc(message)}</div>
    <h3>Items flagged</h3><ul>${r.changes.map((c) => `<li><b>${esc(KIND[c.kind][1])} — ${esc(c.label)}:</b> ${esc(c.note)}${c.high_h ? ` (${c.low_h}–${c.high_h} h)` : ""}${c.quote ? ` — <i>“${esc(c.quote)}”</i>` : ""}</li>`).join("")}</ul>
    <h3>Reply / Change Request Draft</h3><div class="draft">${esc($("#sg-text")?.value || r.message)}</div>
    <p class="foot">Prepared with Scopelight. Work outside the agreed baseline starts only after written client approval.</p>
    </body></html>`;
}
function renderScope(r, message) {
  const est = state.estimate;
  const useRate = state.baseline?.rate || est?.rate;
  const useCur = state.baseline?.currency || est?.currency || "INR";
  const extra = r.extra_high_h && useRate
    ? ` · about ${money(r.extra_low_h * useRate, useCur)}–${money(r.extra_high_h * useRate, useCur)} at your rate` : "";
  const ok = r.verdict === "in_scope";
  $("#scope-out").innerHTML = `
    <div class="sg-verdict ${ok ? "ok" : "bad"}"><span class="sg-ic" aria-hidden="true">${ok ? "✓" : "!"}</span>
      <div><b>${ok ? "Within scope" : "Change request needed"}</b><p class="small">${esc(r.summary)}${extra}</p></div></div>
    <div class="sg-msg">${markText(message, r.changes)}</div>
    <ul class="sg-list">${r.changes.map((c) => `
      <li class="${KIND[c.kind][0]}"><span class="vpill ${KIND[c.kind][0]}">${KIND[c.kind][1]}</span>
        <div><b>${esc(c.label)}</b>${c.before ? ` <span class="muted small">was “${esc(c.before)}”</span>` : ""}
        <p class="small muted">${esc(c.note)}${c.high_h ? ` · ${c.low_h}–${c.high_h} h` : ""}</p>
        ${c.quote ? `<q class="small">${esc(c.quote)}</q>` : ""}</div></li>`).join("")}</ul>
    <div class="panel-bar" style="margin-top:14px"><p>${ok ? "Reply" : "Change request draft"}: edit before sending.</p>
      <div class="row" style="gap:8px"><button type="button" id="sg-print">Print / PDF</button>
      <button type="button" class="primary" id="sg-copy">Copy message</button></div></div>
    <textarea id="sg-text" rows="9" aria-label="Change request message">${esc(r.message)}</textarea>`;
  $("#sg-copy").addEventListener("click", () => copy($("#sg-text").value, "Message"));
  $("#sg-print").addEventListener("click", () => {
    const f = Object.assign(document.createElement("iframe"), { title: "print", style: "position:fixed;width:0;height:0;border:0;right:0;bottom:0" });
    document.body.appendChild(f);
    f.srcdoc = scopePrintHtml(r, message, extra);
    f.onload = () => { f.contentWindow.focus(); f.contentWindow.print(); setTimeout(() => f.remove(), 1500); };
    toast("Choose “Save as PDF” in the print dialog");
  });
}

/* =========================================================================
   3. Client answer form link
   ========================================================================= */
// A feature question about one unsure item ("maybe with online booking") gets yes / later / no buttons.
function featureOf(q, text) {
  if (!q || q.slot !== "features" || !/at launch|or later/i.test(text)) return undefined;
  const it = state.review.items.find((i) => i.slot === "features" && i.status !== "confirmed" && !i.excluded &&
    text.toLowerCase().includes(i.value.toLowerCase()));
  return it ? it.value.toLowerCase() : undefined;
}
$("#form-link").addEventListener("click", async () => {
  if (!state.review) return;
  const qs = [...document.querySelectorAll("#questions [contenteditable]")].map((d, n) => ({
    n: n + 1, s: state.review.questions[n]?.slot || "other", t: d.textContent.trim(),
    f: featureOf(state.review.questions[n], d.textContent) })).filter((q) => q.t);
  if (!qs.length) { toast("No questions to send"); return; }
  const id = Math.random().toString(36).slice(2, 10);
  const forms = store.get(FKEY, {});
  forms[id] = { original: state.original, questions: state.review.questions, at: Date.now() };
  const keep = Object.entries(forms).sort((a, b) => b[1].at - a[1].at).slice(0, 25);
  store.set(FKEY, Object.fromEntries(keep));
  const url = `${location.origin}/answer#f=${b64e({ v: 1, id, q: qs })}`;
  const msg = `Hi! To give you an accurate quote I have ${qs.length} quick question${qs.length > 1 ? "s" : ""}. You can answer them here (takes about 2 minutes): ${url}`;
  const out = $("#form-out");
  window.syncActiveProject?.({ stage: "questions" });
  out.hidden = false;
  out.innerHTML = `<div class="form-card">
    <p><b>Answer form ready.</b> The client answers ${qs.length} question${qs.length > 1 ? "s" : ""} with simple inputs, then sends you a link back. Opening that link updates this brief automatically.</p>
    <div class="link-row"><input readonly value="${esc(url)}" aria-label="Answer form link"><button type="button" class="primary" id="fl-copy">Copy link</button></div>
    <div class="row" style="gap:8px; flex-wrap:wrap">
      <a class="btn" target="_blank" rel="noopener" href="https://wa.me/?text=${encodeURIComponent(msg)}">Share on WhatsApp</a>
      <a class="btn" href="mailto:?subject=${encodeURIComponent("A few questions about your project")}&body=${encodeURIComponent(msg)}">Email</a>
      <a class="btn" target="_blank" rel="noopener" href="${esc(url)}">Preview form</a></div>
    <p class="small muted">The questions travel inside the link; the request text never leaves this browser.</p></div>`;
  $("#fl-copy").addEventListener("click", () => copy(url, "Form link"));
});

// Returning answers: /app#a=<code>
(async () => {
  const m = location.hash.match(/^#a=([\w-]+)$/);
  if (!m) return;
  history.replaceState(null, "", location.pathname + location.search);
  let data;
  try { data = b64d(m[1]); } catch { toast("That answer link is damaged"); return; }
  if (!data || typeof data.reply !== "string") return;
  const form = store.get(FKEY, {})[data.id];
  if (!form) {
    $("#reply").value = data.reply.slice(0, 20000);
    toast("Answers received. Open the original request on this device, review it, then press Update brief.");
    return;
  }
  req.value = form.original; req.dispatchEvent(new Event("input"));
  await run();
  if (!state.review) return;
  $("#reply").value = data.reply.slice(0, 20000);
  selectTab("tab-reply");
  $("#update").click();
  toast(`${data.name ? data.name + "'s" : "The client's"} answers were applied`);
})();
