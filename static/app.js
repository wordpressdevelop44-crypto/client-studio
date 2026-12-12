"use strict";
const $ = (s, el = document) => el.querySelector(s);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const STAGES = ["script", "photos", "render", "review", "ready"];
const STEP_LABELS = [["script", "Script"], ["photos", "Photos"], ["render", "Render"], ["review", "Review"], ["ready", "Ready to post"]];
const TYPES = { short: "Short", x: "X post", text: "Text post" };
const PLATFORMS = [["youtube", "YouTube", "YT"], ["tiktok", "TikTok", "TT"], ["instagram", "Instagram", "IG"],
                   ["facebook", "Facebook", "FB"], ["x", "X", "X"], ["linkedin", "LinkedIn", "in"]];
const DEFAULT_PLATFORMS = { short: ["youtube", "tiktok", "instagram", "facebook"], x: ["x"], text: ["linkedin", "facebook"] };
/* platform logos (simple inline SVG, brand colours) */
const PF_SVG = {
  youtube: `<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="1" y="4.5" width="22" height="15" rx="4.5" fill="#FF0000"/><path d="M9.75 8.4v7.2l6.2-3.6z" fill="#fff"/></svg>`,
  tiktok: `<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="#111" d="M12.525.02c1.31-.02 2.61-.01 3.91-.02.08 1.53.63 3.09 1.75 4.17 1.12 1.11 2.7 1.62 4.24 1.79v4.03c-1.44-.05-2.89-.35-4.2-.97-.57-.26-1.1-.59-1.62-.93-.01 2.92.01 5.84-.02 8.75-.08 1.4-.54 2.79-1.35 3.94-1.31 1.92-3.58 3.17-5.91 3.21-1.43.08-2.86-.31-4.08-1.03-2.02-1.19-3.44-3.37-3.65-5.71-.02-.5-.03-1-.01-1.49.18-1.9 1.12-3.72 2.58-4.96 1.66-1.44 3.98-2.13 6.15-1.72.02 1.48-.04 2.96-.04 4.44-.99-.32-2.15-.23-3.02.37-.63.41-1.11 1.04-1.36 1.75-.21.51-.15 1.07-.14 1.61.24 1.64 1.82 3.02 3.5 2.87 1.12-.01 2.19-.66 2.77-1.61.19-.33.4-.67.41-1.06.1-1.79.06-3.57.07-5.36.01-4.03-.01-8.05.02-12.07z"/></svg>`,
  instagram: `<svg viewBox="0 0 24 24" aria-hidden="true"><defs><linearGradient id="igGrad" x1="0" y1="1" x2="1" y2="0"><stop offset="0" stop-color="#FEDA75"/><stop offset=".35" stop-color="#FA7E1E"/><stop offset=".6" stop-color="#D62976"/><stop offset=".85" stop-color="#962FBF"/><stop offset="1" stop-color="#4F5BD5"/></linearGradient></defs><rect x="2" y="2" width="20" height="20" rx="6" fill="url(#igGrad)"/><circle cx="12" cy="12" r="4.3" fill="none" stroke="#fff" stroke-width="2"/><circle cx="17.4" cy="6.6" r="1.3" fill="#fff"/></svg>`,
  facebook: `<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="11" fill="#1877F2"/><path fill="#fff" transform="translate(3 4.5) scale(.75)" d="M15.12 5.32H17V2.14A26.11 26.11 0 0 0 14.26 2c-2.72 0-4.58 1.66-4.58 4.7v2.62H6.61v3.56h3.07V22h3.68v-9.12h3.06l.46-3.56h-3.52V7.05c0-1.03.28-1.73 1.76-1.73z"/></svg>`,
  x: `<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="#111" transform="translate(2 2) scale(.8333)" d="M18.901 1.153h3.68l-8.04 9.19L24 22.846h-7.406l-5.8-7.584-6.638 7.584H.474l8.6-9.83L0 1.154h7.594l5.243 6.932ZM17.61 20.644h2.039L6.486 3.24H4.298Z"/></svg>`,
  linkedin: `<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="1.5" y="1.5" width="21" height="21" rx="4" fill="#0A66C2"/><rect x="5.2" y="9.4" width="3.1" height="9.4" fill="#fff"/><circle cx="6.75" cy="6.3" r="1.8" fill="#fff"/><path fill="#fff" d="M10.4 9.4h3v1.3c.45-.8 1.5-1.6 3.1-1.6 3.2 0 3.8 2.1 3.8 4.8v4.9h-3.1v-4.3c0-1.1 0-2.4-1.5-2.4s-1.75 1.15-1.75 2.35v4.35h-3.1z"/></svg>`,
};
const pfIcon = (k) => `<span class="pf" title="${esc(PLATFORMS.find((x) => x[0] === k)?.[1] || k)}">${PF_SVG[k] || esc(k)}</span>`;
const STATUS = { idea: "Idea", progress: "In progress", ready: "Ready", posted: "Posted" };
const SOON = {
};

let route = { page: "overview" };
let current = null;          // slug of the open Short
let videos = [];
let posts = [];
let postDetail = null;
let plan = { items: [], suggestions: {}, job: null };
let detail = null;
let detailSig = "";
let pageSig = "";
let planFilter = "all";
let planView = localStorage.getItem("cs-plan-view") === "calendar" ? "calendar" : "list";   // list | calendar
let calMonth = "";                 // "YYYY-MM" shown in the calendar ("" = this month)
const keep = {};             // user-typed values survive re-renders

async function api(path, opts = {}) {
  const res = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts });
  const data = await res.json().catch(() => ({ ok: false, error: "Unreadable response" }));
  if (res.status === 401 && location.hostname !== "127.0.0.1" && location.hostname !== "localhost") { location.reload(); }
  if (!res.ok || data.ok === false) throw new Error(data.error || `Failed (${res.status})`);
  return data;
}
const post = (path, body) => api(path, { method: "POST", body: JSON.stringify(body || {}) });

function toast(msg, err = false) {
  const t = $("#toast");
  t.textContent = msg; t.className = "toast" + (err ? " err" : ""); t.hidden = false;
  t.classList.add("show");
  clearTimeout(toast.h); clearTimeout(toast.o);
  toast.h = setTimeout(() => { t.classList.replace("show", "hide"); toast.o = setTimeout(() => (t.hidden = true), 240); }, err ? 7000 : 3000);
}
/* Our own pop-up instead of the browser's confirm() / alert(). The first paragraph is the title.
   Resolves true when the person clicks the OK button; Cancel, Esc or a click outside resolve false. */
function ask(message, { ok = "OK", cancel = "Cancel", danger = false } = {}) {
  return new Promise((resolve) => {
    const d = $("#askDlg"), okBtn = $("#askOk"), cancelBtn = $("#askCancel");
    const [title, ...rest] = String(message).split("\n\n");
    $("#askTitle").textContent = title;
    $("#askText").innerHTML = rest.map((x) => `<p>${esc(x).replace(/\n/g, "<br>")}</p>`).join("");
    okBtn.textContent = ok;
    okBtn.className = "btn " + (danger ? "bad" : "primary");
    cancelBtn.textContent = cancel || "";
    cancelBtn.hidden = !cancel;
    d.returnValue = "";
    d.showModal();
    (danger && cancel ? cancelBtn : okBtn).focus();      // risky actions: Enter does not delete by accident
    d.addEventListener("close", () => resolve(d.returnValue === "ok"), { once: true });
  });
}
const notice = (message, ok = "OK") => ask(message, { ok, cancel: null });
$("#askDlg").addEventListener("click", (e) => { if (e.target === e.currentTarget) e.currentTarget.close(""); });   // click outside = cancel

async function act(fn, okMsg) {
  try { await fn(); if (okMsg) toast(okMsg); await refresh(true); }
  catch (e) { toast(e.message, true); }
}

/* X counts links as 23 and most symbols/emoji as 2 (same rule as the server) */
const URL_RE = /https?:\/\/\S+|\b(?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|net|org|io|co|au|uk|nz|vn|gov)(?:\/\S*)?/gi;
function xWeight(text) {
  text = (text || "").normalize("NFC");
  let n = (text.match(URL_RE) || []).length * 23;
  for (const ch of text.replace(URL_RE, "")) {
    const cp = ch.codePointAt(0);
    n += (cp <= 4351 || (cp >= 8192 && cp <= 8205) || (cp >= 8208 && cp <= 8223) || (cp >= 8242 && cp <= 8247)) ? 1 : 2;
  }
  return n;
}

/* --------------------------------------------------------------- dates */
const pad = (n) => String(n).padStart(2, "0");
const iso = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const today = () => iso(new Date());
function weekRange() {
  const d = new Date(); const day = (d.getDay() + 6) % 7;          // Monday = 0
  const mon = new Date(d); mon.setDate(d.getDate() - day);
  const sun = new Date(mon); sun.setDate(mon.getDate() + 6);
  return [iso(mon), iso(sun)];
}
function niceDate(s) {
  if (!s) return `<span class="muted">No date</span>`;
  const d = new Date(s + "T00:00:00");
  return d.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" });
}

/* ---------------------------------------------------------------- list */
let listHtml = "";
function renderList(job) {
  const html = videos.length ? videos.map((v) => {
    const running = job && job.running && job.slug === v.slug;
    return `<a class="item ${v.slug === current ? "active" : ""}" href="#/shorts/${esc(v.slug)}">
      <div class="t">${esc(v.title)}</div>
      <div class="s"><span class="dot ${running ? "busy" : v.stage}"></span>${running ? esc(job.label) + "…" : esc(v.stageLabel)}</div>
    </a>`;
  }).join("") : `<div class="side-empty">No Shorts yet.</div>`;
  if (html !== listHtml && $("#list")) $("#list").innerHTML = listHtml = html;
  setCount($("#shortCount"), videos.length);
  const phtml = posts.map((v) => {
    const running = job && job.running && job.slug === v.slug;
    return `<a class="item ${route.page === "post" && v.slug === route.slug ? "active" : ""}" href="#/posts/${esc(v.slug)}">
      <div class="t">${esc(v.title)}</div>
      <div class="s"><span class="dot ${running ? "busy" : "p-" + v.stage}"></span>${running ? esc(job.label) + "…" : esc(TYPES[v.type] + " · " + v.stageLabel)}</div>
    </a>`;
  }).join("");
  if (phtml !== renderList.p && $("#postList")) $("#postList").innerHTML = renderList.p = phtml;
  setCount($("#postCount"), posts.length);
  setCount($("#readyCount"), pendingCount());
  const open = plan.items.filter((i) => i.status !== "posted").length;
  setCount($("#planCount"), open);
  document.querySelectorAll("#menu .nav").forEach((a) => {
    const r = a.dataset.route;
    a.classList.toggle("active", r === route.page || (r === "shorts" && route.page === "short") || (r === "posts" && route.page === "post") || r === "soon-" + route.key);
  });
  // phone: the menu is one sideways-scrolling row; keep the current page's item in view
  const act = $("#menu .nav.active"), menu = $("#menu");
  if (act && menu && menu.scrollWidth > menu.clientWidth && act.dataset.route !== renderList.navSeen) {
    renderList.navSeen = act.dataset.route;
    menu.scrollTo({ left: Math.max(0, act.offsetLeft - 12), behavior: "smooth" });
  }
}

/* -------------------------------------------------------------- detail */
function onscreen(sc) {
  const parts = [];
  if (sc.kicker?.text) parts.push(esc(sc.kicker.text));
  if (sc.n && sc.of) parts.push(`Step ${esc(sc.n)} of ${esc(sc.of)}`);
  if (sc.question) parts.push(`<span class="muted">${esc(sc.question)}</span>`);
  if (sc.claim) parts.push(`<s>${esc(sc.claim)}</s> ${esc(sc.verdict || "Not quite")}`);
  if (sc.headline) parts.push(sc.headline.map((h) => h.accent ? `<span class="acc">${esc(h.text)}</span>` : esc(h.text)).join(" "));
  if (sc.value) parts.push(`<span class="acc">${esc(sc.value)} ${esc(sc.unit || "")}</span>`);
  if (sc.sub?.text) parts.push(esc(sc.sub.text));
  if (sc.type === "versus") [["a", sc.a], ["b", sc.b]].filter(([k, x]) => x && (!sc.focus || sc.focus === k))
    .forEach(([, x]) => parts.push(`${esc(x.label)}: ${(x.points || []).map((p) => esc(p.text)).join(" · ")}`));
  (sc.parts || []).forEach((p) => parts.push("✓ " + esc(p.text)));
  (sc.steps || []).forEach((s) => parts.push(`${esc(s.n)} ${esc(s.text)}`));
  (sc.chips || []).forEach((c) => parts.push("• " + esc(c.label)));
  (sc.items || []).forEach((c) => parts.push("✓ " + esc(c.text)));
  if (sc.note?.text) parts.push(esc(sc.note.text));
  return parts.join("<br>");
}
const words = (b) => (b.scenes || []).reduce((n, s) => n + (s.voiceover || "").trim().split(/\s+/).filter(Boolean).length, 0);

function jobBox(job) {
  if (!job) return "";
  const cls = job.running ? "" : job.ok ? "okd" : "failed";
  const m = /^(\w+) is (.*)$/.exec(job.label);
  const done = m ? `${m[1]} ${job.ok ? "finished" : "stopped"} ${m[2]}${job.ok ? "" : " (failed or stopped)"}`
    : `${job.label} ${job.ok ? "finished" : "failed or stopped"}`;
  const status = job.running ? `<span class="dot busy"></span>${esc(job.label)}…` : `${job.ok ? "✓" : "✕"} ${esc(done)}`;
  return `<div class="job ${cls}" id="job">
    <div class="job-head"><b>${status}</b>${job.running ? `<button class="btn small" data-act="stop">Stop</button>` : ""}</div>
    ${job.running ? `<div class="job-bar" role="progressbar" aria-label="${esc(job.label)}"><span></span></div>` : ""}
    <pre id="joblog">${esc((job.log || []).join("\n")) || "Preparing…"}</pre></div>`;
}

function scriptCard(d) {
  const b = d.brief, approved = d.state.scriptApproved, running = d.job?.running;
  const scenes = (b.scenes || []).map((sc, i) => `<tr>
      <td>${i + 1}</td>
      <td><span class="pill">${esc(sc.pill)}</span><div class="bg-tag">${esc(sc.type)} · ${esc([sc.bg?.photo || sc.bg?.color, sc.bg?.photoB].filter(Boolean).join(" + "))}</div></td>
      <td class="vo">${esc(sc.voiceover)}</td>
      <td class="onscreen">${onscreen(sc)}</td></tr>`).join("");
  const facts = (b.facts || []).map((f) => `<tr><td>${esc(f.claim)}</td><td class="muted">${esc(f.source)}</td></tr>`).join("");
  const sources = (b.sources || []).map((s) => `<li><a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">${esc(s.name)}</a> <span class="muted">(checked ${esc(s.checked)})</span></li>`).join("");
  return `<section class="card"><h2><span class="n">1</span>Script</h2>
    <div class="meta">${FORMAT_NAME[b.format] ? `<span class="chip">Format: ${FORMAT_NAME[b.format]}</span>` : ""}<span class="chip">${(b.scenes || []).length} scenes</span><span class="chip">${words(b)} words · ~${Math.round(words(b) / 2.6)} s</span><span class="chip">Voice: ${esc(b.voice)}</span></div>
    <table><thead><tr><th>#</th><th>Label</th><th>Voiceover</th><th>On-screen text</th></tr></thead><tbody>${scenes}</tbody></table>
    <div class="subh">Facts & sources (must match the source)</div>
    <table><thead><tr><th>Claim</th><th>Source</th></tr></thead><tbody>${facts}</tbody></table>
    <ul class="sources">${sources}</ul>
    <div class="subh">Ask ${AGENT} for a revision</div>
    <textarea id="fb" rows="3" placeholder="e.g. Scene 2 is too long; turn the hook into a question about rent">${esc(keep.fb || "")}</textarea>
    <div class="row" style="margin-top:10px">
      <button class="btn" data-act="revise" ${running ? "disabled" : ""}>Send revision</button>
      ${approved ? `<span class="done-note">✓ Script approved</span>`
                 : `<button class="btn ok" data-act="approve-script" ${running ? "disabled" : ""}>Approve script</button>`}
    </div></section>`;
}

/* Where a background came from: a free photo (with its page), made by AI, or chosen by a person. */
function pictureOrigin(o) {
  if (!o) return "";
  if (o.from === "ai") return `<div class="hint">Made by AI</div>`;
  if (o.from !== "photo") return "";
  const label = `Free photo${o.source ? " · " + esc(o.source) : ""}`;
  return `<div class="hint">${/^https:\/\//.test(o.page || "") ? `<a href="${esc(o.page)}" target="_blank" rel="noopener noreferrer">${label} ↗</a>` : label}</div>`;
}

function photoCard(d) {
  const locked = !d.state.scriptApproved;
  const design = Object.keys(d.state.designScenes || {}).length + d.photos.filter((p) => !p.exists).length;
  const cards = d.photos.map((p) => {
    const k = "src-" + p.file, val = keep[k] || "";
    const q = encodeURIComponent(p.search || d.brief.title || "");
    const preview = p.exists ? `<img src="/media/${esc(d.slug)}/${esc(p.file)}?v=${Date.now()}" alt="${esc(p.file)}">`
      : val ? `<img src="${esc(val)}" alt="preview" referrerpolicy="no-referrer">` : `<span class="ph-empty">No photo yet</span>`;
    return `<div class="ph">
      <div class="name"><span>${esc(p.file)}</span>${p.exists ? `<span class="done-note">✓ ${p.kb} KB</span>` : ""}</div>
      <div class="frame">${preview}</div>
      ${p.search ? `<div class="hint">Suggested search: “${esc(p.search)}”</div>` : ""}
      <a class="hint" href="https://unsplash.com/s/photos/${q}?orientation=portrait&license=free" target="_blank" rel="noopener noreferrer">Search Unsplash (free) ↗</a>
      <input data-keep="${esc(k)}" placeholder="Paste image address (images.unsplash.com/…)" value="${esc(val)}">
      ${pictureOrigin(p.origin)}
      <button class="btn small" data-act="find-picture" data-file="${esc(p.file)}" ${d.job?.running ? "disabled" : ""}>${p.exists ? "Find another picture" : "Find a picture"}</button>
      <button class="btn small" data-act="download" data-file="${esc(p.file)}">${p.exists ? "Replace &" : "Approve &"} download</button>
      <label class="upload">or upload your own file<input type="file" accept="image/jpeg,image/png,image/webp" data-upload="${esc(p.file)}"></label>
    </div>`;
  }).join("");
  const pages = (d.pages || []).map((p) => {
    const host = p.url.replace(/^https?:\/\/(www\.)?/, "");
    return `<div class="ph">
      <div class="name"><span>${esc(p.file)} · website</span>${p.exists ? `<span class="done-note">✓ ${p.kb} KB</span>` : ""}</div>
      <div class="frame page">${p.exists ? `<img src="/media/${esc(d.slug)}/${esc(p.file)}?v=${Date.now()}" alt="${esc(p.file)}">` : `<span class="ph-empty">Not captured yet</span>`}</div>
      <div class="hint">Section “${esc(p.section || "top of the page")}” on <a href="${esc(p.url)}" target="_blank" rel="noopener noreferrer">${esc(host)} ↗</a></div>
      <button class="btn small primary" data-act="capture" data-file="${esc(p.file)}">${p.exists ? "Capture again" : "Capture page"}</button>
      <div class="hint muted">Scrolls slowly behind the scene. Pay, bonus and commission lines are never captured.</div>
    </div>`;
  }).join("");
  return `<section class="card ${locked ? "locked" : ""}"><h2><span class="n">2</span>Background photos${pages ? " &amp; website" : ""}</h2>
    ${locked ? `<p class="lock-note">Approve the script first.</p>` : `<p class="muted" style="margin-top:0">Pictures are found by themselves: a free public-domain photo that fits the scene, or else one made by Antigravity. Not happy with one? Find another, paste an Unsplash address, or upload your own. Then render again.</p>
      ${design ? `<p><button class="btn small primary" data-act="find-picture" ${d.job?.running ? "disabled" : ""}>Find pictures for ${design} scene${design > 1 ? "s" : ""} without one</button></p>` : ""}`}
    <div class="photos">${cards + pages || "<p class='muted'>This script uses no photos.</p>"}</div></section>`;
}

function renderCard(d) {
  const ready = d.state.scriptApproved && d.missingPhotos.length === 0;
  const running = d.job?.running;
  const note = !d.state.scriptApproved ? "Approve the script first." : d.missingPhotos.length ? "Photos still missing: " + d.missingPhotos.join(", ") : "Voice → render → QC → caption pack. About 3–5 minutes.";
  return `<section class="card ${ready ? "" : "locked"}"><h2><span class="n">3</span>Render</h2>
    <p class="${ready ? "muted" : "lock-note"}" style="margin-top:0">${esc(note)}</p>
    ${d.hasVideo && d.state.videoApproved ? `<div class="notice">The approved video will be saved as a copy (…-approved-vN.mp4) before re-rendering.</div>` : ""}
    <button class="btn primary" data-act="render" ${ready && !running ? "" : "disabled"}>${d.hasVideo ? "Re-render" : "Render video"}</button></section>`;
}

function postingBlocks(md) {
  const out = []; const re = /^## (.+)\n```\n([\s\S]*?)\n```/gm; let m;
  while ((m = re.exec(md))) out.push({ title: m[1], text: m[2] });
  return out;
}

function resultCard(d) {
  if (!d.hasVideo) return "";
  const v = Math.round(d.updated);
  const posts = postingBlocks(d.posting).map((p, i) => `<div class="post"><div class="post-h">${esc(p.title)}
      <button class="btn small" data-act="copy" data-i="${i}">${copyLabel()}</button></div><pre>${esc(p.text)}</pre></div>`).join("");
  return `<section class="card"><h2><span class="n">4</span>Result & captions</h2>
    <div class="notice">When you post by hand, <b>turn on the AI-content label</b> on every platform.</div>
    <div class="result">
      <div>
        <video controls preload="metadata" src="/media/${esc(d.slug)}/${esc(d.slug)}.mp4?v=${v}"></video>
        <div class="row" style="margin-top:10px">
          ${d.state.videoApproved ? `<span class="done-note">✓ Video approved</span>` : `<button class="btn ok" data-act="approve-video">Approve video</button>`}
          <button class="btn small" data-act="open-folder">Open folder</button>
        </div>
        ${d.approvedCopies.length ? `<p class="hint muted">Saved copies: ${d.approvedCopies.map(esc).join(", ")}</p>` : ""}
      </div>
      <div>
        ${d.hasSheet ? `<div class="subh" style="margin-top:0">QC frame sheet (check for late or cut-off text)</div>
          <a href="/media/${esc(d.slug)}/${esc(d.slug)}-qc.jpg?v=${v}" target="_blank"><img class="sheet" src="/media/${esc(d.slug)}/${esc(d.slug)}-qc.jpg?v=${v}" alt="QC"></a>` : ""}
        ${d.qc ? `<details class="qc"><summary class="subh">QC report</summary><pre>${esc(d.qc)}</pre></details>` : ""}
      </div>
    </div>
    <div class="subh">Captions per platform</div>${posts || "<p class='muted'>No caption pack yet.</p>"}
    <div class="subh">Auto-posting</div><p class="muted">Not connected yet. The service (Upload-Post / Blotato / official APIs) is still to be chosen; every post will always ask for confirmation.</p>
  </section>`;
}

/* One Short -> an X set and a LinkedIn + Facebook post, written from the approved brief's facts only. */
const SHORT_POST_TYPES = [["x", "X posts", "3 X posts + a reply with the link"], ["text", "LinkedIn + Facebook", "one post for each"]];
const POST_STATUS = { writing: "Being written", choose: "Choose a draft", draft: "Draft · needs approval", approved: "Approved", failed: "Not written" };
function shortPostsCard(d) {
  if (!d.brief) return "";
  const approved = d.state.scriptApproved || d.brief.status === "approved";
  const sp = d.shortPosts || {};
  const rows = SHORT_POST_TYPES.map(([k, label, what]) => {
    const p = sp[k];
    return `<div class="row" style="justify-content:space-between;margin:8px 0">
      <div><b>${esc(label)}</b> <span class="muted small">· ${esc(what)}</span></div>
      ${p ? `<a class="btn small" href="#/posts/${esc(p.slug)}">${esc(POST_STATUS[p.status] || p.status)} · Open →</a>`
          : `<button class="btn small" data-act="short-posts" data-kind="${k}" ${approved && !d.job?.running ? "" : "disabled"}>Write with ${esc(AGENT)}</button>`}
    </div>`;
  }).join("");
  return `<section class="card"><h2>Posts from this Short</h2>
    <p class="muted">Same story as the video, in each platform's own words. Only the facts already approved in this script are used.</p>
    ${approved ? "" : `<p class="hint muted">Approve the script first.</p>`}
    ${rows}
  </section>`;
}

function renderDetail(d) {
  if (d.compare) return renderCompare(d);
  const idx = STAGES.indexOf(d.stage);
  const doneN = d.stage === "ready" ? STEP_LABELS.length : idx, fresh = stepJust(d.slug, doneN);
  const steps = STEP_LABELS.map(([k, l], i) => `<div class="step ${i < doneN ? "done" : i === idx ? "now" : ""} ${fresh.has(i) ? "just-done" : ""}" style="--i:${[...fresh].indexOf(i)}"><span class="step-n">${i < doneN ? "✓" : i + 1}</span><span class="step-l">${esc(l)}</span></div>`).join("");
  const hist = (d.state.history || []).slice(-8).reverse().map((h) => `<li>${esc(h.at)} — ${esc(h.text)}</li>`).join("");
  $("#main").innerHTML = `
    <div class="head"><div><div class="eyebrow">Video</div><h1>${esc(d.title)}</h1><div class="slug">${esc(d.slug)}</div></div>
      <span class="badge ${esc(d.stage)}">${esc(d.stageLabel)}</span></div>
    <div class="steps">${steps}</div>
    ${autoBox(d)}
    ${jobBox(d.job)}
    ${resultCard(d)}
    ${scriptCard(d)}
    ${photoCard(d)}
    ${renderCard(d)}
    ${shortPostsCard(d)}
    ${hist ? `<section class="card"><h2>History</h2><ul class="history">${hist}</ul></section>` : ""}`;
  const log = $("#joblog"); if (log) log.scrollTop = log.scrollHeight;
}

/* The Short runs by itself after the script is written; this says where it is, or why it stopped. */
const FORMAT_NAME = { "price-tour": "Price tour", "one-question": "One question", "step-by-step": "Step by step", "check-first": "Check first",
  "myth-or-fact": "Myth or fact", "a-or-b": "A or B" };
const AUTO_STEP = { checking: "checking the script against the client rules", fixing: "correcting the script, so it does not look like the last Shorts", pictures: "finding or making the background pictures",
  render: "making the voice, video and quality check" };
function autoBox(d) {
  const a = d.state.auto;
  if (!a) return "";
  if (a.error) return `<div class="auto-box stop"><b>Automatic run stopped:</b> ${esc(a.error)}<br><span class="small">Fix it below (or ask ${AGENT} for a revision); the run starts again by itself after a revision.</span></div>`;
  if (AUTO_STEP[a.step]) return `<div class="auto-box run"><span class="spin"></span><b>Running by itself:</b> ${esc(AUTO_STEP[a.step])}. Nothing for you to do.</div>`;
  if (a.step === "done" && d.stage === "ready") return `<div class="auto-box ok"><b>✓ Made automatically.</b> All checks passed. Watch it once before you post.</div>`;
  return "";
}

function renderWaiting(job) {
  $("#main").innerHTML = `<div class="head"><div><h1>${esc(current)}</h1><div class="slug">draft in progress</div></div></div>${jobBox(job)}
    <p class="muted">${AGENT} is reading the source and writing the script. This page fills in automatically once the brief is saved.</p>`;
}


/* ------------------------------------------------------------ overview */
function needsAction() {
  const what = { script: "Approve the script", photos: "Add photos", render: "Start the render", review: "Check the video" };
  const pwhat = { draft: "Approve the post", failed: "Write it again" };
  const running = (v) => v.auto && !v.auto.error && AUTO_STEP[v.auto.step];
  return [...videos.filter((v) => what[v.stage] && !running(v)).map((v) => ({ ...v, todo: what[v.stage], href: "#/shorts/" + v.slug })),
          ...posts.filter((v) => pwhat[v.stage]).map((v) => ({ ...v, stage: "p-" + v.stage, todo: pwhat[v.stage], href: "#/posts/" + v.slug }))];
}
function platformChips(list) {
  return PLATFORMS.filter(([k]) => (list || []).includes(k)).map(([k]) => pfIcon(k)).join("");
}
function statusBadge(it) {
  if (it.link) return `<span class="st st-${esc(it.link.stage)}">${esc(it.link.stageLabel)}</span>`;
  return `<span class="st st-${esc(it.status)}">${esc(STATUS[it.status] || it.status)}</span>`;
}

function renderOverview(job) {
  const [mon, sun] = weekRange(), t = today();
  const week = plan.items.filter((i) => i.date >= mon && i.date <= sun);
  const readyCount = ready.filter((it) => Object.entries(it.platforms).some(([k, p]) => pfOn(k) && !p.posted)).length;
  const todo = needsAction();
  const next = plan.items.filter((i) => i.status !== "posted" && (!i.date || i.date >= t)).slice(0, 5);
  const overdue = plan.items.filter((i) => i.status !== "posted" && i.date && i.date < t);
  const running = job && job.running;

  const stat = (n, l, sub, cls = "") => `<div class="stat ${cls}"><div class="stat-n">${n}</div><div class="stat-l">${l}</div><div class="stat-s">${sub}</div></div>`;
  $("#main").innerHTML = `
    <div class="head"><div><div class="eyebrow">Overview</div><h1>This week</h1>
      <div class="sub">Week of ${niceDate(mon)} – ${niceDate(sun)}</div></div>
      <div class="row"><a class="btn" href="#/plan">Open content plan</a></div></div>

    <div class="stats">
      ${stat(week.length, "Planned this week", `${week.filter((i) => i.status === "posted").length} posted`)}
      ${stat(todo.length, "Needs action", todo.length ? "see below" : "all clear", todo.length ? "warn" : "")}
      ${stat(readyCount, "Ready to post", `<a href="#/ready">${pendingCount()} platform post${pendingCount() === 1 ? "" : "s"} to do</a>`)}
      ${stat(plan.items.filter((i) => i.status === "idea").length, "Ideas in the plan", "not started yet")}
    </div>

    ${running ? `<section class="card"><h2>Running now</h2>
      <div class="running"><span class="dot busy"></span><b>${esc(job.label)}…</b>
      ${job.slug === "content-plan" ? `<a href="#/plan">Open content plan</a>`
        : `<a href="#/${posts.some((p) => p.slug === job.slug) ? "posts" : "shorts"}/${esc(job.slug)}">Open ${esc(job.slug)}</a>`}</div>
      <pre class="mini-log">${esc((job.log || []).slice(-6).join("\n")) || "Preparing…"}</pre></section>` : ""}

    <div class="cols">
      <section class="card"><h2>Needs action</h2>
        ${todo.length ? `<ul class="tasks">${todo.map((v) => `<li><a href="${esc(v.href)}">
            <span class="dot ${esc(v.stage)}"></span><span class="tt">${esc(v.title)}</span><span class="todo">${esc(v.todo)} →</span></a></li>`).join("")}</ul>`
          : `<p class="muted">Nothing waiting for you.</p>`}
        ${overdue.length ? `<div class="notice" style="margin:12px 0 0">${overdue.length} planned item${overdue.length > 1 ? "s are" : " is"} past the planned date. <a href="#/plan">Review the plan</a></div>` : ""}
      </section>
      <section class="card"><h2>Up next</h2>
        ${next.length ? `<ul class="upnext">${next.map((i) => `<li>
            <div class="un-date">${niceDate(i.date)}</div>
            <div class="un-main"><div class="tt">${esc(i.topic)}</div>
              <div class="un-meta"><span class="type">${esc(TYPES[i.type])}</span>${platformChips(i.platforms)}</div></div>
            ${statusBadge(i)}</li>`).join("")}</ul>`
          : `<p class="muted">The plan is empty. <a href="#/plan">Add topics</a> or ask ${AGENT} to suggest some.</p>`}
      </section>
    </div>`;
}

/* -------------------------------------------------------- content plan */
function suggestionsBox(job) {
  const sg = plan.suggestions || {}, items = sg.items || [];
  const running = job && job.running && job.slug === "content-plan";
  const failed = job && !job.running && job.ok === false && job.slug === "content-plan";
  if (!items.length && !running && !failed) return "";
  return `<section class="card sugg"><h2>Suggested by ${AGENT}${sg.at ? `<span class="muted small">· ${esc(sg.at)}</span>` : ""}</h2>
    ${running || failed ? jobBox(job) : ""}
    ${items.length ? `<div class="row" style="justify-content:space-between;margin-bottom:8px">
        <p class="muted" style="margin:0">${sg.week ? `A week plan from ${niceDate(sg.week)}. Add it all, or pick day by day.` : "Pick the ones you like. Adding opens a form so you can set the date and platforms."}</p>
        ${sg.week ? `<button class="btn small primary" data-pact="accept-all">Add all ${items.length} to plan</button>` : ""}</div>
      <div class="sugg-grid">${items.map((s, i) => `<div class="sg">
        <div class="sg-top"><span class="type">${esc(TYPES[s.type] || s.type)}</span>${s.date ? `<span class="muted small">${niceDate(s.date)}</span>` : ""}</div>
        <div class="tt">${esc(s.topic)}</div>
        <div class="why">${esc(s.why)}</div>
        ${s.url ? `<a class="src" href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">${esc(s.url.replace(/^https?:\/\/(www\.)?/, ""))} ↗</a>` : ""}
        <div class="row"><button class="btn small primary" data-pact="accept" data-i="${i}">Add to plan</button>
          <button class="btn small ghost" data-pact="dismiss" data-i="${i}">Dismiss</button></div></div>`).join("")}</div>` : ""}
  </section>`;
}

function renderPlan(job) {
  const t = today();
  const counts = Object.fromEntries(Object.keys(STATUS).map((k) => [k, plan.items.filter((i) => i.status === k).length]));
  const items = plan.items.filter((i) => planFilter === "all" || i.status === planFilter);
  const busy = job && job.running;
  const rows = items.map((i) => {
    const late = i.status !== "posted" && i.date && i.date < t;
    const action = i.link ? `<a class="btn small" href="#/${esc(i.link.route)}">Open</a>`
      : ["short", "x", "text"].includes(i.type) ? `<button class="btn small primary" data-pact="start" data-id="${esc(i.id)}" ${busy ? "disabled" : ""} title="${AGENT} writes the first draft">Start</button>`
      : `<button class="btn small" disabled title="This content type is not built yet">Start</button>`;
    return `<tr>
      <td class="d ${late ? "late" : ""}">${niceDate(i.date)}${late ? `<div class="late-tag">overdue</div>` : ""}</td>
      <td><div class="tt">${esc(i.topic)}</div>${i.notes ? `<div class="note">${esc(i.notes)}</div>` : ""}
        ${i.url ? `<a class="src" href="${esc(i.url)}" target="_blank" rel="noopener noreferrer">${esc(i.url.replace(/^https?:\/\/(www\.)?/, ""))} ↗</a>` : ""}</td>
      <td><span class="type">${esc(TYPES[i.type])}</span></td>
      <td class="pfs">${platformChips(i.platforms) || `<span class="muted">—</span>`}</td>
      <td>${statusBadge(i)}</td>
      <td class="acts">${action}
        <button class="btn small ghost" data-pact="edit" data-id="${esc(i.id)}">Edit</button>
        <button class="btn small ghost danger" data-pact="delete" data-id="${esc(i.id)}" title="Remove from plan">✕</button></td></tr>`;
  }).join("");
  const tab = (k, l, n) => `<button class="tab ${planFilter === k ? "on" : ""}" data-pact="filter" data-f="${k}">${l}<span>${n}</span></button>`;
  $("#main").innerHTML = `
    <div class="head"><div><div class="eyebrow">Content plan</div><h1>What we make, and when</h1>
      <div class="sub">Every topic must be backed by facts on dreamsalesjobs.com.</div></div>
      <div class="row"><button class="btn" data-pact="suggest" ${busy ? "disabled" : ""}>✦ Suggest topics</button>
        <button class="btn primary" data-pact="add">+ Add topic</button></div></div>
    ${suggestionsBox(job)}
    <section class="card flush">
      <div class="tabs">${tab("all", "All", plan.items.length)}${Object.entries(STATUS).map(([k, l]) => tab(k, l, counts[k])).join("")}
        <div class="view-switch" role="group" aria-label="View">
          <button class="${planView === "list" ? "on" : ""}" data-pact="view" data-v="list">☰ List</button>
          <button class="${planView === "calendar" ? "on" : ""}" data-pact="view" data-v="calendar">▦ Calendar</button></div></div>
      ${planView === "calendar" ? calendarView(items) : items.length ? `<table class="plan"><thead><tr><th>Date</th><th>Topic</th><th>Type</th><th>Platforms</th><th>Status</th><th></th></tr></thead>
        <tbody>${rows}</tbody></table>`
        : `<div class="empty small">${plan.items.length ? "Nothing with this status." : "No topics yet. Click “+ Add topic”, or let ${AGENT} suggest some."}</div>`}
    </section>`;
}

/* Month calendar (Monday first). Each topic sits on its date; click opens its Short/post, or the edit form. */
function calendarView(items) {
  const t = today();
  const [y, m] = (calMonth || t.slice(0, 7)).split("-").map(Number);
  const first = new Date(y, m - 1, 1);
  const start = new Date(first); start.setDate(1 - ((first.getDay() + 6) % 7));    // back to Monday
  const last = new Date(y, m, 0);
  const days = Math.ceil(((last - start) / 86400000 + 1) / 7) * 7;
  const byDate = {};
  for (const it of items) if (it.date) (byDate[it.date] ||= []).push(it);
  const monthKey = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}`;
  const prev = monthKey(new Date(y, m - 2, 1)), next = monthKey(new Date(y, m, 1));
  const chip = (it) => {
    const late = it.status !== "posted" && !!it.date && it.date < t;
    const st = it.link ? it.link.stageLabel : STATUS[it.status] || it.status;
    return `<button class="cal-it ty-${esc(it.type)} ${it.status === "posted" ? "done" : ""} ${late ? "late" : ""}" data-pact="cal-open" data-id="${esc(it.id)}"
      title="${esc(`${TYPES[it.type] || it.type} · ${st}${late ? " · overdue" : ""}\n${it.topic}`)}"><span class="dot"></span><span class="tx">${esc(it.topic)}</span></button>`;
  };
  let cells = "";
  for (let i = 0; i < days; i++) {
    const d = new Date(start); d.setDate(start.getDate() + i);
    const key = iso(d), list = byDate[key] || [];
    cells += `<div class="cal-day ${d.getMonth() !== m - 1 ? "out" : ""} ${key === t ? "today" : ""} ${key < t ? "past" : ""}">
      <div class="cal-n"><span>${d.getDate()}</span><button class="cal-plus" data-pact="cal-add" data-date="${key}" title="Add a topic on ${esc(key)}">+</button></div>
      ${list.map(chip).join("")}</div>`;
  }
  const undated = items.filter((i) => !i.date);
  const agenda = items.filter((i) => i.date && i.date.startsWith(`${y}-${pad(m)}`)).sort((p, q) => p.date.localeCompare(q.date));
  const inMonth = agenda.length;           // the agenda list under the grid shows only on phones
  return `<div class="cal">
    <div class="cal-head">
      <button class="btn small ghost" data-pact="cal-move" data-m="${prev}" aria-label="Previous month">‹</button>
      <b>${first.toLocaleDateString("en-GB", { month: "long", year: "numeric" })}</b>
      <button class="btn small ghost" data-pact="cal-move" data-m="${next}" aria-label="Next month">›</button>
      ${calMonth && calMonth !== t.slice(0, 7) ? `<button class="btn small" data-pact="cal-move" data-m="">Today</button>` : ""}
      <span class="muted small">${inMonth} topic${inMonth === 1 ? "" : "s"} this month</span>
      <span class="cal-key"><i class="ty-short"></i>Short <i class="ty-x"></i>X post <i class="ty-text"></i>Text post</span>
    </div>
    <div class="cal-grid">${["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((w) => `<div class="cal-w">${w}</div>`).join("")}${cells}</div>
    ${agenda.length ? `<div class="cal-agenda">${agenda.map((it) => chip(it).replace('<span class="dot">',
      `<span class="ag-d">${esc(new Date(it.date + "T12:00").toLocaleDateString("en-GB", { weekday: "short", day: "numeric" }))}</span><span class="dot">`)).join("")}</div>` : ""}
    ${undated.length ? `<div class="cal-undated"><b>No date yet</b> <span class="muted small">(${undated.length})</span><div>${undated.map(chip).join("")}</div></div>` : ""}
  </div>`;
}

/* ---------------------------------------------------------- other pages */
function renderShortsHome() {
  $("#main").innerHTML = `
    <div class="head"><div><div class="eyebrow">Shorts</div><h1>Vertical Shorts</h1>
      <div class="sub">YouTube Shorts, Reels and TikTok in the Editorial Orange style.</div></div>
      <button class="btn primary" data-pact="new-short">+ New Short</button></div>
    ${videos.length ? `<div class="short-grid">${videos.map((v) => `<a class="short" href="#/shorts/${esc(v.slug)}">
        <div class="tt">${esc(v.title)}</div>
        <div class="s"><span class="dot ${esc(v.stage)}"></span>${esc(v.stageLabel)}</div></a>`).join("")}</div>`
      : `<div class="empty">No Shorts yet. Start one from the content plan, or click “+ New Short”.</div>`}`;
}
function renderSoon(key) {
  const [title, text] = SOON[key] || ["Coming soon", ""];
  $("#main").innerHTML = `<div class="head"><div><div class="eyebrow">Coming soon</div><h1>${esc(title)}</h1></div></div>
    <section class="card soon-card"><p>${esc(text)}</p><p class="muted">This part is planned but not built yet.</p></section>`;
}


/* ------------------------------------------------------ routing/polling */
function parseRoute() {
  const h = location.hash.replace(/^#\/?/, "");
  const [a, b] = h.split("/");
  if (!a || a === "overview") return { page: "overview" };
  if (a === "plan") return { page: "plan" };
  if (a === "shorts") return b ? { page: "short", slug: decodeURIComponent(b) } : { page: "shorts" };
  if (a === "ready") return { page: "ready" };
  if (a === "settings") return { page: "settings" };
  if (a === "setup") return { page: "setup" };
  if (a === "posts") return b ? { page: "post", slug: decodeURIComponent(b) } : { page: "posts" };
  if (a === "soon") return { page: "soon", key: b };
  const RESERVED = ["overview", "plan", "shorts", "posts", "ready", "soon", "settings", "setup"];
  if (/^[a-z0-9]+(-[a-z0-9]+)+$/.test(a) && !RESERVED.includes(a)) { location.replace("#/shorts/" + a); return { page: "short", slug: a }; }   // old links
  return { page: "overview" };
}

let AGENT = "Claude";          // name of the AI agent chosen in Settings (from /api/videos)
function setAgentName(name) {
  if (!name || name === AGENT && setAgentName.done) return;
  AGENT = name; setAgentName.done = true;
  document.querySelectorAll(".agent-name").forEach((el) => { el.textContent = name; });
}

let navToken = 0;               // bumps on every page change; late answers for an old page are dropped
const stale = (tok) => tok !== navToken;

async function refresh(force = false) {
  const tok = navToken;
  const needPlan = route.page === "overview" || route.page === "plan" || force || !refresh.planLoaded;
  const needSettings = !settings || (force && route.page === "settings" && !renderSettings.dirty);
  const soft = (p) => p.catch(() => null);
  const [vRes, pRes, rRes, planRes] = await Promise.all([
    api("/api/videos").catch((e) => ({ error: e })), soft(api("/api/posts")), soft(api("/api/ready")),
    needPlan ? api("/api/plan").catch((e) => { toast(e.message, true); return null; }) : null,
    needSettings ? soft(loadSettings()) : null]);
  if (stale(tok)) return;
  if (vRes.error) { $("#main").innerHTML = `<div class="empty">Server unreachable: ${esc(vRes.error.message)}</div>`; return; }
  const data = vRes;
  setAgentName(data.agent);
  videos = data.videos;
  if (pRes) posts = pRes.posts;
  if (rRes) { ready = rRes.items; pubInfo = rRes.publish || pubInfo; }
  if (planRes) { plan = planRes; refresh.planLoaded = true; }
  current = route.page === "short" ? route.slug : null;
  renderList(data.job);

  if (route.page === "short") return refreshShort(data, force);
  if (route.page === "post") return refreshPost(data, force);
  if (route.page === "settings") { if (force && !renderSettings.dirty) { pageSig = "settings"; renderSettings(); } return; }
  if (route.page === "setup") { if (force) loadSetup(); return; }
  const job = route.page === "plan" ? (plan.job || data.job) : data.job;
  const sig = JSON.stringify([route, planFilter, planView, calMonth, videos.map((v) => [v.slug, v.stage, v.updated]), posts.map((v) => [v.slug, v.stage, v.updated]), ready, readyFilter, pubInfo, plan.items, plan.suggestions,
    job && [job.id, job.running, job.ok, route.page === "plan" ? (job.log || []).length : 0]]);
  if (!force && sig === pageSig) return;
  if (route.page === "plan" && job && job.running && !force && pageSig) {   // only the log moved
    if (updateJobOnly(job)) return;
  }
  pageSig = sig;
  if (route.page === "overview") renderOverview(data.job);
  else if (route.page === "plan") renderPlan(job);
  else if (route.page === "shorts") renderShortsHome();
  else if (route.page === "posts") renderPostsHome();
  else if (route.page === "ready") renderReady();
  else renderSoon(route.key);
}

async function refreshShort(data, force) {
  const exists = videos.some((v) => v.slug === current);
  if (!exists) {
    const j = data.job && data.job.slug === current ? data.job : null;
    if (j) return updateJobOnly(j) || renderWaiting(j);
    $("#main").innerHTML = `<div class="empty">Video “${esc(current)}” not found.</div>`; return;
  }
  const v = videos.find((x) => x.slug === current);
  const sig = [v.slug, v.stage, v.updated, v.job?.running, v.job?.ok, v.job?.id].join("|");
  if (!force && sig === detailSig) { if (v.job) updateJobOnly(v.job); return; }
  const tok = navToken;
  try { detail = await api(`/api/video/${encodeURIComponent(current)}`); } catch (e) { toast(e.message, true); return; }
  if (stale(tok)) return;
  detailSig = sig;
  renderDetail(detail);
}

function updateJobOnly(job) {
  const pre = $("#joblog"); if (!pre) return false;
  const atBottom = pre.scrollHeight - pre.scrollTop - pre.clientHeight < 30;
  pre.textContent = (job.log || []).join("\n") || "Preparing…";
  if (atBottom) pre.scrollTop = pre.scrollHeight;
  return true;
}

function go() { navToken++; route = parseRoute(); detailSig = ""; pageSig = ""; $("#main").scrollTop = 0; refresh(true); }
window.addEventListener("hashchange", go);
setInterval(() => refresh(false), 2000);

/* ------------------------------------------------------------- actions */
document.addEventListener("input", (e) => {
  if (e.target.id === "fb") keep.fb = e.target.value;
  if (e.target.dataset.keep) {
    keep[e.target.dataset.keep] = e.target.value.trim();
    const img = e.target.closest(".ph")?.querySelector(".frame");
    if (img && /^https:\/\/images\.unsplash\.com\//.test(e.target.value.trim())) img.innerHTML = `<img src="${esc(e.target.value.trim())}" alt="preview" referrerpolicy="no-referrer">`;
  }
});

document.addEventListener("change", async (e) => {
  const file = e.target.dataset?.upload; if (!file || !e.target.files[0]) return;
  const f = e.target.files[0];
  if (!(await ask(`Save “${f.name}” (${Math.round(f.size / 1024)} KB) as ${file}?`, { ok: "Save photo" }))) { e.target.value = ""; return; }
  await act(async () => {
    const res = await fetch(`/api/photo/${encodeURIComponent(current)}?file=${encodeURIComponent(file)}&mode=upload`, { method: "POST", body: f });
    const data = await res.json(); if (!res.ok || !data.ok) throw new Error(data.error || "Failed");
  }, `${file} saved`);
});

document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-act]"); if (!b || b.disabled) return;
  const s = encodeURIComponent(current);
  switch (b.dataset.act) {
    case "stop": return act(() => post("/api/stop"), "Job stopped");
    case "pick": {
      const name = b.dataset.name;
      if (!(await ask(`Use the ${name} draft?\n\nThe other drafts are deleted.`, { ok: "Use this draft" }))) return;
      return act(() => post(`/api/pick/${s}`, { agent: b.dataset.agent }), `${name} draft chosen`);
    }
    case "pick-none":
      if (!(await ask("Delete all these drafts?\n\nThis Short is then removed from the list.", { ok: "Delete drafts", danger: true }))) return;
      await act(() => post(`/api/pick/${s}`, { discard: true }), "Drafts deleted");
      location.hash = "#/shorts"; return;
    case "revise":
      if (!keep.fb?.trim()) return toast("Describe what should change first.", true);
      return act(async () => { await post(`/api/revise/${s}`, { feedback: keep.fb }); keep.fb = ""; }, `${AGENT} started revising`);
    case "approve-script": return act(() => post(`/api/approve-script/${s}`), "Script approved");
    case "download": {
      const file = b.dataset.file, src = keep["src-" + file];
      if (!src) return toast("Paste an Unsplash image address first.", true);
      if (!(await ask(`Download this photo from Unsplash and save it as ${file}?\n\n${src}\n\nSize about 300–600 KB.`, { ok: "Download" }))) return;
      return act(async () => { const r = await post(`/api/photo/${s}?file=${encodeURIComponent(file)}`, { source: src }); delete keep["src-" + file]; toast(`${file} saved (${r.kb} KB)`); });
    }
    case "find-picture": {
      const file = b.dataset.file;
      return act(() => post(`/api/pictures/${s}${file ? "?file=" + encodeURIComponent(file) : ""}`), "Looking for pictures (1–3 minutes)");
    }
    case "capture": {
      const file = b.dataset.file, pg = (detail.pages || []).find((x) => x.file === file);
      if (!pg || !(await ask(`Open ${pg.url} in a hidden browser on this computer and save a picture of the section “${pg.section || "top of the page"}” as ${file}?\n\nIt stops above any pay, bonus or commission text. About 5–10 seconds, about 300 KB.`, { ok: "Capture page" }))) return;
      b.disabled = true; b.textContent = "Capturing…";
      return act(async () => { const r = await post(`/api/page/${s}?file=${encodeURIComponent(file)}`); toast(`${file} saved (${r.kb} KB)`); });
    }
    case "render":
      if (!(await ask("Start rendering?\n\nIt takes about 3–5 minutes and runs on this computer.", { ok: "Start render" }))) return;
      return act(() => post(`/api/render/${s}`), "Render started");
    case "approve-video": return act(() => post(`/api/approve-video/${s}`), "Video approved");
    case "short-posts":
      try {
        const r = await post(`/api/short-posts/${s}/${b.dataset.kind}`);
        toast(`${AGENT} started writing the post`); location.hash = "#/posts/" + r.slug;
      } catch (err) { toast(err.message, true); }
      return;
    case "open-folder": return act(() => post(`/api/open-folder/${s}`));
    case "copy": {
      const p = postingBlocks(detail.posting)[+b.dataset.i];
      await navigator.clipboard.writeText(p.text); return copied(b);
    }
  }
});

/* ------------------------------------------------------- plan actions */

function setPlatforms(list) {
  document.querySelectorAll("#platformChecks input").forEach((c) => (c.checked = list.includes(c.value)));
}
function openPlanDlg(it = {}, title = "Add topic") {
  $("#platformChecks").innerHTML = PLATFORMS.filter(([k]) => pfOn(k) || (it.platforms || []).includes(k)).map(([k, l]) =>
    `<label class="check"><input type="checkbox" name="platforms" value="${k}"><span>${PF_SVG[k]}${l}</span></label>`).join("");
  const f = $("#planForm"); f.reset();
  $("#planDlgTitle").textContent = title;
  f.pid.value = it.id || ""; f.topic.value = it.topic || ""; f.type.value = it.type || "short";
  f.date.value = it.date || ""; f.url.value = it.url || ""; f.status.value = it.status || "idea"; f.notes.value = it.notes || "";
  setPlatforms(it.platforms || DEFAULT_PLATFORMS[f.type.value].filter(pfOn));
  f.dataset.fromSuggestion = it._suggestion || "";
  $("#planDlg").showModal();
}
$("#planForm").type.addEventListener("change", (e) => { if (!$("#planForm").pid.value) setPlatforms(DEFAULT_PLATFORMS[e.target.value].filter(pfOn)); });

$("#planForm").addEventListener("submit", async (e) => {
  if (e.submitter?.value !== "ok") return;
  e.preventDefault();
  const f = e.target;
  const body = { topic: f.topic.value, type: f.type.value, date: f.date.value, url: f.url.value, status: f.status.value,
                 notes: f.notes.value, platforms: [...f.querySelectorAll("input[name=platforms]:checked")].map((c) => c.value) };
  try {
    if (f.pid.value) await post(`/api/plan/${encodeURIComponent(f.pid.value)}`, body);
    else await post("/api/plan", body);
    if (f.dataset.fromSuggestion) await post("/api/suggestions/dismiss", { topic: f.dataset.fromSuggestion });
    $("#planDlg").close(); toast(f.pid.value ? "Saved" : "Added to the plan"); refresh(true);
  } catch (err) { toast(err.message, true); }
});

/* week plan: the dialog shows either the topic count or the week's first day */
function nextMonday() {
  const d = new Date(); d.setDate(d.getDate() + ((8 - d.getDay()) % 7 || 7));
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}
function suggestMode() {
  const f = $("#suggestForm");
  f.querySelectorAll("[data-mode]").forEach((el) => (el.hidden = el.dataset.mode !== f.mode.value));
}
$("#suggestForm").mode.addEventListener("change", suggestMode);

$("#suggestForm").addEventListener("submit", async (e) => {
  if (e.submitter?.value !== "ok") return;
  e.preventDefault();
  try {
    const week = e.target.mode.value === "week" ? e.target.week.value : "";
    if (e.target.mode.value === "week" && !week) return toast("Choose the first day of the week.", true);
    await post("/api/suggest", { count: +e.target.count.value, notes: e.target.notes.value, week });
    $("#suggestDlg").close(); toast(`${AGENT} is reading dreamsalesjobs.com…`); refresh(true);
  } catch (err) { toast(err.message, true); }
});

document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-pact]"); if (!b || b.disabled) return;
  const item = () => plan.items.find((i) => i.id === b.dataset.id);
  const sugg = () => (plan.suggestions.items || [])[+b.dataset.i];
  switch (b.dataset.pact) {
    case "filter": planFilter = b.dataset.f; pageSig = ""; return refresh(false);
    case "view": planView = b.dataset.v; localStorage.setItem("cs-plan-view", planView); pageSig = ""; return refresh(false);
    case "cal-move": calMonth = b.dataset.m; pageSig = ""; return refresh(false);
    case "cal-add": return openPlanDlg({ date: b.dataset.date, platforms: DEFAULT_PLATFORMS.short.filter(pfOn) }, "Add topic");
    case "cal-open": {
      const it = item(); if (!it) return;
      if (it.link) { location.hash = "#/" + it.link.route; return; }
      return openPlanDlg(it, "Edit topic");
    }
    case "add": return openPlanDlg();
    case "edit": return openPlanDlg(item(), "Edit topic");
    case "delete": {
      const it = item(); if (!it) return;
      if (!(await ask(`Remove “${it.topic}” from the plan?${it.link ? "\n\nThe Short or post itself is kept." : ""}`, { ok: "Remove", danger: true }))) return;
      return act(() => post(`/api/plan/${encodeURIComponent(it.id)}/delete`), "Removed from the plan");
    }
    case "start": {
      const it = item(); if (!it) return;
      if (!(await ask(`Start “${it.topic}”?\n\n${AGENT} reads the source and drafts the script. Nothing is rendered, downloaded or posted.`, { ok: "Start" }))) return;
      try {
        const r = await post(`/api/plan/${encodeURIComponent(it.id)}/start`);
        toast(`${AGENT} started writing the draft`); location.hash = "#/" + r.route;
      } catch (err) { toast(err.message, true); }
      return;
    }
    case "suggest": {
      const f = $("#suggestForm"); f.reset(); f.week.value = nextMonday(); suggestMode();
      return $("#suggestDlg").showModal();
    }
    case "accept": {
      const s = sugg(); if (!s) return;
      return openPlanDlg({ topic: s.topic, type: TYPES[s.type] ? s.type : "short", url: s.url, notes: s.why, date: s.date || "", _suggestion: s.topic }, "Add suggested topic");
    }
    case "accept-all": {
      const list = (plan.suggestions.items || []).slice();
      if (!list.length || !(await ask(`Add all ${list.length} topics to the plan, with their dates?\n\nNothing is written or posted yet: each one still waits for you to click Start.`, { ok: `Add ${list.length} topics` }))) return;
      return act(async () => {
        for (const s of list) {
          const type = TYPES[s.type] ? s.type : "short";
          await post("/api/plan", { topic: s.topic, type, url: s.url, notes: s.why, date: s.date || "", status: "idea",
                                    platforms: DEFAULT_PLATFORMS[type].filter(pfOn) });
          await post("/api/suggestions/dismiss", { topic: s.topic });
        }
      }, `${list.length} topics added to the plan`);
    }
    case "dismiss": {
      const s = sugg(); if (!s) return;
      return act(() => post("/api/suggestions/dismiss", { topic: s.topic }));
    }
    case "new-short": $("#newForm").reset(); fillAgentPick($("#newForm")); return $("#newDlg").showModal();
  }
});

/* ------------------------------------------------------------ new Short */
$("#newForm").addEventListener("submit", async (e) => {
  if (e.submitter?.value !== "ok") return;
  e.preventDefault();
  const fd = withAgents(e.target);
  try {
    const r = await post("/api/draft", fd);
    $("#newDlg").close(); toast(`${writers(fd)} started writing the draft`); location.hash = "#/shorts/" + r.slug;
  } catch (err) { toast(err.message, true); }
});


/* ---------------------------------------------------------- text posts */
const P_ICON = { x: "X", text: "in · FB" };
function renderPostsHome() {
  $("#main").innerHTML = `
    <div class="head"><div><div class="eyebrow">X &amp; text posts</div><h1>Standalone posts</h1>
      <div class="sub">X post sets (3 options + a link reply) and LinkedIn / Facebook posts, written from sourced facts.</div></div>
      <button class="btn primary" data-xact="new">+ New post</button></div>
    ${posts.length ? `<div class="short-grid">${posts.map((v) => `<a class="short" href="#/posts/${esc(v.slug)}">
        <div class="sg-top"><span class="type">${esc(TYPES[v.type])}</span></div>
        <div class="tt">${esc(v.title)}</div>
        <div class="s"><span class="dot p-${esc(v.stage)}"></span>${esc(v.stageLabel)}</div></a>`).join("")}</div>`
      : `<div class="empty">No posts yet. Start one from the content plan, or click “+ New post”.</div>`}`;
}

async function refreshPost(data, force) {
  const slug = route.slug;
  const v = posts.find((x) => x.slug === slug);
  if (!v) { $("#main").innerHTML = `<div class="empty">Post “${esc(slug)}” not found.</div>`; return; }
  const sig = [v.slug, v.stage, v.updated, v.job?.running, v.job?.ok, v.job?.id].join("|");
  if (!force && sig === detailSig) { if (v.job) updateJobOnly(v.job); return; }
  const tok = navToken;
  try { postDetail = await api(`/api/post/${encodeURIComponent(slug)}`); } catch (e) { toast(e.message, true); return; }
  if (stale(tok)) return;
  detailSig = sig;
  renderPost(postDetail);
}

const isX = (key) => ["x1", "x2", "x3", "reply"].includes(key);
const limitOf = (key) => (isX(key) ? 280 : key === "linkedin" ? 3000 : 5000);
const countOf = (key, text) => (isX(key) ? xWeight(text) : (text || "").length);
const draftKey = (slug, key) => `post:${slug}:${key}`;

function blockCard(d, spec) {
  const blk = (d.content.blocks || []).find((b) => b.key === spec.key) || { text: "" };
  const k = draftKey(d.slug, spec.key);
  const text = keep[k] ?? blk.text ?? "";
  const n = countOf(spec.key, text), lim = limitOf(spec.key);
  return `<div class="pblock ${spec.key === "reply" ? "reply" : ""}">
    <div class="pblock-h"><b>${esc(spec.label)}</b>
      <span class="cnt ${cntState(n, lim)}" data-cnt="${esc(spec.key)}" title="${n} of ${lim} characters">${cntHtml(n, lim)}</span>
      <button class="btn small" data-xact="copy" data-key="${esc(spec.key)}">${copyLabel()}</button></div>
    <textarea data-pkey="${esc(spec.key)}" rows="${isX(spec.key) ? (spec.key === "reply" ? 2 : 7) : 12}">${esc(text)}</textarea></div>`;
}

function renderPost(d) {
  const running = d.job?.running;
  if (d.compare && !running) return renderPostCompare(d);
  const dirty = d.blockSpec.some((s) => keep[draftKey(d.slug, s.key)] !== undefined);
  const facts = (d.content?.facts || []).map((f) => `<tr><td>${esc(f.claim)}</td><td class="muted">${esc(f.source)}</td></tr>`).join("");
  const sources = (d.content?.sources || []).map((s) => `<li><a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">${esc(s.name || s.url)}</a> <span class="muted">(checked ${esc(s.checked)})</span></li>`).join("");
  const hist = (d.meta.history || []).slice(-8).reverse().map((h) => `<li>${esc(h.at)} — ${esc(h.text)}</li>`).join("");
  const checks = !d.content ? "" : d.problems.length
    ? `<div class="checks-box bad"><b>${d.problems.length} problem${d.problems.length > 1 ? "s" : ""} to fix before approval</b><ul>${d.problems.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>`
    : `<div class="checks-box good"><b>✓ All client-rule checks passed</b></div>`;
  const warns = d.content && d.warnings.length ? `<div class="checks-box warn"><b>Please double-check</b><ul>${d.warnings.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>` : "";

  $("#main").innerHTML = `
    <div class="head"><div><div class="eyebrow">${esc(TYPES[d.type])}</div><h1>${esc(d.title)}</h1><div class="slug">${esc(d.slug)}</div>
      ${d.meta?.fromShort ? `<div class="small muted">Made from the Short <a href="#/shorts/${esc(d.meta.fromShort)}">${esc(d.meta.fromShort)}</a></div>` : ""}</div>
      <span class="badge p-${esc(d.stage)}">${esc(d.stageLabel)}</span></div>
    ${jobBox(d.job)}
    ${!d.content ? (running ? `<p class="muted">${AGENT} is reading the source and writing the post. This page fills in automatically.</p>`
        : `<section class="card"><h2>No draft</h2><p class="muted">The draft was not written (${AGENT} failed or was stopped).</p>
           <button class="btn primary" data-xact="redraft">Write it again</button></section>`) : `
    <section class="card"><h2><span class="n">1</span>Text</h2>
      ${checks}${warns}
      <div class="pblocks ${d.type}">${d.blockSpec.map((s) => blockCard(d, s)).join("")}</div>
      <div class="row" style="margin-top:12px">
        <button class="btn" data-xact="save" ${dirty && !running ? "" : "disabled"} id="saveBtn">Save edits</button>
        ${dirty ? `<button class="btn ghost" data-xact="discard">Discard edits</button>` : ""}
        <span class="muted small">Edits are checked again after saving. Saving removes an approval.</span></div>
    </section>
    <section class="card"><h2><span class="n">2</span>Facts &amp; sources</h2>
      <table><thead><tr><th>Claim</th><th>Source</th></tr></thead><tbody>${facts || `<tr><td colspan="2" class="muted">No facts listed.</td></tr>`}</tbody></table>
      <ul class="sources">${sources}</ul></section>
    <section class="card"><h2><span class="n">3</span>Revise &amp; approve</h2>
      <div class="subh" style="margin-top:0">Ask ${AGENT} for a revision</div>
      <textarea id="pfb" rows="3" placeholder="e.g. Make post 2 shorter and start with a question about visas">${esc(keep["pfb:" + d.slug] || "")}</textarea>
      <div class="row" style="margin-top:10px">
        <button class="btn" data-xact="revise" ${running ? "disabled" : ""}>Send revision</button>
        ${d.stage === "approved"
          ? `<span class="done-note">✓ Post approved</span><button class="btn small ghost" data-xact="unapprove">Remove approval</button>`
          : `<button class="btn ok" data-xact="approve" ${running || dirty || d.problems.length ? "disabled" : ""}
               title="${d.problems.length ? "Fix the problems first" : dirty ? "Save your edits first" : ""}">Approve post</button>`}
      </div>
      <div class="notice" style="margin:14px 0 0">Nothing is posted from here. When you post, <b>turn on the AI-content label</b> on every platform.</div>
    </section>`}
    ${hist ? `<section class="card"><h2>History</h2><ul class="history">${hist}</ul></section>` : ""}`;
  const log = $("#joblog"); if (log) log.scrollTop = log.scrollHeight;
}

document.addEventListener("input", (e) => {
  if (e.target.id === "pfb" && route.slug) keep["pfb:" + route.slug] = e.target.value;
  const key = e.target.dataset?.pkey; if (!key || !postDetail) return;
  keep[draftKey(postDetail.slug, key)] = e.target.value;
  const n = countOf(key, e.target.value), lim = limitOf(key), c = $(`[data-cnt="${key}"]`);
  if (c) { updateCnt(c, n, lim); c.title = `${n} of ${lim} characters`; }
  const sb = $("#saveBtn"); if (sb) sb.disabled = false;
  const ab = $('[data-xact="approve"]'); if (ab) { ab.disabled = true; ab.title = "Save your edits first"; }
});

function clearDrafts(slug) { Object.keys(keep).filter((k) => k.startsWith(`post:${slug}:`)).forEach((k) => delete keep[k]); }

document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-xact]"); if (!b || b.disabled) return;
  const slug = route.slug, s = encodeURIComponent(slug || "");
  switch (b.dataset.xact) {
    case "new": $("#postForm").reset(); fillAgentPick($("#postForm")); return $("#postDlg").showModal();
    case "pick": {
      const name = b.dataset.name;
      if (!(await ask(`Use the ${name} draft?\n\nThe other drafts are deleted.`, { ok: "Use this draft" }))) return;
      return act(() => post(`/api/pick/${s}`, { agent: b.dataset.agent }), `${name} draft chosen`);
    }
    case "pick-none":
      if (!(await ask("Delete all these drafts?\n\nYou can then write the post again.", { ok: "Delete drafts", danger: true }))) return;
      return act(() => post(`/api/pick/${s}`, { discard: true }), "Drafts deleted");
    case "copy": {
      const ta = $(`[data-pkey="${b.dataset.key}"]`); if (!ta) return;
      await navigator.clipboard.writeText(ta.value); return copied(b);
    }
    case "save": {
      const blocks = {};
      postDetail.blockSpec.forEach((sp) => { const v = keep[draftKey(slug, sp.key)]; if (v !== undefined) blocks[sp.key] = v; });
      return act(async () => { await post(`/api/post/${s}/save`, { blocks }); clearDrafts(slug); detailSig = ""; }, "Saved");
    }
    case "discard": clearDrafts(slug); detailSig = ""; return refresh(true);
    case "revise": {
      const fb = (keep["pfb:" + slug] || "").trim();
      if (!fb) return toast("Describe what should change first.", true);
      if (Object.keys(keep).some((k) => k.startsWith(`post:${slug}:`)) && !(await ask(`You have unsaved edits.\n\n${AGENT} revises the saved version and your edits are discarded.`, { ok: "Discard edits and revise", danger: true }))) return;
      return act(async () => { await post(`/api/post/${s}/revise`, { feedback: fb }); delete keep["pfb:" + slug]; clearDrafts(slug); }, `${AGENT} started revising`);
    }
    case "redraft": return act(() => post(`/api/post/${s}/redraft`), `${AGENT} started writing the draft`);
    case "approve": return act(() => post(`/api/post/${s}/approve`), "Post approved");
    case "unapprove": return act(() => post(`/api/post/${s}/unapprove`), "Approval removed");
  }
});

$("#postForm").addEventListener("submit", async (e) => {
  if (e.submitter?.value !== "ok") return;
  e.preventDefault();
  const fd = withAgents(e.target);
  try {
    const r = await post("/api/posts/draft", fd);
    $("#postDlg").close(); toast(`${writers(fd)} started writing the post`); location.hash = "#/posts/" + r.slug;
  } catch (err) { toast(err.message, true); }
});



/* ------------------------------------------------------- ready to post */
let ready = [];
let pubInfo = { connected: false, test: false };       // Instagram + Facebook connection (publish.py)
let readyFilter = "all";
const PF_NAME = Object.fromEntries(PLATFORMS.map(([k, l]) => [k, l]));
const PF_HINT = {
  youtube: "Upload the video as a Short. Paste the title. Set “Altered or synthetic content” to Yes.",
  tiktok: "Upload the video, paste the caption, and turn on the “AI-generated content” label.",
  instagram: "Post as a Reel, paste the caption, and add the “AI info” label.",
  facebook: "Post the Reel or the text, and add the AI label where Facebook offers it.",
  x: "Post ONE of the options, then reply to it with the link reply.",
  linkedin: "Paste the post. Mention it was made with AI help if you add media.",
};
const pendingCount = () => ready.reduce((n, it) => n + Object.entries(it.platforms).filter(([k, p]) => pfOn(k) && !p.posted).length, 0);

/* publishing a Short to Instagram / Facebook */
const PUB_PF = ["instagram", "facebook"];
const PUB_BUSY = { preparing: "Preparing…", uploading: "Uploading the video…", processing: "Meta is processing the video…", publishing: "Publishing…" };
const canPublish = (it) => pubInfo.connected && it.kind === "short" && PUB_PF.some((k) => {
  const v = it.platforms[k];
  return v && pfOn(k) && !v.posted && !PUB_BUSY[v.publish?.status] && v.publish?.status !== "unknown";
});
function pubRow(id, pf, v) {
  const p = v.publish;
  if (!p) return "";
  const btn = (act, label) => pubInfo.connected ? `<button class="btn small" data-ract="${act}" data-id="${esc(id)}" data-pf="${pf}">${label}</button>` : "";
  const link = /^https:\/\//.test(p.link || "") ? `<a class="small" href="${esc(p.link)}" target="_blank" rel="noopener">See the post ↗</a>` : "";
  if (PUB_BUSY[p.status]) return `<div class="pub-row run" role="status"><span class="spin"></span><span>${PUB_BUSY[p.status]} <span class="muted">${esc(p.account)}</span></span></div>`;
  if (p.status === "published") return `<div class="pub-row ok"><span>Published by Client Studio on ${esc(p.account)}.</span>${link}</div>`;
  if (v.posted) return "";
  if (p.status === "unknown") return `<div class="pub-row stop"><span><b>Not certain whether it was posted.</b> ${esc(p.error)} Look at ${esc(p.account)}: if the post is there, click “Mark as posted”.</span>
    ${btn("pub-check", "Check again")}${btn("pub-not-there", "It is not there")}</div>`;
  return `<div class="pub-row stop"><span><b>Not posted.</b> ${esc(p.error)}</span>${p.retry ? btn("pub-retry", "Try again") : ""}</div>`;
}

/* green box on top of the page: what was published in the last 24 hours, until it is closed */
const PUB_SEEN = "cs-pub-seen";
const pubSeen = () => { try { return JSON.parse(localStorage.getItem(PUB_SEEN)) || []; } catch { return []; } };
function pubDone() {
  const seen = pubSeen(), since = Date.now() - 864e5;
  return ready.map((it) => {
    const pfs = it.kind !== "short" ? [] : PUB_PF.filter((k) => {
      const v = it.platforms[k];
      return v?.posted && v.publish?.status === "published" && new Date(v.posted.replace(" ", "T")) > since
        && !seen.includes(`${it.slug}|${k}|${v.posted}`);
    });
    if (!pfs.length) return "";
    const links = pfs.map((k) => [k, it.platforms[k].publish.link]).filter(([, l]) => /^https:\/\//.test(l || ""));
    return `<div class="auto-box ok pub-done" role="status">
      <span class="pub-done-tx"><b>✓ Published on ${pfs.map((k) => PF_NAME[k]).join(" and ")}.</b> ${esc(it.title)}${pubInfo.test ? " (test mode: nothing is really online)" : ""}</span>
      ${links.map(([k, l]) => `<a class="btn small" href="${esc(l)}" target="_blank" rel="noopener">See it on ${PF_NAME[k]} ↗</a>`).join("")}
      <button class="btn small ghost" data-ract="pub-close" data-id="${esc(`short:${it.slug}`)}">Close</button></div>`;
  }).join("");
}

let pub = null;                     // the open publish window: {confirmId, platforms, problems, title}
async function openPublish(it, btn) {
  const label = btn.textContent;
  btn.disabled = true; btn.textContent = "Checking the video…";
  try { pub = await post("/api/publish/prepare", { slug: it.slug }); }
  catch (e) { return toast(e.message, true); }
  finally { btn.disabled = false; btn.textContent = label; }
  $("#pubSub").textContent = pub.title;
  $("#pubBody").innerHTML = `${pubInfo.test ? `<div class="notice">Test mode: this goes to a pretend Meta on this computer, not to the internet.</div>` : ""}
    ${pub.problems.map((x) => `<p class="pub-bad">${esc(x)}</p>`).join("")}
    <div class="pub-grid"><video controls preload="metadata" src="/api/publish/preview/${esc(pub.confirmId)}.mp4"></video>
    <div>${Object.entries(pub.platforms).map(([k, p]) => `<fieldset class="pub-pf" data-pf="${k}">
      <label class="pub-pick"><input type="checkbox" name="pf" value="${k}" ${p.blocked ? "disabled" : "checked"}>${pfIcon(k)}<b>${esc(PF_NAME[k])}</b><span class="muted">${esc(p.account)}</span></label>
      ${p.blocked ? `<p class="muted">${esc(p.blocked)}</p>` : `<textarea rows="6" aria-label="${esc(PF_NAME[k])} caption">${esc(p.caption)}</textarea>
      <div class="pub-notes">${p.problems.map((x) => `<p class="pub-bad">${esc(x)}</p>`).join("")}${p.warnings.map((x) => `<p class="muted">Check: ${esc(x)}</p>`).join("")}</div>`}
    </fieldset>`).join("")}</div></div>
    <p class="pub-ai">AI-content label: <b>on</b> for every platform.</p>`;
  $("#pubErr").hidden = true;
  pubButton();
  $("#pubDlg").showModal();
  $("#pubCancel").focus();
}
const pubPicked = () => [...document.querySelectorAll("#pubBody input[name=pf]:checked")].map((x) => x.value);
function pubButton() {
  const names = pubPicked().map((k) => PF_NAME[k]);
  $("#pubOk").textContent = names.length ? `Publish to ${names.join(" and ")}` : "Choose a platform";
  $("#pubOk").disabled = !names.length || pub.problems.length > 0;
}
$("#pubBody").addEventListener("change", (e) => { if (e.target.name === "pf") pubButton(); });
$("#pubBody").addEventListener("input", (e) => {            // the server checks the new text again before publishing
  if (e.target.tagName === "TEXTAREA") { $(".pub-notes", e.target.closest(".pub-pf")).innerHTML = ""; $("#pubErr").hidden = true; }
});
$("#pubForm").addEventListener("submit", (e) => { if (e.submitter !== $("#pubCancel")) e.preventDefault(); });
$("#pubDlg").addEventListener("close", () => { $("#pubBody").innerHTML = ""; pub = null; });
$("#pubOk").addEventListener("click", async () => {
  const platforms = pubPicked(), captions = {};
  for (const k of platforms) captions[k] = $(`.pub-pf[data-pf="${k}"] textarea`, $("#pubBody")).value;
  $("#pubOk").disabled = true; $("#pubErr").hidden = true;
  try {
    await post("/api/publish/start", { confirmId: pub.confirmId, platforms, captions });
    $("#pubDlg").close();
    toast("Publishing started");
    await refresh(true);
  } catch (e) {
    $("#pubErr").textContent = e.message; $("#pubErr").hidden = false;
    if (pub) pubButton();
  }
});

function readyCard(it) {
  const pfs = Object.entries(it.platforms).filter(([k]) => pfOn(k) && (readyFilter === "all" || k === readyFilter));
  if (!pfs.length) return "";
  const id = `${it.kind}:${it.slug}`;
  return `<section class="card rcard ${it.done ? "done" : ""}">
    <div class="rhead"><div><span class="type">${esc(TYPES[it.type] || it.type)}</span>
        <h2>${esc(it.title)}</h2><a class="small" href="#/${esc(it.route)}">Open ${it.kind === "short" ? "Short" : "post"} →</a>
        ${canPublish(it) ? `<div class="row" style="margin-top:12px"><button class="btn primary" data-ract="publish" data-id="${esc(id)}">Publish to Instagram / Facebook…</button></div>` : ""}</div>
      ${it.video ? `<div class="rvid"><video controls preload="metadata" src="${esc(it.video)}"></video>
        <a class="btn small" href="${esc(it.video)}" download="${esc(it.slug)}.mp4">Download video</a></div>` : ""}</div>
    ${pfs.map(([pf, v]) => `<div class="rpf ${v.posted ? "posted" : ""} ${justMarked === `${id}|${pf}` ? "just" : ""}">
      <div class="rpf-h">${pfIcon(pf)}<b>${esc(PF_NAME[pf])}</b>
        <span class="hint">${esc(PF_HINT[pf])}</span>
        ${v.posted ? `<span class="done-note"><svg class="tick" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>Posted ${esc(v.posted)}</span><button class="btn small ghost" data-ract="unmark" data-id="${esc(id)}" data-pf="${pf}">Undo</button>`
                   : PUB_BUSY[v.publish?.status] ? "" : `<button class="btn small ok" data-ract="mark" data-id="${esc(id)}" data-pf="${pf}">Mark as posted</button>`}</div>
      ${pubRow(id, pf, v)}
      <div class="rtexts">${v.texts.map((t, i) => `<div class="rtext"><div class="rtext-h">${esc(t.label)}
          <button class="btn small" data-ract="copy" data-id="${esc(id)}" data-pf="${pf}" data-i="${i}">${copyLabel()}</button></div>
          <pre>${esc(t.text)}</pre></div>`).join("")}</div></div>`).join("")}
  </section>`;
}

let justMarked = "";
function renderReady() {
  const counts = Object.fromEntries(PLATFORMS.map(([k]) => [k, ready.filter((it) => it.platforms[k] && !it.platforms[k].posted).length]));
  const doneOn = (it) => Object.entries(it.platforms).every(([k, p]) => !pfOn(k) || p.posted);
  const open = ready.filter((it) => !doneOn(it)), done = ready.filter(doneOn);
  const tab = (k, l, n) => `<button class="tab ${readyFilter === k ? "on" : ""}" data-ract="filter" data-f="${k}">${l}<span>${n}</span></button>`;
  const openHtml = open.map(readyCard).join("");
  $("#main").innerHTML = `
    <div class="head"><div><div class="eyebrow">Ready to post</div><h1>Approved and waiting</h1>
      <div class="sub">${pubInfo.connected ? "Publish Shorts to Instagram and Facebook from here. For the other platforms, copy the text, post it, then mark it as posted." : "Posting is by hand for now. Copy the text, post it, then mark the platform as posted."}</div></div></div>
    ${pubDone()}
    <div class="notice"><b>Every post:</b> turn on the AI / synthetic-content label on the platform. Instagram max 5 hashtags. On X the link goes only in the reply.</div>
    <div class="card flush" style="margin-bottom:18px"><div class="tabs">${tab("all", "All platforms", pendingCount())}
      ${PLATFORMS.filter(([k]) => pfOn(k)).map(([k, l]) => tab(k, PF_SVG[k] + l, counts[k])).join("")}</div></div>
    ${openHtml || `<div class="empty small">${ready.length ? "Everything here is posted." : "Nothing approved yet. Approve a Short or a post and it shows up here."}</div>`}
    ${done.length ? `<details class="done-list"><summary>Posted everywhere (${done.length})</summary>${done.map(readyCard).join("")}</details>` : ""}`;
}

document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-ract]"); if (!b || b.disabled) return;
  const [kind, slug] = (b.dataset.id || ":").split(":");
  const it = ready.find((x) => x.kind === kind && x.slug === slug);
  switch (b.dataset.ract) {
    case "filter": readyFilter = b.dataset.f; pageSig = ""; return refresh(false);
    case "copy": {
      const t = it?.platforms[b.dataset.pf]?.texts[+b.dataset.i]; if (!t) return;
      await navigator.clipboard.writeText(t.text); return copied(b);
    }
    case "mark":
      if (!(await ask(`Mark “${it.title}” as posted on ${PF_NAME[b.dataset.pf]}?\n\nThis only records it here. Nothing is posted by the dashboard.`, { ok: "Mark as posted" }))) return;
      justMarked = `${b.dataset.id}|${b.dataset.pf}`;
      setTimeout(() => { justMarked = ""; }, 2500);
      return act(() => post("/api/ready/mark", { kind, slug, platform: b.dataset.pf, posted: true }), `Marked as posted on ${PF_NAME[b.dataset.pf]}`);
    case "publish": return openPublish(it, b);
    case "pub-close":
      localStorage.setItem(PUB_SEEN, JSON.stringify([...pubSeen(),
        ...PUB_PF.filter((k) => it.platforms[k]?.posted).map((k) => `${slug}|${k}|${it.platforms[k].posted}`)].slice(-100)));
      pageSig = ""; return refresh(false);
    case "pub-retry":
      if (!(await ask(`Try again: publish “${it.title}” on ${PF_NAME[b.dataset.pf]}?\n\nSame video, caption and account (${it.platforms[b.dataset.pf].publish.account}) as you confirmed before.`, { ok: "Publish" }))) return;
      return act(() => post("/api/publish/retry", { slug, platform: b.dataset.pf }), "Trying again");
    case "pub-check": return act(() => post("/api/publish/check", { slug, platform: b.dataset.pf }), "Asking Meta");
    case "pub-not-there":
      if (!(await ask(`Is “${it.title}” really not on ${PF_NAME[b.dataset.pf]}?\n\nLook at ${it.platforms[b.dataset.pf].publish.account} first. If the post is there and you publish again, it can appear twice.`, { ok: "It is not there", danger: true }))) return;
      return act(() => post("/api/publish/not-there", { slug, platform: b.dataset.pf }), "Noted. You can try again now.");
    case "unmark":
      return act(() => post("/api/ready/mark", { kind, slug, platform: b.dataset.pf, posted: false }), "Undone");
  }
});



/* ------------------------------------------------------------ settings */
let settings = null, settingsInfo = {};
const pfOn = (k) => !settings || settings.platforms[k]?.on !== false;
const BUILTIN_RULES = [
  "Facts only from the source pages, each with a source and date",
  "No earnings: OTE (USD 36k / 42k), commission, bonuses, the USD 1,000 advance, income promises",
  "No invented stats, quotes, testimonials or stories",
  "Prices only as “about / advertised / listed”",
  "X: max 280 characters (X counting), link only in the first reply",
  "Instagram: max 5 hashtags",
  "Turn on the AI / synthetic-content label on every platform",
];

async function loadSettings() {
  const r = await api("/api/settings");
  settings = r.settings; settingsInfo = r.info;
}

function renderSettings() {
  if (!settings) { $("#main").innerHTML = skeletonHtml(); return; }
  if (!agentsInfo) loadAgents();
  loadModels();
  const st = settings;
  $("#main").innerHTML = `
    <div class="head"><div><div class="eyebrow">Settings</div><h1>Client &amp; rules</h1>
      <div class="sub">Used in every AI prompt and in the automatic checks.</div></div></div>
    <form id="setForm" autocomplete="off">
    <section class="card"><h2><span class="n">1</span>Client</h2>
      <div class="grid2">
        <label>Name<input name="cname" value="${esc(st.client.name)}" required></label>
        <label>Brand<input name="cbrand" value="${esc(st.client.brand)}" required></label>
      </div>
      <label>About the client <span class="muted small">(the AI reads this before writing anything)</span>
        <textarea name="cabout" rows="3" required>${esc(st.client.about)}</textarea></label>
    </section>

    <section class="card"><h2><span class="n">2</span>Fact sources</h2>
      <p class="muted" style="margin-top:0">The AI starts from these pages when it suggests topics or writes without a link. Only dreamsalesjobs.com pages are allowed.</p>
      <div id="srcList">${st.sources.map((u) => srcRow(u)).join("")}</div>
      <button type="button" class="btn small" data-sact="add-src">+ Add page</button>
    </section>

    <section class="card"><h2><span class="n">3</span>Client rules</h2>
      <div class="subh" style="margin-top:0">Always on</div>
      <ul class="rules">${BUILTIN_RULES.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>
      <label>Extra blocked words <span class="muted small">(one per line · a post that uses one cannot be approved)</span>
        <textarea name="blocked" rows="4" placeholder="e.g. guaranteed&#10;dream job&#10;get rich">${esc(st.blockedWords.join("\n"))}</textarea></label>
    </section>

    <section class="card"><h2><span class="n">4</span>Platforms</h2>
      <p class="muted" style="margin-top:0">Turned-off platforms are hidden in the content plan and in Ready to post. Account: a handle or link only, <b>never a password or key</b>.</p>
      <div class="pf-rows">${PLATFORMS.map(([k, l, ab]) => `<div class="pf-row">
        <label class="switch"><input type="checkbox" name="on-${k}" ${st.platforms[k].on ? "checked" : ""}><span></span></label>
        ${pfIcon(k)}<b>${esc(l)}</b>
        <input name="acc-${k}" value="${esc(st.platforms[k].account)}" placeholder="@handle or profile link"></div>`).join("")}</div>
    </section>

    <section class="card" id="agentCard"><h2><span class="n">5</span>AI agent</h2>
      <p class="muted" style="margin-top:0">Which AI writes scripts, posts and topic ideas. It uses the account you are already signed in with on this computer
        (no keys are stored here). Every agent works in a separate folder; the dashboard keeps only the files it asked for, after checking them.</p>
      <div id="agentList">${agentRows()}</div>
      <div id="modelBox">${modelRow()}</div>
      <div id="agentJob"></div>
    </section>

    <section class="card"><h2>System</h2>
      <div class="sys">
        <div><span>Dashboard</span><b>${esc(settingsInfo.address)}</b> <span class="lock-tag">${phoneInfo?.running ? "this computer + home Wi-Fi" : "local only"}</span></div>
        <div><span>Voice for Shorts</span><b>${esc(settingsInfo.voice)}</b></div>
        <div><span>Video engine</span><code>${esc(settingsInfo.engine)}</code></div>
        <div><span>Data folder</span><code>${esc(settingsInfo.data)}</code></div>
      </div>
    </section>

    <div class="savebar"><span class="muted small" id="setState">No changes</span>
      <button type="button" class="btn ghost" data-sact="discard">Discard</button>
      <button type="submit" class="btn primary">Save settings</button></div>
    </form>
    ${metaCard()}
    ${phoneCard()}`;
  loadMeta();
  loadPhone();
}

// Connection to Instagram and Facebook (the server refuses /api/meta from a phone). Works at once, not with "Save settings".
let metaInfo = null, metaEdit = false;
function drawMeta() { const box = $("#metaCard"); if (box) box.outerHTML = metaCard(); }
async function loadMeta() {
  try { metaInfo = await api("/api/meta"); } catch (e) { metaInfo = { blocked: true }; }
  drawMeta();
  if (location.hash === "#/settings/publishing") {      // back from the Facebook login
    $("#metaCard")?.scrollIntoView({ block: "center" });
    history.replaceState(null, "", "#/settings");
  }
}
function metaCard() {
  const m = metaInfo, wrap = (html) => `<section class="card" id="metaCard"><h2>Publishing <span class="muted small">(Instagram + Facebook)</span></h2>${html}</section>`;
  if (!m) return wrap(`<p class="muted">Loading…</p>`);
  if (m.blocked) return wrap(`<p class="muted" style="margin-top:0">The connection is managed on the computer.</p>`);
  const note = m.note ? `<p class="meta-note ${m.note.ok ? "ok" : "bad"}" role="status">${esc(m.note.text)}</p>` : "";
  if (m.connected) return wrap(`${note}
    ${m.problem ? `<p class="bad-note">Needs reconnecting: ${esc(m.problem)}</p>` : ""}
    <div class="sys">
      <div><span>Facebook Page</span><b>${esc(m.page)}</b></div>
      <div><span>Instagram</span><b>${esc(m.instagram)}</b></div>
      ${m.since ? `<div><span>Connected since</span>${esc(m.since)}</div>` : ""}
    </div>
    <p class="muted small">Nothing is posted by itself. Every Short needs your confirmation in Ready to post.</p>
    <div class="row">${m.problem && m.app ? `<button type="button" class="btn primary" data-meta="connect">Reconnect</button>` : ""}
      <button type="button" class="btn" data-meta="test">Test connection</button>
      <button type="button" class="btn ghost danger" data-meta="disconnect">Disconnect</button></div>`);
  if (m.choose.length) return wrap(`${note}
    <div class="meta-pages">${m.choose.map((p) => `<button type="button" class="btn" data-meta="choose" data-id="${esc(p.id)}"><b>${esc(p.name)}</b> · ${esc(p.instagram)}</button>`).join("")}</div>`);
  if (m.app && !metaEdit) return wrap(`${note}
    <p class="muted" style="margin-top:0">Click Connect, log in on facebook.com and allow the access. Your password is typed only there; the dashboard never sees it.</p>
    <div class="sys"><div><span>Meta app</span><b>${esc(m.app.name || "App")}</b> <code>${esc(m.app.id)}</code></div></div>
    <div class="row" style="margin-top:12px"><button type="button" class="btn primary" data-meta="connect">Connect</button>
      <button type="button" class="btn ghost" data-meta="edit">Change app details</button>
      <button type="button" class="btn ghost danger" data-meta="forget">Remove app details</button></div>`);
  return wrap(`${note}
    <p class="muted" style="margin-top:0">Not connected. Copy these three from your app on developers.facebook.com.
      The App Secret is encrypted on this computer and never shown again.</p>
    <form id="metaForm" autocomplete="off">
      <div class="grid2">
        <label>App ID<input name="appId" inputmode="numeric" value="${esc(m.app?.id || "")}" required></label>
        <label>Configuration ID<input name="configId" inputmode="numeric" value="${esc(m.app?.configId || "")}" required></label>
      </div>
      <label>App Secret<input name="appSecret" type="password" autocomplete="new-password" spellcheck="false" required></label>
      <div class="row"><button type="submit" class="btn primary">Save app details</button>
        ${metaEdit ? `<button type="button" class="btn ghost" data-meta="cancel-edit">Cancel</button>` : ""}</div>
    </form>`);
}
document.addEventListener("submit", async (e) => {
  if (e.target.id !== "metaForm") return;
  e.preventDefault();
  const f = e.target, btn = f.querySelector("[type=submit]");
  btn.disabled = true;
  try {
    metaInfo = await post("/api/meta/app", { appId: f.appId.value, configId: f.configId.value, appSecret: f.appSecret.value });
    metaEdit = false; drawMeta(); toast("App details saved");
  } catch (err) { btn.disabled = false; toast(err.message, true); }
});
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-meta]"); if (!b) return;
  const what = b.dataset.meta;
  if (what === "edit" || what === "cancel-edit") { metaEdit = what === "edit"; drawMeta(); return; }
  if (what === "disconnect" && !(await ask("Disconnect Instagram and Facebook?\n\nThe saved access is deleted from this computer and taken back at Meta. Posts that are already online stay online.", { ok: "Disconnect", danger: true }))) return;
  if (what === "forget" && !(await ask("Remove the app details?\n\nYou will need the App Secret again to connect.", { ok: "Remove", danger: true }))) return;
  if (what === "connect" && renderSettings.dirty && !(await ask("Leave without saving?\n\nThe other settings on this page have changes that are not saved yet.", { ok: "Leave", danger: true }))) return;
  b.disabled = true;
  try {
    if (what === "connect") { const r = await post("/api/meta/connect"); location.href = r.url; return; }
    metaInfo = await post(`/api/meta/${what === "forget" ? "disconnect" : what}`, { pageId: b.dataset.id, forgetApp: what === "forget" });
    drawMeta();
  } catch (err) { b.disabled = false; toast(err.message, true); }
});

// Phone access over the home Wi-Fi: switched on/off and the code shown only on the computer (the server refuses
// /api/phone from a phone). Changes apply at once, not with "Save settings".
let phoneInfo = null;
async function loadPhone() {
  try { phoneInfo = await api("/api/phone"); } catch (e) { phoneInfo = { blocked: true }; }
  const box = $("#phoneCard"); if (box) box.outerHTML = phoneCard();
  sideNet();
}
function sideNet() {
  const n = $("#sideNet"); if (!n || !phoneInfo) return;
  n.textContent = phoneInfo.blocked ? "Opened on a phone (home Wi-Fi)" : phoneInfo.running ? "This computer + home Wi-Fi (code)" : "Local only · 127.0.0.1";
}
api("/api/phone").then((p) => { phoneInfo = p; sideNet(); }).catch(() => { phoneInfo = { blocked: true }; sideNet(); });
function phoneCard() {
  const p = phoneInfo;
  const head = `<h2>Phone access <span class="muted small">(home Wi-Fi)</span></h2>`;
  if (!p) return `<section class="card" id="phoneCard">${head}<p class="muted">Loading…</p></section>`;
  if (p.blocked) return `<section class="card" id="phoneCard">${head}<p class="muted" style="margin-top:0">You are on your phone.
    Phone access and its code are managed on the computer.</p></section>`;
  const code = p.code.replace(/(\d{4})(\d{4})/, "$1 $2");
  return `<section class="card" id="phoneCard">${head}
    <p class="muted" style="margin-top:0">Open this dashboard on a phone that is on the <b>same Wi-Fi</b> as this computer.
      It stays closed to the internet, and the phone must type the access code once.</p>
    <label class="phone-sw"><span class="switch"><input type="checkbox" data-phone="toggle" ${p.enabled ? "checked" : ""}><span></span></span>
      <b>${p.enabled ? "On" : "Off"}</b></label>
    ${p.enabled && p.running ? `<div class="phone-box">
        <div><span class="muted small">1. On the phone, open</span><div class="phone-url"><code>${esc(p.url)}</code>
          <button type="button" class="btn small" data-phone="copy" data-copy="${esc(p.url)}">Copy</button></div></div>
        <div><span class="muted small">2. Type the access code</span><div class="phone-code">${esc(code)}</div></div>
        <div class="muted small">${p.phones} phone${p.phones === 1 ? "" : "s"} signed in.
          <button type="button" class="btn small ghost danger" data-phone="new-code">New code (signs every phone out)</button></div>
        <div class="muted small">If the phone cannot open it: Windows may ask once whether Python may use the network —
          allow <b>Private networks</b> only, and make sure this computer's Wi-Fi is set to <b>Private</b> (not Public).</div>
      </div>` : ""}
    ${p.enabled && !p.running ? `<p class="bad-note">Could not start: ${esc(p.error || "unknown problem")}</p>` : ""}
  </section>`;
}
document.addEventListener("change", async (e) => {
  if (e.target.dataset?.phone !== "toggle") return;
  const on = e.target.checked;
  if (on && !(await ask("Open the dashboard on your home Wi-Fi?\n\nPhones on the same Wi-Fi can open it after typing the access code. It stays closed to the internet. You can switch it off here at any time.", { ok: "Switch on" }))) {
    e.target.checked = false; return;
  }
  try { phoneInfo = await post("/api/phone", { enabled: on }); } catch (err) { toast(err.message, true); }
  const box = $("#phoneCard"); if (box) box.outerHTML = phoneCard();
  sideNet();
});
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-phone]"); if (!b || b.dataset.phone === "toggle") return;
  if (b.dataset.phone === "copy") { navigator.clipboard?.writeText(b.dataset.copy).then(() => toast("Address copied")); return; }
  if (b.dataset.phone === "new-code") {
    if (!(await ask("Make a new access code?\n\nEvery phone that is signed in now must type the new code.", { ok: "New code", danger: true }))) return;
    try { phoneInfo = await post("/api/phone/new-code"); toast("New code made"); } catch (err) { toast(err.message, true); }
    const box = $("#phoneCard"); if (box) box.outerHTML = phoneCard();
  }
});
const srcRow = (u = "") => `<div class="src-row"><input name="src" type="url" value="${esc(u)}" placeholder="https://dreamsalesjobs.com/…">
  <button type="button" class="btn small ghost danger" data-sact="del-src" title="Remove">✕</button></div>`;

function settingsDirty(on = true) {
  const s = $("#setState"); if (s) { s.textContent = on ? "Unsaved changes" : "No changes"; s.classList.toggle("dirty", on); }
  renderSettings.dirty = on;
}
document.addEventListener("input", (e) => { if (e.target.closest("#setForm")) settingsDirty(); });
document.addEventListener("change", (e) => { if (e.target.closest("#setForm")) settingsDirty(); });

document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-sact]"); if (!b) return;
  if (b.dataset.sact === "add-src") { $("#srcList").insertAdjacentHTML("beforeend", srcRow()); settingsDirty(); }
  if (b.dataset.sact === "del-src") { b.closest(".src-row").remove(); settingsDirty(); }
  if (b.dataset.sact === "discard") { renderSettings.dirty = false; renderSettings(); }
  if (b.dataset.sact === "agent-recheck") { loadAgents(true); loadModels(true); }
  if (b.dataset.sact === "agent-test") testAgent(b.dataset.agent, b);
});

// ---- AI agent choice (Settings)
let agentsInfo = null, modelsInfo = null;
// Model of the chosen agent: Antigravity lists what the signed-in account may use (`agy models`), Claude Code has fixed
// aliases, Codex has no list (uses its own default). The list follows the agent picked above, before saving.
const modelsCache = {};
const AGENT_NAME = { antigravity: "Antigravity", claude: "Claude", codex: "Codex" };
const pickedAgent = () => $("#setForm input[name=agent]:checked")?.value || settings.agent || agentsInfo?.use || "antigravity";
function modelRow() {
  const aid = pickedAgent(), info = modelsInfo && modelsInfo.agent === aid ? modelsInfo : null;
  const name = AGENT_NAME[aid] || aid;
  if (!info) return `<div class="model-row"><b>${esc(name)} model</b> <span class="muted small">Loading the models…</span></div>`;
  if (!info.choice) return `<div class="model-row"><b>${esc(name)} model</b> <span class="muted small">${esc(name)} uses its own default model.</span></div>`;
  const cur = (settings.agentModels || {})[aid] || "";
  const groups = {};
  for (const m of info.models) {
    const g = aid === "antigravity" ? "Gemini" : name;
    (groups[g] ||= []).push(m);
  }
  const known = info.models.some((m) => m.id === cur);
  const note = aid === "antigravity"
    ? `${info.models.length ? `${info.models.length} models available on your account.` : "Could not read the model list (is Antigravity signed in?)."}
       Uses the Gemini weekly quota (see <code>agy usage</code>).`
    : aid === "claude" ? "Each name is the latest model of that family on your Claude plan." : "";
  return `<label class="model-row"><b>${esc(name)} model</b>
      <select name="agentModel" data-agent="${esc(aid)}">
        <option value="" ${cur ? "" : "selected"}>Default (${esc(name)} chooses)</option>
        ${cur && !known ? `<option value="${esc(cur)}" selected>${esc(cur)} (not listed now)</option>` : ""}
        ${Object.entries(groups).map(([g, ms]) => `<optgroup label="${esc(g)}">${ms.map((m) =>
          `<option value="${esc(m.id)}" ${m.id === cur ? "selected" : ""}>${esc(m.name)}</option>`).join("")}</optgroup>`).join("")}
      </select>
      <span class="muted small">Used for every script, revision, post and topic idea ${esc(name)} writes. ${note}</span></label>`;
}
async function loadModels(fresh = false) {
  const aid = pickedAgent();
  if (fresh || !modelsCache[aid]) {
    try { modelsCache[aid] = await api(`/api/agents/models?agent=${encodeURIComponent(aid)}` + (fresh ? "&fresh=1" : "")); }
    catch (e) { modelsCache[aid] = { agent: aid, choice: false, models: [] }; }
  }
  if (aid !== pickedAgent()) return;          // the person picked another agent meanwhile
  modelsInfo = modelsCache[aid];
  const box = $("#modelBox");
  if (box && route.page === "settings") {
    const sel = box.querySelector("select"), keep = sel && sel.dataset.agent === aid && renderSettings.dirty ? sel.value : null;
    box.innerHTML = modelRow();
    if (keep !== null) { const s = box.querySelector("select"); if (s) s.value = keep; }
  }
}
document.addEventListener("change", (e) => { if (e.target.matches?.("#setForm input[name=agent]")) loadModels(); });
const AGENT_NOTE = {
  claude: "Claude Code CLI · paid Claude plan or API account",
  codex: "OpenAI Codex CLI · ChatGPT plan or OpenAI API account",
  antigravity: "Google Antigravity CLI (agy) · Google account (free or Pro plan), weekly quota",
};
function agentRows() {
  if (!agentsInfo) return `<div class="skel"><div class="sk" style="height:46px"></div><div class="sk" style="height:46px"></div></div>`;
  const use = settings.agent || agentsInfo.use;
  const last = agentsInfo.lastTest;
  return `<div class="agent-rows">${agentsInfo.agents.map((a) => `<label class="agent-row ${a.installed ? "" : "missing"}">
      <input type="radio" name="agent" value="${esc(a.id)}" ${a.id === use ? "checked" : ""} ${a.installed || a.id === use ? "" : "disabled"}>
      <span class="agent-main"><b>${esc(a.name)}</b> <span class="muted small">by ${esc(a.maker)}</span>
        <span class="muted small agent-note">${esc(AGENT_NOTE[a.id] || "")}</span></span>
      <span class="agent-state">${a.installed
        ? `<span class="badge ok">Installed</span> <span class="muted small">${esc(a.version || "")}</span>`
        : `<span class="badge">Not installed</span> <a class="small" href="${esc(a.install)}" target="_blank" rel="noopener">How to install</a>`}
        ${last && last.agent === a.id ? `<span class="muted small">· tested ${esc(last.at)} ✓</span>` : ""}</span>
      ${a.installed ? `<button type="button" class="btn small" data-sact="agent-test" data-agent="${esc(a.id)}">Test</button>` : "<span></span>"}
    </label>`).join("")}</div>
    <p class="muted small" style="margin:8px 0 0">Changing the agent takes effect after <b>Save settings</b>.
      <button type="button" class="btn small ghost" data-sact="agent-recheck">Check again</button></p>`;
}
async function loadAgents(fresh = false) {
  try { agentsInfo = await api("/api/agents" + (fresh ? "?fresh=1" : "")); } catch (e) { toast(e.message, true); return; }
  const box = $("#agentList");
  if (box && route.page === "settings") {
    const picked = $("#setForm input[name=agent]:checked")?.value;
    box.innerHTML = agentRows();
    if (picked && renderSettings.dirty) { const r = box.querySelector(`input[value="${picked}"]`); if (r) r.checked = true; }
  }
  if (agentsInfo.job && agentsInfo.job.running) pollAgentTest();
}
async function testAgent(id, btn) {
  btn.disabled = true;
  try { await post("/api/agents/test", { agent: id }); } catch (e) { toast(e.message, true); btn.disabled = false; return; }
  pollAgentTest();
}
async function pollAgentTest() {
  clearTimeout(pollAgentTest.t);
  let r; try { r = await api("/api/agents"); } catch { return; }
  const box = $("#agentJob"); if (!box || route.page !== "settings") return;
  box.innerHTML = jobBox(r.job);
  if (r.job && r.job.running) { pollAgentTest.t = setTimeout(pollAgentTest, 1200); return; }
  agentsInfo = r;
  const picked = $("#setForm input[name=agent]:checked")?.value;
  $("#agentList").innerHTML = agentRows();
  if (picked) { const x = $("#agentList").querySelector(`input[value="${picked}"]`); if (x) x.checked = true; }
  if (r.job) toast(r.job.ok ? "The agent works ✓" : "The test failed. See the log below.", !r.job.ok);
}

document.addEventListener("submit", async (e) => {
  if (e.target.id !== "setForm") return;
  e.preventDefault();
  const f = e.target;
  const body = {
    client: { name: f.cname.value, brand: f.cbrand.value, about: f.cabout.value },
    sources: [...f.querySelectorAll("input[name=src]")].map((i) => i.value.trim()).filter(Boolean),
    blockedWords: f.blocked.value.split("\n").map((w) => w.trim()).filter(Boolean),
    platforms: Object.fromEntries(PLATFORMS.map(([k]) => [k, { on: f[`on-${k}`].checked, account: f[`acc-${k}`].value }])),
  };
  const chosen = f.querySelector("input[name=agent]:checked");
  if (chosen) body.agent = chosen.value;
  if (f.agentModel) body.agentModels = { [f.agentModel.dataset.agent]: f.agentModel.value };
  try {
    const r = await post("/api/settings", body);
    settings = r.settings; renderSettings.dirty = false; renderSettings(); toast("Settings saved");
    listHtml = ""; refresh(true);
  } catch (err) { toast(err.message, true); }
});


go();


// ---------------------------------------------------------------- Setup & help ----
let setupData = null, updateInfo = null;
const LEVEL_ICON = { ok: "✓", warn: "!", bad: "✕" };
async function loadSetup() {
  if (!setupData) $("#main").innerHTML = skeletonHtml();
  try { setupData = await api("/api/setup"); } catch (e) { toast(e.message, true); return; }
  markSetupCount();
  if (route.page === "setup") renderSetup();
}
function markSetupCount() {
  const bad = (setupData?.checks || []).filter((c) => c.level === "bad").length;
  const el = $("#setupCount"); if (el) { el.textContent = bad ? String(bad) : ""; el.title = bad ? `${bad} thing(s) to fix` : ""; }
}
function renderSetup() {
  const d = setupData, u = updateInfo || d.update;
  const bad = d.checks.filter((c) => c.level === "bad").length, warn = d.checks.filter((c) => c.level === "warn").length;
  $("#main").innerHTML = `
    <div class="head"><div><div class="eyebrow">Setup &amp; help</div><h1>${bad ? "Some things need fixing" : "Everything is ready"}</h1>
      <div class="sub">${esc(d.system.os)} · code in <code>${esc(d.system.studio)}</code> · your content in <code>${esc(d.system.work)}</code></div></div>
      <div class="row"><button class="btn" data-uact="recheck">Check again</button></div></div>

    <section class="card"><h2><span class="n">1</span>Ready to work?</h2>
      <p class="muted" style="margin-top:0">${bad ? `${bad} item(s) must be fixed before everything works.` : warn ? "All required parts work. The notes below are optional." : "All parts are installed and working."}</p>
      <div class="schecks">${d.checks.map((c) => `<div class="scheck ${c.level}">
        <span class="check-ico" aria-hidden="true">${LEVEL_ICON[c.level]}</span>
        <div><b>${esc(c.label)}</b> <span class="muted small">${esc(c.value || "")}</span>
          ${c.fix ? `<div class="check-fix small">${esc(c.fix)}</div>` : ""}</div></div>`).join("")}</div>
    </section>

    <section class="card"><h2><span class="n">2</span>Updates</h2>
      ${!u.git ? `<p class="muted" style="margin-top:0">${esc(u.note)}</p>` : `
      <div class="sys">
        <div><span>Installed version</span><b>${esc(u.commit)}</b> <span class="muted small">${esc(u.date || "")}</span></div>
        <div><span>Last checked</span><b>${esc(u.checked || "not yet")}</b></div>
      </div>
      ${u.error ? `<p class="check-fix">${esc(u.error)}</p>` : ""}
      ${u.behind ? `<div class="update-box"><b>${u.behind} update(s) available</b>
          <ul class="small">${(u.changes || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
          <p class="muted small">Updating changes only the program. Your plan, posts, scripts, photos and videos are in a separate folder and are not touched.</p>
          ${u.dirty ? `<p class="check-fix small">The code folder was changed by hand, so updating is blocked. Ask your developer.</p>` : ""}
          <button class="btn primary" data-uact="install" ${u.dirty ? "disabled" : ""}>Install update</button></div>`
        : u.behind === 0 && u.checked ? `<p class="muted">You have the latest version.</p>` : ""}
      <button class="btn" data-uact="check">Check for updates</button>`}
    </section>

    <section class="card"><h2><span class="n">3</span>Something not working?</h2>
      <p class="muted" style="margin-top:0">Save a diagnostics file and send it to your developer. It contains the checks above,
        program versions and the last 5 job logs (these can include topic titles and script text).
        It does <b>not</b> contain photos, videos, account handles, passwords or keys. Your home folder name is replaced by “~”.</p>
      <a class="btn" href="/api/diagnostics.zip" download>Save diagnostics file</a>
    </section>`;
}
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-uact]"); if (!b) return;
  const a = b.dataset.uact;
  if (a === "recheck") { b.disabled = true; setupData = null; updateInfo = null; await loadSetup(); toast("Checked again"); }
  if (a === "check") {
    b.disabled = true; b.textContent = "Checking…";
    try { updateInfo = await api("/api/update"); } catch (err) { toast(err.message, true); }
    renderSetup();
  }
  if (a === "install") {
    if (!(await ask("Install the update now?\n\nOnly the program changes. Your content is not touched.", { ok: "Install update" }))) return;
    b.disabled = true; b.textContent = "Installing…";
    try {
      const r = await post("/api/update", {});
      const extra = r.packagesChanged || r.pythonChanged ? "\n\nThis update also needs new packages: run the installer again before restarting." : "";
      await notice(`Update installed (version ${r.commit}).\n\nClose the Client Studio window and start it again to use the new version.${extra}`);
      updateInfo = null; setupData = null; loadSetup();
    } catch (err) { toast(err.message, true); b.disabled = false; b.textContent = "Install update"; }
  }
});
// show the red count in the menu even before Setup is opened
setTimeout(() => { if (!setupData) api("/api/setup").then((d) => { setupData = d; markSetupCount(); }).catch(() => {}); }, 1500);


/* ------------------------------------------------- compare (multi-agent) */
let agentList = null;   // /api/agents, for the "Written by" choice in the new Short / new post dialogs
async function fillAgentPick(form) {
  const box = form.querySelector("[data-pick]"); if (!box) return;
  box.innerHTML = `<span class="muted small">Looking for AI agents…</span>`;
  try { agentList = await api("/api/agents"); } catch { box.innerHTML = ""; return; }
  const ready = agentList.agents.filter((a) => a.installed);
  if (ready.length < 2) { box.innerHTML = ""; return; }
  box.innerHTML = `<div class="pick-h">Written by</div>
    <div class="pick-list">${ready.map((a) => `<label class="pick-one"><input type="checkbox" name="agents" value="${esc(a.id)}" ${a.id === agentList.use ? "checked" : ""}>
      <span>${esc(a.name)}</span></label>`).join("")}</div>
    <div class="muted small">Tick two or more to compare: each writes its own draft at the same time and you choose one. Each uses its own quota.</div>`;
}
function withAgents(form) {
  const fd = Object.fromEntries(new FormData(form));
  delete fd.agents;
  const ids = [...form.querySelectorAll("input[name=agents]:checked")].map((x) => x.value);
  if (ids.length) fd.agents = ids;
  return fd;
}
function writers(fd) {
  if (!fd.agents?.length || !agentList) return AGENT;
  return fd.agents.map((id) => agentList.agents.find((a) => a.id === id)?.name || id).join(" & ");
}

function compareShell(d, eyebrow, attr, cols, note) {
  return `
    <div class="head"><div><div class="eyebrow">${esc(eyebrow)}</div><h1>${esc(d.title)}</h1><div class="slug">${esc(d.slug)}</div></div>
      <span class="badge choose">Choose a draft</span></div>
    ${jobBox(d.job)}
    <section class="card"><h2>Compare the drafts</h2>
      <p class="muted">${note}</p>
      <div class="compare" style="--cols:${cols.length}">${cols.join("")}</div>
      <div class="row" style="margin-top:14px"><button class="btn ghost" data-${attr}="pick-none">Discard all drafts</button>
        <span class="muted small">Written ${esc(d.compare.at || "")}.</span></div>
    </section>`;
}
function useBtn(a, attr) {
  return `<button class="btn primary small" data-${attr}="pick" data-agent="${esc(a.id)}" data-name="${esc(a.name)}">Use this draft</button>`;
}
function noDraft(a) {
  return `<div class="cmp-col"><div class="cmp-h"><b>${esc(a.name)}</b><span class="chip bad">no draft</span></div>
    <p class="muted">${esc(a.summary || "This agent did not finish a usable draft. See the log above.")}</p></div>`;
}

function renderCompare(d) {
  const cols = d.compare.agents.map((a) => {
    const b = a.data[`briefs/${d.slug}.json`];
    if (!b) return noDraft(a);
    const scenes = (b.scenes || []).map((sc) => `<li>${esc(sc.voiceover)}</li>`).join("");
    return `<div class="cmp-col"><div class="cmp-h"><b>${esc(a.name)}</b>${useBtn(a, "act")}</div>
      <div class="meta"><span class="chip">${(b.scenes || []).length} scenes</span><span class="chip">${words(b)} words · ~${Math.round(words(b) / 2.6)} s</span><span class="chip">${(b.facts || []).length} facts</span></div>
      <div class="cmp-title">${esc(b.title || "")}</div>
      <ol class="cmp-scenes">${scenes}</ol>
      <div class="muted small">${esc(b.sourceLine || "")}</div>
      ${a.summary ? `<div class="cmp-said">${esc(a.summary)}</div>` : ""}</div>`;
  });
  $("#main").innerHTML = compareShell(d, "Video", "act", cols,
    "Each agent wrote its own script from the same sources. Pick the one to continue with; you can still ask for a revision and approve it as usual.");
}

function renderPostCompare(d) {
  const rel = `data/posts/${d.slug}.content.json`;
  const cols = d.compare.agents.map((a) => {
    const c = a.data[rel];
    if (!c) return noDraft(a);
    const checks = a.problems.length
      ? `<div class="checks-box bad"><b>${a.problems.length} problem${a.problems.length > 1 ? "s" : ""}</b><ul>${a.problems.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>`
      : `<div class="checks-box good"><b>✓ All client-rule checks passed</b></div>`;
    const blocks = d.blockSpec.map((sp) => {
      const t = (c.blocks || []).find((x) => x.key === sp.key)?.text || "";
      const n = countOf(sp.key, t), lim = limitOf(sp.key);
      return `<div class="cmp-block"><div class="cmp-bh"><b>${esc(sp.label)}</b><span class="muted small">${n} / ${lim}</span></div><div class="cmp-text">${esc(t)}</div></div>`;
    }).join("");
    return `<div class="cmp-col"><div class="cmp-h"><b>${esc(a.name)}</b>${useBtn(a, "xact")}</div>${checks}${blocks}
      ${a.summary ? `<div class="cmp-said">${esc(a.summary)}</div>` : ""}</div>`;
  });
  $("#main").innerHTML = compareShell(d, TYPES[d.type] || "Post", "xact", cols,
    "Each agent wrote its own version from the same sources. Pick the one to continue with; you can still edit, revise and approve it as usual.");
}

// Phones: tables are shown as stacked cards; each cell gets its column name as a small label (CSS: td::before).
function labelTables(root = document) {
  for (const t of root.querySelectorAll("#main table:not([data-lb])")) {
    const heads = [...t.querySelectorAll("thead th")].map((th) => th.textContent.trim());
    if (!heads.length) continue;
    t.dataset.lb = "1";
    for (const tr of t.querySelectorAll("tbody tr")) [...tr.children].forEach((td, i) => { if (heads[i] && !td.hasAttribute("colspan")) td.dataset.label = heads[i]; });
  }
}
new MutationObserver(() => labelTables()).observe(document.getElementById("main"), { childList: true, subtree: true });
labelTables();
