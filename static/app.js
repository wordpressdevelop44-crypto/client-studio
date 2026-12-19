"use strict";
/* guides.js (the "How to install" pages) is loaded first and uses the helpers below */
const $ = (s, el = document) => el.querySelector(s);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const STAGES = ["script", "photos", "render", "review", "ready"];
/* One page per step of a Short: [route key, name, what it is for] */
const STEPS = [["script", "Script", "What the video says and shows, and the facts behind it."],
               ["photos", "Background photos", "The pictures behind each scene."],
               ["render", "Render", "Voice, video and quality check."],
               ["review", "Review", "Watch the video once before it goes out."],
               ["captions", "Captions", "The text for every platform, and posts made from this Short."]];
const stepOf = (stage) => (stage === "ready" ? "review" : STEPS.some(([k]) => k === stage) ? stage : "script");
const TYPES = { short: "Short", x: "X post", text: "Text post", carousel: "Carousel" };
const PLATFORMS = [["youtube", "YouTube", "YT"], ["tiktok", "TikTok", "TT"], ["instagram", "Instagram", "IG"],
                   ["facebook", "Facebook", "FB"], ["x", "X", "X"], ["linkedin", "LinkedIn", "in"]];
const DEFAULT_PLATFORMS = { short: ["youtube", "tiktok", "instagram", "facebook"], x: ["x"], text: ["linkedin", "facebook"] };
/* platform logos (simple inline SVG, brand colours); the Instagram gradient is in index.html: once per page, never hidden */
const PF_SVG = {
  youtube: `<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="1" y="4.5" width="22" height="15" rx="4.5" fill="#FF0000"/><path d="M9.75 8.4v7.2l6.2-3.6z" fill="#fff"/></svg>`,
  tiktok: `<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="#111" d="M12.525.02c1.31-.02 2.61-.01 3.91-.02.08 1.53.63 3.09 1.75 4.17 1.12 1.11 2.7 1.62 4.24 1.79v4.03c-1.44-.05-2.89-.35-4.2-.97-.57-.26-1.1-.59-1.62-.93-.01 2.92.01 5.84-.02 8.75-.08 1.4-.54 2.79-1.35 3.94-1.31 1.92-3.58 3.17-5.91 3.21-1.43.08-2.86-.31-4.08-1.03-2.02-1.19-3.44-3.37-3.65-5.71-.02-.5-.03-1-.01-1.49.18-1.9 1.12-3.72 2.58-4.96 1.66-1.44 3.98-2.13 6.15-1.72.02 1.48-.04 2.96-.04 4.44-.99-.32-2.15-.23-3.02.37-.63.41-1.11 1.04-1.36 1.75-.21.51-.15 1.07-.14 1.61.24 1.64 1.82 3.02 3.5 2.87 1.12-.01 2.19-.66 2.77-1.61.19-.33.4-.67.41-1.06.1-1.79.06-3.57.07-5.36.01-4.03-.01-8.05.02-12.07z"/></svg>`,
  instagram: `<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="2" y="2" width="20" height="20" rx="6" fill="url(#igGrad)"/><circle cx="12" cy="12" r="4.3" fill="none" stroke="#fff" stroke-width="2"/><circle cx="17.4" cy="6.6" r="1.3" fill="#fff"/></svg>`,
  facebook: `<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="11" fill="#1877F2"/><path fill="#fff" transform="translate(3 4.5) scale(.75)" d="M15.12 5.32H17V2.14A26.11 26.11 0 0 0 14.26 2c-2.72 0-4.58 1.66-4.58 4.7v2.62H6.61v3.56h3.07V22h3.68v-9.12h3.06l.46-3.56h-3.52V7.05c0-1.03.28-1.73 1.76-1.73z"/></svg>`,
  x: `<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="#111" transform="translate(2 2) scale(.8333)" d="M18.901 1.153h3.68l-8.04 9.19L24 22.846h-7.406l-5.8-7.584-6.638 7.584H.474l8.6-9.83L0 1.154h7.594l5.243 6.932ZM17.61 20.644h2.039L6.486 3.24H4.298Z"/></svg>`,
  linkedin: `<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="1.5" y="1.5" width="21" height="21" rx="4" fill="#0A66C2"/><rect x="5.2" y="9.4" width="3.1" height="9.4" fill="#fff"/><circle cx="6.75" cy="6.3" r="1.8" fill="#fff"/><path fill="#fff" d="M10.4 9.4h3v1.3c.45-.8 1.5-1.6 3.1-1.6 3.2 0 3.8 2.1 3.8 4.8v4.9h-3.1v-4.3c0-1.1 0-2.4-1.5-2.4s-1.75 1.15-1.75 2.35v4.35h-3.1z"/></svg>`,
};
const pfIcon = (k) => `<span class="pf" title="${esc(PLATFORMS.find((x) => x[0] === k)?.[1] || k)}">${PF_SVG[k] || esc(k)}</span>`;
const STATUS = { idea: "Idea", progress: "In progress", ready: "Ready", posted: "Posted" };
let route = { page: "dashboard" };
let current = null;          // slug of the open Short
const lastShort = () => {    // the Short the menu opens: the one looked at last, else the newest
  let s = null; try { s = localStorage.getItem("cs-short"); } catch {}
  return videos.some((v) => v.slug === s) ? s : videos[0]?.slug;
};
let videos = [];
let posts = [];
let postDetail = null;
let plan = { items: [], suggestions: {}, job: null };
let replies = { batches: [], job: null };
let runReport = null;
let batchInfo = { batch: null, running: false, weeks: [] };      // Make this week
let apInfo = null;                                              // Autopilot
let sched = { slots: [], unscheduled: [], times: {}, due: 0, now: "", tz: null };
let detail = null;
let detailSig = "";
let pageSig = "";
let planFilter = "all";
let planView = localStorage.getItem("cs-plan-view") === "calendar" ? "calendar" : "list";   // list | calendar
let schedWeek = 0;                 // dashboard schedule: weeks from now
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
const serverToday = () => (sched.now ? sched.now.slice(0, 10) : today());
function nextDay(ymd) {
  const [y, m, d] = ymd.split("-").map(Number);
  return iso(new Date(y, m - 1, d + 1));
}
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
document.querySelectorAll('.subnav[data-sub="social"] .snav').forEach((a) => a.insertAdjacentHTML("afterbegin", `<span class="pf" aria-hidden="true">${PF_SVG[a.dataset.key]}</span>`));
const MENU_OF = { short: "shorts", shorts: "shorts", post: "posts", guide: "settings" };      // page -> menu item
const subKey = () => ({ short: route.step, social: route.pf, settings: route.tab, guide: ["youtube", "buffer"].includes(route.agent) ? "connections" : "agent" }[route.page]);
let subClosed = false;             // the person clicked the open main item again: its sub menu is folded away
$("#menu").addEventListener("click", (e) => {
  const a = e.target.closest(".nav"); if (!a || e.ctrlKey || e.metaKey || e.shiftKey) return;
  const key = a.dataset.route;
  if (key !== renderList.menu || !$(`.subnav[data-sub="${key}"]`)) return;       // another menu item: open it as usual
  e.preventDefault();              // same item: only fold or unfold, the page stays as it is
  subClosed = !subClosed; renderList();
});
function renderList() {
  setCount($("#shortCount"), videos.length);
  setCount($("#postCount"), posts.length);
  setCount($("#readyCount"), pendingCount());
  setCount($("#planCount"), plan.items.filter((i) => i.status !== "posted").length);
  const menuKey = MENU_OF[route.page] || route.page, sub = subKey(), slug = current || lastShort();
  if (menuKey !== renderList.menu) subClosed = false;
  const stage = videos.find((v) => v.slug === slug)?.stage, doneN = stage === "ready" ? STEPS.length : STAGES.indexOf(stage);
  document.querySelectorAll(".subnav").forEach((box) => {
    if (box.dataset.sub !== menuKey) { box.hidden = true; return; }
    showSub(box, !subClosed);
  });
  document.querySelectorAll("#menu .snav").forEach((a) => {
    const k = a.dataset.key, group = a.parentElement.dataset.sub, n = STEPS.findIndex(([x]) => x === k);
    if (group === "shorts") {
      a.setAttribute("href", slug ? `#/shorts/${encodeURIComponent(slug)}/${k}` : "#/shorts");
      a.classList.toggle("done", n < doneN);
    }
    if (group === "social") setCount($(".count", a), pendingCount(k));
    const on = group === menuKey && k === sub;
    a.classList.toggle("active", on);
    on ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current");
  });
  document.querySelectorAll("#menu .nav").forEach((a) => {
    const on = a.dataset.route === menuKey;
    a.classList.toggle("active", on);
    if ($(`.subnav[data-sub="${a.dataset.route}"]`)) a.setAttribute("aria-expanded", on && !subClosed);
  });
  renderList.menu = menuKey;
}

/* Phone: the menu is a sidebar that slides in from the right, opened with the button at the top right */
const phoneWidth = window.matchMedia("(max-width: 820px)");
function setDrawer(open) {
  open = open && phoneWidth.matches;
  const btn = $("#menuToggle"), label = open ? "Close menu" : "Open menu";
  if (!open && $("#drawer").contains(document.activeElement)) btn.focus();
  if (open) document.documentElement.classList.add("drawer-moves");      // no sliding while the window is only resized
  document.documentElement.classList.toggle("drawer-open", open);
  btn.setAttribute("aria-expanded", open); btn.setAttribute("aria-label", label); btn.title = label;
  $("#main").inert = open;
}
$("#menuToggle").addEventListener("click", () => setDrawer(!document.documentElement.classList.contains("drawer-open")));
$("#drawer").addEventListener("click", (e) => {
  const a = e.target.closest("a");
  // a page was chosen, or a tap beside the panel; a main item with a sub menu only unfolds, so the sidebar stays open
  if (a ? !$(`.subnav[data-sub="${a.dataset.route}"]`) : e.target === e.currentTarget) setDrawer(false);
});
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("dialog[open]")) setDrawer(false); });
$("#main").addEventListener("click", (e) => {        // dashboard: the "Needs action" number jumps to the list
  if (!e.target.closest('a[href="#/dashboard/todo"]')) return;
  e.preventDefault(); $("#needsAction").scrollIntoView({ block: "center", behavior: "smooth" });
});
phoneWidth.addEventListener("change", () => { document.documentElement.classList.remove("drawer-moves"); setDrawer(false); });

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
  return `<section class="card"><h2>Script</h2>
    ${(d.spelling || []).length ? `<div class="hint warn" role="note"><b>British English check:</b> ${d.spelling.map((x) => `“${esc(x.us)}” → “${esc(x.uk)}”`).join(", ")}.
      <span class="muted">A warning only: nothing is changed or stopped. Edit the line or ask for a revision.</span></div>` : ""}
    <div class="meta">${FORMAT_NAME[b.format] ? `<span class="chip">Format: ${FORMAT_NAME[b.format]}</span>` : ""}<span class="chip">${(b.scenes || []).length} scenes</span><span class="chip">${words(b)} words · ~${Math.round(words(b) / 2.6)} s</span><span class="chip">Voice for the next render: ${esc(d.voice || settings?.speechVoice || "en-GB-OliverNeural")}</span></div>
    <table><thead><tr><th>#</th><th>Label</th><th>Voiceover</th><th>On-screen text</th></tr></thead><tbody>${scenes}</tbody></table>
    <div class="subh">Facts & sources (must match the source)</div>
    <table class="facts"><thead><tr><th>Claim</th><th>Source</th></tr></thead><tbody>${facts}</tbody></table>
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
  const label = `${o.closest ? "Closest free photo" : "Free photo"}${o.source ? " · " + esc(o.source) : ""}`;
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
  return `<section class="card ${locked ? "locked" : ""}"><h2>Background photos${pages ? " &amp; website" : ""}</h2>
    ${locked ? `<p class="lock-note">Approve the script first.</p>` : `<p class="muted" style="margin-top:0">Pictures are found by themselves: a free public-domain photo that fits the scene, or else one made by Antigravity. Not happy with one? Find another, paste an Unsplash address, or upload your own. Then render again.</p>
      ${design ? `<p><button class="btn small primary" data-act="find-picture" ${d.job?.running ? "disabled" : ""}>Find pictures for ${design} scene${design > 1 ? "s" : ""} without one</button></p>` : ""}`}
    <div class="photos">${cards + pages || "<p class='muted'>This script uses no photos.</p>"}</div></section>`;
}

function renderCard(d) {
  const ready = d.state.scriptApproved && d.missingPhotos.length === 0;
  const running = d.job?.running;
  const note = !d.state.scriptApproved ? "Approve the script first." : d.missingPhotos.length ? "Photos still missing: " + d.missingPhotos.join(", ") : "Voice → render → QC → caption pack. About 3–5 minutes.";
  return `<section class="card ${ready ? "" : "locked"}"><h2>Render</h2>
    <p class="${ready ? "muted" : "lock-note"}" style="margin-top:0">${esc(note)}</p>
    ${d.hasVideo && d.state.videoApproved ? `<div class="notice">The approved video will be saved as a copy (…-approved-vN.mp4) before re-rendering.</div>` : ""}
    <button class="btn primary" data-act="render" ${ready && !running ? "" : "disabled"}>${d.hasVideo ? "Re-render" : "Render video"}</button></section>`;
}

function postingBlocks(md) {
  const out = []; const re = /^## (.+)\n```\n([\s\S]*?)\n```/gm; let m;
  while ((m = re.exec(md))) out.push({ title: m[1], text: m[2] });
  return out;
}

function reviewCard(d) {
  if (!d.hasVideo) return noVideo(d);
  const v = Math.round(d.updated);
  return `<section class="card"><h2>Video</h2>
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
    </div></section>${usherCard(d)}`;
}
const USHER_Q = { 1: "A stranger understands it in one second", 2: "Nothing cut off, covered or unreadable", 3: "Pictures match the words",
  4: "No claim outside the facts table", 5: "Would stop the scroll, works with sound off" };
function usherCard(d) {
  const u = d.state.usher, busyNow = d.job?.running;
  const failed = (u?.answers || []).some((a) => !a.pass);
  const again = `<button class="btn small" data-act="usher" ${busyNow ? "disabled" : ""}>Check again</button>` +
    (failed ? ` <button class="btn small primary" data-act="usher-fix" ${busyNow ? "disabled" : ""} title="${AGENT} rewrites the script from these notes; the video is then made again by itself">Fix with ${AGENT}</button>` : "");
  if (!u) return `<section class="card"><h2>Independent check</h2><p class="muted" style="margin-top:0">Not done for this video.</p>${again}</section>`;
  if (u.skipped) return `<section class="card"><h2>Independent check</h2><p class="muted" style="margin-top:0">Skipped: ${esc(u.skipped)}. This never blocks a video.</p>${again}</section>`;
  const rows = (u.answers || []).map((a) => `<tr><td class="u-mark ${a.pass ? "ok" : "bad"}">${a.pass ? "✓" : "✗"}</td><td class="u-q">${esc(USHER_Q[a.q] || "")}</td>
    <td class="small">${esc(a.evidence)}${!a.pass && a.fix ? `<br><b>Fix:</b> ${esc(a.fix)}` : ""}</td></tr>`).join("");
  return `<section class="card"><h2>Independent check <span class="muted small">${esc(u.at || "")}</span></h2>
    ${u.held ? `<div class="notice">A claim is not in the facts table: this video was not approved automatically.</div>` : ""}
    <table class="usher"><tbody>${rows}</tbody></table>
    ${(u.cannotJudge || []).length ? `<p class="hint muted">Not judged: ${esc(u.cannotJudge.join(", "))}. It looks at a few frames only: watch the video with sound before you post.</p>` : ""}
    ${again}</section>`;
}
const noVideo = (d) => `<section class="card"><h2>No video yet</h2><p class="muted">This page fills in after the video is made.</p>
  <a class="btn" href="#/shorts/${esc(d.slug)}/render">Go to Render</a></section>`;

function captionsCard(d) {
  const posts = postingBlocks(d.posting).map((p, i) => `<div class="post"><div class="post-h">${esc(p.title)}
      <button class="btn small" data-act="copy" data-i="${i}">${copyLabel()}</button></div><pre>${esc(p.text)}</pre></div>`).join("");
  if (!posts) return noVideo(d);
  return `<section class="card"><h2>Captions per platform</h2>
    <div class="notice">When you post by hand, <b>turn on the AI-content label</b> on every platform.</div>${posts}</section>`;
}

/* One Short -> an X set and a LinkedIn + Facebook post, written from the approved brief's facts only. */
const SHORT_POST_TYPES = [["x", "X posts", "3 X posts + a reply with the link"], ["text", "LinkedIn + Facebook", "one post for each"], ["carousel", "Instagram carousel", "7 slides + a caption"]];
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

/* Top of every step page: which Short is open (stays the same when you change the step). */
function shortPicker(slug) {
  const known = videos.some((v) => v.slug === slug);
  return `<div class="short-pick"><label for="shortPick">Short</label>
    <select id="shortPick">${known ? "" : `<option selected disabled>${esc(slug)}</option>`}${videos.map((v) =>
      `<option value="${esc(v.slug)}" ${v.slug === slug ? "selected" : ""}>${esc(v.title)} · ${esc(v.stageLabel)}</option>`).join("")}</select>
    <button class="btn primary" data-pact="new-short">+ New Short</button></div>`;
}
document.addEventListener("change", (e) => {
  if (e.target.id === "shortPick") location.hash = `#/shorts/${encodeURIComponent(e.target.value)}/${route.step || ""}`;
});

function renderDetail(d) {
  if (d.compare) return renderCompare(d);
  const at = STEPS.findIndex(([k]) => k === route.step), [key, name, about] = STEPS[at];
  const idx = STAGES.indexOf(d.stage), href = (k) => `#/shorts/${encodeURIComponent(d.slug)}/${k}`;
  const doneN = d.stage === "ready" ? STEPS.length : idx, fresh = stepJust(d.slug, doneN);
  const steps = STEPS.map(([k, l], i) => `<a href="${href(k)}" ${i === at ? `aria-current="step"` : ""} class="step ${i < doneN ? "done" : i === idx ? "now" : ""} ${i === at ? "open" : ""} ${fresh.has(i) ? "just-done" : ""}" style="--i:${[...fresh].indexOf(i)}"><span class="step-n">${i < doneN ? "✓" : i + 1}</span><span class="step-l">${esc(l)}</span></a>`).join("");
  const hist = (d.state.history || []).slice(-8).reverse().map((h) => `<li>${esc(h.at)} — ${esc(h.text)}</li>`).join("");
  const page = { script: () => scriptCard(d), photos: () => photoCard(d), render: () => renderCard(d), review: () => reviewCard(d),
    captions: () => captionsCard(d) + shortPostsCard(d) + (hist ? `<section class="card"><h2>History</h2><ul class="history">${hist}</ul></section>` : "") }[key];
  const back = STEPS[at - 1], next = STEPS[at + 1];
  $("#main").innerHTML = `
    <div class="head"><div><div class="eyebrow">Shorts · Step ${at + 1} of ${STEPS.length}</div><h1>${esc(name)}</h1><div class="sub">${esc(about)}</div></div>
      <span class="badge ${esc(d.stage)}">${esc(d.stageLabel)}</span></div>
    ${shortPicker(d.slug)}
    <div class="steps">${steps}</div>
    ${autoBox(d)}
    ${holdBar("short", d.slug, d.state.hold, d.title)}
    ${jobBox(d.job)}
    ${page()}
    <div class="step-nav">${back ? `<a class="btn" href="${href(back[0])}">← ${esc(back[1])}</a>` : "<span></span>"}
      ${next ? `<a class="btn primary" href="${href(next[0])}">Next: ${esc(next[1])} →</a>` : `<a class="btn primary" href="#/social">Post to Social Media →</a>`}</div>`;
  const log = $("#joblog"); if (log) log.scrollTop = log.scrollHeight;
}

/* The Short runs by itself after the script is written; this says where it is, or why it stopped. */
const FORMAT_NAME = { "price-tour": "Price tour", "one-question": "One question", "step-by-step": "Step by step", "check-first": "Check first",
  "myth-or-fact": "Myth or fact", "a-or-b": "A or B" };
const AUTO_STEP = { checking: "checking the script against the client rules", fixing: "correcting the script, so it does not look like the last Shorts", wording: "rewriting lines that do not sound like the user", pictures: "finding or making the background pictures",
  render: "making the voice, video and quality check", review: "an independent check of the finished video" };
function autoBox(d) {
  const a = d.state.auto;
  if (d.state.videoStale && d.hasVideo && !d.job?.running)
    return `<div class="auto-box stop"><b>A picture was changed after this video was made.</b> The video still shows the old one.<br><span class="small">Open Render and make the video again. Until then it cannot be approved or published.</span></div>`;
  if (!a) return "";
  if (a.error) return `<div class="auto-box stop"><b>Automatic run stopped:</b> ${esc(a.error)}<br><span class="small">Fix it in the step marked orange above (or ask ${AGENT} for a revision in Script); the run starts again by itself after a revision.</span></div>`;
  if (a.step === "held" && d.stage === "review" && d.state.usher?.held && !Object.keys(d.state.designScenes || {}).length) {
    const bad = (d.state.usher.answers || []).find((x) => x.q === 4 && !x.pass);
    return `<div class="auto-box stop"><b>Video made, but the independent check found a claim that is not in the sources.</b>${bad ? " " + esc(bad.evidence) : ""}<br>
      <span class="small">${bad && bad.fix ? esc(bad.fix.replace(/[.\s]+$/, "")) + ". " : ""}Fix the script in Script (the video is made again by itself), or watch the video and approve it yourself.</span></div>`;
  }
  if (a.step === "held" && d.stage === "review") {
    const n = Object.keys(d.state.designScenes || {}).length, why = d.state.pictureProblem;
    return `<div class="auto-box stop"><b>Video made, but ${n === 1 ? "1 scene has" : n + " scenes have"} no picture of ${n === 1 ? "its" : "their"} own.</b>${why ? " " + esc(why) + "." : ""}<br>
      <span class="small">Open Background photos and click “Find pictures”: when all are found, the video is made again by itself. Or watch this one and approve it as it is.</span></div>`;
  }
  if (AUTO_STEP[a.step]) return `<div class="auto-box run"><span class="spin"></span><b>Running by itself:</b> ${esc(AUTO_STEP[a.step])}. Nothing for you to do.</div>`;
  if (a.step === "done" && d.stage === "ready") return `<div class="auto-box ok"><b>✓ Made automatically.</b> All checks passed. Watch it once before you post.</div>`;
  return "";
}

function renderWaiting(job) {
  $("#main").innerHTML = `<div class="head"><div><div class="eyebrow">Shorts</div><h1>Draft in progress</h1></div></div>${shortPicker(current)}${jobBox(job)}
    <p class="muted">${AGENT} is reading the source and writing the script. This page fills in automatically once the brief is saved.</p>`;
}


/* ----------------------------------------------------------- dashboard */
function needsAction() {
  const what = { script: "Approve the script", photos: "Add photos", render: "Start the render", review: "Check the video" };
  const pwhat = { draft: "Approve the post", failed: "Write it again" };
  const running = (v) => v.auto && !v.auto.error && AUTO_STEP[v.auto.step];
  return [...videos.filter((v) => what[v.stage] && !running(v)).map((v) => ({ ...v, todo: what[v.stage], href: `#/shorts/${v.slug}/${stepOf(v.stage)}` })),
          ...posts.filter((v) => pwhat[v.stage]).map((v) => ({ ...v, stage: "p-" + v.stage, todo: pwhat[v.stage], href: "#/posts/" + v.slug }))];
}
function platformChips(list) {
  return PLATFORMS.filter(([k]) => (list || []).includes(k)).map(([k]) => pfIcon(k)).join("");
}
function statusBadge(it) {
  if (it.link) return `<span class="st st-${esc(it.link.stage)}">${esc(it.link.stageLabel)}</span>`;
  return `<span class="st st-${esc(it.status)}">${esc(STATUS[it.status] || it.status)}</span>`;
}

/* Two weeks of the content plan, Monday first; the arrows move one week */
function scheduleView() {
  const t = today(), start = new Date(weekRange()[0] + "T12:00");
  start.setDate(start.getDate() + schedWeek * 7);
  const keys = Array.from({ length: 14 }, (_, i) => { const d = new Date(start); d.setDate(start.getDate() + i); return iso(d); });
  const inView = plan.items.filter((i) => i.date >= keys[0] && i.date <= keys[13]).sort((a, b) => a.date.localeCompare(b.date));
  const overdue = plan.items.filter((i) => i.status !== "posted" && i.date && i.date < t).length;
  const undated = plan.items.filter((i) => i.status !== "posted" && !i.date).length;
  const sugg = (plan.suggestions?.items || []).length;
  const hints = [overdue && `<b class="bad-tx">${overdue} overdue</b>`, undated && `${undated} without a date`, sugg && `${sugg} suggested topic${sugg === 1 ? "" : "s"} waiting`].filter(Boolean);
  return `<section class="card" aria-labelledby="schedT"><div class="card-top"><h2 id="schedT">Schedule</h2><a class="small" href="#/plan">Open content plan →</a></div>
    <div class="cal sched"><div class="cal-head">
      <button class="btn small ghost" data-pact="sched-move" data-n="-1" aria-label="One week back">‹</button>
      <b>${niceDate(keys[0])} – ${niceDate(keys[13])}</b>
      <button class="btn small ghost" data-pact="sched-move" data-n="1" aria-label="One week on">›</button>
      ${schedWeek ? `<button class="btn small" data-pact="sched-move" data-n="0">This week</button>` : ""}
      ${CAL_KEY}</div>
    ${sched.tz?.label ? `<div class="muted small cal-tz">Posting times use this computer's time zone: <b>${esc(sched.tz.label)}</b></div>` : ""}
    <div class="cal-grid">${CAL_DAYS}${keys.map((k) => calCell(k, inView.filter((i) => i.date === k), { month: k.endsWith("-01") || k === keys[0] })).join("")}</div>
    ${calAgenda(inView)}
    ${inView.length || sched.slots.some((x) => x.at.slice(0, 10) >= keys[0] && x.at.slice(0, 10) <= keys[13]) ? "" : `<p class="muted small" style="margin:10px 0 0">Nothing planned in these two weeks. Click + on a day to add a topic.</p>`}
    ${hints.length ? `<p class="muted small" style="margin:10px 0 0">Also in the plan: ${hints.join(" · ")}. <a href="#/plan">Look at it</a></p>` : ""}</div></section>`;
}

function renderDashboard(job) {
  const [mon, sun] = weekRange();
  const week = plan.items.filter((i) => i.date >= mon && i.date <= sun);
  const open = (it) => Object.values(it.platforms).some((p) => !p.posted);
  const toPost = ready.filter(open), done = ready.filter((it) => !open(it));
  const postedOn = ready.flatMap((it) => Object.values(it.platforms).map((p) => p.posted).filter(Boolean));
  const postedWeek = postedOn.filter((d) => String(d).slice(0, 10) >= mon && String(d).slice(0, 10) <= sun).length;
  const todo = needsAction();
  const running = job && job.running;
  const left = pendingCount();

  const stat = (n, l, sub, href, cls = "") => `<a class="stat ${cls}" href="${href}"><div class="stat-n">${n}</div><div class="stat-l">${l}</div><div class="stat-s">${sub}</div></a>`;
  // how many pieces are at each step; one scale for both groups, the number stands next to the bar
  const ofKind = (list, kind) => list.filter((it) => it.kind === kind).length;
  const groups = [
    ["Shorts", "#/shorts", [["Script", videos.filter((v) => v.stage === "script").length], ["Background photos", videos.filter((v) => v.stage === "photos").length],
      ["Render", videos.filter((v) => v.stage === "render").length], ["Review", videos.filter((v) => v.stage === "review").length],
      ["Ready to post", ofKind(toPost, "short")], ["Posted everywhere", ofKind(done, "short")]]],
    ["X & text posts", "#/posts", [["Draft", posts.filter((v) => v.stage !== "approved").length], ["Ready to post", ofKind(toPost, "post")], ["Posted everywhere", ofKind(done, "post")]]]];
  const max = Math.max(1, ...groups.flatMap(([, , rows]) => rows.map(([, n]) => n)));
  const bar = (n, of) => `<span class="meter" aria-hidden="true"><i style="width:${of ? (n / of) * 100 : 0}%"></i></span>`;
  const pf = PLATFORMS.map(([k, name]) => {
    const all = ready.filter((it) => it.platforms[k]), n = all.filter((it) => it.platforms[k].posted).length;
    const linked = pubOn(k);
    return `<a class="pf-tile" href="#/social/${k}"><span class="pf-top">${pfIcon(k)}<b>${name}</b></span>
      <span class="pf-num"><b>${all.length - n}</b> to post</span>${bar(n, all.length)}
      <span class="muted small">${n} of ${all.length} posted</span><span class="badge ${linked ? "ok" : ""}">${linked ? "Connected" : "By hand"}</span></a>`;
  }).join("");

  $("#main").innerHTML = `
    <div class="head"><div><div class="eyebrow">Week of ${niceDate(mon)} – ${niceDate(sun)}</div><h1>Dashboard</h1>
      <div class="sub">What is planned, what is being made and what is ready to post.</div></div>
      <div class="row"><button class="btn" data-pact="add">+ Add topic</button><button class="btn primary" data-pact="new-short">+ New Short</button></div></div>

    <div class="stats">
      ${stat(todo.length, "Needs action", todo.length ? "waiting for you" : "all clear", todo.length === 1 ? esc(todo[0].href) : "#/dashboard/todo", todo.length ? "warn" : "")}
      ${stat(week.length, "Planned this week", `${plan.items.filter((i) => i.status !== "posted").length} open in the plan`, "#/plan")}
      ${stat(toPost.length, "Ready to post", `${left} platform post${left === 1 ? "" : "s"} to do`, "#/social")}
      ${stat(postedWeek, "Posted this week", `${postedOn.length} platform post${postedOn.length === 1 ? "" : "s"} in total`, "#/social")}
    </div>

    ${runReport ? `<p class="run-report" title="Counted from what the dashboard did in the last 7 days. Only times you confirmed in advance are posted by themselves.">${esc(runReport.text)}</p>` : ""}

    ${running ? `<section class="card"><h2>Running now</h2>
      <div class="running"><span class="dot busy"></span><b>${esc(job.label)}…</b>
      ${job.slug === "content-plan" ? `<a href="#/plan">Open content plan</a>`
        : `<a href="#/${posts.some((p) => p.slug === job.slug) ? "posts" : "shorts"}/${esc(job.slug)}">Open ${esc(job.slug)}</a>`}</div>
      <pre class="mini-log">${esc((job.log || []).slice(-6).join("\n")) || "Preparing…"}</pre></section>` : ""}

    ${autopilotCard()}

    ${batchCard(running)}

    ${postingSchedule()}

    ${scheduleView()}

    <div class="cols even">
      <section class="card" id="needsAction"><h2>Needs action</h2>
        ${todo.length ? `<ul class="tasks">${todo.map((v) => `<li><a href="${esc(v.href)}">
            <span class="dot ${esc(v.stage)}"></span><span class="tt">${esc(v.title)}</span><span class="todo">${esc(v.todo)} →</span></a></li>`).join("")}</ul>`
          : `<p class="muted">Nothing waiting for you.</p>`}
      </section>
      <section class="card"><h2>In production</h2>
        ${groups.map(([name, href, rows]) => `<div class="prod"><a class="prod-h" href="${href}">${name}</a>
          ${rows.map(([l, n]) => `<div class="prod-r ${n ? "" : "none"}"><span>${l}</span>${bar(n, max)}<b>${n}</b></div>`).join("")}</div>`).join("")}
      </section>
    </div>

    <section class="card dash-pf"><div class="card-top"><h2>Posting per platform</h2><a class="small" href="#/social">Post to Social Media →</a></div>
      <div class="pf-tiles">${pf}</div></section>`;
}

/* ----------------------------------------------------- posting schedule */
const slotOf = (it, pf) => sched.slots.find((x) => x.kind === it.kind && x.slug === it.slug && x.platform === pf);
const SLOT_LABEL = { scheduled: "Scheduled", due: "Due now", overdue: "Overdue", posted: "Posted", held: "On hold", notready: "Not ready" };
const slotWhen = (at, tz) => `${niceDate(at.slice(0, 10))} · ${at.slice(11)}${tz?.offset ? ` ${tz.offset}` : ""}`;

function postingSchedule() {
  const open = sched.slots.filter((x) => x.status !== "posted"), tday = serverToday();
  const posted = sched.slots.filter((x) => x.status === "posted" && x.at.slice(0, 10) === tday);
  const days = [...new Set([...open, ...posted].map((x) => x.at.slice(0, 10)))].sort();
  const row = (x) => {
    const tz = x.tz || sched.tz;
    return `<li class="ps-row ${esc(x.status)}"><span class="ps-time" title="${esc(tz?.label ? `${tz.label} (this computer's time)` : "")}">${esc(x.at.slice(11))}${tz?.offset ? ` <span class="ps-off">${esc(tz.offset)}</span>` : ""}</span>
      <a class="ps-pf" href="#/social/${esc(x.platform)}">${pfIcon(x.platform)}<b>${esc(PF_NAME[x.platform])}</b></a>
      <a class="ps-title" href="#/${esc(x.route)}">${esc(x.title)}</a>
      <span class="slot-chip slot-${esc(x.status)}" title="${esc(x.why || "")}">${esc(SLOT_LABEL[x.status])}</span>${autoChip(x)}
      ${x.status === "posted" ? "" : x.status === "held" ? `<a class="small" href="#/${esc(x.route)}">Release →</a>` : x.status === "notready" ? `<a class="small" href="#/${esc(x.route)}">Look →</a>` : `<a class="small" href="#/social/${esc(x.platform)}">Publish →</a>`}</li>`;
  };
  const left = sched.unscheduled.length;
  return `<section class="card posting-sched"><div class="card-top"><h2>When to post${sched.due ? ` <span class="slot-chip slot-due">${sched.due} due</span>` : ""}</h2>
      <span class="row"><a class="btn small ghost" href="/api/schedule.ics" download title="Open it in Google Calendar, Outlook or Apple Calendar">Calendar file (.ics)</a>
        <a class="btn small ghost" href="/api/schedule.html" download title="A page anyone can open, no dashboard needed">Page to send (.html)</a>
        <button class="btn small ${left ? "primary" : ""}" data-sact="plan" ${left ? "" : "disabled"} title="Gives every ready post a day and time in the next 7 days">Plan the week</button></span></div>
    <p class="muted" style="margin-top:0">A time is a plan: when it comes, you click Publish (or post by hand and mark it). A time you confirmed with “Post automatically” posts by itself.${sched.tz?.label ? `<br>Times use this computer's time zone: <b>${esc(sched.tz.label)}</b>.` : ""}
      ${left ? `<b>${left} ready post${left === 1 ? " has" : "s have"} no time yet.</b>` : ""}</p>
    ${days.length ? days.map((d) => `<div class="ps-day"><div class="ps-dh">${d === tday ? "Today · " : ""}${niceDate(d)}</div>
        <ul class="ps-list">${[...open, ...posted].filter((x) => x.at.slice(0, 10) === d).map(row).join("")}</ul></div>`).join("")
      : `<div class="empty small">${left ? "Click “Plan the week” to give every ready post a day and time." : "Nothing is scheduled. Approve a Short or a post and it shows up here."}</div>`}
  </section>`;
}

const AUTO_TEXT = { starting: "Publishing now…", started: "Sent for publishing", stopped: "Not posted by itself", missed: "Missed, not posted", changed: "Changed, not posted" };
function autoChip(x) {
  if (x.status === "posted" || x.status === "held") return "";
  if (x.status === "notready") return `<span class="small ps-why">${esc(x.why)}</span>`;
  if (x.auto) return `<span class="slot-chip slot-autoend" title="${esc(x.auto.reason || "")}">${esc(AUTO_TEXT[x.auto.state] || x.auto.state)}</span>`;
  return x.confirmed ? `<span class="slot-chip slot-auto" title="Confirmed by you. It is posted at this time if nothing has changed.">Posts by itself</span>` : "";
}
function slotRow(it, pf) {
  const sl = slotOf(it, pf), id = `${it.kind}:${it.slug}`, tz = sl?.tz || sched.tz;
  const tomorrow = nextDay(serverToday());
  const val = (sl ? sl.at : `${tomorrow} ${sched.times[pf] || "12:00"}`).replace(" ", "T");
  return `<div class="slot-row"><span class="slot-chip slot-${sl ? esc(sl.status) : "none"}" title="${esc(tz?.label ? `${tz.label} (this computer's time)` : "")}">${sl ? `${esc(SLOT_LABEL[sl.status])} · ${slotWhen(sl.at, tz)}` : "No time yet"}</span>
    <input type="datetime-local" data-slot-at step="60" value="${esc(val)}" aria-label="Time to post on ${esc(PF_NAME[pf])}${tz?.label ? ` (${esc(tz.label)}, this computer's time)` : ""}">
    ${tz?.label ? `<span class="muted small slot-tz" title="Posting times always use this computer's time zone, not your browser's">${esc(tz.label)} · computer time</span>` : ""}
    <button class="btn small" data-sact="set" data-id="${esc(id)}" data-pf="${pf}">${sl ? "Move" : "Set time"}</button>
    ${sl ? `<button class="btn small ghost" data-sact="clear" data-id="${esc(id)}" data-pf="${pf}">Clear</button>` : ""}
    ${sl && !["posted", "held"].includes(sl.status) ? `${autoChip(sl)}${sl.confirmed && !sl.auto
      ? `<button class="btn small" data-sact="auto-cancel" data-id="${esc(id)}" data-pf="${pf}">Cancel automatic post</button>`
      : pubState(pf, it).off ? "" : `<button class="btn small" data-sact="auto" data-id="${esc(id)}" data-pf="${pf}">${sl.auto ? "Confirm again" : "Post automatically…"}</button>`}` : ""}</div>`;
}

document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-sact]"); if (!b || b.disabled) return;
  const [kind, slug] = (b.dataset.id || ":").split(":"), pf = b.dataset.pf;
  switch (b.dataset.sact) {
    case "plan": {
      const tzText = sched.tz?.label ? ` Times use this computer's time zone (${sched.tz.label}).` : "";
      if (!(await ask(`Plan the week?\n\n${sched.unscheduled.length} ready post${sched.unscheduled.length === 1 ? "" : "s"} get a day and time in the next 7 days (one per platform and day, at each platform's usual time).${tzText} You can move any of them. Nothing is posted.`, { ok: "Plan the week" }))) return;
      try {
        const r = await post("/api/schedule/plan");
        toast(r.left ? `${r.planned} planned, ${r.left} did not fit in 7 days` : `${r.planned} post${r.planned === 1 ? "" : "s"} planned`);
        return refresh(true);
      } catch (err) { return toast(err.message, true); }
    }
    case "set": {
      const at = b.closest(".slot-row").querySelector("[data-slot-at]").value;
      if (!at) return toast("Choose a day and time first.", true);
      return act(async () => {
        const r = await post("/api/schedule/set", { kind, slug, platform: pf, at });
        toast(`Time saved (${r.at}${r.tz?.offset ? " " + r.tz.offset : ""})`);
      });
    }
    case "clear": return act(() => post("/api/schedule/clear", { kind, slug, platform: pf }), "Time removed");
    case "auto-cancel": return act(() => post("/api/publish/slot-cancel", { kind, slug, platform: pf }), "Automatic post cancelled");
    case "auto": {
      let p;
      toast("Checking what would be posted…");
      try { p = await post("/api/publish/slot-preview", { kind, slug, platform: pf }); } catch (err) { return toast(err.message, true); }
      const sl = slotOf({ kind, slug }, pf), late = sl && sl.status !== "scheduled";
      const tz = p.tz || sl?.tz || sched.tz;
      const tzLine = tz?.label ? `\nTime zone: ${tz.label} (this computer's time)` : "";
      const text = [p.postTitle && `Title: ${p.postTitle}`, p.caption, p.reply && `First reply: ${p.reply}`].filter(Boolean).join("\n\n");
      const warn = p.warnings && p.warnings.length ? `\n\nPlease note: ${p.warnings.join(" ")}` : "";
      if (!(await ask(`Post this automatically on ${PF_NAME[pf]}?\n\n${p.title}\nAccount: ${p.account}${tzLine}\n${late ? `Scheduled for ${slotWhen(p.at, tz)}. The time has come: it is posted within a minute.` : `It is posted by itself on ${slotWhen(p.at, tz)}.`}\n\n${text}${warn}\n\nIf the video, the text, the account or the time changes, or you put it on hold, it is NOT posted. If Client Studio is not running at that time, it is posted when you start it within 3 hours; later than that it is not posted.`,
        { ok: late ? "Post now" : "Confirm automatic post" }))) return;
      return act(() => post("/api/publish/slot-confirm", { kind, slug, platform: pf, fp: p.fp }), late ? "Confirmed: posting now" : "Confirmed: it posts by itself at that time");
    }
  }
});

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

/* Make this week: the open topics of a week go through the automatic run one after another; nothing is posted. */
const B_STATE = { waiting: "Waiting", working: "Making…", done: "Done", held: "Needs a look", failed: "Stopped", skipped: "Already made" };
const AP_STEP = { starting: "starting", topics: "asking for topics", making: "making the week", planning: "planning the times", done: "done", error: "stopped by a problem" };
function autopilotCard() {
  const a = apInfo;
  if (!a) return "";
  const rows = (a.platforms || []).filter((r) => r.connected || r.on).map((r) => {
    const status = r.blocked ? `<span class="badge">Blocked</span> <span class="muted small">${esc(r.blocked.reason)}</span> <button class="btn small" data-pact="ap-unblock" data-pf="${esc(r.platform)}">Switch on again</button>`
      : r.on ? (r.allowed ? `<span class="badge ok">Posts by itself</span>` : `<span class="badge">Not posting</span> <span class="muted small">${a.on ? (a.paused ? "paused" : "the connected account changed") : ""}</span>`)
      : `<span class="muted small">off</span>`;
    return `<tr>${a.on ? "" : `<td><input type="checkbox" class="ap-pf" value="${esc(r.platform)}" ${r.connected ? "" : "disabled"} aria-label="${esc(PF_NAME[r.platform] || r.platform)}"></td>`}
      <td><b>${esc(PF_NAME[r.platform] || r.platform)}</b></td><td>${esc(r.account || "not connected")}</td><td>${a.on ? status : ""}</td></tr>`;
  }).join("");
  const cy = a.cycle || {}, state = !a.on ? "Off" : a.paused ? "Paused" : "On";
  return `<section class="card" id="apCard"><h2>Autopilot <span class="badge ${a.on && !a.paused ? "ok" : ""}">${state}</span></h2>
    ${a.on ? `<p class="muted" style="margin-top:0">Fills the week's plan, makes the Shorts and posts, with no person in between. Switched on ${esc(a.consentAt)}.
        ${a.cycleRunning ? `<span class="spin"></span> ${esc(AP_STEP[cy.step] || cy.step || "working")}…` : cy.day ? `Last cycle ${esc(cy.day)}: ${esc(AP_STEP[cy.step] || cy.step || "")}${cy.note ? `. ${esc(cy.note)}` : ""}` : "The first cycle runs after 06:00."}</p>`
      : `<p class="muted" style="margin-top:0">Off. When it is on, Client Studio fills the week's plan, makes the Shorts, schedules and posts by itself, only for the accounts you tick here. Every normal check still applies.</p>`}
    <table class="plan"><tbody>${rows || `<tr><td class="muted">No platform is connected yet (Settings &gt; Connections).</td></tr>`}</tbody></table>
    <div class="row" style="margin-top:10px">
      ${a.on ? `${a.paused ? `<button class="btn primary small" data-pact="ap-resume">Resume</button>` : `<button class="btn danger small" data-pact="ap-pause">Pause all</button>`}
        <button class="btn small" data-pact="ap-run" ${a.paused || a.cycleRunning ? "disabled" : ""}>Run a cycle now</button>
        <button class="btn small ghost" data-pact="ap-off">Turn off</button>`
      : `<button class="btn primary small" data-pact="ap-on">Turn on Autopilot…</button>`}</div>
    ${(a.log || []).length ? `<details style="margin-top:10px"><summary class="muted small">Recent Autopilot notes</summary>
      <ul class="small">${a.log.slice().reverse().map((l) => `<li><span class="muted">${esc(l.at)}</span> ${esc(l.text)}</li>`).join("")}</ul></details>` : ""}
  </section>`;
}

function batchCard(busyNow) {
  const b = batchInfo.batch, run = batchInfo.running, weeks = batchInfo.weeks || [];
  if (!b && !weeks.length) return "";
  const rows = b ? b.items.map((e) => `<tr><td>${niceDate(e.date)}</td><td>${esc(e.topic)}</td><td>${esc(TYPES[e.type] || e.type)}</td>
      <td><span class="badge ${e.state === "done" ? "ok" : ""}">${esc(B_STATE[e.state] || e.state)}${e.state === "working" && e.auto && AUTO_STEP[e.auto] ? ` · ${esc(AUTO_STEP[e.auto])}` : ""}</span>
        ${e.note ? `<div class="muted small">${esc(e.note)}</div>` : ""}</td>
      <td>${e.slug ? `<a class="btn small ghost" href="#/${e.type === "short" ? "shorts" : "posts"}/${esc(e.slug)}">Open</a>` : ""}</td></tr>`).join("") : "";
  const open = !run && b && ["stopped", "interrupted"].includes(b.status) && b.items.some((e) => e.state === "waiting");
  return `<section class="card" id="batchCard"><h2>Make this week</h2>
    ${b ? `<p class="muted" style="margin-top:0">${run ? `<span class="spin"></span> Week of ${niceDate(b.week)}: making the topics one after another. Keep this computer on.` : esc(b.summary || "")}
      ${b.status === "interrupted" ? " Client Studio was closed while it ran." : ""}</p>
      <table class="plan"><tbody>${rows}</tbody></table>
      <div class="row" style="margin-top:10px">${run ? `<button class="btn danger small" data-pact="batch-stop">Stop batch</button>` : ""}
        ${open ? `<button class="btn primary small" data-pact="batch-continue" ${busyNow ? "disabled" : ""}>Continue with the rest</button>` : ""}</div>` : ""}
    ${!run ? weeks.map((w) => `<div class="row" style="margin-top:10px;align-items:center"><span><b>${niceDate(w.week)} – ${niceDate(w.end)}</b>: ${esc(w.text)} · about ${w.minutes} minutes</span>
      <button class="btn primary small" data-pact="batch-start" data-week="${esc(w.week)}" data-text="${esc(w.text)}" data-min="${w.minutes}" ${busyNow ? "disabled" : ""}>Make this week</button></div>`).join("") : ""}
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
      <div class="sub">Every topic must be backed by facts on your fact sources (Settings).</div></div>
      <div class="row"><button class="btn" data-pact="suggest" ${busy ? "disabled" : ""}>✦ Suggest topics</button>
        <button class="btn primary" data-pact="add">+ Add topic</button></div></div>
    ${suggestionsBox(job)}
    ${batchCard(busy)}
    <section class="card flush">
      <div class="tabs">${tab("all", "All", plan.items.length)}${Object.entries(STATUS).map(([k, l]) => tab(k, l, counts[k])).join("")}
        <div class="view-switch" role="group" aria-label="View">
          <button class="${planView === "list" ? "on" : ""}" data-pact="view" data-v="list">☰ List</button>
          <button class="${planView === "calendar" ? "on" : ""}" data-pact="view" data-v="calendar">▦ Calendar</button></div></div>
      ${planView === "calendar" ? calendarView(items) : items.length ? `<table class="plan"><thead><tr><th>Date</th><th>Topic</th><th>Type</th><th>Platforms</th><th>Status</th><th></th></tr></thead>
        <tbody>${rows}</tbody></table>`
        : `<div class="empty small">${plan.items.length ? "Nothing with this status." : `No topics yet. Click “+ Add topic”, or let ${AGENT} suggest some.`}</div>`}
    </section>`;
}

/* Month calendar (Monday first). Each topic sits on its date; click opens its Short/post, or the edit form. */
const CAL_DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((w) => `<div class="cal-w">${w}</div>`).join("");
const CAL_KEY = `<span class="cal-key"><i class="ty-short"></i>Short <i class="ty-x"></i>X post <i class="ty-text"></i>Text post <i class="ty-slot"></i>Planned post time</span>`;
function calChip(it) {
  const late = it.status !== "posted" && !!it.date && it.date < today();
  const st = it.link ? it.link.stageLabel : STATUS[it.status] || it.status;
  return `<button class="cal-it ty-${esc(it.type)} ${it.status === "posted" ? "done" : ""} ${late ? "late" : ""}" data-pact="cal-open" data-id="${esc(it.id)}"
    title="${esc(`${TYPES[it.type] || it.type} · ${st}${late ? " · overdue" : ""}\n${it.topic}`)}"><span class="dot"></span><span class="tx">${esc(it.topic)}</span></button>`;
}
function slotChip(x) {
  const tz = x.tz || sched.tz;
  const off = tz?.offset ? ` ${tz.offset}` : "";
  const tzTip = tz?.label ? ` · ${tz.label} (this computer's time)` : "";
  return `<a class="cal-slot slot-${esc(x.status)}" href="#/social/${esc(x.platform)}" title="${esc(`${PF_NAME[x.platform]} · ${x.at.slice(11)}${off} · ${SLOT_LABEL[x.status]}${tzTip}\n${x.title}`)}"><span class="cal-slot-top">${pfIcon(x.platform)}<b>${esc(x.at.slice(11))}</b>${tz?.offset ? `<span class="cal-slot-off">${esc(tz.offset)}</span>` : ""}</span><span class="tx">${esc(x.title)}</span></a>`;
}
function calCell(key, list, { out = false, month = false } = {}) {
  const t = today(), d = new Date(key + "T12:00"), slots = sched.slots.filter((x) => x.at.slice(0, 10) === key);
  return `<div class="cal-day ${out ? "out" : ""} ${key === t ? "today" : ""} ${key < t ? "past" : ""}">
    <div class="cal-n"><span>${d.getDate()}${month ? `<i> ${d.toLocaleDateString("en-GB", { month: "short" })}</i>` : ""}</span><button class="cal-plus" data-pact="cal-add" data-date="${key}" title="Add a topic on ${key}" aria-label="Add a topic on ${key}">+</button></div>
    ${list.map(calChip).join("")}${slots.map(slotChip).join("")}</div>`;
}
// the list under the grid; only phones show it (the grid has just dots there)
const calAgenda = (list) => (list.length ? `<div class="cal-agenda">${list.map((it) => calChip(it).replace('<span class="dot">',
  `<span class="ag-d">${esc(new Date(it.date + "T12:00").toLocaleDateString("en-GB", { weekday: "short", day: "numeric" }))}</span><span class="dot">`)).join("")}</div>` : "");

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
  let cells = "";
  for (let i = 0; i < days; i++) {
    const d = new Date(start); d.setDate(start.getDate() + i);
    const key = iso(d), list = byDate[key] || [];
    cells += calCell(key, list, { out: d.getMonth() !== m - 1 });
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
      ${CAL_KEY}
    </div>
    ${sched.tz?.label ? `<div class="muted small cal-tz">Posting times use this computer's time zone: <b>${esc(sched.tz.label)}</b></div>` : ""}
    <div class="cal-grid">${CAL_DAYS}${cells}</div>
    ${calAgenda(agenda)}
    ${undated.length ? `<div class="cal-undated"><b>No date yet</b> <span class="muted small">(${undated.length})</span><div>${undated.map(calChip).join("")}</div></div>` : ""}
  </div>`;
}

/* ---------------------------------------------------------- other pages */
function renderShortsHome() {          // only while there is no Short at all; else the menu opens the Script step
  $("#main").innerHTML = `
    <div class="head"><div><div class="eyebrow">Shorts</div><h1>Vertical Shorts</h1>
      <div class="sub">YouTube Shorts, Reels and TikTok in the Editorial Orange style.</div></div>
      <button class="btn primary" data-pact="new-short">+ New Short</button></div>
    <div class="empty">No Shorts yet. Start one from the content plan, or click “+ New Short”.</div>`;
}

/* ------------------------------------------------------ routing/polling */
const SET_TABS = ["user", "agent", "connections", "mobile", "setup"];
function parseRoute() {
  const [a, b, c] = location.hash.replace(/^#\/?/, "").split("/").map(decodeURIComponent);
  const to = (hash, r) => { history.replaceState(null, "", hash); return r; };        // old or short address -> the real one
  if (a === "overview") return to("#/dashboard", { page: "dashboard" });
  if (a === "plan") return { page: "plan" };
  if (a === "shorts") return b ? { page: "short", slug: b, step: STEPS.some(([k]) => k === c) ? c : null } : { page: "shorts" };
  if (a === "posts") return b ? { page: "post", slug: b } : { page: "posts" };
  if (a === "replies") return { page: "replies" };
  if (a === "social" || a === "ready") {
    const pf = PLATFORMS.some(([k]) => k === b) ? b : PLATFORMS[0][0];
    return to("#/social/" + pf, { page: "social", pf });
  }
  if (a === "settings" || a === "setup") {
    const tab = a === "setup" ? "setup" : b === "publishing" ? "connections" : SET_TABS.includes(b) ? b : SET_TABS[0];
    return to("#/settings/" + tab, { page: "settings", tab });
  }
  if (a === "guide" && (GUIDES[b] || b === "youtube" || b === "buffer")) return { page: "guide", agent: b, way: c };
  if (/^[a-z0-9]+(-[a-z0-9]+)+$/.test(a)) return to("#/shorts/" + a, { page: "short", slug: a, step: null });   // old links
  return { page: "dashboard" };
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
  const needPlan = route.page === "dashboard" || route.page === "plan" || force || !refresh.planLoaded;
  const inForm = route.page === "settings" && ["user", "agent"].includes(route.tab);
  const needSettings = !settings || (force && inForm && !settingsDirty.on);
  const soft = (p) => p.catch(() => null);
  const [vRes, pRes, rRes, planRes, , schRes, repRes, batRes, apRes] = await Promise.all([
    api("/api/videos").catch((e) => ({ error: e })), soft(api("/api/posts")), soft(api("/api/ready")),
    needPlan ? api("/api/plan").catch((e) => { toast(e.message, true); return null; }) : null,
    needSettings ? soft(loadSettings()) : null, soft(api("/api/schedule")), soft(api("/api/report")), soft(api("/api/batch")), soft(api("/api/autopilot"))]);
  if (stale(tok)) return;
  if (vRes.error) { $("#main").innerHTML = `<div class="empty">Server unreachable: ${esc(vRes.error.message)}</div>`; return; }
  const data = vRes;
  setAgentName(data.agent);
  videos = data.videos;
  if (pRes) posts = pRes.posts;
  if (schRes) sched = schRes;
  if (repRes) runReport = repRes;
  if (batRes) batchInfo = batRes;
  if (apRes) apInfo = apRes;
  if (rRes) { ready = rRes.items; pubInfo = rRes.publish || pubInfo; }
  if (planRes) { plan = planRes; refresh.planLoaded = true; }
  if (route.page === "replies") {
    const rRep = await soft(api("/api/replies"));
    if (stale(tok)) return;
    if (rRep) replies = rRep;
  }
  if (route.page === "shorts" && videos.length) {                       // main menu "Shorts" = the first step
    route = { page: "short", slug: lastShort(), step: STEPS[0][0] };
    history.replaceState(null, "", `#/shorts/${encodeURIComponent(route.slug)}/${route.step}`);
  }
  current = route.page === "short" ? route.slug : null;
  if (current && !route.step) {                                         // a link without a step opens where the Short is now
    const v = videos.find((x) => x.slug === current);
    if (v) { route.step = stepOf(v.stage); history.replaceState(null, "", `#/shorts/${encodeURIComponent(current)}/${route.step}`); }
  }
  if (current) try { localStorage.setItem("cs-short", current); } catch {}
  renderList();

  if (route.page === "short") return refreshShort(data, force);
  if (route.page === "post") return refreshPost(data, force);
  if (route.page === "settings") { if (force && !settingsDirty.on) renderSettingsPage(); return; }
  if (route.page === "guide") { if (force) renderGuide(); return; }
  const job = route.page === "plan" ? (plan.job || data.job) : route.page === "replies" ? replies.job : data.job;
  const sig = JSON.stringify([route, planFilter, planView, calMonth, schedWeek, today(), videos.map((v) => [v.slug, v.stage, v.updated]), posts.map((v) => [v.slug, v.stage, v.updated]), ready, pubInfo, plan.items, plan.suggestions, replySig(), sched, runReport && runReport.text, batchInfo, apInfo,
    job && [job.id, job.running, job.ok, ["plan", "replies"].includes(route.page) ? (job.log || []).length : 0]]);
  if (!force && sig === pageSig) return;
  if (["plan", "replies"].includes(route.page) && job && job.running && !force && pageSig) {   // only the log moved
    if (updateJobOnly(job)) return;
  }
  pageSig = sig;
  if (route.page === "dashboard") renderDashboard(data.job);
  else if (route.page === "plan") renderPlan(job);
  else if (route.page === "shorts") renderShortsHome();
  else if (route.page === "posts") renderPostsHome();
  else if (route.page === "replies") renderReplies(job);
  else if (route.page === "social") renderSocial();
}

async function refreshShort(data, force) {
  const exists = videos.some((v) => v.slug === current);
  if (!exists) {
    const j = data.job && data.job.slug === current ? data.job : null;
    if (j) return updateJobOnly(j) || renderWaiting(j);
    $("#main").innerHTML = `<div class="empty">Video “${esc(current)}” not found.</div>`; return;
  }
  const v = videos.find((x) => x.slug === current);
  const sig = [v.slug, v.stage, v.updated, v.job?.running, v.job?.ok, v.job?.id, videos.length].join("|");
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
let lastHash = location.hash;
window.addEventListener("hashchange", async () => {
  if (settingsDirty.on) {                        // unsaved settings: ask before another page replaces the form
    const want = location.hash;
    history.replaceState(null, "", lastHash);
    if (want === lastHash || !(await ask("Leave without saving?\n\nThe changes on this page are not saved yet.", { ok: "Leave", danger: true }))) return;
    settingsDirty.on = false;
    history.replaceState(null, "", want);
  }
  go(); lastHash = location.hash;
});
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
    case "usher": return act(() => post(`/api/usher/${s}`), "Independent check started");
    case "usher-fix": return act(() => post(`/api/usher-fix/${s}`), "Fix requested: the script is revised and the video is made again");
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

/* ------------------------------------------------------ comment replies */
// What makes the page draw again: new batches, a batch that changed state, an item marked. Texts the person is typing are not in it.
const replySig = () => replies.batches.map((b) => [b.id, b.status, b.items.map((i) => [i.id, i.status, i.lead, i.note, !!i.reply])]);
const REPLY_STATUS_LABEL = { draft: "To reply", done: "Posted", skipped: "Skipped" };

function replyCard(b, it) {
  const k = `reply:${b.id}:${it.id}`, text = keep[k] ?? it.reply ?? "";
  const bad = (it.problems || []).length > 0, off = it.status !== "draft";
  const issues = [...(it.problems || []).map((x) => `<li class="bad-tx">${esc(x)}</li>`), ...(it.warnings || []).map((x) => `<li class="muted">${esc(x)}</li>`)].join("");
  return `<div class="rp ${it.lead ? "lead" : ""} ${off ? "off" : ""}" data-b="${esc(b.id)}" data-i="${it.id}">
    <div class="rp-top">${it.lead ? `<span class="pill">Possible candidate</span>` : ""}<span class="muted small">${esc(REPLY_STATUS_LABEL[it.status] || "")}</span></div>
    <blockquote class="rp-comment">${esc(it.comment)}</blockquote>
    ${it.why ? `<div class="muted small rp-why">${esc(it.why)}</div>` : ""}
    ${it.note ? `<div class="rp-note">${esc(it.note)}</div>` : ""}
    <textarea data-rtext rows="${Math.max(2, Math.min(6, Math.ceil((text.length || 60) / 70)))}" placeholder="Write the reply here, or leave it empty." ${off ? "disabled" : ""}>${esc(text)}</textarea>
    <ul class="rp-issues">${issues}</ul>
    <div class="row rp-act"><span class="cnt ${cntState(it.count, it.limit)}" data-rcnt title="${it.count} of ${it.limit} characters">${cntHtml(it.count, it.limit)}</span>
      <span class="grow"></span>
      <button class="btn small" data-ract="copy" ${bad || !text.trim() ? "disabled" : ""}>${copyLabel()}</button>
      ${it.status === "draft"
        ? `<button class="btn small primary" data-ract="done" ${text.trim() ? "" : "disabled"}>Mark as posted</button><button class="btn small ghost" data-ract="skipped">Skip</button>`
        : `<button class="btn small ghost" data-ract="draft">Undo</button>`}</div></div>`;
}

function replyBatch(b) {
  const items = b.items.slice().sort((x, y) => (y.lead && y.status === "draft") - (x.lead && x.status === "draft") || x.id - y.id);
  const leads = b.items.filter((i) => i.lead).length, todo = b.items.filter((i) => i.status === "draft" && i.reply).length;
  const head = `<div class="card-top"><h2>${esc(b.platformName)}<span class="muted small"> · ${esc(b.at)}</span></h2>
      <button class="btn small ghost" data-ract="delete-batch" data-b="${esc(b.id)}">Remove</button></div>
    ${b.post ? `<details class="rp-post"><summary class="muted small">The post they commented on</summary><pre>${esc(b.post)}</pre></details>` : ""}`;
  if (b.status === "writing") return `<section class="card">${head}<p class="muted">${AGENT} is writing ${b.items.length} repl${b.items.length === 1 ? "y" : "ies"}…</p></section>`;
  if (b.status === "failed") return `<section class="card">${head}<div class="empty small">The replies could not be written. Remove this and try again.</div></section>`;
  return `<section class="card">${head}
    <p class="muted" style="margin-top:0">${b.items.length} comment${b.items.length === 1 ? "" : "s"} · ${leads ? `<b>${leads} possible candidate${leads === 1 ? "" : "s"}</b> at the top · ` : ""}${todo} repl${todo === 1 ? "y" : "ies"} to post by hand</p>
    <div class="rp-list">${items.map((it) => replyCard(b, it)).join("")}</div></section>`;
}

function renderReplies(job) {
  const busy = job && job.running;
  $("#main").innerHTML = `
    <div class="head"><div><div class="eyebrow">Replies</div><h1>Replies to comments</h1>
      <div class="sub">Paste real comments. ${AGENT} drafts a reply for each in your voice and marks possible candidates. You post them yourself.</div></div>
      <button class="btn primary" data-ract="new" ${busy ? "disabled" : ""}>+ Paste comments</button></div>
    ${job && (job.running || job.ok === false) ? jobBox(job) : ""}
    ${replies.batches.length ? replies.batches.map(replyBatch).join("")
      : `<div class="empty">No comments yet. Click “+ Paste comments” and paste the comments of one post.</div>`}`;
}

$("#replyForm").addEventListener("submit", async (e) => {
  if (e.submitter?.value !== "ok") return;
  e.preventDefault();
  const f = e.target;
  try {
    await post("/api/replies/draft", { platform: f.platform.value, post: f.post.value, comments: f.comments.value });
    $("#replyDlg").close(); f.reset(); toast(`${AGENT} is writing the replies…`); refresh(true);
  } catch (err) { toast(err.message, true); }
});

document.addEventListener("input", (e) => {
  const t = e.target.closest("[data-rtext]"); if (!t) return;
  const c = t.closest(".rp"); keep[`reply:${c.dataset.b}:${c.dataset.i}`] = t.value;
  for (const b of c.querySelectorAll('[data-ract="copy"], [data-ract="done"]')) b.disabled = !t.value.trim();
});
document.addEventListener("change", async (e) => {      // saved when the person leaves the box; only that card is updated
  const t = e.target.closest("[data-rtext]"); if (!t) return;
  const c = t.closest(".rp"), k = `reply:${c.dataset.b}:${c.dataset.i}`;
  try {
    const r = await post(`/api/replies/${encodeURIComponent(c.dataset.b)}/item`, { item: +c.dataset.i, reply: t.value });
    delete keep[k];
    const it = replies.batches.find((x) => x.id === c.dataset.b)?.items.find((x) => x.id === +c.dataset.i);
    if (it) Object.assign(it, r.item);
    c.querySelector(".rp-issues").innerHTML = [...r.item.problems.map((x) => `<li class="bad-tx">${esc(x)}</li>`), ...r.item.warnings.map((x) => `<li class="muted">${esc(x)}</li>`)].join("");
    const n = c.querySelector("[data-rcnt]"); n.className = `cnt ${cntState(r.item.count, r.item.limit)}`; n.innerHTML = cntHtml(r.item.count, r.item.limit);
    c.querySelector('[data-ract="copy"]').disabled = r.item.problems.length > 0 || !t.value.trim();
  } catch (err) { toast(err.message, true); }
});

document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-ract]"); if (!b || b.disabled) return;
  const c = b.closest(".rp"), bid = c?.dataset.b || b.dataset.b, item = c ? +c.dataset.i : 0;
  switch (b.dataset.ract) {
    case "new": { const f = $("#replyForm"); return $("#replyDlg").showModal(), f.comments.focus(); }
    case "copy": await navigator.clipboard.writeText(c.querySelector("[data-rtext]").value.trim()); return copied(b);
    case "done": case "skipped": case "draft":
      return act(() => post(`/api/replies/${encodeURIComponent(bid)}/item`, { item, status: b.dataset.ract }));
    case "delete-batch":
      if (!(await ask("Remove these comments and replies?\n\nNothing was posted from here, so nothing else changes.", { ok: "Remove", danger: true }))) return;
      return act(() => post(`/api/replies/${encodeURIComponent(bid)}/delete`), "Removed");
  }
});

/* ------------------------------------------------------- plan actions */

function setPlatforms(list) {
  document.querySelectorAll("#platformChecks input").forEach((c) => (c.checked = list.includes(c.value)));
}
function openPlanDlg(it = {}, title = "Add topic") {
  $("#platformChecks").innerHTML = PLATFORMS.map(([k, l]) =>
    `<label class="check"><input type="checkbox" name="platforms" value="${k}"><span>${PF_SVG[k]}${l}</span></label>`).join("");
  const f = $("#planForm"); f.reset();
  $("#planDlgTitle").textContent = title;
  f.pid.value = it.id || ""; f.topic.value = it.topic || ""; f.type.value = it.type || "short";
  f.date.value = it.date || ""; f.url.value = it.url || ""; f.status.value = it.status || "idea"; f.notes.value = it.notes || "";
  setPlatforms(it.platforms || DEFAULT_PLATFORMS[f.type.value]);
  f.dataset.fromSuggestion = it._suggestion || "";
  $("#planDlg").showModal();
}
$("#planForm").type.addEventListener("change", (e) => { if (!$("#planForm").pid.value) setPlatforms(DEFAULT_PLATFORMS[e.target.value]); });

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
    $("#suggestDlg").close(); toast(`${AGENT} is reading the fact sources…`); refresh(true);
  } catch (err) { toast(err.message, true); }
});

document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-pact]"); if (!b || b.disabled) return;
  const item = () => plan.items.find((i) => i.id === b.dataset.id);
  const sugg = () => (plan.suggestions.items || [])[+b.dataset.i];
  switch (b.dataset.pact) {
    case "filter": planFilter = b.dataset.f; pageSig = ""; return refresh(false);
    case "view": planView = b.dataset.v; localStorage.setItem("cs-plan-view", planView); pageSig = ""; return refresh(false);
    case "sched-move": schedWeek = +b.dataset.n ? schedWeek + +b.dataset.n : 0; pageSig = ""; return refresh(false);
    case "cal-move": calMonth = b.dataset.m; pageSig = ""; return refresh(false);
    case "cal-add": return openPlanDlg({ date: b.dataset.date, platforms: DEFAULT_PLATFORMS.short }, "Add topic");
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
    case "batch-start": {
      if (!(await ask(`Make this week (${b.dataset.text})?\n\n${AGENT} writes each one and the dashboard makes the videos, one after another. About ${b.dataset.min} minutes: keep this computer on. Nothing is posted.`, { ok: "Make this week" }))) return;
      return act(() => post("/api/batch/start", { week: b.dataset.week }), "Making the week");
    }
    case "batch-stop": return act(() => post("/api/batch/stop"), "Stopping");
    case "ap-on": {
      const pfs = [...document.querySelectorAll("#apCard .ap-pf:checked")].map((x) => x.value);
      if (!pfs.length) return notice("Tick at least one platform first.");
      const lines = pfs.map((p) => { const r = (apInfo.platforms || []).find((x) => x.platform === p); return `• ${PF_NAME[p] || p}: ${r ? r.account : p}`; }).join("\n");
      if (!(await ask(`Turn on Autopilot for these accounts?\n\n${lines}\n\nFrom now on Client Studio writes, makes, schedules and posts by itself, with no person in between. Every normal check still applies, a platform that fails is blocked, and “Pause all” takes back everything that has not started. Posts are public on these accounts and cannot be taken back by Client Studio.`, { ok: "Turn on Autopilot" }))) return;
      return act(() => post("/api/autopilot/enable", { platforms: pfs }), "Autopilot is on");
    }
    case "ap-off": {
      if (!(await ask("Turn Autopilot off?\n\nConfirmed posts that have not started stay as they are. Use “Pause all” to take them back.", { ok: "Turn off" }))) return;
      return act(() => post("/api/autopilot/disable"), "Autopilot is off");
    }
    case "ap-pause": return act(() => post("/api/autopilot/pause", { on: true }), "Paused: confirmations that had not started were taken back");
    case "ap-resume": return act(() => post("/api/autopilot/pause", { on: false }), "Autopilot is running again");
    case "ap-run": return act(() => post("/api/autopilot/run"), "Autopilot is filling and making the week");
    case "ap-unblock": return act(() => post("/api/autopilot/unblock", { platform: b.dataset.pf }), "Switched on again");
    case "batch-continue": return act(() => post("/api/batch/continue"), "Continuing");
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
      if (!list.length || !(await ask(`Add all ${list.length} topics to the plan, with their dates?\n\nNothing is written or posted yet: each one waits for you to click Start, or for “Make this week”.`, { ok: `Add ${list.length} topics` }))) return;
      return act(async () => {
        for (const s of list) {
          const type = TYPES[s.type] ? s.type : "short";
          await post("/api/plan", { topic: s.topic, type, url: s.url, notes: s.why, date: s.date || "", status: "idea",
                                    platforms: DEFAULT_PLATFORMS[type] });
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
const isSlide = (key) => /^s[1-7]$/.test(key);
const limitOf = (key) => (isX(key) ? 280 : isSlide(key) ? 160 : key === "caption" ? 2200 : key === "linkedin" ? 3000 : 5000);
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
    <textarea data-pkey="${esc(spec.key)}" rows="${isSlide(spec.key) ? 4 : spec.key === "caption" ? 9 : isX(spec.key) ? (spec.key === "reply" ? 2 : 7) : 12}" ${isSlide(spec.key) ? `placeholder="Headline (5 words or less)&#10;Key word (one word of the headline)&#10;One short line"` : ""}>${esc(text)}</textarea></div>`;
}

function slidesCard(d, dirty, running) {
  const im = d.images || { files: [] }, has = im.files.length > 0;
  const status = !has ? `<p class="muted">The pictures are made from the text above, in the same look as the Shorts (1080 × 1350, the 4:5 feed size). It takes about a minute.</p>`
    : im.stale ? `<div class="checks-box warn"><b>The text changed after these pictures were made.</b> Make them again before you post.</div>`
    : `<p class="muted">Made ${esc(im.made || "")}. Click a slide to see it full size.</p>`;
  return `<section class="card"><h2>Slides</h2>${status}
    ${has ? `<div class="slides">${im.files.map((u, i) => `<a href="${esc(u)}" target="_blank" rel="noopener noreferrer" title="Slide ${i + 1}"><img src="${esc(u)}" alt="Slide ${i + 1}" loading="lazy"></a>`).join("")}</div>` : ""}
    <div class="row" style="margin-top:12px">
      <button class="btn ${has && !im.stale ? "" : "primary"}" data-xact="images" ${running || dirty || d.problems.length ? "disabled" : ""}
        title="${d.problems.length ? "Fix the problems first" : dirty ? "Save your edits first" : ""}">${has ? "Make the slides again" : "Make the slides"}</button>
      ${has ? `<button class="btn ghost" data-xact="open-slides">Open folder</button>` : ""}</div></section>`;
}

/* Hold for review: a person keeps a Short or post unpublished (no Publish, no time in the schedule) until it has been looked at */
function holdBar(kind, slug, hold, title) {
  const at = `data-hact="${hold ? "release" : "hold"}" data-kind="${kind}" data-slug="${esc(slug)}" data-title="${esc(title || slug)}"`;
  return hold ? `<div class="hold-bar on" role="status"><span><b>On hold for review</b> since ${esc(hold.at)}. It cannot be published or scheduled.${hold.note ? ` ${esc(hold.note)}` : ""}</span>
      <button class="btn small" ${at}>Release</button></div>`
    : `<div class="hold-bar"><span class="muted small">Keep it unpublished until someone has reviewed it.</span><button class="btn small ghost" ${at}>Hold for review</button></div>`;
}
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-hact]"); if (!b) return;
  const on = b.dataset.hact === "hold", name = b.dataset.title;
  if (!(await ask(on ? `Hold “${name}” for review?\n\nIt cannot be published or given a time in the schedule until you release it. Nothing else changes.`
    : `Release “${name}”?\n\nIt can be published and scheduled again.`, { ok: on ? "Hold for review" : "Release" }))) return;
  act(() => post("/api/hold", { kind: b.dataset.kind, slug: b.dataset.slug, hold: on }), on ? "On hold for review" : "Released");
});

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
    ${d.meta && d.content ? holdBar("post", d.slug, d.meta.hold, d.title) : ""}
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
    ${d.type === "carousel" ? slidesCard(d, dirty, running) : ""}
    <section class="card"><h2><span class="n">2</span>Facts &amp; sources</h2>
      <table class="facts"><thead><tr><th>Claim</th><th>Source</th></tr></thead><tbody>${facts || `<tr><td colspan="2" class="muted">No facts listed.</td></tr>`}</tbody></table>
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
    case "images": return act(() => post(`/api/post/${s}/images`), "Making the slides…");
    case "open-slides": return act(() => post(`/api/post/${s}/open-folder`));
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



/* ------------------------------------------------- post to social media */
let ready = [];
let pubInfo = { platforms: [], test: false };       // platforms with a connected account (publish.py)
const pubOn = (pf) => pubInfo.platforms.includes(pf);
const PF_NAME = Object.fromEntries(PLATFORMS.map(([k, l]) => [k, l]));
const PF_HINT = {
  youtube: "Upload the video as a Short. Paste the title and the description. Set “Altered or synthetic content” to Yes.",
  tiktok: "Upload the video, paste the caption, and turn on the “AI-generated content” label.",
  instagram: "Post as a Reel, paste the caption, and add the “AI info” label.",
  facebook: "Post the Reel or the text, and add the AI label where Facebook offers it.",
  x: "Post ONE of the options, then reply to it with the link reply.",
  linkedin: "Paste the post. Mention it was made with AI help if you add media.",
};
const pendingCount = (pf) => ready.reduce((n, it) => n + Object.entries(it.platforms).filter(([k, p]) => (!pf || k === pf) && !p.posted).length, 0);

/* publishing a Short to the platforms that can be connected */
const PUB_TEXT_PF = ["x", "linkedin"];              // posts without a video: only through Buffer
const PUB_SITE = { instagram: "Meta", facebook: "Meta", youtube: "YouTube" };      // the others go through Buffer
const pubSite = (pf) => PUB_SITE[pf] || "Buffer";
const PUB_BUSY = { preparing: "Preparing…", uploading: "Sending it to the platform…", processing: "processing", publishing: "Publishing…" };
const pubBusy = (pf, status) => status === "processing" ? (PUB_SITE[pf] ? `${PUB_SITE[pf]} is processing the video…` : "Buffer is sending it…") : PUB_BUSY[status];
/* The Publish button is on every platform; it works only where an API is connected. off = why it does not. */
function pubState(pf, it) {
  if (phoneInfo?.blocked) return { off: "Publishing works only on the computer itself" };
  if (it.hold) return { off: "On hold for review. Release the hold on the Short or post page to publish it" };
  if (it.type === "carousel") return { off: "Carousels are posted by hand: download the 7 slides and paste the caption" };
  if (!pubOn(pf)) return { off: `${PF_NAME[pf]} is not connected yet`, link: `<a class="small" href="#/settings/connections">Connect it in Settings →</a>` };
  if (it.kind !== "short" && !PUB_TEXT_PF.includes(pf)) return { off: `Text posts for ${PF_NAME[pf]} are posted by hand` };
  const status = it.platforms[pf].publish?.status;
  return PUB_BUSY[status] || status === "unknown" ? { off: "See the message below" } : {};
}
function pubRow(id, pf, v) {
  const p = v.publish;
  if (!p) return "";
  const btn = (act, label) => pubOn(pf) ? `<button class="btn small" data-ract="${act}" data-id="${esc(id)}" data-pf="${pf}">${label}</button>` : "";
  const link = /^https:\/\//.test(p.link || "") ? `<a class="small" href="${esc(p.link)}" target="_blank" rel="noopener">See the post ↗</a>` : "";
  if (PUB_BUSY[p.status]) return `<div class="pub-row run" role="status"><span class="spin"></span><span>${pubBusy(pf, p.status)} <span class="muted">${esc(p.account)}</span></span></div>`;
  if (p.status === "published") return `<div class="pub-row ok"><span>Published by Client Studio on ${esc(p.account)}.</span>${link}</div>`;
  if (v.posted) return "";
  if (p.status === "unknown") return `<div class="pub-row stop"><span><b>Not certain whether it was posted.</b> ${esc(p.error)} Look at ${esc(p.account)}: if the post is there, click “Mark as posted”.</span>
    ${btn("pub-check", "Check again")}${btn("pub-not-there", "It is not there")}</div>`;
  return `<div class="pub-row stop"><span><b>Not posted.</b> ${esc(p.error)}</span>${p.retry ? btn("pub-retry", "Try again") : ""}</div>`;
}

/* green box on top of the page: what was published in the last 24 hours, until it is closed */
const PUB_SEEN = "cs-pub-seen";
const pubSeen = () => { try { return JSON.parse(localStorage.getItem(PUB_SEEN)) || []; } catch { return []; } };
function pubDone(pf) {
  const seen = pubSeen(), since = Date.now() - 864e5;
  return ready.map((it) => {
    const pfs = [pf].filter((k) => {
      const v = it.platforms[k];
      return v?.posted && v.publish?.status === "published" && new Date(v.posted.replace(" ", "T")) > since
        && !seen.includes(`${it.slug}|${k}|${v.posted}`);
    });
    if (!pfs.length) return "";
    const links = pfs.map((k) => [k, it.platforms[k].publish.link]).filter(([, l]) => /^https:\/\//.test(l || ""));
    return `<div class="auto-box ok pub-done" role="status">
      <span class="pub-done-tx"><b>✓ Published on ${pfs.map((k) => PF_NAME[k]).join(" and ")}.</b> ${esc(it.title)}${pubInfo.test ? " (test mode: nothing is really online)" : ""}</span>
      ${links.map(([k, l]) => `<a class="btn small" href="${esc(l)}" target="_blank" rel="noopener">See it on ${PF_NAME[k]} ↗</a>`).join("")}
      <button class="btn small ghost" data-ract="pub-close" data-pf="${pf}" data-id="${esc(`${it.kind}:${it.slug}`)}">Close</button></div>`;
  }).join("");
}

let pub = null;                     // the open publish window: {confirmId, platforms, problems, title}
async function openPublish(it, btn, only) {        // only: the platform whose page the button is on; the others can be ticked too
  const label = btn.textContent;
  btn.disabled = true; btn.textContent = it.kind === "short" ? "Checking the video…" : "Checking the text…";
  try { pub = await post("/api/publish/prepare", { kind: it.kind, slug: it.slug }); }
  catch (e) { return toast(e.message, true); }
  finally { btn.disabled = false; btn.textContent = label; }
  $("#pubTitle").textContent = pub.video ? "Publish this Short" : "Publish this post";
  $("#pubSub").textContent = pub.title;
  $("#pubBody").innerHTML = `${pubInfo.test ? `<div class="notice">Test mode: this goes to pretend accounts on this computer, not to the internet.</div>` : ""}
    ${pub.problems.map((x) => `<p class="pub-bad">${esc(x)}</p>`).join("")}
    <div class="${pub.video ? "pub-grid" : ""}">${pub.video ? `<video controls preload="metadata" src="/api/publish/preview/${esc(pub.confirmId)}.mp4"></video>` : ""}
    <div>${Object.entries(pub.platforms).sort(([a], [b]) => (b === only) - (a === only)).map(([k, p]) => `<fieldset class="pub-pf" data-pf="${k}">
      <label class="pub-pick"><input type="checkbox" name="pf" value="${k}" ${p.blocked ? "disabled" : k === only ? "checked" : ""}>${pfIcon(k)}<b>${esc(PF_NAME[k])}</b><span class="muted">${esc(p.account)}</span></label>
      ${p.blocked ? `<p class="muted">${esc(p.blocked)}</p>` : `${k === "youtube" ? `<label class="pub-title">Title<input name="title" maxlength="100" value="${esc(p.title)}"></label>` : ""}
      ${k === "youtube" ? `<label class="pub-title" for="pubDesc">Description</label>` : ""}
      ${p.options?.length > 1 ? `<div class="pub-opts" role="group" aria-label="Choose one of the texts">${p.options.map((o, i) => `<button type="button" class="btn small ${i ? "" : "primary"}" aria-pressed="${!i}" data-pubopt="${i}">Option ${i + 1}</button>`).join("")}</div>` : ""}
      <textarea rows="6" data-main ${k === "youtube" ? `id="pubDesc"` : `aria-label="${esc(PF_NAME[k])} caption"`}>${esc(p.caption)}</textarea>
      ${k === "youtube" ? `<p class="muted">Goes public as soon as YouTube has processed it. Audience: not made for kids.</p>` : ""}
      ${k === "x" ? `<label class="pub-title" for="pubReply">First reply, with the link</label><textarea rows="3" id="pubReply">${esc(p.reply)}</textarea>` : ""}
      ${k === "linkedin" && pub.video ? `<p class="muted">LinkedIn offers no AI label here, so the text itself has to say it.</p>` : ""}
      <div class="pub-notes">${p.problems.map((x) => `<p class="pub-bad">${esc(x)}</p>`).join("")}${p.warnings.map((x) => `<p class="muted">Check: ${esc(x)}</p>`).join("")}</div>`}
    </fieldset>`).join("")}</div></div>
    <p class="pub-ai">AI-content label: <b>on</b>${pub.platforms.linkedin ? " wherever the platform has one (not LinkedIn)" : " for every platform"}.</p>`;
  $("#pubErr").hidden = true;
  pubButton();
  $("#pubDlg").showModal();
  $("#pubCancel").focus();
}
const pubPicked = () => [...document.querySelectorAll("#pubBody input[name=pf]:checked")].map((x) => x.value);
function pubButton() {
  const names = pubPicked().map((k) => PF_NAME[k]);
  $("#pubOk").textContent = names.length ? `Publish to ${names.join(", ").replace(/, ([^,]*)$/, " and $1")}` : "Choose a platform";
  $("#pubOk").disabled = !names.length || pub.problems.length > 0;
}
$("#pubBody").addEventListener("change", (e) => { if (e.target.name === "pf") pubButton(); });
$("#pubBody").addEventListener("input", (e) => {            // the server checks the new text again before publishing
  if (e.target.tagName === "TEXTAREA" || e.target.name === "title") { $(".pub-notes", e.target.closest(".pub-pf")).innerHTML = ""; $("#pubErr").hidden = true; }
});
$("#pubBody").addEventListener("click", (e) => {            // X: one of the texts
  const b = e.target.closest("[data-pubopt]"); if (!b) return;
  for (const x of b.parentElement.children) { x.classList.toggle("primary", x === b); x.setAttribute("aria-pressed", x === b); }
  const box = b.closest(".pub-pf"), t = $("[data-main]", box);
  t.value = pub.platforms[box.dataset.pf].options[+b.dataset.pubopt].text;
  t.dispatchEvent(new Event("input", { bubbles: true }));
});
$("#pubForm").addEventListener("submit", (e) => { if (e.submitter !== $("#pubCancel")) e.preventDefault(); });
$("#pubDlg").addEventListener("close", () => { $("#pubBody").innerHTML = ""; pub = null; });
$("#pubOk").addEventListener("click", async () => {
  const platforms = pubPicked(), captions = {};
  for (const k of platforms) captions[k] = $(`.pub-pf[data-pf="${k}"] [data-main]`, $("#pubBody")).value;
  $("#pubOk").disabled = true; $("#pubErr").hidden = true;
  try {
    await post("/api/publish/start", { confirmId: pub.confirmId, platforms, captions,
      title: $("#pubBody input[name=title]")?.value, reply: $("#pubReply")?.value });
    $("#pubDlg").close();
    toast("Publishing started");
    await refresh(true);
  } catch (e) {
    $("#pubErr").textContent = e.message; $("#pubErr").hidden = false;
    if (pub) pubButton();
  }
});

function readyCard(it, pf) {
  const v = it.platforms[pf], id = `${it.kind}:${it.slug}`, st = pubState(pf, it), busy = PUB_BUSY[v.publish?.status];
  const at = `data-id="${esc(id)}" data-pf="${pf}"`;
  return `<section class="card rcard ${v.posted ? "done" : ""} ${justMarked === `${id}|${pf}` ? "just" : ""}">
    <div class="rhead"><div><span class="type">${esc(TYPES[it.type] || it.type)}</span>
        <h2>${esc(it.title)}</h2><a class="small" href="#/${esc(it.route)}">Open ${it.kind === "short" ? "Short" : "post"} →</a>
        <div class="row" style="margin-top:14px">
          ${v.posted ? `<span class="done-note"><svg class="tick" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>Posted ${esc(v.posted)}</span>
              <button class="btn small ghost" data-ract="unmark" ${at}>Undo</button>`
            : `<button class="btn primary" data-ract="publish" ${at} ${st.off ? "disabled" : ""}>Publish to ${esc(PF_NAME[pf])}…</button>
              ${busy ? "" : `<button class="btn" data-ract="mark" ${at}>Mark as posted</button>`}`}</div>
        ${!v.posted && st.off ? `<p class="hint muted">${esc(st.off)}. ${st.link || ""}</p>` : ""}</div>
      ${it.video ? `<div class="rvid"><video controls preload="metadata" src="${esc(it.video)}"></video>
        <a class="btn small" href="${esc(it.video)}" download="${esc(it.slug)}.mp4">Download video</a></div>` : ""}</div>
    ${pubRow(id, pf, v)}
    ${it.hold && !v.posted ? `<div class="hold-note"><span class="slot-chip slot-held">On hold for review</span> <span class="muted small">Not published and no time scheduled.${it.hold.note ? ` ${esc(it.hold.note)}` : ""}</span></div>` : v.posted ? "" : slotRow(it, pf)}
    ${(it.images || []).length ? `<div class="slides small">${it.images.map((u, i) => `<a href="${esc(u)}" download="${esc(it.slug)}-slide-${i + 1}.png" title="Download slide ${i + 1}"><img src="${esc(u)}" alt="Slide ${i + 1}" loading="lazy"></a>`).join("")}</div>
      <p class="muted small">Post the 7 slides as one Instagram carousel, in this order. Click a slide to download it.</p>` : it.type === "carousel" ? `<p class="hint muted">The slides are not made yet. Open the post and click “Make the slides”.</p>` : ""}
    <div class="rtexts">${v.texts.map((t, i) => `<div class="rtext"><div class="rtext-h">${esc(t.label)}
        <button class="btn small" data-ract="copy" ${at} data-i="${i}">${copyLabel()}</button></div>
        <pre>${esc(t.text)}</pre></div>`).join("")}</div>
  </section>`;
}

let justMarked = "";
function renderSocial() {
  const pf = route.pf, here = ready.filter((it) => it.platforms[pf]);
  const open = here.filter((it) => !it.platforms[pf].posted), done = here.filter((it) => it.platforms[pf].posted);
  const auto = pubOn(pf);
  $("#main").innerHTML = `
    <div class="head"><div><div class="eyebrow">Post to Social Media</div><h1 class="pf-title">${pfIcon(pf)}${esc(PF_NAME[pf])}</h1>
      <div class="sub">${auto ? "Publish from here, or post by hand and mark it as posted." : "Copy the text, post it by hand, then mark it as posted."}</div></div>
      <span class="badge ${auto ? "ready" : ""}">${auto ? "Connected" : "By hand"}</span></div>
    ${pubDone(pf)}
    <div class="notice"><b>By hand:</b> ${esc(PF_HINT[pf])}</div>
    ${open.map((it) => readyCard(it, pf)).join("")
      || `<div class="empty small">${done.length ? "Everything here is posted." : "Nothing for this platform yet. Approve a Short or a post and it shows up here."}</div>`}
    ${done.length ? `<details class="done-list"><summary>Posted (${done.length})</summary>${done.map((it) => readyCard(it, pf)).join("")}</details>` : ""}`;
}

document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-ract]"); if (!b || b.disabled) return;
  const [kind, slug] = (b.dataset.id || ":").split(":");
  const it = ready.find((x) => x.kind === kind && x.slug === slug);
  switch (b.dataset.ract) {
    case "copy": {
      const t = it?.platforms[b.dataset.pf]?.texts[+b.dataset.i]; if (!t) return;
      await navigator.clipboard.writeText(t.text); return copied(b);
    }
    case "mark":
      if (!(await ask(`Mark “${it.title}” as posted on ${PF_NAME[b.dataset.pf]}?\n\nThis only records it here. Nothing is posted by the dashboard.`, { ok: "Mark as posted" }))) return;
      justMarked = `${b.dataset.id}|${b.dataset.pf}`;
      setTimeout(() => { justMarked = ""; }, 2500);
      return act(() => post("/api/ready/mark", { kind, slug, platform: b.dataset.pf, posted: true }), `Marked as posted on ${PF_NAME[b.dataset.pf]}`);
    case "publish": return openPublish(it, b, b.dataset.pf);
    case "pub-close":
      localStorage.setItem(PUB_SEEN, JSON.stringify([...pubSeen(),
        `${slug}|${b.dataset.pf}|${it.platforms[b.dataset.pf].posted}`].slice(-100)));
      pageSig = ""; return refresh(false);
    case "pub-retry":
      if (!(await ask(`Try again: publish “${it.title}” on ${PF_NAME[b.dataset.pf]}?\n\nSame content and account (${it.platforms[b.dataset.pf].publish.account}) as you confirmed before.`, { ok: "Publish" }))) return;
      return act(() => post("/api/publish/retry", { kind, slug, platform: b.dataset.pf }), "Trying again");
    case "pub-check": return act(() => post("/api/publish/check", { kind, slug, platform: b.dataset.pf }), `Asking ${pubSite(b.dataset.pf)}`);
    case "pub-not-there":
      if (!(await ask(`Is “${it.title}” really not on ${PF_NAME[b.dataset.pf]}?\n\nLook at ${it.platforms[b.dataset.pf].publish.account} first. If the post is there and you publish again, it can appear twice.`, { ok: "It is not there", danger: true }))) return;
      return act(() => post("/api/publish/not-there", { kind, slug, platform: b.dataset.pf }), "Noted. You can try again now.");
    case "unmark":
      return act(() => post("/api/ready/mark", { kind, slug, platform: b.dataset.pf, posted: false }), "Undone");
  }
});



/* ------------------------------------------------------------ settings */
let settings = null, settingsInfo = {};
let builtinRules = [];            // [{id, text, auto, locked}] from the server (rules.py)
const DEFAULT_SPEECH_VOICES = [
  { id: "en-GB-OliverNeural", label: "Oliver (British, male, default)" },
  { id: "en-GB-HollieNeural", label: "Hollie (British, female)" },
];
let speechVoices = DEFAULT_SPEECH_VOICES;
const speechVoiceLabel = (id) => speechVoices.find((v) => v.id === id)?.label || id || DEFAULT_SPEECH_VOICES[0].label;

async function loadSettings() {
  const r = await api("/api/settings");
  settings = r.settings; settingsInfo = r.info; builtinRules = r.builtinRules;
  if (Array.isArray(r.speechVoices) && r.speechVoices.length) speechVoices = r.speechVoices;
  $("#brandSub").textContent = settings.client.brand;
}

const SET_PAGES = {
  user: ["User & rules", "Used in every AI prompt and in the automatic checks."],
  agent: ["AI agent", "Which AI writes scripts, posts and topic ideas, and how it signs in."],
  connections: ["Connections", "Accounts that Client Studio may publish to, after you confirm each post."],
  mobile: ["Mobile access", "Open this dashboard on a phone at home."],
};
const saveBar = `<div class="savebar"><span class="muted small" id="setState">No changes</span>
  <button type="button" class="btn ghost" data-sact="discard">Discard</button>
  <button type="submit" class="btn primary">Save settings</button></div>`;

function renderSettingsPage() {
  if (route.tab === "setup") return loadSetup();
  if (!settings) { $("#main").innerHTML = skeletonHtml(); return; }
  const [title, sub] = SET_PAGES[route.tab];
  const body = { user: userPage, agent: agentPage, connections: () => metaCard() + tubeCard() + bufferCard(), mobile: phoneCard }[route.tab]();
  $("#main").innerHTML = `<div class="head"><div><div class="eyebrow">Settings</div><h1>${esc(title)}</h1><div class="sub">${esc(sub)}</div></div></div>${body}`;
  if (route.tab === "agent") { if (!agentsInfo) loadAgents(); loadModels(); }
  if (route.tab === "connections") { loadMeta(); loadTube(); loadBuffer(); }
  if (route.tab === "mobile") loadPhone();
}

function userPage() {
  const st = settings;
  return `<form id="setForm" autocomplete="off">
    <section class="card"><h2>User</h2>
      <div class="grid2">
        <label>Name<input name="cname" value="${esc(st.client.name)}" required></label>
        <label>Brand<input name="cbrand" value="${esc(st.client.brand)}" required></label>
      </div>
      <label>About the user <span class="muted small">(the AI reads this before writing anything)</span>
        <textarea name="cabout" rows="3" required>${esc(st.client.about)}</textarea></label>
    </section>

    <section class="card"><h2>Writing voice</h2>
      <p class="muted" style="margin-top:0">How scripts and posts should sound. The AI reads this every time. All fields are optional; the rules below always win.</p>
      <label>Who reads it <span class="muted small">(their situation and what they want to know)</span>
        <textarea name="vaudience" rows="3" maxlength="600" placeholder="e.g. Salespeople who think about working abroad and want straight answers first">${esc(st.voice.audience)}</textarea></label>
      <label>What the user stands for <span class="muted small">(one belief per line, about 3)</span>
        <textarea name="vbeliefs" rows="3" maxlength="1000" placeholder="e.g. People decide better when they know the facts first">${esc(st.voice.beliefs)}</textarea></label>
      <label>The user's own writing <span class="muted small">(2 or 3 real texts or replies; the AI copies the tone, not the content)</span>
        <textarea name="vexamples" rows="6" maxlength="3000" placeholder="Paste real texts, not made-up ones">${esc(st.voice.examples)}</textarea></label>
      <div class="grid2">
        <label>Words to use <span class="muted small">(one per line)</span>
          <textarea name="vuse" rows="7">${esc(st.voice.use.join("\n"))}</textarea></label>
        <label>Words to avoid <span class="muted small">(one per line)</span>
          <textarea name="vavoid" rows="7">${esc(st.voice.avoid.join("\n"))}</textarea></label>
      </div>
      <p class="muted small" style="margin-bottom:0">Words to avoid are checked automatically, also in other forms (unlock, unlocked): only the lines that use one are rewritten, once.
        This never stops a video. For words that must never appear, use “Extra blocked words” below.</p>
    </section>

    <section class="card"><h2>Video voice</h2>
      <p class="muted" style="margin-top:0">The speaking voice used for newly rendered Shorts. Existing finished videos are not changed or re-rendered.</p>
      <div class="voice-opts">${speechVoices.map((v) => `<label class="voice-opt"><input type="radio" name="speechVoice" value="${esc(v.id)}" ${(st.speechVoice || "en-GB-OliverNeural") === v.id ? "checked" : ""}>
        <span><b>${esc(v.label)}</b><span class="muted small"><code>${esc(v.id)}</code></span></span></label>`).join("")}</div>
    </section>

    <section class="card"><h2>Fact sources</h2>
      <p class="muted" style="margin-top:0">The AI starts from these pages when it suggests topics or writes without a link. Any public website works.
        Pages below an address are read too: <code>https://example.com/blog/</code> also covers its articles.</p>
      <div id="srcList">${st.sources.map((u) => srcRow(u)).join("")}</div>
      <button type="button" class="btn small" data-sact="add-src">+ Add page</button>
    </section>

    <section class="card"><h2>Rules</h2>
      <p class="muted" style="margin-top:0">Every script and post must follow the active rules.</p>
      <ul class="rule-list" id="ruleList">${builtinRules.map((r) => ruleRow(r, st.rules.removed.includes(r.id))).join("")}${st.rules.own.map((t) => ownRow(t)).join("")}</ul>
      <div class="rule-add"><input id="newRule" data-now maxlength="300" placeholder="e.g. Always mention that interviews are online" aria-label="New rule">
        <button type="button" class="btn" data-sact="add-rule">+ Add rule</button></div>
      <label style="margin-top:20px">Extra blocked words <span class="muted small">(one per line · checked automatically: a script or post that uses one is stopped)</span>
        <textarea name="blocked" rows="4" placeholder="e.g. guaranteed&#10;dream job&#10;get rich">${esc(st.blockedWords.join("\n"))}</textarea></label>
    </section>

    <section class="card"><h2>System</h2>
      <div class="sys">
        <div><span>Dashboard</span><b>${esc(settingsInfo.address)}</b> <span class="lock-tag">${phoneInfo?.running ? "this computer + home Wi-Fi" : "local only"}</span></div>
        <div><span>Voice for Shorts</span><b>${esc(speechVoiceLabel(st.speechVoice))}</b> <code>${esc(st.speechVoice || settingsInfo.voice)}</code></div>
        <div><span>Video engine</span><code>${esc(settingsInfo.engine)}</code></div>
        <div><span>Data folder</span><code>${esc(settingsInfo.data)}</code></div>
      </div>
    </section>
    ${saveBar}</form>`;
}
/* One rule. A built-in one that was removed stays in the list, struck through, so it can be put back. */
const ruleTag = (auto) => `<span class="rule-tag ${auto ? "auto" : ""}">${auto ? "Checked automatically" : "Told to the AI"}</span>`;
function ruleRow(r, removed) {
  return `<li class="rule ${removed ? "off" : ""}" data-rule="${esc(r.id)}"><span class="rule-tx">${esc(r.text)}</span>
    ${removed ? `<span class="rule-tag">Removed</span>` : r.id === "label" ? `<span class="rule-tag">Always on when publishing</span>` : ruleTag(r.auto)}
    ${r.locked ? `<span class="rule-lock muted small">Locked</span>`
      : `<button type="button" class="btn small ghost ${removed ? "" : "danger"}" data-sact="toggle-rule">${removed ? "Put back" : "Remove"}</button>`}</li>`;
}
const ownRow = (text) => `<li class="rule" data-own="${esc(text)}"><span class="rule-tx">${esc(text)}</span>${ruleTag(false)}
    <button type="button" class="btn small ghost danger" data-sact="del-rule">Remove</button></li>`;
function addRule() {
  const f = $("#newRule"), text = f.value.trim().replace(/\s+/g, " ");
  if (!text) { f.focus(); return; }
  if ([...document.querySelectorAll("#ruleList .rule-tx")].some((x) => x.textContent.toLowerCase() === text.toLowerCase())) return toast("That rule is already in the list.", true);
  $("#ruleList").insertAdjacentHTML("beforeend", ownRow(text));
  f.value = ""; f.focus(); settingsDirty();
}
document.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target.id === "newRule") { e.preventDefault(); addRule(); } });

function agentPage() {
  keyEdit = null;
  return `<form id="setForm" autocomplete="off">
    <section class="card" id="agentCard"><h2>AI agents</h2>
      <p class="muted" style="margin-top:0">Choose who writes. Each agent can sign in with the account on this computer (local agent) or with an API key.
        Every agent works in a separate folder; the dashboard keeps only the files it asked for, after checking them.</p>
      <div id="agentList">${agentRows()}</div>
      <div id="modelBox">${modelRow()}</div>
      <div id="agentJob"></div>
    </section>
    ${saveBar}</form>`;
}

// Connection to Instagram and Facebook (the server refuses /api/meta from a phone). Works at once, not with "Save settings".
let metaInfo = null, metaEdit = false;
function drawMeta() { const box = $("#metaCard"); if (box) box.outerHTML = metaCard(); }
async function loadMeta() {
  try { metaInfo = await api("/api/meta"); } catch (e) { metaInfo = { blocked: true }; }
  drawMeta();
}
function metaCard() {
  const m = metaInfo, wrap = (html) => `<section class="card" id="metaCard"><h2>Instagram + Facebook</h2>${html}</section>`;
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
    <p class="muted small">Nothing is posted without your confirmation: you click Publish, or confirm a time in advance and it posts by itself then.</p>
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
  b.disabled = true;
  try {
    if (what === "connect") { const r = await post("/api/meta/connect"); location.href = r.url; return; }
    metaInfo = await post(`/api/meta/${what === "forget" ? "disconnect" : what}`, { pageId: b.dataset.id, forgetApp: what === "forget" });
    drawMeta();
  } catch (err) { b.disabled = false; toast(err.message, true); }
});

// Connection to YouTube (/api/youtube), the same way
let tubeInfo = null, tubeEdit = false;
function drawTube() { const box = $("#tubeCard"); if (box) box.outerHTML = tubeCard(); }
async function loadTube() {
  try { tubeInfo = await api("/api/youtube"); } catch (e) { tubeInfo = { blocked: true }; }
  drawTube();
}
// a Client ID starts with the number of its project, so this opens the right one
const tubeApi = (id) => `https://console.cloud.google.com/apis/library/youtube.googleapis.com?project=${encodeURIComponent(id.split("-")[0])}`;
function tubeCard() {
  const m = tubeInfo, wrap = (html) => `<section class="card" id="tubeCard"><h2>YouTube</h2>${html}</section>`;
  if (!m) return wrap(`<p class="muted">Loading…</p>`);
  if (m.blocked) return wrap(`<p class="muted" style="margin-top:0">The connection is managed on the computer.</p>`);
  const note = m.note ? `<p class="meta-note ${m.note.ok ? "ok" : "bad"}" role="status">${esc(m.note.text)}</p>` : "";
  if (m.connected) return wrap(`${note}
    ${m.problem ? `<p class="bad-note">Needs reconnecting: ${esc(m.problem)}</p>` : ""}
    <div class="sys">
      <div><span>Channel</span><b>${esc(m.channel)}</b></div>
      ${m.since ? `<div><span>Connected since</span>${esc(m.since)}</div>` : ""}
    </div>
    <p class="muted small">Nothing is posted without your confirmation: you click Publish, or confirm a time in advance and it posts by itself then.</p>
    <div class="row">${m.problem && m.app ? `<button type="button" class="btn primary" data-tube="connect">Reconnect</button>` : ""}
      <button type="button" class="btn" data-tube="test">Test connection</button>
      <button type="button" class="btn ghost danger" data-tube="disconnect">Disconnect</button></div>`);
  if (m.app && !tubeEdit) return wrap(`${note}
    <p class="muted" style="margin-top:0">Click Connect, log in on google.com with the account that made the Google app, choose the channel and allow the access.
      Your password is typed only there; the dashboard never sees it.</p>
    <div class="sys"><div><span>Google app</span><code style="overflow-wrap:anywhere">${esc(m.app.id)}</code></div></div>
    <div class="row" style="margin-top:12px"><button type="button" class="btn primary" data-tube="connect">Connect</button>
      <a class="btn" href="${esc(tubeApi(m.app.id))}" target="_blank" rel="noopener noreferrer">Switch on the YouTube API ↗</a>
      <button type="button" class="btn ghost" data-tube="edit">Change app details</button>
      <button type="button" class="btn ghost danger" data-tube="forget">Remove app details</button></div>`);
  return wrap(`${note}
    <p class="muted" style="margin-top:0">Not connected. You need a Client ID and a Client secret from Google Cloud (free, about 5 minutes).
      The secret is encrypted on this computer and never shown again.</p>
    <p><a class="btn small" href="#/guide/youtube">How to get these two</a></p>
    <form id="tubeForm" autocomplete="off">
      <label>Client ID<input name="clientId" spellcheck="false" placeholder="….apps.googleusercontent.com" value="${esc(m.app?.id || "")}" required></label>
      <label>Client secret<input name="clientSecret" type="password" autocomplete="new-password" spellcheck="false" required></label>
      <div class="row"><button type="submit" class="btn primary">Save app details</button>
        ${tubeEdit ? `<button type="button" class="btn ghost" data-tube="cancel-edit">Cancel</button>` : ""}</div>
    </form>`);
}
document.addEventListener("submit", async (e) => {
  if (e.target.id !== "tubeForm") return;
  e.preventDefault();
  const f = e.target, btn = f.querySelector("[type=submit]");
  btn.disabled = true;
  try {
    tubeInfo = await post("/api/youtube/app", { clientId: f.clientId.value, clientSecret: f.clientSecret.value });
    tubeEdit = false; drawTube(); toast("App details saved");
  } catch (err) { btn.disabled = false; toast(err.message, true); }
});
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-tube]"); if (!b) return;
  const what = b.dataset.tube;
  if (what === "edit" || what === "cancel-edit") { tubeEdit = what === "edit"; drawTube(); return; }
  if (what === "disconnect" && !(await ask("Disconnect YouTube?\n\nThe saved access is deleted from this computer and taken back at Google. Videos that are already online stay online.", { ok: "Disconnect", danger: true }))) return;
  if (what === "forget" && !(await ask("Remove the app details?\n\nYou will need the Client secret again to connect.", { ok: "Remove", danger: true }))) return;
  b.disabled = true;
  try {
    if (what === "connect") { const r = await post("/api/youtube/connect"); location.href = r.url; return; }
    tubeInfo = await post(`/api/youtube/${what === "forget" ? "disconnect" : what}`, { forgetApp: what === "forget" });
    drawTube();
  } catch (err) { b.disabled = false; toast(err.message, true); }
});

// Connection to X, LinkedIn and TikTok through Buffer (/api/buffer): one key, pasted here
let bufferInfo = null;
function drawBuffer() { const box = $("#bufferCard"); if (box) box.outerHTML = bufferCard(); }
async function loadBuffer() {
  try { bufferInfo = await api("/api/buffer"); } catch (e) { bufferInfo = { blocked: true }; }
  drawBuffer();
}
function bufferCard() {
  const m = bufferInfo, wrap = (html) => `<section class="card" id="bufferCard"><h2>X + LinkedIn + TikTok <span class="muted small">through Buffer</span></h2>${html}</section>`;
  if (!m) return wrap(`<p class="muted">Loading…</p>`);
  if (m.blocked) return wrap(`<p class="muted" style="margin-top:0">The connection is managed on the computer.</p>`);
  const note = m.note ? `<p class="meta-note ${m.note.ok ? "ok" : "bad"}" role="status">${esc(m.note.text)}</p>` : "";
  const form = (label) => `<form id="bufferForm" autocomplete="off">
      <label>Buffer API key<input name="key" type="password" autocomplete="new-password" spellcheck="false" required></label>
      <div class="row"><button type="submit" class="btn primary">${label}</button></div></form>`;
  if (m.connected) return wrap(`${note}
    ${m.problem ? `<p class="bad-note">Needs a new key: ${esc(m.problem)}</p>${form("Save the new key")}` : ""}
    <div class="sys">${m.accounts.map((a) => `<div><span>${esc(PF_NAME[a.platform])}</span>${a.found.length > 1
      ? `<select data-bufpick="${a.platform}" aria-label="${esc(PF_NAME[a.platform])} account">${a.id ? "" : `<option value="">Choose the account…</option>`}${a.found.map((f) => `<option value="${esc(f.id)}" ${f.id === a.id ? "selected" : ""}>${esc(f.name)}</option>`).join("")}</select>`
      : a.name ? `<b>${esc(a.name)}</b>` : `<span class="muted">Not connected at Buffer</span>`}</div>`).join("")}
      ${m.since ? `<div><span>Connected since</span>${esc(m.since)}</div>` : ""}</div>
    <p class="muted small">Nothing is posted without your confirmation: you click Publish, or confirm a time in advance and it posts by itself then.</p>
    <div class="row"><button type="button" class="btn" data-buffer="test">Check again</button>
      <a class="btn" href="https://publish.buffer.com/" target="_blank" rel="noopener noreferrer">Open Buffer ↗</a>
      <button type="button" class="btn ghost danger" data-buffer="disconnect">Disconnect</button></div>`);
  return wrap(`${note}
    <p class="muted" style="margin-top:0">Not connected. Buffer is a posting service with a free plan for 3 accounts. Connect your accounts there, make an API key and paste it here.
      The key is encrypted on this computer and never shown again.</p>
    <p><a class="btn small" href="#/guide/buffer">How to get the key</a></p>${form("Save key")}`);
}
document.addEventListener("submit", async (e) => {
  if (e.target.id !== "bufferForm") return;
  e.preventDefault();
  const btn = e.target.querySelector("[type=submit]");
  btn.disabled = true;
  try {
    bufferInfo = await post("/api/buffer/app", { key: e.target.key.value });
    drawBuffer(); toast("Key saved");
  } catch (err) { btn.disabled = false; toast(err.message, true); }
});
document.addEventListener("change", async (e) => {
  const pf = e.target.dataset?.bufpick; if (!pf || !e.target.value) return;
  try { bufferInfo = await post("/api/buffer/choose", { platform: pf, account: e.target.value }); }
  catch (err) { toast(err.message, true); }
  drawBuffer();
});
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-buffer]"); if (!b) return;
  if (b.dataset.buffer === "disconnect" && !(await ask("Disconnect X, LinkedIn and TikTok?\n\nThe key is deleted from this computer. Posts that are already online stay online. Your Buffer account stays too.", { ok: "Disconnect", danger: true }))) return;
  b.disabled = true;
  try { bufferInfo = await post(`/api/buffer/${b.dataset.buffer}`, {}); drawBuffer(); }
  catch (err) { b.disabled = false; toast(err.message, true); }
});

// Mobile access over the home Wi-Fi: switched on/off and the code shown only on the computer (the server refuses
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
  const head = `<h2>Home Wi-Fi</h2>`;
  if (!p) return `<section class="card" id="phoneCard">${head}<p class="muted">Loading…</p></section>`;
  if (p.blocked) return `<section class="card" id="phoneCard">${head}<p class="muted" style="margin-top:0">You are on your phone.
    Mobile access and its code are managed on the computer.</p></section>`;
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
const srcRow = (u = "") => `<div class="src-row"><input name="src" type="url" value="${esc(u)}" placeholder="https://…">
  <button type="button" class="btn small ghost danger" data-sact="del-src" title="Remove">✕</button></div>`;

async function toggleRule(row) {
  const r = builtinRules.find((x) => x.id === row.dataset.rule), remove = !row.classList.contains("off");
  if (remove && !(await ask(`Remove this rule?\n\n${r.text}\n\n${r.auto ? "Its automatic check stops too. " : ""}You can put it back here at any time.`, { ok: "Remove rule", danger: true }))) return;
  row.outerHTML = ruleRow(r, remove);
  settingsDirty();
}
function settingsDirty(on = true) {
  const s = $("#setState"); if (s) { s.textContent = on ? "Unsaved changes" : "No changes"; s.classList.toggle("dirty", on); }
  settingsDirty.on = on;
}
for (const type of ["input", "change"])          // fields marked data-now are not part of "Save settings"
  document.addEventListener(type, (e) => { if (e.target.closest("#setForm") && !("now" in e.target.dataset)) settingsDirty(); });

document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-sact]"); if (!b) return;
  if (b.dataset.sact === "add-src") { $("#srcList").insertAdjacentHTML("beforeend", srcRow()); settingsDirty(); }
  if (b.dataset.sact === "del-src") { b.closest(".src-row").remove(); settingsDirty(); }
  if (b.dataset.sact === "discard") { settingsDirty.on = false; renderSettingsPage(); }
  if (b.dataset.sact === "add-rule") addRule();
  if (b.dataset.sact === "del-rule") { b.closest(".rule").remove(); settingsDirty(); }
  if (b.dataset.sact === "toggle-rule") toggleRule(b.closest(".rule"));
  if (b.dataset.sact === "key-edit") { keyEdit = keyEdit === b.dataset.agent ? null : b.dataset.agent; drawAgents(); $("#keyInput")?.focus(); }
  if (b.dataset.sact === "key-save") saveKey(b.dataset.agent, b);
  if (b.dataset.sact === "key-remove") removeKey(b.dataset.agent);
  if (b.dataset.sact === "agent-recheck") { loadAgents(true); loadModels(true); }
  if (b.dataset.sact === "agent-test") testAgent(b.dataset.agent, b);
});

// ---- AI agent choice (Settings)
let agentsInfo = null, modelsInfo = null;
// Model of the chosen agent: Antigravity lists what the signed-in account may use (`agy models`), Claude Code has fixed
// aliases, Codex has no list (uses its own default). The list follows the agent picked above, before saving.
let modelsCache = {};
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
       Uses the ${settings.agentAccess.antigravity === "key" ? "quota of your Gemini API key" : "Gemini weekly quota (see <code>agy usage</code>)"}.`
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
  if (box) {
    const sel = box.querySelector("select"), keep = sel && sel.dataset.agent === aid && settingsDirty.on ? sel.value : null;
    box.innerHTML = modelRow();
    if (keep !== null) { const s = box.querySelector("select"); if (s) s.value = keep; }
  }
}
document.addEventListener("change", (e) => { if (e.target.matches?.("#setForm input[name=agent]")) loadModels(); });
const AGENT_NOTE = {
  claude: "Claude Code CLI",
  codex: "OpenAI Codex CLI",
  antigravity: "Google Antigravity CLI (agy)",
};
const AGENT_LOCAL = { claude: "paid Claude plan", codex: "ChatGPT plan", antigravity: "Google account, weekly quota" };
const AGENT_KEY = { claude: "Anthropic API, paid per use", codex: "OpenAI API, paid per use", antigravity: "Gemini API, own quota" };
let keyEdit = null;               // agent whose API key field is open
const onPhone = () => !!phoneInfo?.blocked;
function agentRows() {
  if (!agentsInfo) return `<div class="skel"><div class="sk" style="height:46px"></div><div class="sk" style="height:46px"></div></div>`;
  const use = settings.agent || agentsInfo.use;
  const last = agentsInfo.lastTest;
  return `<div class="agent-rows">${agentsInfo.agents.map((a) => {
    const way = settings.agentAccess[a.id] || "local", name = `way-${a.id}`;
    return `<div class="agent-row ${a.installed ? "" : "missing"}">
      <div class="agent-top"><label class="agent-pickone"><input type="radio" name="agent" value="${esc(a.id)}" ${a.id === use ? "checked" : ""} ${a.installed || a.id === use ? "" : "disabled"}>
          <span><b>${esc(a.name)}</b> <span class="muted small">by ${esc(a.maker)} · ${esc(AGENT_NOTE[a.id])}</span></span></label>
        <span class="agent-state">${a.installed ? `<span class="badge ok">Installed</span> <span class="muted small">${esc(a.version || "")}</span>` : `<span class="badge">Not installed</span>`}
          ${last && last.agent === a.id ? `<span class="muted small">· tested ${esc(last.at)} ✓</span>` : ""}</span>
        ${a.installed ? `<button type="button" class="btn small" data-sact="agent-test" data-agent="${esc(a.id)}">Test</button>`
          : `<a class="btn small" href="#/guide/${esc(a.id)}">How to install</a>`}</div>
      <div class="agent-ways">
        <label class="way"><input type="radio" name="${name}" value="local" ${way === "local" ? "checked" : ""}>
          <span><b>Local agent</b><span class="muted small">Account signed in on this computer · ${esc(AGENT_LOCAL[a.id])}</span></span></label>
        <div class="way"><label><input type="radio" name="${name}" value="key" ${way === "key" ? "checked" : ""} ${a.hasKey ? "" : "disabled"}>
          <span><b>API key</b><span class="muted small">${a.hasKey ? "Saved and encrypted on this computer" : "No key saved"} · ${esc(AGENT_KEY[a.id])}</span></span></label>
          ${onPhone() ? "" : keyEdit === a.id ? `<div class="key-row"><input id="keyInput" data-now type="password" autocomplete="new-password" spellcheck="false" placeholder="Paste the API key" aria-label="${esc(a.name)} API key">
              <button type="button" class="btn small primary" data-sact="key-save" data-agent="${esc(a.id)}">Save key</button>
              <button type="button" class="btn small ghost" data-sact="key-edit" data-agent="${esc(a.id)}">Cancel</button>
              <a class="small" href="#/guide/${esc(a.id)}/key">How to get a key</a></div>`
            : `<div class="key-row"><button type="button" class="btn small" data-sact="key-edit" data-agent="${esc(a.id)}">${a.hasKey ? "Replace key" : "+ Add API key"}</button>
              ${a.hasKey ? `<button type="button" class="btn small ghost danger" data-sact="key-remove" data-agent="${esc(a.id)}">Delete key</button>` : ""}</div>`}</div>
      </div></div>`;
  }).join("")}</div>
    <p class="muted small" style="margin:10px 0 0">A choice takes effect after <b>Save settings</b>. A key is saved at once and never shown again.
      <button type="button" class="btn small ghost" data-sact="agent-recheck">Check again</button></p>`;
}
/* Draw the list again without losing choices that are not saved yet. */
function drawAgents() {
  const box = $("#agentList"); if (!box) return;
  const picked = settingsDirty.on ? [...box.querySelectorAll("input[type=radio]:checked")].map((r) => [r.name, r.value]) : [];
  box.innerHTML = agentRows();
  for (const [name, value] of picked) { const r = box.querySelector(`input[name="${name}"][value="${value}"]`); if (r && !r.disabled) r.checked = true; }
}
async function keyChanged(id, body, text) {
  await post("/api/agents/key", { agent: id, ...body });
  keyEdit = null;
  { const st = (await api("/api/settings")).settings; settings.agentAccess = st.agentAccess; settings.agentModels = st.agentModels; }
  modelsCache = {};
  agentsInfo = await api("/api/agents");
  const box = $(`#agentList input[name="way-${id}"][value="${settings.agentAccess[id] || "local"}"]`); if (box) { box.disabled = false; box.checked = true; }
  drawAgents(); loadModels(true); toast(text);
}
async function saveKey(id, btn) {
  const key = $("#keyInput").value.trim();
  if (!key) return toast("Paste the API key first.", true);
  btn.disabled = true;
  try { await keyChanged(id, { key }, "API key saved. Click Test to try it."); } catch (e) { btn.disabled = false; toast(e.message, true); }
}
async function removeKey(id) {
  if (!(await ask(`Delete the API key of ${AGENT_NAME[id]}?\n\nIt is removed from this computer and the local agent is used again. To make the key itself useless, also delete it on the website where you made it.`, { ok: "Delete key", danger: true }))) return;
  try { await keyChanged(id, { remove: true }, "API key deleted"); } catch (e) { toast(e.message, true); }
}
document.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target.id === "keyInput") { e.preventDefault(); $('[data-sact="key-save"]').click(); } });
async function loadAgents(fresh = false) {
  try { agentsInfo = await api("/api/agents" + (fresh ? "?fresh=1" : "")); } catch (e) { toast(e.message, true); return; }
  drawAgents();
  if (agentsInfo.job && agentsInfo.job.running) pollAgentTest();
}
async function testAgent(id, btn) {
  if (settingsDirty.on) return toast("Save the settings first: the test uses the saved ones.", true);
  btn.disabled = true;
  try { await post("/api/agents/test", { agent: id }); } catch (e) { toast(e.message, true); btn.disabled = false; return; }
  pollAgentTest();
}
async function pollAgentTest() {
  clearTimeout(pollAgentTest.t);
  let r; try { r = await api("/api/agents"); } catch { return; }
  const box = $("#agentJob"); if (!box) return;
  box.innerHTML = jobBox(r.job);
  if (r.job && r.job.running) { pollAgentTest.t = setTimeout(pollAgentTest, 1200); return; }
  agentsInfo = r;
  drawAgents();
  if (r.job) toast(r.job.ok ? "The agent works ✓" : "The test failed. See the log below.", !r.job.ok);
}

document.addEventListener("submit", async (e) => {
  if (e.target.id !== "setForm") return;
  e.preventDefault();
  const f = e.target;
  const list = (sel) => [...f.querySelectorAll(sel)];
  const lines = (field) => field.value.split("\n").map((w) => w.trim()).filter(Boolean);
  const body = route.tab === "user" ? {
    client: { name: f.cname.value, brand: f.cbrand.value, about: f.cabout.value },
    speechVoice: f.querySelector("input[name=speechVoice]:checked")?.value || settings.speechVoice,
    sources: list("input[name=src]").map((i) => i.value.trim()).filter(Boolean),
    blockedWords: lines(f.blocked), voice: { audience: f.vaudience.value, beliefs: f.vbeliefs.value, examples: f.vexamples.value, use: lines(f.vuse), avoid: lines(f.vavoid) },
    rules: { removed: list(".rule.off").map((x) => x.dataset.rule), own: list(".rule[data-own]").map((x) => x.dataset.own) },
  } : {
    agentAccess: Object.fromEntries(list(".agent-ways input[type=radio]:checked").map((r) => [r.name.slice(4), r.value])),
  };
  const chosen = f.querySelector("input[name=agent]:checked");
  if (chosen) body.agent = chosen.value;
  if (f.agentModel) body.agentModels = { [f.agentModel.dataset.agent]: f.agentModel.value };
  const extra = $("#newRule")?.value.trim();
  if (extra) body.rules.own.push(extra);              // typed but "Add rule" was not clicked
  try {
    const r = await post("/api/settings", body);
    settings = r.settings; settingsInfo.voice = settings.speechVoice; settingsDirty.on = false; toast("Settings saved");
    if (route.tab === "agent") { modelsCache = {}; loadModels(); }       // an API key offers other models than the account
    $("#brandSub").textContent = settings.client.brand; refresh(true);
  } catch (err) { toast(err.message, true); }
});



// ---------------------------------------------------------------- Setup & help ----
let setupData = null, updateInfo = null;
const LEVEL_ICON = { ok: "✓", warn: "!", bad: "✕" };
async function loadSetup() {
  if (!setupData) $("#main").innerHTML = skeletonHtml();
  try { setupData = await api("/api/setup"); } catch (e) { toast(e.message, true); return; }
  markSetupCount();
  if (route.page === "settings" && route.tab === "setup") renderSetup();
}
function markSetupCount() {
  const bad = (setupData?.checks || []).filter((c) => c.level === "bad").length;
  for (const el of [$("#setupCount"), ...document.querySelectorAll('.snav[data-key="setup"] .count')]) { el.textContent = bad ? String(bad) : ""; el.title = bad ? `${bad} thing(s) to fix` : ""; }
}
function renderSetup() {
  const d = setupData, u = updateInfo || d.update;
  const bad = d.checks.filter((c) => c.level === "bad").length, warn = d.checks.filter((c) => c.level === "warn").length;
  const win = !!(d.startup && d.startup.supported);
  let n = 1;
  $("#main").innerHTML = `
    <div class="head"><div><div class="eyebrow">Settings · Setup &amp; help</div><h1>${bad ? "Some things need fixing" : "Everything is ready"}</h1>
      <div class="sub">${esc(d.system.os)} · code in <code>${esc(d.system.studio)}</code> · your content in <code>${esc(d.system.work)}</code></div></div>
      <div class="row"><button class="btn" data-uact="recheck">Check again</button></div></div>

    <section class="card"><h2><span class="n">${n++}</span>Ready to work?</h2>
      <p class="muted" style="margin-top:0">${bad ? `${bad} item(s) must be fixed before everything works.` : warn ? "All required parts work. The notes below are optional." : "All parts are installed and working."}</p>
      <div class="schecks">${d.checks.map((c) => `<div class="scheck ${c.level}">
        <span class="check-ico" aria-hidden="true">${LEVEL_ICON[c.level]}</span>
        <div><b>${esc(c.label)}</b> <span class="muted small">${esc(c.value || "")}</span>
          ${c.fix ? `<div class="check-fix small">${esc(c.fix)}</div>` : ""}</div></div>`).join("")}</div>
    </section>

    ${win ? `<section class="card" id="startupCard"><h2><span class="n">${n++}</span>Start with Windows</h2>
      ${onPhone() ? `<p class="muted" style="margin-top:0">Starting with Windows and desktop notifications are managed on the computer.</p>` : `
      <p class="muted" style="margin-top:0">Keep Client Studio running quietly in the background so confirmed scheduled posts go out on time. No browser window opens when you sign in.</p>
      <div class="row" style="align-items:center;gap:16px">
        <label class="phone-sw"><span class="switch"><input type="checkbox" data-uact="startup" ${d.startup.enabled ? "checked" : ""}><span></span></span>
          <b>Start Client Studio when I sign in to Windows</b></label>
        <button type="button" class="btn small" data-uact="notify-test">Send a test notification</button>
      </div>
      <p class="muted small" style="margin:10px 0 0">You get a Windows notification if an automatic post stops, changes, is missed, or fails after a restart.</p>`}
    </section>` : ""}

    <section class="card"><h2><span class="n">${n++}</span>Updates</h2>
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

    <section class="card"><h2><span class="n">${n++}</span>Something not working?</h2>
      <p class="muted" style="margin-top:0">Save a diagnostics file and send it to your developer. It contains the checks above,
        program versions and the last 5 job logs (these can include topic titles and script text).
        It does <b>not</b> contain photos, videos, account handles, passwords or keys. Your home folder name is replaced by “~”.</p>
      <a class="btn" href="/api/diagnostics.zip" download>Save diagnostics file</a>
    </section>`;
}
document.addEventListener("change", async (e) => {
  if (e.target.dataset?.uact !== "startup") return;
  const input = e.target, on = input.checked;
  input.disabled = true;
  try {
    const r = await post("/api/startup", { enabled: on });
    if (setupData) setupData.startup = { supported: r.supported, enabled: r.enabled, file: r.file };
    toast(r.enabled ? "Will start when you sign in to Windows" : "Removed from Windows startup");
  } catch (err) {
    input.checked = !on;
    toast(err.message, true);
  } finally {
    input.disabled = false;
  }
});
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-uact]"); if (!b || b.dataset.uact === "startup") return;
  const a = b.dataset.uact;
  if (a === "notify-test") {
    b.disabled = true;
    try { await post("/api/notify/test", {}); toast("Test notification sent"); }
    catch (err) { toast(err.message, true); }
    finally { b.disabled = false; }
  }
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
go();
