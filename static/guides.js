"use strict";
/* "How to install" pages (#/guide/<agent>, linked from Settings > AI agent, not in the menu).
   Steps checked against the official documentation on 2026-12-12 (see "docs" of each agent).
   Way 1 = install the program and sign in (terminal). Way 2 = get an API key on the maker's website (browser only);
   the program itself is still what runs, so way 2 says whether it is on this computer (keyProgram). */
const TEST_STEP = { t: "Test it", d: "In Settings > AI agent choose this agent, save, and click <b>Test</b>. It writes one small file to prove that everything works." };
const keySteps = (name) => [
  { t: "Paste it in Client Studio", d: `Go back to Settings > AI agent. Under ${name} click <b>+ Add API key</b>, paste the key and click <b>Save key</b>. It is encrypted on this computer and never shown again.`, l: ["Open Settings > AI agent", "#/settings/agent"] },
  { t: "Use it and test it", d: `Under ${name} choose <b>API key</b> instead of Local agent, click <b>Save settings</b>, then click <b>Test</b>.` }];
const GUIDES = {
  antigravity: {
    name: "Antigravity", docs: "https://antigravity.google/docs/install",
    note: "The default agent. It also finds or makes the background pictures, so it is needed even when another agent writes.",
    install: { win: "irm https://antigravity.google/cli/install.ps1 | iex", mac: "curl -fsSL https://antigravity.google/cli/install.sh | bash", check: "agy --version" },
    local: {
      need: "A personal Google account (free, Pro or Ultra). Google Workspace accounts do not include Antigravity.",
      cost: "Free to start. Each plan has a weekly quota; Pro and Ultra have more.",
      steps: [
        { t: "Sign in", d: "Run this, choose <b>Google OAuth</b> and finish the sign-in in the browser window that opens. Then answer the first-start questions (colours, display).", c: "agy" },
        { t: "See your quota", d: "This shows the account is signed in and how much of the week is left.", c: "agy usage" },
        TEST_STEP],
    },
    key: {
      need: "A Google account.",
      cost: "Starts in Google's free tier, with limits. The paid tier is prepaid (from USD 5) and separate from an Antigravity plan.",
      steps: [
        { t: "Open Google AI Studio", d: "Click the button below. It opens the <b>API keys</b> page. Sign in with your Google account and, the first time, read and accept Google's terms.", l: ["Open the API keys page", "https://aistudio.google.com/api-keys"] },
        { t: "Create the key", d: "Click <b>Create API key</b> and follow the small window: give the key a name and choose a project. A new account already has a project and a key in the list; you can use that one." },
        { t: "Copy the key", d: "Click the key in the list and copy it. Do not share it or send it in a chat." },
        { t: "Only if the free limits are too small", d: "On the same page, find your project and click <b>Set up billing</b> in the <b>Billing Tier</b> column. Google then asks for your country, your details and a first payment. You can skip this step." },
        ...keySteps("Antigravity")],
    },
  },
  claude: {
    name: "Claude", docs: "https://code.claude.com/docs/en/setup",
    install: { win: "irm https://claude.ai/install.ps1 | iex", mac: "curl -fsSL https://claude.ai/install.sh | bash", check: "claude --version" },
    local: {
      need: "A paid Claude plan (Pro, Max, Team or Enterprise). The free plan does not include Claude Code.",
      cost: "Included in the Claude plan, within its usage limits.",
      steps: [
        { t: "Sign in", d: "Run this and follow the sign-in in the browser. Choose the account with your Claude plan.", c: "claude" },
        { t: "Check the sign-in", d: "Type this inside Claude to see which account is active. Type <code>/exit</code> to close it.", c: "/status" },
        TEST_STEP],
    },
    key: {
      need: "A Claude Console account (a Claude plan is a different thing) and a payment card.",
      cost: "Prepaid credit, used up per run. A Claude plan does not pay for this. Credit expires after one year and is not refunded.",
      steps: [
        { t: "Open the Claude Console", d: "Click the button below and sign in, or create an account.", l: ["Open the Claude Console", "https://platform.claude.com/"] },
        { t: "Buy credit", d: "Open the <b>Billing</b> page, click <b>Buy credits</b>, enter an amount and confirm. Start small. Leave auto-reload off if you do not want automatic payments.", l: ["Open the Billing page", "https://platform.claude.com/settings/billing"] },
        { t: "Create the key", d: "Open the <b>API keys</b> page and click <b>Create key</b>. If it first offers other ways to connect, click <b>Continue with an API key</b> or <b>Somewhere else</b>. Then fill in:<ul><li><b>Name:</b> Client Studio</li><li><b>Expires:</b> how long the key works. You cannot change this later.</li><li><b>Linked account:</b> your own name, marked (you)</li><li><b>Scope:</b> one workspace, not Organization</li></ul>", l: ["Open the API keys page", "https://platform.claude.com/keys/api-keys"] },
        { t: "Copy the key", d: "Copy it right away: it is shown only once. It starts with <code>sk-ant-</code>. Lost it? Create a new one." },
        ...keySteps("Claude")],
    },
  },
  codex: {
    name: "Codex", docs: "https://developers.openai.com/codex/cli",
    install: { win: "powershell -ExecutionPolicy ByPass -c \"irm https://chatgpt.com/codex/install.ps1 | iex\"", mac: "curl -fsSL https://chatgpt.com/codex/install.sh | sh", check: "codex --version" },
    local: {
      need: "A ChatGPT account with a plan that includes Codex.",
      cost: "Included in the ChatGPT plan, within its usage limits.",
      steps: [
        { t: "Sign in", d: "Run this and finish the ChatGPT sign-in in the browser.", c: "codex login" },
        { t: "Check the sign-in", d: "This shows how Codex is signed in now.", c: "codex login status" },
        TEST_STEP],
    },
    key: {
      need: "An OpenAI Platform account (a ChatGPT plan is a different thing) and a payment card.",
      cost: "Prepaid credit from USD 5, used up per run. A ChatGPT plan does not pay for this. Credit expires after one year and is normally not refunded.",
      steps: [
        { t: "Open the OpenAI Platform", d: "Click the button below and sign in. The account you use for ChatGPT works here too.", l: ["Open the OpenAI Platform", "https://platform.openai.com/"] },
        { t: "Buy credit", d: "Open the <b>Billing</b> page, click <b>Add payment details</b> and choose an amount. <b>Use auto-reload</b> is on by default: switch it off if you do not want automatic payments.", l: ["Open the Billing page", "https://platform.openai.com/account/billing/overview"] },
        { t: "Create the key", d: "Open the <b>API keys</b> page and click <b>+ Create new secret key</b>. Name it Client Studio and confirm. If you see a monthly limit, you can set one here.", l: ["Open the API keys page", "https://platform.openai.com/api-keys"] },
        { t: "Copy the key", d: "Copy it right away: it is shown only once. It starts with <code>sk-</code>. Lost it? Create a new one." },
        ...keySteps("Codex")],
    },
  },
};

const codeLine = (text, label = "") => `<div class="code-line">${label ? `<span class="muted small">${label}</span>` : ""}
  <code>${esc(text)}</code><button type="button" class="btn small" data-copytext="${esc(text)}">${copyLabel()}</button></div>`;

/* #/guide/youtube (linked from Settings > Connections). Steps checked against Google's help pages on 2026-12-12:
   support.google.com/cloud/answer/15544987 (Personal mode) and developers.google.com/youtube/v3 */
const TUBE_STEPS = [
  { t: "Use the right Google account", d: "Sign in to Google in your browser with the account that <b>owns or manages the YouTube channel</b>. Only the account that makes the app can connect later. If you have no channel yet, create it on YouTube first." },
  { t: "Open the Personal mode page", d: "Click the button below. Personal mode is meant for an app that only you use: no review by Google and no new login every week.", l: ["Open Google Cloud", "https://console.cloud.google.com/auth/overview/personal"] },
  { t: "Create the app", d: "Fill in:<ul><li><b>Project:</b> create a new project (Google makes one for you)</li><li><b>Application type:</b> Desktop app</li><li><b>AI-powered agent:</b> leave this off</li></ul>Read and accept Google's terms, then click <b>Continue</b>." },
  { t: "Copy the two values", d: "The window “OAuth client created” shows the <b>Client ID</b> and the <b>Client secret</b>. Keep it open until step 5 is done: the secret is shown only once. Do not send it in a chat." },
  { t: "Paste them in Client Studio", d: "Open Settings > Connections in another tab, paste both under YouTube and click <b>Save app details</b>.", l: ["Open Settings > Connections", "#/settings/connections"] },
  { t: "Switch on the YouTube API", d: "In Settings > Connections, under YouTube, click <b>Switch on the YouTube API</b>. It opens the project that belongs to your Client ID. Then click <b>Enable</b>. If it says <b>Manage</b>, it is already on.", l: ["Open Settings > Connections", "#/settings/connections"] },
  { t: "Connect", d: "In Settings > Connections click <b>Connect</b> under YouTube, choose the same Google account and the channel, and allow the access. Then click <b>Test connection</b>. Nothing is posted by this." }];
/* #/guide/buffer. Checked against buffer.com/pricing, developers.buffer.com and Buffer's own settings pages on 2026-12-15 */
const BUFFER_STEPS = [
  { t: "Make a free Buffer account", d: "Click the button below and sign up yourself. Choose the <b>Free</b> plan (3 accounts), not a trial of a paid plan.", l: ["Open Buffer", "https://buffer.com/signup"] },
  { t: "Connect X, LinkedIn and TikTok", d: "First sign in to the right accounts in this browser: Buffer takes the account that is signed in, and the posts will appear there. Then click <b>Connect Channel</b> in Buffer for each of them.<ul><li><b>TikTok:</b> Buffer asks for a TikTok business account. You can change this in the TikTok app.</li><li><b>Instagram, Facebook and YouTube:</b> leave them out. They are connected directly, and the free plan has only 3 places.</li></ul>", l: ["Open Buffer's channels", "https://publish.buffer.com/settings/channels"] },
  { t: "Make an API key", d: "Open <b>Settings > API</b> in Buffer, click <b>New Key</b> and name it Client Studio. If you can choose permissions, allow <b>account (read)</b>, <b>posts (read and write)</b> and <b>assets (read and write)</b>. Copy the key. Do not send it in a chat.", l: ["Open Buffer's API settings", "https://publish.buffer.com/settings/api"] },
  { t: "Paste it in Client Studio", d: "Open Settings > Connections, paste the key under <b>X + LinkedIn + TikTok</b> and click <b>Save key</b>. The three accounts show up by name. Nothing is posted by this.", l: ["Open Settings > Connections", "#/settings/connections"] }];
const guideStep = (s) => `<li><div class="gs-t">${s.t}</div><div class="gs-d">${s.d}</div>${s.html || ""}${s.c ? codeLine(s.c) : ""}
    ${!s.l ? "" : s.l[1][0] === "#" ? `<a class="btn small" href="${esc(s.l[1])}">${esc(s.l[0])} →</a>`
      : `<a class="btn small" href="${esc(s.l[1])}" target="_blank" rel="noopener noreferrer">${esc(s.l[0])} ↗</a>`}</li>`;
function renderTubeGuide() {
  $("#main").innerHTML = `
    <div class="head"><div><div class="eyebrow">Settings · Connections</div><h1>How to connect YouTube</h1>
      <div class="sub">Once, about 5 minutes, in your browser. After this, Shorts can be published from the dashboard.</div></div>
      <a class="btn" href="#/settings/connections">← Back to Connections</a></div>
    <section class="card guide">
      <div class="sys"><div><span>You need</span><b>The Google account of the YouTube channel.</b></div>
        <div><span>Cost</span><b>Free. The limit is 100 uploads a day.</b></div></div>
      <ol class="guide-steps">${TUBE_STEPS.map(guideStep).join("")}</ol></section>
    <section class="card guide"><h2>If something goes wrong</h2>
      <div class="gs-d"><ul>
        <li><b>client_user_mismatch:</b> you chose another Google account than the one that made the app.</li>
        <li><b>“YouTube Data API v3” is not switched on:</b> do step 6 again with the button in Settings > Connections. You can have several projects with the same name. It can take a few minutes.</li>
        <li><b>The secret is lost:</b> make a new one in Google Cloud: Google Auth Platform > Clients > your app.</li></ul></div></section>
    <p class="muted small">Websites change: a button can have a slightly different name. Official guide:
      <a href="https://support.google.com/cloud/answer/15544987" target="_blank" rel="noopener noreferrer">support.google.com/cloud ↗</a> · Steps checked on 12 Dec 2026.</p>`;
}
function renderBufferGuide() {
  $("#main").innerHTML = `
    <div class="head"><div><div class="eyebrow">Settings · Connections</div><h1>How to connect X, LinkedIn and TikTok</h1>
      <div class="sub">Once, about 10 minutes, in your browser. All three go through one service: Buffer.</div></div>
      <a class="btn" href="#/settings/connections">← Back to Connections</a></div>
    <section class="card guide">
      <div class="sys"><div><span>You need</span><b>Your X, LinkedIn and TikTok logins.</b></div>
        <div><span>Cost</span><b>Free for 3 accounts.</b></div></div>
      <ol class="guide-steps">${BUFFER_STEPS.map(guideStep).join("")}</ol></section>
    <section class="card guide"><h2>Good to know</h2>
      <div class="gs-d"><ul>
        <li>The video and the text go through Buffer's servers, and Buffer may post to these accounts.</li>
        <li>An account is missing in Client Studio: connect it at Buffer, then click <b>Check again</b>.</li>
        <li>“The key may not do this”: make a new key with all permissions from step 3.</li></ul></div></section>
    <p class="muted small">Websites change: a button can have a slightly different name. Official guide:
      <a href="https://developers.buffer.com/guides/authentication.html" target="_blank" rel="noopener noreferrer">developers.buffer.com ↗</a> · Steps checked on 15 Dec 2026.</p>`;
}
function renderGuide() {
  if (route.agent === "buffer") return renderBufferGuide();
  if (route.agent === "youtube") return renderTubeGuide();
  const g = GUIDES[route.agent];
  const install = [
    { t: "Open a terminal", d: "<b>Windows:</b> open the Start menu, type <b>PowerShell</b> and press Enter. <b>Mac:</b> open <b>Terminal</b>." },
    { t: `Install ${g.name}`, d: "Copy the line for your computer, paste it in the terminal and press Enter. This downloads the program from its maker.", html: codeLine(g.install.win, "Windows") + codeLine(g.install.mac, "Mac") },
    { t: "Check that it works", d: "Close the terminal, open a new one and run this. It shows a version number.", c: g.install.check },
  ];
  const way = (n, title, sub, w) => `<section class="card guide" id="guide${n}" aria-labelledby="way${n}"><h2 id="way${n}"><span class="n">${n}</span>${title}</h2>
      <p class="muted" style="margin-top:0">${sub}</p>
      <div class="sys"><div><span>You need</span><b>${w.need}</b></div><div><span>Cost</span><b>${w.cost}</b></div></div>
      ${n === 2 ? `<div class="notice guide-prog" id="keyProgram" hidden></div>` : ""}
      <ol class="guide-steps">${w.steps.map(guideStep).join("")}</ol></section>`;
  $("#main").innerHTML = `
    <div class="head"><div><div class="eyebrow">Settings · AI agent</div><h1>How to install ${esc(g.name)}</h1>
      <div class="sub">Two ways: with the account on this computer, or with an API key. You need only one of them.</div></div>
      <a class="btn" href="#/settings/agent">← Back to AI agent</a></div>
    <div class="guide-pick">${Object.entries(GUIDES).map(([id, x]) => `<a class="btn small ${id === route.agent ? "primary" : ""}" href="#/guide/${id}">${esc(x.name)}</a>`).join("")}</div>
    ${g.note ? `<div class="notice">${esc(g.note)}</div>` : ""}
    <div class="guide-ways">
      ${way(1, "Local agent", "The program signs in with your own account. Best when you already have a plan.", { ...g.local, steps: [...install, ...g.local.steps] })}
      ${way(2, "API key", "You get the key in your browser and paste it here. No terminal needed for the key.", g.key)}
    </div>
    <p class="muted small">Installing is done by you, in your own terminal; Client Studio never installs an agent. Websites change: a button can have a slightly different name.
      Official guide: <a href="${esc(g.docs)}" target="_blank" rel="noopener noreferrer">${esc(g.docs.replace("https://", ""))} ↗</a> · Steps checked on 12 Dec 2026.</p>`;
  keyProgram(route.agent);
  if (route.way === "key") $("#guide2").scrollIntoView({ block: "start" });
}
// A key only replaces the sign-in: the agent's program still does the work, so say whether it is on this computer
async function keyProgram(id) {
  let info; try { info = agentsInfo || await api("/api/agents"); } catch { return; }
  const a = info.agents.find((x) => x.id === id), box = $("#keyProgram");
  if (!a || !box || route.agent !== id) return;
  box.hidden = false; box.classList.toggle("ok", a.installed);
  box.innerHTML = a.installed ? `✓ The ${esc(a.name)} program is already on this computer. You only need the key.`
    : `The key replaces the sign-in, not the program: ${esc(a.name)} must also be on this computer. Do steps 1 to 3 of <b>Local agent</b> once, then come back here for the key.`;
}
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-copytext]"); if (!b) return;
  await navigator.clipboard.writeText(b.dataset.copytext); copied(b);
});
