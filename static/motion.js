/* Small UI motions. Loaded before app.js; everything here is global on purpose.
   Animations only run on real changes (the 2-second poll re-renders without moving anything)
   and are switched off when Windows "Animation effects" is off (prefers-reduced-motion). */
const calmMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/* 1. Copy button: copy icon spins into a check, label says "Copied", then back */
const COPY_ICON = `<span class="cp-ico" aria-hidden="true">
  <svg class="cp-copy" viewBox="0 0 24 24"><rect x="8" y="8" width="12" height="12" rx="2.5"/><path d="M16 8V6.5A2.5 2.5 0 0 0 13.5 4h-7A2.5 2.5 0 0 0 4 6.5v7A2.5 2.5 0 0 0 6.5 16H8"/></svg>
  <svg class="cp-check" viewBox="0 0 24 24"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg></span>`;
const copyLabel = () => `${COPY_ICON}<span class="cp-l">Copy</span>`;
function copied(btn) {
  if (!btn) return;
  const l = btn.querySelector(".cp-l");
  btn.classList.add("copied");
  if (l) l.textContent = "Copied";
  clearTimeout(btn._cpT);
  btn._cpT = setTimeout(() => { btn.classList.remove("copied"); if (l) l.textContent = "Copy"; }, 1500);
}

/* 2. Counts that roll: the old number slides up and out, the new one slides in */
function setCount(el, value) {
  if (!el) return;
  const next = value ? String(value) : "";
  const prev = el.dataset.n ?? null;
  if (prev === next) return;
  el.dataset.n = next;
  if (prev === null || prev === "" || next === "" || calmMotion()) { el.textContent = next; return; }
  const up = +next < +prev;               // fewer to do: roll upwards
  el.classList.remove("roll-up", "roll-down"); void el.offsetWidth;
  el.innerHTML = `<span class="roll"><span class="old">${prev}</span><span class="new">${next}</span></span>`;
  el.classList.add(up ? "roll-up" : "roll-down", "bump");
  clearTimeout(el._rollT);
  el._rollT = setTimeout(() => { el.textContent = next; el.classList.remove("roll-up", "roll-down", "bump"); }, 520);
}

/* 3. Character ring for X / text limits */
const RING_C = 2 * Math.PI * 8;
function cntHtml(n, lim) {
  return `<svg class="ring" viewBox="0 0 20 20" aria-hidden="true"><circle class="ring-bg" cx="10" cy="10" r="8"/>
    <circle class="ring-fg" cx="10" cy="10" r="8" stroke-dasharray="${RING_C.toFixed(2)}" style="stroke-dashoffset:${ringOffset(n, lim)}"/></svg><span class="cnt-n">${n}/${lim}</span>`;
}
function ringOffset(n, lim) { return (RING_C * (1 - Math.min(1, lim ? n / lim : 0))).toFixed(2); }
function cntState(n, lim) { return n > lim ? "over" : n > lim * 0.9 ? "near" : ""; }
function updateCnt(el, n, lim) {
  if (!el) return;
  const fg = el.querySelector(".ring-fg"), t = el.querySelector(".cnt-n");
  if (!fg || !t) { el.innerHTML = cntHtml(n, lim); }
  else { fg.style.strokeDashoffset = ringOffset(n, lim); t.textContent = `${n}/${lim}`; }
  const was = el.classList.contains("over");
  el.className = "cnt " + cntState(n, lim);
  if (n > lim && !was && !calmMotion()) { el.classList.add("shake"); setTimeout(() => el.classList.remove("shake"), 400); }
}

/* Sub menu: unfolds with its items (and icons) coming in one after another, folds away when its main item is clicked
   again (motion.css, .opening / .closing). Does nothing when the box is already in the wanted state. */
function showSub(box, open) {
  if (open === (!box.hidden && !box.classList.contains("closing"))) return;
  const from = box.hidden ? 0 : box.offsetHeight;          // also right when clicked again halfway
  box.subAnim?.cancel(); box.classList.remove("opening", "closing");
  box.hidden = false;
  const full = box.offsetHeight;
  if (calmMotion() || !full) { box.hidden = !open; return; }                 // !full: not shown at this screen size
  void box.offsetWidth; box.classList.add(open ? "opening" : "closing");
  const cs = getComputedStyle(box), flat = { marginTop: "0px", marginBottom: "0px", paddingTop: "0px", paddingBottom: "0px" };
  const size = { marginTop: cs.marginTop, marginBottom: cs.marginBottom, paddingTop: cs.paddingTop, paddingBottom: cs.paddingBottom };
  const at = (h, rest) => ({ height: h + "px", overflow: "hidden", ...rest });
  const anim = box.subAnim = box.animate(open ? [at(from, flat), at(full, size)] : [at(from || full, size), at(0, flat)],
    { duration: open ? 260 : 220, easing: open ? "cubic-bezier(.2, .8, .2, 1)" : "cubic-bezier(.4, 0, .2, 1)" });
  anim.onfinish = () => {
    if (!open) { box.hidden = true; box.classList.remove("closing"); }
    else setTimeout(() => { if (box.subAnim === anim) box.classList.remove("opening"); }, 440);      // the last items are still coming in
  };
}

/* 4. Sliding highlight: one pill that glides to the active menu item / filter tab */
function placeInd(box, activeSel, indClass, from) {
  const act = box.querySelector(activeSel);
  let ind = box.querySelector(":scope > ." + indClass);
  if (!act) { if (ind) ind.style.opacity = "0"; return; }
  if (!ind) { ind = document.createElement("span"); ind.className = indClass; ind.setAttribute("aria-hidden", "true"); box.prepend(ind); box.classList.add("has-ind"); }
  const r = { x: act.offsetLeft, y: act.offsetTop, w: act.offsetWidth, h: act.offsetHeight };
  const set = (p) => { ind.style.transform = `translate(${p.x}px, ${p.y}px)`; ind.style.width = p.w + "px"; ind.style.height = p.h + "px"; };
  if (from && !calmMotion()) {
    ind.style.transition = "none"; set(from); ind.style.opacity = "1"; void ind.offsetWidth; ind.style.transition = "";
  } else if (!ind.dataset.placed) { ind.style.transition = "none"; set(r); void ind.offsetWidth; ind.style.transition = ""; }
  ind.dataset.placed = "1"; ind.style.opacity = "1"; set(r);
}

(function () {
  const menu = document.getElementById("menu"), main = document.getElementById("main");
  const navNow = () => placeInd(menu, ".nav.active", "nav-ind");
  new MutationObserver(navNow).observe(menu, { attributes: true, attributeFilter: ["class", "hidden"], subtree: true });
  window.addEventListener("resize", () => { navNow(); tabsNow(); });

  let lastTab = null;   // where the pill was when a tab was clicked, so the new render can glide from there
  document.addEventListener("pointerdown", (e) => {
    const t = e.target.closest(".tabs .tab"); if (!t) return;
    const on = t.parentElement.querySelector(".tab.on");
    if (on && on !== t) lastTab = { x: on.offsetLeft, y: on.offsetTop, w: on.offsetWidth, h: on.offsetHeight, at: Date.now() };
  }, true);
  function tabsNow() {
    const from = lastTab && Date.now() - lastTab.at < 3000 ? lastTab : null;
    main.querySelectorAll(".tabs").forEach((box) => placeInd(box, ".tab.on", "tab-ind", from));
    if (from && main.querySelector(".tabs .tab-ind")) lastTab = null;
  }
  let q = 0;
  new MutationObserver(() => { cancelAnimationFrame(q); q = requestAnimationFrame(tabsNow); }).observe(main, { childList: true, subtree: true });
  if (document.fonts) document.fonts.ready.then(navNow);
})();

/* 5. Video stages: remember how far each Short was, so newly finished steps can fill in */
const stepSeen = new Map();
function stepJust(slug, doneN) {
  const prev = stepSeen.get(slug); stepSeen.set(slug, doneN);
  const fresh = new Set();
  if (prev !== undefined && doneN > prev && !calmMotion()) for (let i = prev; i < doneN; i++) fresh.add(i);
  return fresh;
}

/* 7. Skeleton shown while a page's data loads */
function skeletonHtml() {
  return `<div class="skel" aria-busy="true" aria-label="Loading"><div class="sk sk-eyebrow"></div><div class="sk sk-title"></div><div class="sk sk-line"></div>
    <div class="sk sk-card tall"></div><div class="sk sk-card"></div></div>`;
}
