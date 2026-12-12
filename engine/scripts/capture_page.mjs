// Takes a phone-width, full-length screenshot of one web page, for the "page scroll" scene background.
// Uses the Chrome that Remotion already installed (node_modules/.remotion/chrome-headless-shell): nothing new to install.
// Usage: node capture_page.mjs <url> <out.jpg> [cssHeight] [section heading text] [stop pattern]
// stop pattern: a regular expression (case-insensitive); the capture ends just above the first text that matches it
// (the dashboard passes its earnings words, so pay figures never get into the picture).
// Prints one JSON line: {ok, width, height, pageHeight, top, found, text} where "text" is the page text inside the captured part
// (the dashboard checks it for earnings words before keeping the picture).
// Only the dashboard runs this, after the person clicks "Capture page"; the URL is checked there (only sites of the fact sources in Settings).
import { spawn } from "node:child_process";
import { mkdtempSync, readdirSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const [url, out, maxArg, section, stopPattern] = process.argv.slice(2);
const MIN_H = 820;          // CSS pixels: at least one phone screen (768) plus a little scroll
if (!url || !out) {
  console.error("usage: node capture_page.mjs <url> <out.jpg> [cssHeightMax]");
  process.exit(2);
}
const WIDTH = 432;          // CSS pixels: a large phone
const SCALE = 2.5;          // 432 x 2.5 = 1080 px wide, like the video
const MAX_H = Number(maxArg) || 1400;   // CSS pixels kept, from the section heading down (x 2.5 = 3500 px)
const TIMEOUT_MS = 60000;

function findBrowser() {
  const root = join(dirname(fileURLToPath(import.meta.url)), "..", "node_modules", ".remotion", "chrome-headless-shell");
  const names = new Set(["chrome-headless-shell", "chrome-headless-shell.exe"]);
  const walk = (dir, depth) => {
    for (const name of readdirSync(dir)) {
      const p = join(dir, name);
      const st = statSync(p);
      if (st.isFile() && names.has(name)) return p;
      if (st.isDirectory() && depth < 5) {
        const hit = walk(p, depth + 1);
        if (hit) return hit;
      }
    }
    return null;
  };
  try {
    return walk(root, 0);
  } catch {
    return null;
  }
}

const exe = findBrowser();
if (!exe) {
  console.error("Remotion's browser is not installed yet. Render one video first (it is downloaded then), or run: npx remotion browser ensure");
  process.exit(3);
}

const profile = mkdtempSync(join(tmpdir(), "cs-page-"));
const chrome = spawn(exe, [
  "--headless", "--disable-gpu", "--hide-scrollbars", "--mute-audio", "--no-first-run", "--no-default-browser-check",
  `--user-data-dir=${profile}`, "--remote-debugging-port=0", "about:blank",
], { stdio: ["ignore", "ignore", "pipe"] });

const cleanup = () => {
  try { chrome.kill(); } catch {}
  setTimeout(() => { try { rmSync(profile, { recursive: true, force: true }); } catch {} }, 500);
};
const fail = (msg) => { console.error(msg); cleanup(); setTimeout(() => process.exit(1), 700); };
const timer = setTimeout(() => fail("Timed out while capturing the page."), TIMEOUT_MS);

const wsUrl = await new Promise((resolve, reject) => {
  let buf = "";
  chrome.stderr.on("data", (d) => {
    buf += d.toString();
    const m = buf.match(/DevTools listening on (ws:\/\/\S+)/);
    if (m) resolve(m[1]);
  });
  chrome.on("exit", (code) => reject(new Error(`Browser stopped (${code})`)));
}).catch((e) => fail(e.message));

const ws = new WebSocket(wsUrl);
await new Promise((r) => ws.addEventListener("open", r, { once: true }));
let nextId = 1;
const pending = new Map();
const listeners = [];
ws.addEventListener("message", (ev) => {
  const msg = JSON.parse(ev.data);
  if (msg.id && pending.has(msg.id)) {
    const { resolve, reject } = pending.get(msg.id);
    pending.delete(msg.id);
    msg.error ? reject(new Error(msg.error.message)) : resolve(msg.result);
  } else if (msg.method) {
    for (const l of listeners) l(msg);
  }
});
const send = (method, params = {}, sessionId) => new Promise((resolve, reject) => {
  const id = nextId++;
  pending.set(id, { resolve, reject });
  ws.send(JSON.stringify({ id, method, params, ...(sessionId ? { sessionId } : {}) }));
});
const once = (method, sessionId, ms) => new Promise((resolve) => {
  const t = setTimeout(resolve, ms);
  listeners.push((m) => { if (m.method === method && m.sessionId === sessionId) { clearTimeout(t); resolve(m); } });
});
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

try {
  const { targetId } = await send("Target.createTarget", { url: "about:blank" });
  const { sessionId } = await send("Target.attachToTarget", { targetId, flatten: true });
  const s = (m, p) => send(m, p, sessionId);
  await s("Page.enable");
  await s("Emulation.setDeviceMetricsOverride", { width: WIDTH, height: 900, deviceScaleFactor: SCALE, mobile: true });
  await s("Emulation.setUserAgentOverride", {
    userAgent: "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Mobile Safari/537.36",
  });
  const loaded = once("Page.loadEventFired", sessionId, 30000);
  const nav = await s("Page.navigate", { url });
  if (nav.errorText) throw new Error(`Could not open the page: ${nav.errorText}`);
  await loaded;
  // Scroll down once so lazy images load, then back to the top.
  await s("Runtime.evaluate", {
    awaitPromise: true,
    expression: `(async () => { for (let y = 0; y < Math.min(document.body.scrollHeight, ${MAX_H}); y += 600) {
      window.scrollTo(0, y); await new Promise(r => setTimeout(r, 120)); } window.scrollTo(0, 0); })()`,
  });
  await sleep(1500);
  const metrics = await s("Page.getLayoutMetrics");
  const fullH = Math.ceil((metrics.cssContentSize || metrics.contentSize).height);
  // Where to start: the first heading (or bold label) whose text contains the section words; else the top of the page.
  const at = await run(s, findSection, (section || "").toLowerCase().replace(/\s+/g, " ").trim());
  if (at === -2) throw new Error(`Section not found on the page: "${section}"`);
  const top = Math.max(0, Math.min(at < 0 ? 0 : at, Math.max(0, fullH - 600)));
  let h = Math.min(fullH - top, MAX_H);
  if (stopPattern) {
    const hit = await run(s, firstMatch, top, top + h, stopPattern);
    if (typeof hit !== "number") throw new Error("Could not check the page text. Nothing saved.");
    if (hit >= 0) h = Math.min(h, hit - top - 16);
    if (h < MIN_H) throw new Error("Pay or bonus details start too close below this section, so there is not enough to show. Choose another section.");
  }
  // The words visible inside the captured part: the dashboard checks them for earnings words before keeping the picture.
  const text = await run(s, textBetween, top, top + h);
  if (typeof text !== "string") throw new Error("Could not read the page text, so it cannot be checked. Nothing saved.");
  const shot = await s("Page.captureScreenshot", {
    format: "jpeg", quality: 86, captureBeyondViewport: true,
    clip: { x: 0, y: top, width: WIDTH, height: h, scale: 1 },
  });
  writeFileSync(out, Buffer.from(shot.data, "base64"));
  console.log(JSON.stringify({ ok: true, width: Math.round(WIDTH * SCALE), height: Math.round(h * SCALE), pageHeight: fullH,
                               top, found: at >= 0, text }));
  clearTimeout(timer);
  ws.close();
  cleanup();
  setTimeout(() => process.exit(0), 700);
} catch (e) {
  clearTimeout(timer);
  fail(e.message);
}

// --- code that runs inside the page (plain functions: no escaping inside template strings) ---
function findSection(want) {
  if (!want) return -1;
  const norm = (s) => (s || "").toLowerCase().replace(/[\u2010-\u2015]/g, "-").replace(/\s+/g, " ").trim();
  for (const el of document.querySelectorAll("h1,h2,h3,h4,h5,h6,summary,dt,strong,b")) {
    if (norm(el.textContent).includes(norm(want))) return Math.max(0, Math.round(el.getBoundingClientRect().top + window.scrollY - 24));
  }
  return -2;
}

function textBetween(top, bottom) {
  const out = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const range = document.createRange();
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    if (!n.textContent.trim() || !n.parentElement) continue;
    const st = getComputedStyle(n.parentElement);
    if (st.display === "none" || st.visibility === "hidden") continue;
    range.selectNodeContents(n);
    for (const r of range.getClientRects()) {
      const y = r.top + window.scrollY;
      if (r.height > 0 && y + r.height > top && y < bottom) { out.push(n.textContent.trim()); break; }
    }
  }
  // alt text of images in the part counts too
  for (const img of document.images) {
    const r = img.getBoundingClientRect(), y = r.top + window.scrollY;
    if (r.height > 0 && y + r.height > top && y < bottom && img.alt) out.push(img.alt);
  }
  return out.join("\n");
}

// y (page CSS px) of the first visible text or image alt between top and bottom that matches the pattern; -1 if none.
function firstMatch(top, bottom, pattern) {
  const re = new RegExp(pattern, "i");
  let best = -1;
  const note = (y) => { if (best < 0 || y < best) best = y; };
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const range = document.createRange();
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    if (!n.parentElement || !re.test(n.textContent)) continue;
    const st = getComputedStyle(n.parentElement);
    if (st.display === "none" || st.visibility === "hidden") continue;
    range.selectNodeContents(n);
    for (const r of range.getClientRects()) {
      const y = r.top + window.scrollY;
      if (r.height > 0 && y + r.height > top && y < bottom) note(y);
    }
  }
  for (const img of document.images) {
    const r = img.getBoundingClientRect(), y = r.top + window.scrollY;
    if (r.height > 0 && y + r.height > top && y < bottom && re.test(img.alt || "")) note(y);
  }
  return best;
}

// Runs fn(args) in the page; any error stops the capture (never silently returns nothing).
async function run(s, fn, ...args) {
  const r = await s("Runtime.evaluate", { returnByValue: true, awaitPromise: true,
    expression: `(${fn.toString()})(...${JSON.stringify(args)})` });
  if (r.exceptionDetails) throw new Error(`Page script failed: ${r.exceptionDetails.exception?.description || r.exceptionDetails.text}`);
  return r.result.value;
}
