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
   VOICE INPUT (Web Speech API + server AI fallback, Hinglish & English)
   ===================================================================== */
(() => {
  const DEV_RE = /[\u0900-\u097f]/;
  const DEV_TOKEN_RE = /[\u0900-\u0963\u0966-\u097f]+(?:[\u093c\u094d-\u094f-][\u0900-\u0963\u0966-\u097f]+)*|।/g;
  const DO_VERB_PREV = new Set(["हटा", "छोड़", "रहने", "बता", "भेज", "कर", "बना", "लगा", "डाल", "जोड़", "रख", "ले", "दे"]);
  const DEV_VOCAB = {
    "०": "0", "१": "1", "२": "2", "३": "3", "४": "4", "५": "5", "६": "6", "७": "7", "८": "8", "९": "9",
    "वेबसाइट": "website", "वेबसाईट": "website", "वेबसाइटें": "website", "वेबसाइट्स": "website",
    "साइट": "site", "साईट": "site", "साइट्स": "site",
    "ऐप": "app", "एप": "app", "ऍप": "app", "ऐप्स": "app", "एप्स": "app",
    "एप्लीकेशन": "application", "ऐप्लीकेशन": "application", "एप्लिकेशन": "application",
    "मोबाइल": "mobile", "एंड्रॉयड": "android", "एंड्रॉइड": "android", "आईओएस": "ios", "आयओएस": "ios",
    "डैशबोर्ड": "dashboard", "ई-कॉमर्स": "ecommerce", "ईकॉमर्स": "ecommerce", "पोर्टफोलियो": "portfolio",
    "स्टोर": "store", "ऑनलाइन": "online", "शॉप": "shop", "दुकान": "shop",
    "वर्डप्रेस": "wordpress", "शॉपिफाई": "shopify", "शॉपिफ़ाई": "shopify", "विक्स": "wix", "वेबफ्लो": "webflow",
    "रिएक्ट": "react", "नेक्स्टजेएस": "nextjs", "व्यू": "vue", "एंगुलर": "angular",
    "लारावेल": "laravel", "जेंगो": "django", "नोड": "nodejs",
    "फ्लटर": "flutter", "पीएचपी": "php", "पायथन": "python", "डेटाबेस": "database",
    "फायरबेस": "firebase", "फ़ायरबेस": "firebase", "सुपाबेस": "supabase",
    "मोंगोडीबी": "mongodb", "मायएसक्यूएल": "mysql", "पोस्टग्रेस": "postgres", "फिग्मा": "figma", "फ़िग्मा": "figma",
    "पेज": "pages", "पेज़": "pages", "पेजेस": "pages", "पेजों": "pages", "पन्ने": "pages",
    "स्क्रीन": "screens", "स्क्रीन्स": "screens", "स्क्रीनों": "screens",
    "होम": "home", "होमपेज": "homepage", "अबाउट": "about", "एबाउट": "about",
    "कॉन्टैक्ट": "contact", "कांटेक्ट": "contact", "संपर्क": "contact",
    "गैलरी": "gallery", "मेनू": "menu", "मेन्यू": "menu",
    "सर्विसेज": "services", "सर्विस": "service", "प्रोडक्ट्स": "products", "प्रोडक्ट": "product",
    "प्राइसिंग": "pricing", "टीम": "team", "ब्लॉग": "blog", "इवेंट्स": "events",
    "करियर": "careers", "करियर्स": "careers", "शेड्यूल": "schedule", "क्लासेस": "classes",
    "कोर्स": "course", "कोर्सेस": "courses", "टेस्टिमोनियल्स": "testimonials",
    "बुकिंग": "booking", "अपोइंटमेंट": "appointment", "अपॉइंटमेंट": "appointment",
    "पेमेंट": "payment", "पेमेंट्स": "payments", "पेमेन्ट": "payment",
    "गेटवे": "gateway", "चेकआउट": "checkout", "कार्ट": "cart", "ऑर्डर": "order", "ऑर्डर्स": "orders",
    "लॉगिन": "login", "लॉग-इन": "login", "साइनअप": "signup", "साइन-अप": "signup",
    "रजिस्ट्रेशन": "registration", "रजिस्टर": "registration", "अकाउंट": "account", "ओटीपी": "otp",
    "फॉर्म": "form", "फ़ॉर्म": "form", "फॉर्म्स": "forms", "फ़ॉर्म्स": "forms",
    "इंक्वायरी": "inquiry", "इन्क्वायरी": "inquiry", "एडमिन": "admin", "पैनल": "panel",
    "चैट": "chat", "चैटबॉट": "chatbot", "व्हाट्सएप": "whatsapp", "व्हाट्सऐप": "whatsapp", "वॉट्सऐप": "whatsapp",
    "ईमेल": "email", "सर्च": "search", "फिल्टर": "filters", "फिल्टर्स": "filters",
    "रिव्यू": "reviews", "रिव्यूज": "reviews", "रेटिंग": "ratings",
    "मैप": "map", "मैप्स": "maps", "कैलेंडर": "calendar", "नोटिफिकेशन": "notifications", "नोटिफिकेशन्स": "notifications",
    "सब्सक्रिप्शन": "subscriptions", "सब्सक्रिप्शन्स": "subscriptions", "मेम्बरशिप": "membership", "मेंबरशिप": "membership",
    "इन्वेंटरी": "inventory", "ट्रैकिंग": "tracking", "डिलीवरी": "delivery",
    "रेजरपे": "razorpay", "रेज़रपे": "razorpay", "यूपीआई": "upi", "स्ट्राइप": "stripe", "पेपाल": "paypal",
    "सीओडी": "cod", "कूपन": "coupons", "कूपन्स": "coupons", "विशलिस्ट": "wishlist", "इनवॉइस": "invoice",
    "रिस्पॉन्सिव": "responsive", "रिस्पांसिव": "responsive", "डार्क": "dark", "मोड": "mode",
    "एसईओ": "seo", "एनालिटिक्स": "analytics", "गूगल": "google", "इंस्टाग्राम": "instagram",
    "न्यूज़लेटर": "newsletter", "न्यूजलेटर": "newsletter", "अपलोड": "upload",
    "बजट": "budget", "बज़ट": "budget", "खर्च": "budget", "खर्चा": "budget", "कीमत": "budget",
    "पैसा": "budget", "पैसे": "budget",
    "रुपये": "rupees", "रुपए": "rupees", "रुपया": "rupees", "रुपयों": "rupees", "रुपय": "rupees",
    "हजार": "hazar", "हज़ार": "hazar", "हजारों": "hazar", "हज़ारों": "hazar",
    "लाख": "lakh", "करोड़": "crore", "डेढ़": "1.5", "ढाई": "2.5",
    "एक": "1", "दो": "2", "तीन": "3", "चार": "4", "पांच": "5", "पाँच": "5",
    "छह": "6", "छः": "6", "सात": "7", "आठ": "8", "नौ": "9", "दस": "10",
    "ग्यारह": "11", "बारह": "12", "तेरह": "13", "चौदह": "14", "पंद्रह": "15",
    "सोलह": "16", "सत्रह": "17", "अठारह": "18", "उन्नीस": "19", "बीस": "20",
    "पच्चीस": "25", "तीस": "30", "पैंतीस": "35", "चालीस": "40", "पैंतालीस": "45",
    "पचास": "50", "साठ": "60", "सत्तर": "70", "अस्सी": "80", "नब्बे": "90", "सौ": "100",
    "सस्ता": "sasta", "कम": "kam", "अफोर्डेबल": "affordable", "अफ़ोर्डेबल": "affordable", "रीज़नेबल": "reasonable",
    "डेडलाइन": "deadline", "टाइमलाइन": "timeline", "लॉन्च": "launch", "जल्दी": "jaldi",
    "फटाफट": "jaldi", "तुरंत": "urgent", "अर्जेंट": "urgent", "अगले": "agle", "अगला": "agle", "इस": "is",
    "कल": "tomorrow", "परसों": "parso", "हफ्ते": "hafte", "हफ़्ते": "hafte", "हफ्ता": "hafte", "हफ़्ता": "hafte",
    "सप्ताह": "hafte", "महीने": "mahine", "महीना": "mahine", "दिन": "din", "दिनों": "din", "साल": "saal", "अंदर": "andar",
    "जनवरी": "january", "फरवरी": "february", "मार्च": "march", "अप्रैल": "april",
    "मई": "may", "जून": "june", "जुलाई": "july", "अगस्त": "august",
    "सितंबर": "september", "अक्टूबर": "october", "नवंबर": "november", "दिसंबर": "december",
    "डिज़ाइन": "design", "डिजाइन": "design", "मॉडर्न": "modern", "सिंपल": "simple",
    "साफ": "clean", "क्लीन": "clean", "प्रोफेशनल": "professional", "अच्छा": "acha", "अच्छी": "acha", "अच्छे": "ache",
    "थीम": "theme", "लेआउट": "layout", "प्रीमियम": "premium",
    "फोटो": "photos", "फ़ोटो": "photos", "फोटोज": "photos", "फ़ोटोज़": "photos",
    "तस्वीरें": "photos", "तस्वीर": "photos", "इमेज": "images", "इमेजेस": "images",
    "वीडियो": "videos", "वीडियोज": "videos", "कंटेंट": "content", "लोगो": "logo", "टेक्स्ट": "text",
    "डोमेन": "domain", "होस्टिंग": "hosting", "सर्वर": "server", "गोडैडी": "godaddy", "होस्टिंगर": "hostinger",
    "रिवीजन": "revisions", "रिविजन": "revisions", "रिवीजन्स": "revisions", "रिविजन्स": "revisions",
    "बदलाव": "revisions", "चेंज": "changes", "चेंजेस": "changes", "राउंड": "rounds", "राउंड्स": "rounds",
    "अप्रूवल": "approval", "अप्रूव": "approve", "फाइनल": "final", "ओनर": "owner",
    "योगा": "yoga", "स्टूडियो": "studio", "बिजनेस": "business", "कंपनी": "company", "कम्पनी": "company",
    "स्टार्टअप": "startup", "कस्टमर": "customer", "कस्टमर्स": "customers", "क्लाइंट": "client", "क्लाइंट्स": "clients",
    "यूजर": "user", "यूजर्स": "users", "मेंबर": "member", "मेंबर्स": "members", "स्टूडेंट": "student", "स्टूडेंट्स": "students",
    "रेस्टोरेंट": "restaurant", "कैफे": "cafe", "बेकरी": "bakery", "क्लिनिक": "clinic", "क्लीनिक": "clinic",
    "हॉस्पिटल": "hospital", "होटल": "hotel", "सलून": "salon", "सैलून": "salon", "जिम": "gym", "फिटनेस": "fitness",
    "कोचिंग": "coaching", "स्कूल": "school", "कॉलेज": "college", "बुटीक": "boutique", "फैशन": "fashion",
    "ज्वेलरी": "jewellery", "फर्नीचर": "furniture", "फोटोग्राफी": "photography", "एजेंसी": "agency",
    "प्रॉपर्टी": "property", "इंश्योरेंस": "insurance", "सॉफ्टवेयर": "software", "सिस्टम": "system",
    "प्लेटफॉर्म": "platform", "प्लेटफ़ॉर्म": "platform", "पोर्टल": "portal", "फीचर": "feature", "फीचर्स": "features",
    "प्रोफाइल": "profile", "प्रोफ़ाइल": "profile", "डिटेल": "detail", "डिटेल्स": "details", "मैसेज": "message",
    "सपोर्ट": "support", "हेल्प": "help", "डिस्काउंट": "discount", "ऑफर": "offer", "ऑफ़र": "offer",
    "कैटलॉग": "catalog", "प्राइवेसी": "privacy", "सिक्योरिटी": "security", "डेमो": "demo", "मीटिंग": "meeting",
    "कॉल": "call", "आइडिया": "idea", "कोटेशन": "quotation", "एस्टिमेट": "estimate", "प्रपोजल": "proposal",
    "बिलिंग": "billing", "जीएसटी": "gst", "टैक्स": "tax", "एड्रेस": "address", "पासवर्ड": "password",
    "लॉगआउट": "logout", "डाउनलोड": "download", "अपडेट": "update", "क्रिएट": "create", "एडिट": "edit",
    "डिलीट": "delete", "मैनेज": "manage", "मैनेजमेंट": "management", "इंटीग्रेट": "integrate", "इंटीग्रेशन": "integration",
    "कस्टम": "custom", "कस्टमाइज": "customize", "बेसिक": "basic", "एडवांस्ड": "advanced", "स्टैंडर्ड": "standard",
    "फ्री": "free", "फास्ट": "fast", "फ़ास्ट": "fast", "यूनिक": "unique", "बटन": "button",
    "हेडर": "header", "फुटर": "footer", "बैनर": "banner", "स्लाइडर": "slider", "लिस्ट": "list",
    "लिस्टिंग": "listing", "लिस्टिंग्स": "listings", "सेक्शन": "section", "सेक्शन्स": "sections",
    "रिपोर्ट": "report", "रिपोर्ट्स": "reports", "फीडबैक": "feedback", "ऑडियो": "audio", "कमेंट": "comment",
    "कमेंट्स": "comments", "शेयर": "share", "सेव": "save", "नंबर": "number", "ब्रांड": "brand",
    "कलर": "color", "कलर्स": "colors", "फॉन्ट": "font", "फ़ॉन्ट": "font", "वायरफ्रेम": "wireframe", "मॉकअप": "mockup",
    "चाहिए": "chahiye", "चाहिये": "chahiye", "बनानी": "banwani", "बनवानी": "banwani", "बनवाना": "banwani",
    "बनाना": "banana", "बनाओ": "banao", "बनाएं": "banayen", "बनाएंगे": "banayenge", "बनाऊंगा": "banaunga",
    "चाहते": "chahte", "चाहता": "chahta", "चाहती": "chahti",
    "कर": "kar", "करना": "karna", "करनी": "karni", "करने": "karne", "करें": "karen", "करेंगे": "karenge", "करूंगा": "karunga",
    "सकता": "sakta", "सकती": "sakti", "सकते": "sakte", "सकें": "saken",
    "रखना": "rakhna", "रखो": "rakho", "रखें": "rakhen", "लगेगा": "lagega", "मिलेगा": "milega",
    "महंगा": "mehnga", "महंगी": "mehngi", "बढ़िया": "badhiya", "आसान": "aasaan", "तैयार": "taiyar",
    "जरूरी": "zaroori", "ज़रूरी": "zaroori", "जरूरत": "zaroorat", "ज़रूरत": "zaroorat",
    "शायद": "shayad", "लगभग": "lagbhag", "करीब": "kareeb", "क़रीब": "kareeb",
    "आसपास": "aas paas", "आस-पास": "aas paas",
    "वगैरह": "etc", "वगैरा": "etc", "इत्यादि": "etc", "आदि": "etc",
    "नहीं": "nahi", "नही": "nahi", "ना": "nahi", "बिना": "without", "मत": "mat",
    "छोड़": "chhod", "हटा": "hata", "रहने": "rehne", "बता": "bata", "बताना": "batana", "बताओ": "batao",
    "भेज": "bhej", "भेजना": "bhejna", "भेजो": "bhejo", "भेजेंगे": "bhejenge", "डिस्कस": "discuss",
    "और": "aur", "या": "ya", "भी": "bhi", "तो": "toh", "अगर": "agar", "लेकिन": "lekin", "मगर": "magar", "ताकि": "taaki",
    "बाद": "baad", "में": "mein", "से": "se", "का": "ka", "की": "ki", "के": "ke", "को": "ko", "पे": "pe",
    "लिए": "liye", "साथ": "saath", "है": "hai", "हैं": "hain", "हो": "ho", "पर": "par", "कि": "ki",
    "मैं": "main", "हम": "hum", "हमें": "humein", "मुझे": "mujhe", "मेरा": "mera", "मेरी": "meri", "मेरे": "mere",
    "हमारा": "humara", "हमारी": "humari", "हमारे": "humare", "अपना": "apna", "अपनी": "apni", "अपने": "apne",
    "आप": "aap", "आपका": "aapka", "आपकी": "aapki", "आपके": "aapke",
    "अभी": "abhi", "दे": "de", "देना": "dena", "देंगे": "denge", "दूंगा": "dunga", "दूंगी": "dungi",
    "पास": "paas", "दोनों": "dono", "कुछ": "kuch", "सब": "sab", "बहुत": "bahut", "थोड़ा": "thoda", "ज्यादा": "zyada", "ज़्यादा": "zyada",
    "क्या": "kya", "कब": "kab", "कैसे": "kaise", "क्यों": "kyon", "क्योंकि": "kyonki", "सिर्फ": "sirf", "सिर्फ़": "sirf",
    "सोच": "soch", "रहे": "rahe", "रहा": "raha", "रही": "rahi", "हूं": "hoon", "हूँ": "hoon", "देखते": "dekhte",
    "भाई": "bhai", "यार": "yaar", "ये": "ye", "वो": "wo", "इसकी": "iski", "इसमें": "isme", "उसमें": "usme",
    "नया": "naya", "नई": "nai", "नए": "naye", "वाला": "wala", "वाली": "wali", "वाले": "wale",
    "जैसा": "jaisa", "जैसी": "jaisi", "शुरू": "shuru", "तारीख": "tareekh", "फेसबुक": "facebook",
    "प्राइस": "price", "कॉस्ट": "cost", "होगा": "hoga", "होगी": "hogi", "जाएगा": "jayega", "जाएगी": "jayegi",
    "करके": "karke", "करवा": "karwa", "करवानी": "karwani", "लगाना": "lagana", "डालना": "daalna",
    "चाहूंगा": "chahunga", "चाहूंगी": "chahungi",
    "आई": "I", "आइ": "I", "वी": "we", "यू": "you", "ए": "a", "एन": "an", "द": "the",
    "नीड": "need", "वांट": "want", "वॉन्ट": "want", "वुड": "would", "लाइक": "like", "हैव": "have",
    "फॉर": "for", "फ़ॉर": "for", "विद": "with", "अबाउट": "about", "एंड": "and", "इन": "in", "ऑन": "on",
    "माई": "my", "माय": "my", "अवर": "our", "योर": "your", "दिस": "this", "दैट": "that",
    "इज़": "is", "इज": "is", "आर": "are", "कैन": "can", "विल": "will", "बिल्ड": "build", "मेक": "make",
    "क्रिएट": "create", "डॉलर": "dollar", "डॉलर्स": "dollars", "प्लीज": "please", "प्लीज़": "please",
    "हैलो": "hello", "हाय": "hi", "थैंक्स": "thanks", "ग्रे": "gray",
  };
  const DEV_VOWELS = { "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo", "ऋ": "ri", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऑ": "o" };
  const DEV_MATRAS = { "ा": "a", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo", "ृ": "ri", "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ॉ": "o", "ं": "n", "ँ": "n", "ः": "h", "्": "" };
  const DEV_VOWEL_MATRAS = new Set(["ा", "ि", "ी", "ु", "ू", "ृ", "े", "ै", "ो", "ौ", "ॉ"]);
  const DEV_LABIALS = new Set(["प", "फ", "ब", "भ", "म", "फ़"]);
  const DEV_CONS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "ng", "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "ny",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n", "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m", "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh",
    "ष": "sh", "स": "s", "ह": "h", "ड़": "d", "ढ़": "dh", "क़": "q", "ख़": "kh", "ग़": "g", "ज़": "z", "फ़": "f",
  };

  function nextHasVowel(word, idx) {
    if (idx >= word.length) return false;
    let j = idx;
    if (DEV_CONS[word.slice(idx, idx + 2)]) j += 2;
    else if (DEV_CONS[word[idx]]) j += 1;
    else return false;
    return j < word.length && DEV_VOWEL_MATRAS.has(word[j]);
  }

  function translitWord(word) {
    if (DEV_VOCAB[word]) return DEV_VOCAB[word];
    if (word in DEV_MATRAS || word === "़") return "";
    const out = [];
    let i = 0, hadVowel = false, afterCluster = false;
    while (i < word.length) {
      const ch = word[i], pair = word.slice(i, i + 2);
      let cons = null;
      if (word.slice(i, i + 3) === "ज्ञ") { cons = "gy"; i += 3; }
      else if (DEV_CONS[pair]) { cons = DEV_CONS[pair]; i += 2; }
      else if (DEV_CONS[ch]) { cons = DEV_CONS[ch]; i += 1; }
      else if (DEV_VOWELS[ch]) { out.push(DEV_VOWELS[ch]); hadVowel = true; afterCluster = false; i += 1; continue; }
      else if (ch in DEV_MATRAS) {
        if (ch === "ं" || ch === "ँ") {
          out.push(DEV_LABIALS.has(word[i + 1] || "") ? "m" : "n");
          afterCluster = true;
        } else {
          out.push(DEV_MATRAS[ch]);
          afterCluster = false;
        }
        i += 1;
        continue;
      } else if (DEV_VOCAB[ch]) { out.push(DEV_VOCAB[ch]); hadVowel = true; afterCluster = false; i += 1; continue; }
      else { out.push(ch.charCodeAt(0) < 128 ? ch : ""); afterCluster = false; i += 1; continue; }
      out.push(cons);
      const nxt = word[i] || "";
      if (nxt === "्") { afterCluster = true; i += 1; }
      else if (DEV_VOWEL_MATRAS.has(nxt)) { out.push(DEV_MATRAS[nxt]); hadVowel = true; afterCluster = false; i += 1; }
      else if (nxt === "ं" || nxt === "ँ" || nxt === "ः") { out.push("a"); hadVowel = true; afterCluster = false; }
      else if (nxt === "अ") { hadVowel = true; afterCluster = false; }
      else if (nxt && i < word.length) {
        if (hadVowel && !afterCluster && nextHasVowel(word, i)) {
          afterCluster = false;
        } else {
          out.push("a");
          hadVowel = true;
          afterCluster = false;
        }
      }
    }
    return out.join("") || word;
  }

  function devanagariToHinglish(text) {
    if (!text || !DEV_RE.test(text)) return text;
    let prev = "";
    const out = text.replace(DEV_TOKEN_RE, (tok) => {
      let rep;
      if (tok === "।") rep = ".";
      else if (tok === "दो" && DO_VERB_PREV.has(prev)) rep = "do";
      else rep = translitWord(tok);
      prev = tok;
      return rep || " ";
    });
    return out.replace(/\s{2,}/g, " ").trim();
  }

  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const mic = $("#mic"), langSel = $("#mic-lang");
  const MODES = {
    auto: { srLang: "en-IN", apiMode: "auto", label: "Auto (detect voice)" },
    hinglish: { srLang: "hi-IN", apiMode: "hinglish", label: "Hinglish (Hi + En)" },
    "en-IN": { srLang: "en-IN", apiMode: "english", label: "English (IN)" },
    "en-US": { srLang: "en-US", apiMode: "english", label: "English (US)" },
  };
  const HINGLISH_HINT_RE = /\b(?:mujhe|muje|mujay|humein|humara|hamara|mera|meri|apna|apne|apni|chahiye|chahie|chaiye|chaya|chahte|banwani|banwana|banani|banana|karwana|karna|karo|karenge|karunga|hai|hain|hoon|aur|bhi|ya|hazar|hazaar|hajar|hajaar|rupaye|rupay|shayad|nahi|mat|agle|hafte|mahine|din|kal|parso|jaldi|sasta|accha|acha|thik|theek|bilkul|abhi|baad|dekh|batao|bhej|kuch|thoda|zyada|kitna|kitne|bhai|yaar|wala|wale|wali|liye|saath|aas\s+paas|lagbhag|kareeb|humko|apko|aapko)\b/i;
  const EN_GRAMMAR_RE = /\b(?:i|we|you|they|my|our|your|this|that|with|for|from|need|want|would|like|build|make|create|have|has|will|can|the|a|an|is|are|please)\b/gi;
  const EN_US_HINT_RE = /\$\s*\d|\busd\b|\bdollars?\b|\b(?:color|colors|customize|customized|favorite|catalog|center|program|canceled|gray)\b/i;
  const EN_IN_HINT_RE = /₹|\b(?:rs\.?|inr|rupees|lakh|lakhs|crore|crores|kindly|revert|prepone|pincode|upi|razorpay|paytm|gst)\b/i;
  const canRecord = () => Boolean(state.voiceNotesAvailable && navigator.mediaDevices?.getUserMedia && typeof MediaRecorder !== "undefined");

  // Start Auto on Chrome's bilingual hi-IN model so Hindi + Hinglish + Indian English loanwords all transcribe from word 1;
  // automatically switch to en-US / en-IN when fluent English is spoken, or back to hi-IN for Hinglish.
  let activeAuto = "hinglish", lastSwitchAt = 0, restarting = false, stopRequested = false;

  function detectVoiceMode(raw, norm, fallback = activeAuto) {
    if (HINGLISH_HINT_RE.test(norm)) return "hinglish";
    const enHits = (norm.match(EN_GRAMMAR_RE) || []).length;
    if (EN_US_HINT_RE.test(norm) && !EN_IN_HINT_RE.test(norm)) return "en-US";
    if (EN_IN_HINT_RE.test(norm) || enHits >= 2) return "en-IN";
    if (DEV_RE.test(raw)) return "hinglish";
    return fallback;
  }

  function updateAutoLabel(detectedKey) {
    const autoOpt = langSel?.querySelector('option[value="auto"]');
    if (!autoOpt) return;
    if (!detectedKey || detectedKey === "auto" || !MODES[detectedKey]) {
      autoOpt.textContent = "Mic: Auto (detect voice)";
      return;
    }
    autoOpt.textContent = `Mic: Auto · ${MODES[detectedKey].label}`;
    mic.title = `Auto-detected: ${MODES[detectedKey].label}`;
  }

  function syncMicVisibility() {
    const show = Boolean(SR || canRecord());
    mic.hidden = !show;
    if (langSel) langSel.hidden = !show;
  }
  syncMicVisibility();
  window.onHealthLoaded = syncMicVisibility;

  if (langSel) {
    try {
      const saved = localStorage.getItem("scopelight-mic-lang");
      if (saved && MODES[saved]) langSel.value = saved;
    } catch {}
    langSel.addEventListener("change", () => {
      try { localStorage.setItem("scopelight-mic-lang", langSel.value); } catch {}
      if (langSel.value !== "auto") updateAutoLabel(null);
    });
  }

  let rec = null, mediaRec = null, mediaStream = null, speechNetFailed = false, base = "";
  const setListening = (on) => {
    mic.classList.toggle("listening", on);
    mic.setAttribute("aria-pressed", String(on));
  };
  const appendDictation = (chunk) => {
    const clean = chunk.trim();
    if (!clean) return;
    const cur = req.value;
    req.value = (cur && !/\s$/.test(cur) ? cur + " " : cur) + clean;
    updateCount();
  };

  async function startRecorder() {
    const modeKey = langSel?.value || "auto";
    const modeCfg = MODES[modeKey] || MODES.auto;
    try {
      mediaStream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      toast("Microphone permission was denied");
      return;
    }
    const mime = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"]
      .find((m) => MediaRecorder.isTypeSupported(m)) || "";
    const ext = mime.includes("ogg") ? "ogg" : mime.includes("mp4") ? "m4a" : "webm";
    const chunks = [];
    mediaRec = mime ? new MediaRecorder(mediaStream, { mimeType: mime }) : new MediaRecorder(mediaStream);
    mediaRec.ondataavailable = (ev) => { if (ev.data && ev.data.size) chunks.push(ev.data); };
    mediaRec.onstop = async () => {
      const tracks = mediaStream ? mediaStream.getTracks() : [];
      tracks.forEach((t) => t.stop());
      mediaStream = null; mediaRec = null; setListening(false);
      const blob = new Blob(chunks, { type: mime || "audio/webm" });
      if (!blob.size) { toast("No audio recorded"); return; }
      toast(modeKey === "auto" ? "Detecting voice & transcribing…" : `Transcribing (${modeCfg.label})…`);
      try {
        const data_b64 = await new Promise((res, rej) => {
          const fr = new FileReader();
          fr.onload = () => res(String(fr.result || ""));
          fr.onerror = () => rej(new Error("Could not read recording"));
          fr.readAsDataURL(blob);
        });
        const out = await api("/api/transcribe", { filename: `voice.${ext}`, data_b64, mode: modeCfg.apiMode });
        if (modeKey === "auto" && out.detected_mode) {
          activeAuto = out.detected_mode;
          updateAutoLabel(out.detected_mode);
        }
        const txt = (out.detected_mode === "hinglish" || modeCfg.apiMode === "hinglish")
          ? devanagariToHinglish(out.text || "") : (out.text || "");
        if (txt.trim()) {
          appendDictation(txt);
          toast(modeKey === "auto" && out.detected_label ? `Added (${out.detected_label})` : "Voice added");
        } else toast("No speech detected in recording");
      } catch (err) {
        toast(err.message || "Voice transcription failed");
      }
    };
    mediaRec.start();
    setListening(true);
    toast(modeKey === "auto" ? "Recording (Auto-detect)… click mic to transcribe" : `Recording (${modeCfg.label})… click mic again to transcribe`);
  }

  function startSpeech() {
    const modeKey = langSel?.value || "auto";
    const effectiveKey = modeKey === "auto" ? activeAuto : modeKey;
    const modeCfg = MODES[effectiveKey] || MODES["en-IN"];
    stopRequested = false;
    restarting = false;
    rec = new SR();
    rec.continuous = true; rec.interimResults = true; rec.lang = modeCfg.srLang;
    base = req.value;
    let lastCheckedIdx = 0;
    rec.onresult = (e) => {
      if (restarting || stopRequested) return;
      let finalText = "", interim = "";
      let newlyFinalRaw = "", newlyFinalNorm = "", lowConfHindi = false;
      for (let i = 0; i < e.results.length; i++) {
        const alt = e.results[i][0];
        const raw = alt.transcript;
        const txt = (effectiveKey === "hinglish" || modeKey === "auto" ? devanagariToHinglish(raw) : raw).trim();
        if (!txt) continue;
        if (e.results[i].isFinal) {
          finalText += txt + " ";
          if (i >= lastCheckedIdx) {
            lastCheckedIdx = i + 1;
            newlyFinalRaw += " " + raw;
            newlyFinalNorm += " " + txt;
            if (typeof alt.confidence === "number" && alt.confidence > 0 && alt.confidence < 0.58 && txt.split(/\s+/).length >= 2) {
              lowConfHindi = true;
            }
          }
        } else {
          interim += (interim ? " " : "") + txt;
        }
      }
      req.value = (base && !/\s$/.test(base) ? base + " " : base) + finalText + interim;
      updateCount();

      if (modeKey === "auto" && newlyFinalNorm.trim()) {
        let nextMode = detectVoiceMode(newlyFinalRaw, newlyFinalNorm, activeAuto);
        if (lowConfHindi && activeAuto !== "hinglish" && nextMode === activeAuto && !EN_IN_HINT_RE.test(newlyFinalNorm) && !EN_US_HINT_RE.test(newlyFinalNorm)) {
          nextMode = "hinglish";
        }
        updateAutoLabel(nextMode);
        if (nextMode !== activeAuto) {
          const nextSrLang = MODES[nextMode].srLang;
          if (nextSrLang === modeCfg.srLang) {
            activeAuto = nextMode;
          } else if (Date.now() - lastSwitchAt > 1200 && !stopRequested) {
            activeAuto = nextMode;
            lastSwitchAt = Date.now();
            restarting = true;
            base = (base && !/\s$/.test(base) ? base + " " : base) + finalText;
            req.value = base;
            updateCount();
            toast(`Detected ${MODES[nextMode].label}`);
            try { rec.stop(); } catch {}
          }
        }
      }
    };
    rec.onerror = (e) => {
      if (e.error === "not-allowed") {
        toast("Microphone permission was denied");
      } else if (e.error === "no-speech") {
        if (!restarting) toast("No speech detected — try speaking closer to the mic");
      } else if (e.error === "language-not-supported" && effectiveKey === "hinglish") {
        if (canRecord()) {
          restarting = false; rec = null; setListening(false);
          startRecorder();
        } else {
          activeAuto = "en-IN";
          if (langSel && modeKey !== "auto") langSel.value = "en-IN";
          updateAutoLabel(modeKey === "auto" ? "en-IN" : null);
          toast("Hinglish browser dictation isn't supported here; switched to English (IN)");
        }
      } else if (e.error === "network" || e.error === "service-not-allowed") {
        speechNetFailed = true;
        if (canRecord()) {
          restarting = false; rec = null; setListening(false);
          startRecorder();
        } else {
          toast("Browser speech service is unavailable here. Upload a Voice note or configure an AI key for mic transcription.");
        }
      } else if (!restarting) {
        toast("Voice input stopped");
      }
    };
    rec.onend = () => {
      if (restarting && !stopRequested) {
        restarting = false;
        rec = null;
        startSpeech();
        return;
      }
      rec = null; setListening(false);
    };
    try {
      rec.start();
      setListening(true);
      if (modeKey === "auto") {
        toast(`Listening (Auto · ${modeCfg.label})… click mic to stop`);
      } else {
        toast(`Listening (${modeCfg.label})… click mic to stop`);
      }
    } catch {
      rec = null;
      if (canRecord()) startRecorder();
      else toast("Voice input couldn't start here");
    }
  }

  mic.addEventListener("click", () => {
    if (mediaRec && mediaRec.state !== "inactive") { mediaRec.stop(); return; }
    if (rec) { stopRequested = true; restarting = false; rec.stop(); return; }
    if ((!SR || speechNetFailed) && canRecord()) startRecorder();
    else if (SR) startSpeech();
    else toast("Voice input needs Chrome/Edge or an AI speech provider");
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
