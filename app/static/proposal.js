"use strict";
// Client side of the proposal: #p= (review and sign), #s= (signed copy, verified), #v= (print view).
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const SYM = { INR: "₹", USD: "$", EUR: "€", GBP: "£" };
const money = (v, cur) => `${SYM[cur] || ""}${Math.round(v).toLocaleString(cur === "INR" ? "en-IN" : "en-US")}`;
function toast(m) { const t = $("#toast"); t.textContent = m; t.classList.add("show"); clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.remove("show"), 2000); }
const canon = (v) => Array.isArray(v) ? `[${v.map(canon).join(",")}]`
  : v && typeof v === "object" ? `{${Object.keys(v).sort().map((k) => `${JSON.stringify(k)}:${canon(v[k])}`).join(",")}}` : JSON.stringify(v);

const b64url = (bytes) => { let s = ""; for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, ""); };
const unb64 = (s) => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
async function pack(obj) {
  const raw = new TextEncoder().encode(JSON.stringify(obj));
  if (typeof CompressionStream === "undefined") return "j" + b64url(raw);
  const buf = await new Response(new Blob([raw]).stream().pipeThrough(new CompressionStream("deflate-raw"))).arrayBuffer();
  return "z" + b64url(new Uint8Array(buf));
}
async function unpack(code) {
  const bytes = unb64(code.slice(1));
  if (code[0] === "j") return JSON.parse(new TextDecoder().decode(bytes));
  if (code[0] !== "z" || typeof DecompressionStream === "undefined") throw new Error("unsupported link");
  const buf = await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("deflate-raw"))).arrayBuffer();
  return JSON.parse(new TextDecoder().decode(buf));
}
async function post(path, body) {
  const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.detail?.[0]?.msg?.replace(/^Value error, /, "") || (typeof j.detail === "string" ? j.detail : `Request failed (${r.status})`));
  return j;
}

function applyAddons(base, picked) {
  if (!picked || !picked.length) return JSON.parse(JSON.stringify(base));
  const p = JSON.parse(JSON.stringify(base));
  const addTotal = picked.reduce((s, a) => s + (Number(a.price) || 0), 0);
  p.price = Math.round((Number(base.price) || 0) + addTotal);
  const existing = new Set((p.deliverables || []).map((d) => d.name.toLowerCase()));
  picked.forEach((a) => {
    if (!existing.has(a.name.toLowerCase())) {
      p.deliverables.push({ name: a.name, done_when: a.done_when, quote: a.quote || "Selected as an optional add-on" });
    }
  });
  const pickedNames = new Set(picked.map((a) => a.name.toLowerCase().replace(/ page$/, "")));
  p.out_of_scope = (p.out_of_scope || []).filter((line) => {
    const lo = line.toLowerCase();
    return !(lo.includes("not included until the client confirms it") && [...pickedNames].some((n) => lo.includes(n)));
  });
  if (Array.isArray(p.milestones) && p.milestones.length) {
    let rem = p.price;
    p.milestones = p.milestones.map((m, idx) => {
      const amt = idx === p.milestones.length - 1 ? rem : Math.round(p.price * (m.percent / 100));
      rem -= amt;
      return { ...m, amount: amt };
    });
  }
  p.selected_addons = picked.map((a) => ({ name: a.name, price: Number(a.price) || 0 }));
  return p;
}

function body(p) {
  const m = (v) => money(v, p.currency);
  return `<div class="pp">
    <div class="pp-head"><h1 style="font-size:1.5rem">${esc(p.title)}</h1>
      <p class="pp-price">${m(p.price)}</p>
      <p class="small muted">${esc(p.start)} → ${esc(p.end)}${p.freelancer ? ` · from ${esc(p.freelancer)}` : ""}${p.client ? ` · to ${esc(p.client)}` : ""} · prepared ${esc(p.created)}</p></div>
    ${p.selected_addons?.length ? `<p class="small" style="color:var(--ok-fg);background:var(--ok-bg);padding:6px 10px;border-radius:8px">Includes ${p.selected_addons.length} chosen optional add-on(s): ${p.selected_addons.map((a) => `${esc(a.name)} (+${m(a.price)})`).join(", ")}</p>` : ""}
    <h4>What you get</h4>
    <ul class="pp-deliv">${p.deliverables.map((d) => `<li><b>${esc(d.name)}</b><span class="small">Done when ${esc(d.done_when)}.</span>${d.quote ? `<q class="small">You said: ${esc(d.quote)}</q>` : ""}</li>`).join("") || "<li>To be confirmed</li>"}</ul>
    <h4>Milestones and payments</h4>
    <ol class="pp-ms">${p.milestones.map((x) => `<li><div class="pp-ms-top"><b>${x.n}. ${esc(x.name)}</b><span>${esc(x.due)}</span><span class="pp-amt">${x.percent}% · ${m(x.amount)}</span></div>
      <span class="small muted">${x.items.map(esc).join(", ")}</span></li>`).join("")}</ol>
    ${p.out_of_scope.length ? `<h4>Not included</h4><ul class="pp-list">${p.out_of_scope.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
    <h4>Terms</h4><ul class="pp-list">${p.terms.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
    ${p.assumptions.length ? `<h4>Assumptions</h4><ul class="pp-list">${p.assumptions.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
  </div>`;
}

function sealBox(sig, check) {
  const ok = check.valid;
  const when = new Date(sig.signed_at).toLocaleString();
  return `<div class="seal ${ok ? "ok" : "bad"}"><div class="stamp" aria-hidden="true">${ok ? "✓" : "✗"}</div>
    <div><b>${ok ? `Accepted by ${esc(sig.signer)}` : "Seal does not match"}</b>
      <p class="small">${ok ? `Signed ${esc(when)}. ${esc(check.reason)}` : esc(check.reason)}</p>
      ${check.local ? `<p class="small"><b>${esc(check.local)}</b></p>` : ""}
      <p class="typed" aria-label="Signature">${esc(sig.signer)}</p>
      <code>SHA-256 ${esc(sig.hash)}</code></div></div>`;
}

async function signFlow(data) {
  const base = data.p;
  const addons = Array.isArray(data.addons) ? data.addons : [];
  const chosen = new Set();
  const getActive = () => applyAddons(base, addons.filter((_, idx) => chosen.has(idx)));
  const addonBox = addons.length ? `<div class="addon-pick no-print" id="addon-box">
    <h3>Optional add-ons <span class="small muted" style="font-weight:400">(tick any you would like included now)</span></h3>
    ${addons.map((a, idx) => `<label class="addon-opt">
      <input type="checkbox" data-addon-idx="${idx}">
      <span class="addon-opt-main"><b>${esc(a.name)}</b><span class="small muted">Done when ${esc(a.done_when)}.</span></span>
      <span class="addon-opt-price">+ ${money(a.price, base.currency)}</span>
    </label>`).join("")}
  </div>` : "";
  $("#view").innerHTML = `<div id="pp-live">${body(getActive())}</div>${addonBox}
    <form id="sign" class="sign no-print" novalidate>
      <h2 style="font-size:1.1rem">Accept this proposal</h2>
      <label class="small" for="signer"><b>Type your full name as your signature</b></label>
      <input id="signer" type="text" maxlength="80" autocomplete="name" required value="${esc(base.client || "")}">
      <label class="agree"><input type="checkbox" id="agree"> I agree to the deliverables, milestones, payments and terms above.</label>
      <p id="err" class="af-err" role="alert" hidden></p>
      <div class="row" style="gap:8px; flex-wrap:wrap"><button type="submit" class="primary btn-lg">Accept and sign</button>
        <button type="button" id="print" class="btn-lg">Print / PDF</button></div>
      <p class="small muted">Not happy with something? Don't sign: reply to the sender with your changes.</p>
    </form>`;
  $("#addon-box")?.addEventListener("change", (e) => {
    const idx = Number(e.target.dataset.addonIdx);
    if (Number.isNaN(idx)) return;
    if (e.target.checked) chosen.add(idx); else chosen.delete(idx);
    $("#pp-live").innerHTML = body(getActive());
  });
  $("#print").addEventListener("click", () => window.print());
  $("#sign").addEventListener("submit", async (e) => {
    e.preventDefault();
    const signer = $("#signer").value.trim().replace(/\s+/g, " ");
    const err = (m) => { $("#err").hidden = false; $("#err").textContent = m; };
    if (signer.length < 2) return err("Type your full name to sign.");
    if (!$("#agree").checked) return err("Tick the box to confirm you agree.");
    const p = getActive();
    try {
      const sig = await post("/api/proposal/seal", { proposal: p, signer });
      const back = `${location.origin}/proposal#s=${await pack({ id: data.id, p, sig })}`;
      history.replaceState(null, "", `#s=${back.split("#s=")[1]}`);
      const msg = `I have accepted the proposal${p.title ? ` (${p.title})` : ""}. Signed copy: ${back}`;
      $("#view").innerHTML = `${sealBox(sig, { valid: true, reason: "This copy is sealed: any change to it will show." })}${body(p)}
        <div class="sign no-print"><h2 style="font-size:1.1rem">Send the signed copy back</h2>
          <div class="af-send"><a class="btn btn-primary" target="_blank" rel="noopener" href="https://wa.me/?text=${encodeURIComponent(msg)}">Send on WhatsApp</a>
          <a class="btn" href="mailto:?subject=${encodeURIComponent("Signed: " + p.title)}&body=${encodeURIComponent(msg)}">Send by email</a>
          <button type="button" id="cp">Copy link</button><button type="button" id="pr">Save as PDF</button></div>
          <p class="small muted">Keep this link or the PDF: it is your copy of the agreement.</p></div>`;
      $("#cp").addEventListener("click", async () => { try { await navigator.clipboard.writeText(back); toast("Link copied"); } catch { prompt("Copy this link", back); } });
      $("#pr").addEventListener("click", () => window.print());
      window.scrollTo({ top: 0 });
    } catch (e2) { err(e2.message); }
  });
}

async function signedView(data) {
  let check;
  try { check = await post("/api/proposal/verify", { proposal: data.p, ...data.sig }); }
  catch (e) { check = { valid: false, reason: `Could not check the seal (${e.message}).` }; }
  // On the sender's device, also compare with the version that was sent (including authorized client add-on picks).
  try {
    const sent = (JSON.parse(localStorage.getItem("scopelight-proposals")) || {})[data.id];
    if (sent) {
      let ok = sent.canon === canon(data.p);
      let addonNote = "";
      if (!ok && sent.base && Array.isArray(data.p.selected_addons) && Array.isArray(sent.addons)) {
        const picked = data.p.selected_addons.map((sel) =>
          sent.addons.find((a) => a.name === sel.name && Number(a.price) === Number(sel.price))
        ).filter(Boolean);
        if (picked.length === data.p.selected_addons.length) {
          const expected = applyAddons(sent.base, picked);
          ok = canon(expected) === canon(data.p);
          if (ok) addonNote = ` (client selected ${picked.length} optional add-on${picked.length > 1 ? "s" : ""})`;
        }
      }
      check.local = ok ? `Matches the version you sent${addonNote}.` : "Differs from the version you sent!";
      if (!ok) check.valid = false;
    }
  } catch {}
  $("#view").innerHTML = `${sealBox(data.sig, check)}${body(data.p)}
    <div class="row no-print" style="gap:8px"><button type="button" class="primary" id="pr">Save as PDF</button></div>`;
  $("#pr").addEventListener("click", () => window.print());
}

async function loadRoute() {
  $("#view").hidden = true; $("#bad").hidden = true;
  const m = location.hash.match(/^#([psv])=([\w-]+)$/);
  try {
    if (!m) throw new Error("no data");
    const data = await unpack(m[2]);
    if (!data?.p?.milestones) throw new Error("bad data");
    $("#view").hidden = false;
    document.title = `${data.p.title} · Scopelight`;
    if (m[1] === "p") await signFlow(data);
    else if (m[1] === "s") await signedView(data);
    else { $("#view").innerHTML = body(data.p) + `<div class="row no-print"><button type="button" class="primary" onclick="window.print()">Print / PDF</button></div>`; }
  } catch { $("#bad").hidden = false; }
}
loadRoute();
window.addEventListener("hashchange", loadRoute);
