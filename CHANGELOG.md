# Changelog

## 1.4.0: productivity suite, automatic Hinglish voice, OCR & sync hardening

- **Top 5 workspace upgrades:** Inline call-note overrides (`Confirm`, `Out of scope`, `Missing +` inline editor with `(confirmed by you)` brief labels), unified **My projects** pipeline drawer across guest and signed-in accounts, locked/signed `#s=` proposal baselines in Scope Guard, interactive client **optional add-ons** on `/proposal` with sender-side verification, and passphrase-encrypted `.scopelight` cross-device vaults (PBKDF2 + AES-256-GCM) alongside branded Project Brief and Scope Check PDFs.
- **Intro & auth/guest flow:** Animated logo intro replays on initial load/reload while skipping repeat replays when navigating between `/app` and `/`; `/login` & `/signup` include **Continue as guest** routing straight to `/`, and cold loads or reloads of `/` clear guest state so guests re-enter through Intro → Login → Hero (`intro.js`, `landing.html`).
- **Hinglish voice notes & automatic dictation (`Mic: Auto`):** Added Devanagari-to-Hinglish normalizer & offset mapper (`hinglish.py`), Romanized Hinglish speech prompts + Gemini audio fallback (`llm.py`), standalone `POST /api/voice-note` upload, `POST /api/transcribe` with language auto-detection, live `Mic: Auto` switching across **Hinglish (Hi + En)**, **English (IN)**, and **English (US)**, and robust WhatsApp audio filename/bidi cleanup (`chat.py`).
- **Document, screenshot OCR & encrypted sync polish:** Clipboard `Ctrl+V` screenshot OCR paste in the composer, WhatsApp `.zip` screenshot attachment OCR, Qwen `<think>` tag cleanup, CloudMailin/Postmark BCC & Gmail-forwarding header resolution (`Delivered-To`, `X-Original-To`, `X-Forwarded-To`), focus-safe background sync modal updates, and Android share-sheet routing for audio and image files (`129` tests total).
- **Docs, landing claims & licensing:** Updated `landing.html` hero notes and footer disclosure (*No sign-up required*, *No readable server storage*, browser-only accounts, ciphertext-until-fetched synced mail), expanded `README.md` with the 9-tab workspace guide, offline-vs-setup matrix, clarified encrypted-on-arrival sync wording, and full Team Quintet names, and added the MIT `LICENSE`.

## 1.3.1: new logo, README

- New hand-drawn logo: a yellow sticky note (the client's request) with green, yellow and dashed-pink highlighter strokes (Confirmed, Unclear, Missing) under a magnifying glass with a green check, two small "light" rays, and a white sticker edge so it reads on dark backgrounds. Used for the favicon, app icons and the navigation; the strokes draw in on load and the lens peeks on hover (off with reduced motion).
- README rewritten around the full flow (bring in → review → ask → quote → agree → guard), with the logo and new screenshots.
- Removed the unused 3D files (three.js, scene and models). Icons now cache for a day instead of 30, so logo changes reach returning visitors.

## 1.3.0: hand-drawn notebook redesign

- The landing hero now matches too: dotted paper (chalkboard in dark mode) instead of the glowing gradient, a handwritten headline with highlighter strokes, ink-outlined bubbles, buttons and logo tile. The crowd and animation are unchanged.
- Every page redesigned as a hand-drawn notebook: paper with a dot grid, ink outlines with wobbly hand-drawn corners and hard ink shadows, handwritten headings (Kalam, Caveat), highlighter statuses (Confirmed green, Unclear yellow, Missing pink), sticky notes with tape, lined paper for the request, reply and brief boxes, notebook-divider tabs, wavy underlines and circled vague words. Dark mode is a chalkboard.
- Landing sections rebuilt: two characters reading the same vague message differently, sticky-note problem cards, numbered steps with hand-drawn arrows, a checked-claims flow with a stamp, a sticky-note board of outputs, character portraits for who it is for, and a sticky-note call to action.
- The 3D scenes and models are gone: the workspace empty state, the login page and the landing sections use the same hand-drawn characters as the hero (shared in `doodles.js`) and new ink icons. three.js is no longer loaded on any page.
- Screenshot OCR and voice-note transcription wait briefly and retry once when the AI provider rate-limits (HTTP 429).
- Dashboard bars are hatched with ink outlines; answer form and proposal pages restyled; no sideways scrolling at phone width.

## 1.2.0: conversation sync

- **Synced conversations**: one project per client conversation. A private address per project (`<inbound>+<project id>@…`) receives only the emails you BCC, forward or auto-forward with a Gmail filter for that client; nothing signs in to your mailbox or WhatsApp.
- End-to-end encrypted: the browser makes an RSA-OAEP key pair (private key non-extractable, kept in IndexedDB); the server encrypts each email on arrival (AES-256-GCM, key wrapped with RSA-OAEP-SHA256), stores only ciphertext, and deletes it after the browser acknowledges. Fetch needs the project's sync key; nobody can re-register a project id with another key.
- Email handling: Postmark and CloudMailin webhooks; quoted history, `>` lines and signatures stripped; "Forwarded message" blocks split into one message per original sender; your own address learned from forwards; Gmail forwarding confirmation codes shown in the app.
- WhatsApp chats join the same project (merged without duplicates); on Android the installed app appears in the share sheet (service worker share target). Emails and WhatsApp merge into one timeline; the brief re-reviews itself when new messages sync (every 45 s while the app is open).
- Restart-safe on the free plan: mail for a project the server forgot gets "retry later" (503), and the app re-registers on every sync.
- 7 new tests (113 in total); browser test covers project creation, three encrypted emails, decryption, quoted-text removal, a WhatsApp merge and the combined review.

## 1.1.1: new landing hero

- New landing hero: a crowd of clients walks past; a vague request pops up over one person, Scopelight types the question, throws it along an arc, and a confirmed answer comes back. Original SVG figures and plain JavaScript (no images from other sites, no new libraries). New colour scheme: sky, lavender and peach glow on light; deep navy, indigo and plum on dark. Pauses off-screen, still frame with reduced motion, one conversation at a time on phones.
- Characters redrawn in a hand-drawn, black-and-white line-art style: big heads, solid black hair, striped, dotted and hooded tops, glasses, beards, phones, a white sticker edge; people at the back fade to soft grey. All original drawings generated in code.
- The characters move: heads tilt and eyes blink on each person's own rhythm, phone holders tap and scroll; the chosen person talks while asking, looks up when the question arrives, nods when confirming. People far back stay still. Characters are inline SVG; the sticker edge is a white silhouette instead of an SVG filter, so the extra motion costs little (about 7.3 vs 8.3 frames a second in a software-rendered test browser).
- Landing no longer loads the 3D hero scene.
- Fix: "Try it now" and other primary link buttons showed a white background since 1.0.0.

## 1.1.0: Round 3 improvements

1. **WhatsApp chat and voice-note import, Hindi and Hinglish** (`/api/chat-import`, "WhatsApp chat" import button). Parses Android and iOS exports (multi-line messages, system lines, media placeholders), picks the client automatically (switchable), reviews only the client's messages, and keeps the latest statement per field ("budget 35,000 rupees" replaces "Rs. 30,000"; "blog nahi chahiye" removes an earlier "shayad blog"). Voice notes inside a `.zip` export are transcribed with Whisper (Groq `whisper-large-v3-turbo`). Each fact is tagged with its message time; message markers appear in the original. New Hinglish rules: hedges (soch raha hoon, agar possible, dekhte hain), "discuss kar lete hain" counts as nothing given, "chat kar lein" is not a chat feature, online order features, "agle hafte" and "4 weeks ke andar" dates, "agar ... comfortable" for undecided tech.
   - New Hinglish sets (30 AI-written requests, AI-assisted labels): set A (15) used for tuning: 90.3% → 97.6%; **set B (15) held out: 92.7% → 93.9%**, missing recall 97.2% → 99.1%. English sets unchanged or better (dev 99.6%, fresh 88.6%).
2. **Document and screenshot intake** (`/api/document`, "Document or screenshot" import button). PDF (pypdf, per page), Word `.docx` (per heading section, no extra library), images (vision model `qwen/qwen3.8-27b`, with repeated-fragment cleanup and a check-the-text warning), text files. Page markers in the original, page buttons with fact counts, and a page tag on every fact. Headings are not read as facts. Long documents: up to 60,000 characters, sent to the AI a few pages at a time.
3. **Proposal, milestones and client sign-off** (`/api/proposal`, Proposal tab, `/proposal` page). Deliverables from confirmed pages and features, each with a "done when" check and the client's quote; 30/40/30 milestones with dates (capped at the client's deadline, warning when too tight) and amounts; not-included list (excluded and unconfirmed items); terms from confirmed revisions, content and approver. Client signs by typing their name; the server seals hash + signer + time with HMAC (`SIGN_SECRET`) and stores nothing. The freelancer's copy shows whether the seal is valid and whether it matches the version sent; any edit breaks it. Print or save as PDF.
- 19 new tests (106 in total); browser test covers chat import with a real voice note, PDF page citations, and sign-off including a tampered link.

## 1.0.0: Round 3 improvements

1. **Estimate & quote builder** (`/api/estimate`, Estimate tab). Hours and price range from the brief: base by project type, per page, grouped features (Razorpay and "online payments" count once), revisions and platform savings. Unsure features count only in the high end; every unclear or missing field adds a named uncertainty buffer. Confidence level, budget check (fits, tight, below; currency mismatch detected), deadline check in weeks, and a quote draft listing the assumptions.
2. **Scope guard** (`/api/scope-check`, Scope guard tab). Compares a new client message with the agreed brief: new features and pages, features that were agreed as out of scope, a "maybe" that became a yes, removed items, technology switches, deadline moved earlier (in days), budget cuts, and creep phrases the lexicon can't name. Each flag quotes the message, is highlighted in place, has an hours range and feeds a change-request draft.
3. **Client answer form** (`/answer`). One click turns the questions into a link with smart inputs (date picker with no past dates, budget with currency, page and feature chips, yes / later / not needed for an unsure feature, "Not sure yet"). Answers are phrased so the engine confirms them; the client sends back a link that re-opens the review and applies the answers. Nothing reaches the server.
- **Speed:** gzip (about 822 KB → 208 KB for the main files), 30-day immutable cache for the 3D library and icons, memoised rules reviews (35 ms → 1.3 ms on repeat).
- 15 new tests (87 in total); a browser test covers the full form round trip.

## 0.9.0: accuracy fixes, re-tested on fresh unseen data

- Fixed the four error causes found on the synthetic set:
  1. Alternatives ("a website or maybe an app", "site/app/online store", "ya") now mark the project type **Unclear**.
  2. Asking the freelancer for a timeline ("let me know cost and timeline", "get back asap") is no longer read as a deadline.
  3. Pages: homepage, schedule, listing, booking, registration, admissions and course pages are recognised.
  4. Undecided tech ("not sure whether Shopify or WooCommerce", "open to suggestions") marks the platform **Unclear**.
- Synthetic set (now used for tuning, so no longer unseen): accuracy 80.5% → 87.5%, missing recall 89.7% → 94.3%, confirmed precision 64.1% → 79.0%.
- **New fresh set** `evals/fresh.jsonl`: 20 new requests generated after the fixes (seed 2026), labelled AI-assisted. First run, unseen: accuracy **86.8%**, missing recall 94.5%, confirmed precision 65.0% (old engine on the same 20: 85.5% and 59.5%). After one further fix (`/` between kinds): 88.2% and 70.3%.
- Still holding on every set: grounding 100%, invented facts 0. Confirmed precision is still below the 90% target; the main remaining cause is alternatives split across clauses.
- 4 regression tests added (72 tests).

## 0.8.0: login and signup

- New `/login` and `/signup` page: split layout with the live 3D scene, floating-label inputs, password strength meter, show/hide password, friendly validation, light and dark themes, mobile layout.
- Accounts live only in the browser: passwords are salted and hashed with PBKDF2 (Web Crypto, 150k iterations), and nothing is sent to the server.
- Signed-in extras: profile menu with initials avatar, "☆ Save" to a **My briefs** library (open or delete), welcome banner. Guests keep full access.

## 0.7.2: synthetic set labelled and scored (first unseen measurement)

- 40 synthetic requests labelled (AI-assisted, using the `evals/LABELING.md` rules; team spot-check pending).
- **Unseen result:** grounding 100%, invented facts 0, field accuracy 80.5%, missing recall 89.7%, confirmed precision 64.1%. Below target on three metrics: the dev set's 99.6% was inflated by tuning.
- Main error causes: (1) "website or maybe an app" confirms the project type; (2) "let me know cost and timeline" is read as an unclear deadline; (3) page names like homepage, landing page and schedule page are missed; (4) tech words inside open questions are read as a confirmed platform.

## 0.7.1: synthetic test set

- No public dataset passed both checks (licensed under rule 5, and real client project requests). Details are in `evals/LABELING.md`.
- `scripts/generate_synthetic.py` wrote 40 synthetic requests with Groq `openai/gpt-oss-120b`: 20 personas, 4 channels, 4 styles (vague, mixed, detailed, Hinglish). Unlabelled until the team labels them with `scripts/label.py --set synthetic`. Disclosed as AI-generated.

## 0.7.0: AI provider presets and a real test set

- `LLM_PROVIDER` presets: gemini, openai, openrouter, anthropic, groq, ollama (keyless local). `/api/health` reports provider and model.
- The AI client retries without JSON mode when a provider rejects it.
- Real test set support: `scripts/import_requests.py` (scrubs emails, phones, links), `scripts/label.py` (blind hand-labelling), `evals/LABELING.md`, `scripts/eval.py --set real`, and a dev/real switch on `/eval`.
- Tests: 60 → 66.

## 0.6.0: AI agent, guided demo, deploy, CI, export/history/voice

- **AI intake agent** (`/api/agent`, Agent tab): six tools, a deterministic planner (offline) or an OpenAI-compatible model with function calling. Live tool trace. Final answers are checked, and invented quotes, dates or amounts cause a verified fallback summary.
- **Guided demo**: 7 captioned steps from vague request to agent answer (`/app?demo=1`). Kept out of history.
- **Deploy**: `render.yaml` blueprint, Docker `HEALTHCHECK`, per-IP rate limiting (`RATE_LIMIT_PER_MIN`, `TRUST_PROXY`), version in `/api/health`.
- **Automated checks**: GitHub Actions runs pytest, the strict golden-set eval gate (metrics in the job summary, results artifact), and a Docker build with container smoke test. Live `/eval` dashboard.
- **Export / share / history / voice**: PDF and Word export, compressed share links in the URL fragment, last 8 reviews in localStorage, Web Speech voice input.
- Tests: 45 → 60.

## 0.5.0: renamed to Scopelight, new colours, icon and animations

- Renamed BriefReady → Scopelight across the site, API title, manifest and docs.
- New sky-blue/cyan palette (light and dark); status colours unchanged.
- New icon: spotlight beam over three status-coloured brief lines. SVG, 32/180/192/512 px PNGs, maskable icon, web manifest, `/favicon.ico`.
- Animations: logo bars slide in and the beam sweeps; scroll progress bar; drifting aurora and a pointer spotlight in the hero; shimmering headline; marquee of example phrases with their labels; light sweep on primary buttons; flowing CTA gradient; pulsing section markers; readiness ring glows at 11/11. All off with reduced motion.

## 0.4.0: 3D models for each idea

- 10 procedural 3D models on the landing page (pages, people, clock, medal, chat bubble, magnifier, paper plane, quote marks, template, shield), built in code with no external model files.
- One WebGL context draws them all (scissor viewports into each slot); they scale in with the scroll reveal, speed up on hover, follow the theme, pause off-screen and stay still with reduced motion. Icons remain as the no-WebGL fallback.

## 0.3.0: 3D animated front end

- Three.js "sorting" scene in the landing hero and the empty workspace: request words swirl, flip and land on Confirmed / Unclear / Missing shelves; dashed "?" chips fill Missing. Follows light/dark theme, mouse parallax, pauses off-screen, still frame with reduced motion, static HTML fallback without WebGL or JS.
- Pointer-driven 3D tilt with glare on cards, scroll-reveal on sections, hero entrance animation.
- Workspace: field tiles flip in, review items rise in, readiness ring and number animate.
- Three.js bundled locally (no CDN) to keep the offline guarantee.

## 0.2.0: website and redesigned workspace

- New landing page at `/`: hero with a worked example, the problem, how it works, the "no invented facts" guarantees, outputs, audience and a call to action.
- Workspace moved to `/app`: brief-readiness ring, a grid of all 11 fields (click to jump to the evidence), tab counts, a message preview, a `.md` download and `?sample=` deep links.
- Inter typeface, light/dark themes with a toggle, responsive down to 390px wide.
- Engine and API unchanged; golden-set metrics unchanged.

Golden-set metrics are re-run after every engine change (`python scripts/eval.py`).

## 0.1.1: fixes from the first golden-set run

Baseline (0.1.0, 25 requests): accuracy 97.1% · missing recall 99.4% · confirmed precision 95.0% · grounding 100% · invented 0.

| Disagreement found | Fix |
|---|---|
| "landing page" counted as a page | Removed `landing` from page names. It stays a project type |
| "Possibly something with payments" → payments Confirmed | `with` no longer splits hedge scope |
| "My assistant will provide the text" → content Unclear | Content owner accepts "my/our <role>" |
| "I already own coachmira.com" → design Confirmed, hosting Missing | Owned domain tokens count as hosting evidence and are excluded from design references |
| "shopify store" → project type Missing | Added `store`, `shop`, `webshop` |
| "simple website" → design Missing | Usability words (simple, user-friendly) now create an Unclear design item |
| "Done when it ranks on Google? Not sure." → approval Confirmed | Clauses ending in `?` are Unclear ("Asked as a question") |

After: accuracy **99.6%** · missing recall **99.4%** · confirmed precision **100%** · grounding **100%** · invented **0**.
Known trade-off: "user-friendly and fast" now flags design as Unclear (1 remaining disagreement).
Regression tests were added for each fix.

## 0.1.0: first build

- Rules engine: segmentation with offsets, 11 slots, hedge scoping, negation → exclusions, absolute/relative dates, money, vague-term lexicon, prompt-injection quarantine.
- Optional OpenAI-compatible LLM extractor; every claim verified (quote found, value found, status recomputed). Falls back to rules on timeout or malformed JSON.
- Template brief, checklist and up to 7 prioritised questions.
- Client-reply loop with supersession, numbered-answer mapping and brief diff.
- Two-pane UI with highlights, tabs, copy buttons, light/dark themes.
