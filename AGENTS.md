# AGENTS.md — Client Studio

> If you were started by the dashboard (in a `cs-agent-*` job folder) to draft or revise something, follow only the request you were given and `RULES.md`; the development notes below are not your task.

## What this is
**Client Studio** is a local dashboard for making faceless vertical Shorts (YouTube Shorts / Reels / TikTok, plus captions for FB, LinkedIn, X) for one client:
**Jeff Goodwin · Dream Sales Jobs** (dreamsalesjobs.com). The client recruits English-speaking salespeople (AU / NZ / UK) for 2 sales roles in **Hoi An, Vietnam**.
It replaces doing the workflow in AgentOS (AgentOS updates overwrite custom code; this folder is ours).

## Language
- **Everything in this project is in English**: code, comments, docs (README, this file), instructions, the dashboard UI and
  server messages, video content, captions, briefs, reports (progress reports go from Agus to Jeff, written in Agus's voice).
- Only the chat with the user (Agus) is in **Bahasa Indonesia**, plain and simple. Explain step by step, test each step.
- The user is not a developer: give PowerShell commands, not bash.

## Hard rules (from the user)
- Run everything **locally**. Never expose the dashboard or an agent to the internet (server binds `127.0.0.1`; the only exception is the optional
  phone access on the home Wi-Fi below: off by default, private addresses only, access code; user decision 2026-12-11).
- Never write API keys/passwords into code or shared files; ask the user when a credential is needed.
- **Ask first** before: posting to any platform, signing up / paying for a service, deleting files, installing software, downloading files (say file name, source, size).- Only one agent edits the same code at a time.
- Free options first; if suggesting paid, give the price and the reason.
- No fake content or spam; quality over quantity.

## Content rules (client)
- Facts only from the source (mainly dreamsalesjobs.com `recruitment-facts` and `blog/`), with their confirmation dates. Every on-screen fact has a source line.
- **Never** talk about pay: OTE (USD 36k / 42k), commission, bonuses, the USD 1,000 advance, salary, earnings, income. No income promises.
  Since the run is automatic, these words are blocked outright (figure or not) by `EARN_BLOCK_RE` in server.py (posts, topic
  suggestions, page captures) and the same regex in make_video.py `validate()` (whole brief + Settings blocked words); tests keep the two equal.
- No invented stats, quotes, testimonials or stories. Prices: "about / advertised / listed".
- Instagram max 5 hashtags. X: 3 posts ≤ 280 chars (X weighting: arrows/bullets count 2 → use "-"), link only in the first reply.
- Turn on the AI/synthetic-content label on every platform when posting.

## Architecture
```
Browser  ──►  server.py (Python stdlib + Pillow, 127.0.0.1:3838)
                ├─ static/index.html, app.js, style.css   (UI, polls /api/videos every 2 s)
                ├─ AI agent (agents.py: Antigravity (default) / Claude / Codex, chosen in Settings) in a throw-away job folder → drafts / revisions / ideas
                └─ python <ENGINE>/scripts/make_video.py <slug>   → voice → render → QC → posting pack
ENGINE = ./engine   (clean Remotion 4.0.549 project, only OrangeShort; env CLIENT_STUDIO_ENGINE overrides)
WORK   = ~/ClientStudio   (all client content; env CLIENT_STUDIO_HOME overrides; passed to make_video.py)
```
- Cross-platform (Windows + macOS): no hard-coded Windows paths. `WINDOWS` switches taskkill/killpg, explorer/open,
  PowerShell rules; `PY` = `python` on Windows, the running interpreter on macOS.
- macOS install: `Install Client Studio.command` (asks before each download, `--yes` for CI; user folder only, no admin):
  uv 0.13.13 → `~/.client-studio/uv`, Python 3.12 → `.venv` (+ `requirements.txt`), Node v24.24.0 → `~/.client-studio/node`,
  `npm ci` + `npx remotion browser ensure`, writes `engine/node_modules/.cs-lock-hash`. Downloads checked against published SHA-256.
  Re-run is safe (skips what is there). Launcher `Start Client Studio.command`: puts that Node first in PATH, uses `.venv/bin/python`,
  `caffeinate` while running, opens the browser, detects an already running copy.
- Settings > Setup & help (`maintenance.py`): `GET /api/setup` (checks with fixes), `GET /api/update` (git fetch + behind count),
  `POST /api/update` (fast-forward only; refused if tracked files were changed by hand or a job runs; reports if engine
  packages / requirements changed → run the installer again; restart needed), `GET /api/diagnostics.zip` (report + last 5 logs,
  home folder → "~", no media/briefs/posts/handles). Updates never touch WORK.
- Code and content are separate: code in this repo, content in WORK (`data/`, `briefs/`, `public/images|audio/`, `out/`).
  Old layout → `python tools/migrate_data.py --engine <old engine> [--apply]` (copies only, never overwrites).
  On this PC the old engine `C:\Ghatfan\Coba\short-explainer` is left untouched; `engine/node_modules` is a junction to its node_modules.
- Mobile access (`phone.py`, Settings > Mobile access, switched on/off only from the computer): a second listener on this
  computer's home-network address, same port (`lan_ip()`; env `CLIENT_STUDIO_PHONE_HOST/PORT` for tests). `Handler.phone_gate()`:
  private client address + Host header = that address (DNS rebinding) + session cookie `cs_phone` (HttpOnly, SameSite=Strict,
  30 days, max 10) given after the 8-digit code at `POST /phone/login`; 5 wrong codes per address / 30 overall per 15 min lock it.
  From a phone `/api/phone*` and open-folder are refused. Code + session hashes in `WORK/data/_phone.json` (not in the
  diagnostics zip). New code = every phone signed out. Windows asks once to let Python use the network: Private networks only.
- One job at a time (`JOB` in server.py); logs kept in memory and in `WORK/data/logs/<slug>-<kind>.log`.
- AI agents (`agents.py`, `start_agent` in server.py). Security is enforced by the server, not by the agent:
  each run gets a fresh temp job folder (`cs-agent-*`) with RULES.md (+ CLAUDE.md/AGENTS.md/GEMINI.md), `reference/`
  (brief template + format), `sources/` (pages the server downloaded as text: the link, or Settings sources + up to 8-12 blog posts)
  and copies of the files to change. Afterwards the server reads back only the task's output files, checks them
  (`check_brief` forces `status: draft`, `check_photo_search`, `check_post_content` drops unknown blocks, `check_suggestions`
  drops links outside the fact-source sites) and writes them to WORK itself; the job folder is deleted. Agent env has `CLIENT_STUDIO_HOME=<job folder>`
  so the check commands (`make_video.py --check`, `server.py --check-post`) run against the job folder.
  Commands: Claude `-p --output-format stream-json --allowedTools` (Read/Edit job folder, Read engine, the 2 check commands,
  WebSearch, WebFetch dreamsalesjobs.com + link host); Codex `exec --json --sandbox workspace-write --skip-git-repo-check -C <job> -`;
  (Gemini CLI was removed 2026-12-11 at the user's request: Gemini models come with Antigravity.) Prompt on stdin.
  Antigravity (`agy`, tested with 1.5.28 on Windows): runs READ-ONLY: `agy -p <prompt> --output-format stream-json --mode plan
  --json-schema <job>/.answer-schema.json`; files come back in `result.structured_output.files[{path, content}]` and
  `agents.write_structured` puts only the task's output paths into the job folder. Why: in `accept-edits` it wrote outside its
  folder, and ONE refused tool (command, or reading outside the folder) makes it discard everything ("no output produced").
  So read-only agents get `check_step()` self-check text instead of check commands, and the exact source file names.
  `--disable-slash-commands` switches plan mode off: never add it. Never `--dangerously-skip-permissions`.
  Stream: `{"event": "step_update", "step_update": {step_type tool|agent_response, state ACTIVE|DONE|ERROR, tool_name,
  tool_info.parameters, text_delta}}`, final `{"event": "result", "result": {status, structured_output, denied_actions, usage}}`.
  Account must pass Google's Antigravity eligibility check (`agy usage` shows quota when signed in).
  Model per agent: Settings `agentModels` {agent: id} (missing = CLI default) → `--model <id>`; Settings shows only the models
  of the agent picked above it. Antigravity: only its Gemini models from `agy models` (`agents.list_models`, cached 10 min; the Claude/GPT models agy also
  offers are hidden on purpose, user decision 2026-12-11); Claude: fixed aliases
  opus/sonnet/haiku/fable (`CLAUDE_MODELS`); Codex: no choice (own default). Old `agentModel` is read as the Antigravity one.
  `GET /api/agents/models?agent=<id>`; only ids from that agent's list are accepted.
- Compare mode (multi-agent): the New Short / New post dialogs list installed agents ("Written by"); ticking 2+ sends
  `agents: [...]` to `/api/draft` or `/api/posts/draft`. `start_agent(compare=...)` runs each agent in its own job folder at the
  same time (one JOB, several processes in `JOB["procs"]`, log lines prefixed with the agent name). Checked files go to
  `WORK/data/candidates/<slug>/<agent>/...` plus `_compare.json`; nothing reaches the real brief/post until the person clicks
  "Use this draft" → `POST /api/pick/<slug> {agent}` copies those files into place and deletes the candidates
  (`{discard: true}` deletes all). A Short waiting to be chosen is listed with `choose: true` / "Choose a draft"; posts get stage
  `choose`. One ticked agent = a normal run by that agent. Revisions still use the agent chosen in Settings.
  Output → readable lines by `agents.Parser`. Settings `agent` (default antigravity: user decision 2026-12-11, the dashboard workflow uses Antigravity; Claude is only for development and chat with Agus); `GET /api/agents` detects installs (`--version`),
  `POST /api/agents/test` runs a tiny job (writes `data/_agent-test.json`).
  Codex event field names are from docs, not yet tried with the real CLI.
- **API keys** (2026-12-12): Settings `agentAccess` {agent: "key"} (missing = local sign-in). `POST /api/agents/key` saves a key sealed by
  `secretbox.py` in `data/_agent-keys.json`; no route returns it, the diagnostics zip leaves it out, `run_process` replaces it in the log
  (`job["secret"]`). `agents.agent_env()` removes every known key variable from the child environment and sets only this agent's
  (`KEY_ENV`: GEMINI_API_KEY / ANTHROPIC_API_KEY / CODEX_API_KEY). Antigravity also needs `--settings '{"modelProvider":"gemini"}'`
  (`key_args`; per run, the user's own agy settings are not touched). An unreadable key stops the run. Not yet tried with a real key,
  also not the picture making.
- **Rules** (`rules.py`, 2026-12-12): `BUILTIN` (id, text, auto, locked), Settings `rules` {removed: [ids], own: [texts]}. `pay` and `label` are
  locked. `rules.lines()` fills `{{RULES}}` in RULES.md and the post/suggest prompts; `rule_on(id)` switches the matching check off.
  Own rules are only told to the AI; blocked words are checked. The 280-character limit of X is a platform limit, not a rule.
- **Writing voice** (`wording.py`, 2026-12-15): Settings `voice` {audience, beliefs, examples, use[], avoid[]} fills `{{VOICE}}` in RULES.md and
  the post prompts. Pay words are refused in it. `fix_voice()` (automatic run: step `wording`, after the script check; posts: before
  `auto_approve_post`) looks for the words to avoid, sends only those lines to the agent once, and `wording.refuse()` drops a new line that
  changes a number, link, hashtag, "not" or a hedge, or is too long; if the result breaks a rule, all old lines come back. Soft: it never stops
  a run; what is left shows as a warning. Empty `avoid` = off. Hand edits are not rewritten. Old and new lines are in the history.
  Tried with the real Antigravity (3 lines, about 45 s). Examples must be Jeff's real texts: his site has none in his own words.
- **Replies to comments** (`replies.py`, 2026-12-16, idea 3 of `HANDOFF/video-social-autopilot-context.md`): menu item **Replies** (`#/replies`). The person
  pastes real comments of one post (platform, optional post text, one comment per paragraph, max 30); `start_replies()` stores a batch in
  `data/_replies.json` and one agent run (`data/replies-out.json`, sources read like a post) drafts a reply per comment in the Settings voice, with
  per-platform rules (`replies.RULES`, `LIMITS`) and a `lead` flag + reason for commenters who could become candidates (shown first). The server keeps the
  comments as pasted (never from the agent) and refuses/flags: pay (`EARN_BLOCK_RE`; a comment about pay gets NO reply, only a note), links, job promises
  (`replies.promises()`: `PROMISE_RE` minus denials such as "does not guarantee" / "no guarantee", a negation in the 4 words before it in the same clause), too long (X counted the X way), blocked words; warnings for words to avoid and hashtags. Problems are worked out when shown, so a hand
  edit is re-checked (`POST /api/replies/<id>/item`); a reply with a problem cannot be copied. Per item: To reply / Posted / Skipped.
  **Nothing is ever posted from here**; the person copies each reply and posts it by hand. Routes: `GET /api/replies`, `POST /api/replies/draft`
  `{platform, post, comments}`, `POST /api/replies/<id>/item` `{item, reply?, status?}`, `POST /api/replies/<id>/delete`. Not built: importing comments from a
  platform, the voice-check rewrite for replies, a second try for a failed batch (remove it and paste again).
- **Instagram carousel** (2026-12-16, idea 4 of `HANDOFF/video-social-autopilot-context.md`): a third post type `carousel` (`POST_BLOCKS`, so it reuses the whole
  post flow: New post dialog, "Posts from this Short", compare, revise, save, approve). Blocks `s1`..`s7` + `caption`. Each slide block is 3 lines of plain
  text: headline (5 words or less), ONE key word of that headline (orange), one short line (max 100 characters); slide 1 = hook, 2-6 one step each, 7 asks to
  save + follow. `slide_rules()` in server.py checks it (+ pay / blocked words through `text_rules`); caption max 2200 characters, max 5 hashtags, a link is
  only a warning ("link in bio"). Pictures: `engine/scripts/make_carousel.py <slug>` renders composition `OrangeCarousel`
  (`engine/src/orange/OrangeCarousel.tsx`, 1080x1350, one frame = one slide, `remotion render --sequence`, same Editorial Orange look: navy, orange key word,
  swipe pill on the cover, counter + progress bars) to `WORK/out/<slug>-slide-1..7.png`. After a carousel is approved automatically the server makes the
  pictures too (`auto_carousel`); `POST /api/post/<slug>/images` makes them again, `.../open-folder` opens `out/`. `meta.images.hash` = the slide texts the pictures
  were made from, so an edit shows "out of date". The finished carousel is listed under **Instagram** in Post to Social Media (caption + 7 slides to download);
  posting is always by hand (the Publish button is off for carousels). Tests use `tests/fake_carousel.py` (`CLIENT_STUDIO_FAKE_CAROUSEL`). Not built: plan type
  "carousel", photos on slides, publishing through Meta (needs public image URLs).
- **Posting schedule** (`schedule.py`, 2026-12-16, idea 5 of `HANDOFF/video-social-autopilot-context.md`; user decision: for now a plan only, automatic posting
  may come later as the last step): `data/_schedule.json` = `{slots: [{kind short|post, slug, platform, at "YYYY-MM-DD HH:MM"}]}`, one slot per ready item and
  platform (local time of this computer). `schedule.plan_week()` ("Plan the week" on the Dashboard card **When to post**) gives every ready item without a slot the
  first free day from today (max 7 days, one slot per platform and day) at the platform's usual time (`DEFAULT_TIMES`); each platform page has a date-time box
  to move or clear a slot. `schedule.status_of()` = posted / overdue (a day late) / due (time has come) / scheduled; the card and the page only show them, **nothing is
  posted by itself**: the person clicks Publish or posts by hand. A slot whose item is no longer ready is hidden, unless a person confirmed it or the automatic run tried it: then it is shown as `notready` with the reason (left out of the .ics). Slots older than 30 days are dropped.
  A picture or page capture saved while a video exists sets `state.videoStale`: the Short leaves *ready* (stage render), cannot be approved, published or posted by a slot until a new video is rendered.
  Routes: `GET /api/schedule` (`slots`, `unscheduled`, `due`), `POST /api/schedule/plan`, `/set` `{kind, slug, platform, at}`, `/clear`. Automatic posting
  of a slot a person confirmed in advance: see "Automatic posting of a confirmed slot". Not built: reminders outside the dashboard.
- **Run report** (`report.py`, 2026-12-16, idea 6 of `HANDOFF/video-social-autopilot-context.md`): one line at the top of the Dashboard, e.g. "Last 7 days: 1 Short and
  2 posts made for 6 platform posts · 4 replies drafted, 2 leads flagged · 1 line rewritten to the voice · nothing posted yet". `server.run_report()` only reads and counts
  (`GET /api/report`): Shorts/posts whose history has "Video approved…" / "Post approved…" in the window (and are still ready) with their platforms; replies that can be copied
  (text, no problem) and leads in `ready` reply batches; lines from the history entry "Voice check: N of M line(s) rewritten" (**keep that wording: the report parses it**); platform posts marked
  or published by a person (`_posted.json` dates). Nothing is stored for it and nothing is started or posted by it.
- **British English** (`spelling.py`, rule `british` in `rules.BUILTIN`, 2026-12-16, client request): the rule text goes to every agent prompt (British spelling and
  everyday words: organise, colour, holiday not vacation, flat not apartment, CV not resume). `spelling.find(text)` lists American spellings (-ize / -our / -re families,
  doubled l, a few everyday words) as `(american, british)`. It is a **warning only**: `text_rules()` adds it for posts, captions, carousels and replies, and
  `GET /api/video/<slug>` returns `spelling` (script, on-screen text and captions) which the Script step shows. It never stops a run and never rewrites a line.
  Removing the rule in Settings switches the prompt text and the check off. Tried with the real Antigravity: with the rule on an American-worded topic came out in British
  English; with it off the agent wrote "apartment".
- **British video voice** (2026-12-17, client request): Settings > User & rules stores `speechVoice` (`en-GB-OliverNeural` default / `en-GB-HollieNeural`; missing or unknown -> Oliver; `voice` stays the writing voice). `engine/scripts/make_video.py` always reads `speechVoice` from Settings and ignores any `voice` field in older briefs; per-scene cache hashes `voice` (and stores `voice`) so audio is never reused across voices. Existing finished videos are not re-rendered or marked stale.
- **Hold for review** (2026-12-16, client request: keep three Shorts unpublished until he has looked at them): `state.hold` (Short) / `meta.hold` (post) = `{at, note}`,
  set by `POST /api/hold {kind, slug, hold, note?}` (buttons "Hold for review" / "Release" on the Short and post pages, shown on the platform cards). A held item cannot be
  published (`publish.prepare` and `blocked()` refuse it, also a confirmation made before the hold), gets no time in the schedule (`schedule_set` refuses, slots show
  "On hold", they are never due, "Plan the week" skips it). Nothing else changes: marking as posted by hand still works. The hold is written in the history.
- **Visual calendar & time zones** (2026-12-16, updated 2026-12-17, client request): planned post times (the slots of the Posting schedule) show inside both calendars (Dashboard two weeks, Content plan month) as dashed chips with the platform logo, time and per-date UTC offset (`slotChip()`, `calCell()` in app.js); a click opens that platform page. Stored slot times (`"YYYY-MM-DD HH:MM"`) and confirmation fingerprints stay unchanged. `schedule.tz_info()` (Python stdlib only, Windows + macOS, always showing `UTC±HH:MM`) supplies the computer's zone and per-date DST offsets from the server in `/api/schedule`, `/api/schedule/set`, and `/api/publish/slot-preview`, shown wherever posting times appear or are entered (When to post, platform time boxes, Post automatically confirmation, both calendars, and `/api/schedule.html`). For a client who cannot open the dashboard, **When to post** has two downloads: `GET /api/schedule.ics` (any calendar app; held and posted items left out; `DTSTART`/`DTEND`/`DTSTAMP` in UTC `...Z`, converted with the DST offset valid on each date; `schedule.to_ics`) and `GET /api/schedule.html` (one self-contained page per day with the computer's time zone and each slot's UTC offset, held shown; `schedule.to_html`). Still a plan only: nothing is posted by itself.
- **Automatic posting of a confirmed slot** (2026-12-16, user decision: option A; the rule "every post needs a person's confirmation" is kept but the
  confirmation is given **once per slot, in advance**, not at the time of posting): on a platform page a slot has "Post automatically…" (needs a time, a connected
  account, the normal Publish checks). `POST /api/publish/slot-preview` `{kind, slug, platform}` shows exactly what would go out (account, caption, title, reply,
  time, problems) and a fingerprint `fp` (video + text + account + time); the dialog asks; `POST /api/publish/slot-confirm {..., fp}` stores `confirm: {at, fp}`
  in the slot only if the fingerprint still matches; `slot-cancel` removes it. All three need `Origin` and are refused from a phone (`/api/publish*`).
  `auto_publish_loop()` (thread, every 30 s, env `CLIENT_STUDIO_TICK`) calls `auto_publish_tick()`: a confirmed slot whose time has come is re-planned through
  `PUBLISHER.slot_plan` (= `prepare`) and posted through `PUBLISHER.start` only if the new fingerprint equals the confirmed one. Safety: **one try per slot**
  (`auto.state` starting → started | stopped | changed | missed; nothing is retried, a crash in "starting" is never repeated), an edit / new video / changed
  account / moved time = no post (moving or clearing the time removes the confirmation), a hold removes the confirmation and also stops a slot that was held by
  other means, a slot more than 3 hours late (`AUTO_LATE`, Client Studio was not running) is **not posted late** (`missed`), the duplicate protection of
  `publish.py` is unchanged. A stopped/changed/missed slot waits for a person to confirm again. The Dashboard rows and the calendars show "Posts by itself" or
  the reason it did not. Needs Client Studio to be running at that time (no platform-side scheduling; not built, see the research notes: Buffer free = 10
  scheduled posts per channel, Meta probably cannot). Carousels are still by hand. Tried with the pretend Meta on this computer (tests/test_publish.py section A3
  and `tests/demo_publish.py`). The publish records (`_publish.json`, checked 2026-12-19) show posts of 5 Shorts and one X post as `published` on all 6 platforms on 2026-12-16..18 through the real platforms (Agus's test accounts), several by confirmed slots; one X slot ended `stopped` (Buffer unreachable). Jeff's accounts: not yet.
- **Reliability (Windows first, safe no-ops on macOS)** (`reliability.py`, 2026-12-17):
  - **Start with Windows**: Settings > Setup & help switch "Start Client Studio when I sign in to Windows" (off by default, hidden on macOS).
    `POST /api/startup` (`Origin` + `own_host` required, refused from a phone) writes or removes only `Client Studio.vbs` (UTF-16LE with BOM
    so spaces and non-ASCII paths work) in the user's Windows Startup folder (`CLIENT_STUDIO_STARTUP_DIR` overrides for tests), starting
    `server.py` hidden without opening a browser. `already_running()` exits a second start of `server.py` quietly (exit 0) if Client Studio is
    already answering on `HOST:PORT`; `ensure_stdio()` guards `pythonw.exe`.
  - **Desktop notifications**: built-in PowerShell `NotifyIcon` (`PS_NOTIFY` is a constant; title/body pass only through `CS_NOTIFY_TITLE` /
    `CS_NOTIFY_BODY` env vars, scrubbed of secrets) notifies once when a confirmed slot ends as `stopped`, `changed` or `missed`, or when a
    slot-started / recovered publish fails later (`failed` / `needs_reconnect` / `unknown`). Persistent dedup in `WORK/data/_reliability.json`
    ensures a failure never repeats after a restart. "Send a test notification" (`POST /api/notify/test`, `Origin` + `own_host`, refused from a
    phone) sits next to the switch. `CLIENT_STUDIO_NOTIFY_LOG` appends JSON lines to a file instead of showing popups (tests).
  - **Recovery after restart**: on boot, `PUBLISHER.boot()` and `reliability.recover_slots()` never retry an interrupted publish or a slot left
    in `starting`; they mark it as needing a person (`failed` / `stopped`, `confirm` cleared) and notify once (deduplicated when both match).
    Posts already `sent` are checked without retrying, and notify only if they end in failure/uncertainty.
- **Independent check ("usher")** (`usher.py`, 2026-12-19, idea 4 of `HANDOFF/skool-deepseek-ideas-and-usher-design.md`): after an automatic render and all QC checks pass, `render()` sets
  `auto.step = "review"` and `usher_then_approve()` runs a job `review` (`run_usher`): `make_video.py <slug> --usher-frames <dir>` saves ~7 frames (first frame + one per scene at 70%)
  and `frames.json` (words heard around each), then one read-only Antigravity run (`agents.picture_command`, schema `usher.SCHEMA`) gets the frames, `facts.md`, `script.json` and
  answers 5 questions. `usher.clean()` accepts exactly 5 answers (q 1..5, boolean `pass`, texts capped at 200); anything else = **skipped**, never blocks. Result in `state.usher`
  `{at, answers[{q,pass,evidence,fix}], cannotJudge, held}` or `{at, skipped}` (reset when a new render starts). Only FAIL on question 4 (claim not in the facts table) holds the video
  (`auto.step = "held"`, stage review, `usher_decide`); other FAILs are warnings on the Review page ("Independent check" card, button "Check again" = `POST /api/usher/<slug>`).
  History line "Independent check: N of 5 passed" (the run report does not parse it). Built-in rule `usher` (not locked) switches it off in Settings. The agent must NOT run commands
  (a refused command discards the whole answer; found in the real run, so the prompt says so). Real run 2026-12-19: ~130 s for 6 frames, valid answers. Known limit: frame 0 is at 0.3 s, so
  question 1 can fail while the hook text is still arriving. Tests: `CLIENT_STUDIO_FAKE_FRAMES`, fake agent markers `[usherfail] [usherwarn] [usherbad]`.
- **Fix from the independent check** (2026-12-19): the card "Independent check" shows **Fix with <agent>** when an answer failed. `POST /api/usher-fix/<slug>` (same route family as `usher`) turns the failed answers into feedback
  (`usher.fix_feedback()`: question, evidence, suggested fix) and runs the normal revision (`brief_job`, history "Revision requested from the independent check"); the automatic run then starts again by itself, the video is made again and
  checked again. 409 when nothing failed or a job runs. Nothing is posted.
- **Picture quota in a batch** (2026-12-19): once a picture run ends with "quota used up", `pictures.QUOTA_UNTIL` (in memory, from the reset time in the message, else 3 hours) makes every later picture run say so in its prompt
  (`NO_AI_NOTE`: never call the image-generator, choice 0 = closest free photo) so a batch no longer waits for a failing picture maker for each Short. A restart forgets it (one failed try, then known again).
- **Batch note on the desktop** (2026-12-19): when a batch ends (done or stopped) `run_batch` sends one desktop notification with the summary through `NOTIFIER` (Windows; dedup key `batch:<id>`; `CLIENT_STUDIO_NOTIFY_LOG` in tests).
- **Autopilot** (`autopilot.py` + `autopilot_*` in server.py, 2026-12-19, user decision: no person in between, one standing consent instead of one per slot):
  a card on the Dashboard (`autopilotCard()`), off by default. **Turn on** (platform ticks + a dialog naming the connected accounts) = `POST /api/autopilot/enable {platforms}`: only connected
  platforms; the accounts connected at that moment (`id`, `name`) are written to `data/_autopilot.json` as the consent. A platform whose connected account id differs later is not posted to.
  `autopilot_tick()` runs every 30 s before `auto_publish_tick()`: plans ready items without a slot (`schedule_plan_week`), and confirms each unconfirmed slot of a consented platform through the SAME
  `slot_preview` + `slot_confirm` a person uses (so every normal check applies: video approved and not stale, no hold, no caption problem, fingerprint), marking `confirm.by = "autopilot"`.
  A slot whose time already went by is cleared and planned again; a slot with a problem is looked at again after 10 min (`AP_RETRY`). `autopilot_cycle()` (once a day after 06:00, or "Run a cycle now"):
  if the target week (`autopilot.target_week`: this week, from Friday the next) has fewer than 3 open topics it asks the agent for a week plan and adds the topics, then `batch_start(week)`, then plans the week.
  **Pause all** (`POST /api/autopilot/pause`) stops new confirmations, stops a running batch and takes back every confirmation that has not started (also manual ones). **Blocks**: a slot Autopilot confirmed that
  ends `stopped` / `missed`, or whose publish ends `failed` / `needs_reconnect` / `unknown`, blocks that platform (desktop note) until a person clicks "Switch on again" (`/unblock`); a slot that ended `changed`
  (edited after the confirmation) is confirmed again. Routes need `Origin` and are refused from a phone (`/api/autopilot`); `/disable`, `/run`. Not built: a warm-up (first N posts per platform confirmed by a person),
  a daily cap beyond the existing "one slot per platform and day". Tests: `tests/test_publish.py` section A4 (real server + pretend Meta: confirms by itself, posted at its time, Pause all, hold, block, other account,
  off) and `tests/test_server.py` H4 (rules, refusals, the weekly cycle with the fake agent). Env for tests: `CLIENT_STUDIO_AP_CYCLE=0` (no daily cycle), `CLIENT_STUDIO_AP_RETRY`.
- **Make this week** (`batch.py` + `run_batch` in server.py, 2026-12-19, design: `HANDOFF/make-this-week-design.md`): on the Content plan page and the Dashboard, a card lists weeks that have open topics
  ("Make this week", counts, about N minutes). `POST /api/batch/start {week}` (any day of the week) takes the plan items dated Monday..Sunday with status idea/progress and type short/x/text
  (an item whose Short/post already exists is listed as `skipped`: no duplicates), in date order, and one thread runs them one at a time through `plan_start` (= the normal automatic run), waiting until
  each Short's `state.auto.step` is done/held/stopped (or the draft/render job failed) or each post is approved. A failed or held item never stops the batch; its note says why. Record: `data/_batch.json`
  `{week, status running|done|stopped|interrupted, items[{pid, topic, type, date, slug, state waiting|working|done|held|failed|skipped, note}], summary}`. `POST /api/batch/stop` (also stops the job being made;
  that item = failed, the rest stay waiting), `POST /api/batch/continue` (only waiting items), `GET /api/batch` (+ `weeks`). The POSTs need `Origin` and are refused from a phone (`/api/batch/`).
  A restart marks a running batch `interrupted` (`batch_boot`): never resumed by itself. Nothing is posted or scheduled by a batch. Quota used up: the pictures step already takes the closest free photo at once;
  the batch only adds a note (it does not skip the picture attempt of later Shorts: not built). Tests: section H3 in `tests/test_server.py`.
- **No statements in a named person's mouth** (2026-12-19, found by the independent check: a real draft wrote "Jeff Goodwin confirmed no fee for candidates"): `make_video.py validate()` refuses a script whose
  scenes (voice-over or on-screen text, not captions or facts) say that a named person "confirmed / said / told / promised…" something (`attributions()`: two capitalised words + verb, or the client's name from Settings,
  also "according to <client>"; organisations, places and "the page says" are fine; 0 hits on the 11 real briefs). It is a PROBLEM, so the automatic run stops like for a pay word. The rule text is in
  `agent/RULES.md` ("Facts come from the page, never from a person") and in the built-in rule `invented`.
- **Frame 0 names the subject** (2026-12-19, usher questions 1 and 5 failed on hooks like "FIRST WEEK"): `agent/RULES.md` Hooks asks for a scene 1 `pill` that names the subject or audience in 2-3 words and a
  `headline` of at most 3 short words that make sense alone (the headline lands word by word with the voice). Prompt rule only, not checked by the server.
- **Fact sources**: any public http(s) website (`check_source` refuses local and private addresses). `source_hosts()` = sites whose pages may be
  captured, suggested or fetched; `make_video.py` reads the same list from Settings.
- Brief-writing rules: `agent/RULES.md` (copied from the global `client-short` skill, which is not used by the dashboard any more). Claude path rules via `agents.path_rule()` (`//c/...` on Windows, `//Users/...` on macOS).
- The agent **never** renders, downloads, posts, installs or deletes. Those are done by the server (automatic run) or from button clicks.
- **Automatic run (always on, user decision 2026-12-11: no human step until the video is made)**: after a script is written
  (draft, revision, or a compare draft picked) `auto_short()` → `make_video.py --check` (any PROBLEM other than photos/captures
  stops the run: `state.auto.error`) → script approved → `auto_pictures()` (captures website scenes; finds or makes the
  photos, see "Background pictures"; scenes still without a picture get `{"color": "navy"}` = the moving design background
  `DesignBg` in OrangeShort.tsx) →
  `render(auto=True)` → if render + all QC checks pass, `videoApproved` (stage *ready*); a QC failure stays in *review* for a person.
  Post drafts with 0 rule problems are approved automatically (`auto_approve_post`). Posting itself stays manual. The approve
  buttons remain as the fallback when a run stops. `state.auto = {step: checking|fixing|wording|pictures|render|held|done|stopped, error}` shows on the
  Short page (`autoBox` in app.js). Tests use `tests/fake_render.py` (`CLIENT_STUDIO_FAKE_RENDER`). State writes from threads
  go through `STATE_LOCK`; `read_json`/`write_json` retry on Windows sharing errors.

- **Background pictures** (`pictures.py`, user decision 2026-12-12: found or made inside the automatic run, no person): per
  scene a search on Openverse (CC0/PDM, portrait, only stocksnap/rawpixel/wikimedia/wordpress; no key, 1000 requests a day) →
  numbered sheet of up to 6 → one Antigravity run picks a number per scene, or makes the picture with its built-in
  `image-generator` subagent → saved through `save_photo()`. Also read-only (`--mode plan`, `agents.picture_command`): the
  prompt must say "not a coding task, no plan", otherwise plan mode only writes a plan. Made pictures land in
  `~/.gemini/antigravity-cli/brain/<conversation>/`; `made_picture()` accepts only new images from there or the job folder.
  About 1–2 minutes for 4 scenes, uses the Antigravity quota. Origin in `state.pictures` (photo + page link / ai / person), shown on
  the Short page. `state.designScenes` remembers which photo a fallback scene wanted; "Find pictures" tries again.
  A wrong path in the answer is looked up by file name (`locate`), missing pictures get a second try after 45 s, and a hook
  without a picture borrows another photo of the same Short instead of a plain card.
  Needs Antigravity installed, also when another agent writes the script.
  **No picture could be made** (2026-12-15: the picture quota of Antigravity runs out after a few Shorts a day): the answer also names the
  `closest` free photo and the `problem`. Quota used up → the closest photo at once, no second try; another problem → second try first, then
  the closest photo. `closest` is 0 when nothing really suits. `state.pictureProblem` = the reason in plain words. A video with scenes that
  still miss their picture (`designScenes`) is not approved: `auto.step` = `held`, stage *review*; "Find pictures" finds them later and then
  makes the video again by itself.

- **Story formats** (`formats.py`, user decision 2026-12-12: "creative but professional", the look stays, the story changes):
  `engine/briefs/formats/<id>.json` = price-tour, one-question, step-by-step, myth-or-fact, a-or-b, check-first (example scenes, "useFor", "must").
  `start_draft` stores `state.variety` = allowed formats (not those of the last 2 Shorts) + background order / opening / ending of the
  last one; the prompt lists them and the job folder gets `reference/format-<id>.json` (the template there has no scenes: agents
  copied them). `run_auto_short` checks format, "must", max 1 plain card, photo in first + last scene, other background order;
  a script that fails goes back to the agent at most twice (`fix_variety`, step `fixing`), then the run stops with the reason.
  `state.variety` is dropped once passed and on a person's own revision (their wish wins). New scene types in `OrangeShort.tsx`:
  `number`, `step`, `answer`, `myth`, `versus` (split screen, second picture in `bg.photoB`); `title` has `place: "low"`. Openings/endings are only asked for in the prompt, not enforced.

### Stages (per slug, `stage_of`)
`script` (script awaiting approval) → `photos` (photos missing) → `render` (ready to render) → `review` (video made, not approved yet) → `ready` (ready to post).

### API (all POST routes require same origin)
| Route | Does |
|---|---|
| `GET /api/videos` | list + current job |
| `GET /api/video/<slug>` | brief, state, photos, posting md, QC md |
| `GET /media/<slug>/<slug>.mp4 \| <slug>-qc.jpg \| bg-N.jpg` | files (Range supported) |
| `POST /api/draft` `{topic, url, slug?, notes}` | Claude writes `briefs/<slug>.json` (draft) + `data/<slug>.photos.json` |
| `POST /api/revise/<slug>` `{feedback}` | Claude revises; resets script approval |
| `POST /api/approve-script/<slug>` | runs `--check`, sets `scriptApproved` |
| `POST /api/pictures/<slug>[?file=bg-N.jpg]` | job: find or make the missing pictures, or another one for that file |
| `POST /api/photo/<slug>?file=bg-N.jpg` `{source}` | downloads from images.unsplash.com only (user clicked approve) |
| `POST /api/photo/<slug>?file=bg-N.jpg&mode=upload` | raw image body; all photos fitted to 1080×1920 JPEG |
| `POST /api/page/<slug>?file=page-N.jpg` | the person clicked "Capture page": `engine/scripts/capture_page.mjs` (Remotion's headless Chrome over DevTools, Node built-in WebSocket) saves a 1080 px wide picture of the brief's `bg.section` on `bg.url` (fact-source sites only). It stops above the first pay/bonus/commission/advance/money text (`capture_stop()`), is refused when < 820 CSS px are left, and the server re-checks the captured text with `EARN_BLOCK_RE`/`MONEY_RE`/`EARN_WARN_RE` before keeping it |
| `POST /api/render/<slug>` | sets brief `status: approved`, runs full pipeline; copies an approved video to `out/<slug>-approved-vN.mp4` first |
| `POST /api/approve-video/<slug>`, `/api/open-folder/<slug>`, `/api/stop` | — |
| `GET /api/plan` | content plan items (+ linked Short stage), Claude's topic suggestions, suggest job |
| `POST /api/plan` · `/api/plan/<id>` · `/api/plan/<id>/delete` | add / update / remove a plan item (`topic, type short\|x\|text, platforms, date, url, status idea\|progress\|ready\|posted, notes`) |
| `POST /api/plan/<id>/start` | Short / X / text: starts the Claude draft, links the slug, returns `route` |
| `POST /api/short-posts/<short>/x\|text\|carousel` `{agents?}` | posts that retell an approved Short (script approved): post slug `<short>-x` / `<short>-text`, meta `fromShort`, agent gets the brief as `reference/short-brief.json` and may use only its facts; one of each type per Short (409 after); redraft/revise keep the link. Short detail returns `shortPosts` |
| `GET /api/posts` · `GET /api/post/<slug>` | text posts list / detail (+ `problems`, `warnings`, X-weighted `counts`) |
| `POST /api/posts/draft` `{topic, type x\|text\|carousel, url, notes}` | Claude writes `data/posts/<slug>.content.json` and runs `server.py --check-post <slug>` itself |
| `POST /api/post/<slug>/save\|revise\|redraft\|approve\|unapprove\|images\|open-folder` | hand edits (remove approval), Claude revision, approve only with 0 problems |
| `GET /api/ready` · `POST /api/ready/mark` `{kind short\|post, slug, platform, posted}` | approved Shorts (from `-posting.md`) and posts grouped per platform; the user marks each platform as posted by hand (plan row → *posted* when all are done) |
| `POST /api/publish/prepare\|start\|retry\|check\|not-there` · `GET /api/publish/preview/<id>.mp4` | Publish a ready Short to Instagram + Facebook + YouTube (only the connected ones) after a person confirmed it (`publish.py`; design and rules: `docs/publish-meta.md`, `docs/publish-youtube.md`, `docs/publish-buffer.md`). Also TikTok, X and LinkedIn through Buffer, and with `kind: "post"` text posts to X and LinkedIn. YouTube: `captions.youtube` = description, `title` separately; X: `reply` = first reply. `Origin` header required, refused from a phone |
| `POST /api/agents/key` `{agent, key}` or `{agent, remove: true}` | save / delete an API key. `Origin` required, refused from a phone and while a job runs |
| `GET /api/meta` · `POST /api/meta/app\|connect\|choose\|test\|disconnect` · `GET /auth/meta/callback` | Settings > Connections: connect a Facebook Page + its Instagram account by Facebook login (`meta.py`). Never returns a secret; `Origin` required, refused from a phone |
| `GET /api/youtube` · `POST /api/youtube/app\|connect\|test\|disconnect` · `GET /auth/youtube/callback` | Same for a YouTube channel (`youtube.py`, `{clientId, clientSecret}` of the person's own Google Cloud project in Personal mode) |
| `GET /api/buffer` · `POST /api/buffer/app\|choose\|test\|disconnect` | Same for X, LinkedIn and TikTok through Buffer (`buffer.py`, one `{key}`; no login page) |
| `GET /api/settings` · `POST /api/settings` | user profile (`client` in the file; used in prompts), writing `voice`, video `speechVoice`, fact sources (any public website), rules, extra blocked words, agent + model + `agentAccess`. GET also returns `builtinRules` and `speechVoices`. All platforms are always on |
| `POST /api/suggest` `{count, notes, week?}` · `/api/suggestions/dismiss` `{topic}` | The agent reads the fact sources and writes `data/_suggestions.json`; nothing enters the plan until the user adds it. `week: "YYYY-MM-DD"` = week plan: one topic per day for 7 days (~4 Shorts, 2 X, 1 text), topics without a date in that week are dropped; UI "Add all N to plan" |

### Files
| What | Where |
|---|---|
| Dashboard code | `server.py`, `static/` |
| Pop-ups | Never the browser's `confirm()` / `alert()`: use `ask(message, {ok, cancel, danger})` (Promise → true on OK; Esc, Cancel or a click outside → false) and `notice(message)` in `app.js`, dialog `#askDlg` in `index.html`. First paragraph (before a blank line) = title. `danger: true` = red button and Cancel gets the focus |
| Look & themes | Fonts IBM Plex Sans/Mono (`static/plex-*.woff2`, local). Light/dark toggle in the sidebar (`localStorage cs-theme`, default follows the OS). Dark = `static/theme-dark.css` (tokens + hand fixes) + the generated `DARK-AUTO` block at the end of `style.css`. Motions (copy check, rolling counts, X character ring, sliding menu/tab highlight, stage line fill, job progress bar, loading skeleton, dialog/toast entry): `static/motion.js` + `motion.css`, loaded before `app.js`, off under prefers-reduced-motion. Text contrast must pass WCAG AA (4.5:1, large text 3:1) in both themes (checked 2026-12-11): white text on orange uses `--accent-strong` (#C94F26), not `--accent`/`--orange`; only disabled buttons and locked cards may be dimmer. Phones (≤ 820 px, checked at 375 px 2026-12-11): the sidebar becomes a sticky top bar with a menu button; the menu slides in from the right (`.drawer`), tables stack as labelled cards up to 1240 px (`labelTables()` in app.js sets `td[data-label]`), the calendar shows dots plus a month list under it (`.cal-agenda`), touch screens get ≥ 36 px buttons and 16 px inputs (`pointer: coarse`). After changing colours in `style.css`, rerun `python tools/make_dark.py static/style.css` or add the dark rule to `theme-dark.css`. |
| Content plan / suggestions | `data/_plan.json`, `data/_suggestions.json` |
| Settings | `data/_settings.json` (missing file = defaults in `DEFAULT_SETTINGS`) |
| Posted record (manual) | `data/_posted.json` (`"<kind>:<slug>": {platform: date}`) |
| Publish records | `data/_publish.json` (per Short + platform), upload copies in `data/publish/`. Never edit by hand: they prevent double posts |
| Meta connection | `data/_meta.json`: names and ids in plain text; app secret and tokens sealed by `secretbox.py` (Windows DPAPI, macOS Keychain), useless on another computer |
| YouTube connection | `data/_youtube.json`, the same way. Steps for the person: `#/guide/youtube` (`static/guides.js`) |
| Buffer connection | `data/_buffer.json`, the same way (key sealed). Steps for the person: `#/guide/buffer` |
| Text posts | `data/posts/<slug>.json` (state) + `<slug>.content.json` (blocks, facts, sources). X set = x1, x2, x3 + reply (link only in reply); text = linkedin + facebook |
| Post rule check | `python server.py --check-post <slug>` (same `check_post` the dashboard uses) |
| Dashboard state per video | `data/<slug>.json` (`scriptApproved`, `videoApproved`, `photoSearch`, `request`, `history`) |
| API keys | `data/_agent-keys.json`, sealed by `secretbox.py` (useless on another computer) |
| "How to install" pages | `static/guides.js`: two ways per agent with the official links: Local agent = install + sign in (terminal), API key = browser steps only (which page and button), with a line that says whether the program is on this computer; `#/guide/<agent>/key` scrolls to the key way; the button shows only for an agent that is not installed (else: "How to get a key" in the open key field); check them again when a CLI changes |
| Agent instructions | `agent/` (`CLAUDE.md` + `RULES.md`, copied into every job folder) · adapters `agents.py` |
| Briefs | `WORK/briefs/<slug>.json` — schema in `engine/briefs/README.md`, template `engine/briefs/_template.json` |
| Composition | `engine/src/orange/OrangeShort.tsx` (data-driven "Editorial Orange"), registered in `engine/src/Root.tsx`. Keep text out of the lowest 470 px: the platforms put their own name and caption there |
| Pipeline | `engine/scripts/make_video.py <slug> [--check] [--step voice\|render\|qc\|pack] [--force-voice] [--allow-draft]` |
| Outputs | `WORK/out/<slug>.mp4`, `-qc.jpg`, `-qc.md`, `-posting.md` |
| Photos | `WORK/public/images/<slug>/bg-N.jpg` (Remotion gets `--public-dir=WORK/public`) |
| Client notes / video log | Obsidian vault `C:\Users\LENOVO\Obsidian Vault` → `Proyek/Klien - Relokasi Australia.md` (existing note, name kept; rows go under its "Video yang sudah dibuat" table, else a new "## Videos made") |
| Style guide / templates | `C:\Proyek\agent-os\templates\` (00-style-guide.md: orange #E8663A, navy #16242F, cream #EFE6DA, peach #F4A97F) |
| Auto-upload research | `C:\Proyek\agent-os\riset-upload-otomatis.md` |

Old engine `C:\Ghatfan\Coba\short-explainer`: do not touch the user's Bali composition `BaliRemoteExplainer`, `VIDEO_STYLE_CONTEXT.md`, the `src-backup-*` folders (none of them are in this repo).
Repo: private GitHub `wordpressdevelop44-crypto/client-studio` (branch `main`). `.gitignore` keeps client data, media and secrets out.

### Tooling notes
- Voice: edge-tts 7.4.1, `en-GB-OliverNeural` (default) or `en-GB-HollieNeural` (Settings `speechVoice`; older brief `voice` fields are ignored); cached per scene in `public/audio/<slug>/voice-cache.json`.
- No system ffmpeg: QC uses Remotion's bundled ffmpeg (`npx.cmd remotion ffmpeg`, small filter set: `scale`, `crop`, `loudnorm`, `volume`, `amix`, `atempo`, `silencedetect`…; encoders aac, libmp3lame, opus) + Python/Pillow.
- Write JSON as UTF-8 without BOM (`load_brief` tolerates a BOM via utf-8-sig).
- Windows: `claude` is `C:\Users\LENOVO\.local\bin\claude.exe`; use `npx.cmd` / `npm.cmd`.

## Run & test
```powershell
python C:\Proyek\client-studio\server.py      # or double-click "Start Client Studio.bat"
```
Preview tool config: `.claude/launch.json` in this repo (also `C:\Proyek\agent-os\.claude\launch.json`) → `client-studio` (port 3838).
Quick checks: `GET /api/videos`; POST with a foreign `Origin` must be 403; `/media/..` traversal must be 404; render of an unapproved brief must be refused.
Automated tests (sample content from `tests/fixtures.py`, a temp work folder; never real client data):
```powershell
python tests\test_server.py      # 495 checks; own server copy on port 3939; AI agents replaced by tests/fake_agent.py (offline, free)
python tests\test_publish.py     # 154 checks; publishing and connecting against tests/fake_meta.py (pretend Meta on this computer)
python tests\test_youtube.py     # 62 checks; the same for YouTube against tests/fake_youtube.py
python tests\test_buffer.py      # 68 checks; X, LinkedIn and TikTok against tests/fake_buffer.py
python tests\test_reliability.py # Windows startup, desktop notifications and restart recovery (env overrides, offline)
python tests\demo_publish.py     # try the Publish window by hand: http://127.0.0.1:3940/#/social, nothing is posted
                                 #   (add --login to try Settings > Connections; stop the demo before test_server.py: both use port 3940)
python tests\test_update.py      # update mechanism on throw-away git repos
python tests\render_smoke.py     # full voice -> render -> QC -> pack of a sample Short (~4 min, needs internet for the voice)
```
GitHub Actions: `.github/workflows/tests.yml` (Linux, every push: server + publishing tests, brief check + TypeScript check),
`mac.yml` (macOS, only by hand: Actions > Mac test > Run workflow; real installer twice, launcher + setup checks, server/update tests, render smoke, sample video kept 7 days).
Test switches: `CLIENT_STUDIO_PORT` (server port), `CLIENT_STUDIO_TEST=1` (engine skips AgentOS / Obsidian copies).

## Status (2026-12-11)
- `hoi-an-relocation-package` — approved by the user, stage *ready* (copy: `out/hoi-an-relocation-package-approved-v1.mp4`).
  Made before the dashboard existed, so it has no `data/<slug>.json`: `get_state()` derives the approvals (normal, not lost).
  Normalised to -14 LUFS on 2026-12-11 (backup `out/hoi-an-relocation-package-before-loudness.mp4`); no music yet (re-render adds it). Nothing posted.
- `hoi-an-relocation-package-x` — X set made from that Short by Claude, draft, waiting for the user's approval.
- `check-before-sales-job-abroad` — drafted by Claude via the dashboard (6 scenes, 78 words), **waiting for the user's script approval**; photos not chosen yet.
- `applying-through-dream-sales-jobs-is-free` — X post draft, waiting for approval.
- Week plan 14–20 Dec 2026 suggested by Claude (`data/_suggestions.json`), not added to the plan yet.

## Dashboard menu (changed by the user 2026-12-12)
**Dashboard** (was Overview) · Content plan · **Shorts** (Script, Background photos, Render, Review, Captions) · X & text posts · **Post to Social Media** (YouTube, TikTok,
Instagram, Facebook, X, LinkedIn) · **Settings** (User & rules, AI agent, Connections, Mobile access, Setup & help). A click on a main item opens its first
sub page (a second click hides the sub menu); only the open item shows its sub menu; on phones the whole menu is a sidebar
that slides in from the right (`setDrawer()` in app.js, button `#menuToggle` next to the theme button, user decision 2026-12-12). Every sub page has an icon (inline SVG in
`index.html`; platform logos from `PF_SVG`); opening a sub menu unfolds it with the items coming in one by one (`showSub()` in `motion.js`), a second click on
the open main item folds it away without leaving the page (`subClosed`). The Short is chosen at the
top of each step page and remembered (`localStorage cs-short`). "Publish to …" is on every platform page, switched off where no API is connected.
Say "User" in the UI, not "Client" (the app name stays Client Studio), and "Mobile", not "Phone". (YouTube long-form was dropped by the user on 2026-12-10: not used.)
Dashboard (`renderDashboard()`): 4 numbers, running job, **Schedule** (`scheduleView()`: two weeks of the content plan, arrows move a week, "+" adds a topic;
shares `calCell`/`calChip`/`calAgenda` with the month calendar), Needs action, In production (pieces per step), Posting per platform.
Built: Dashboard, Content plan (list sorted by date, or a month calendar — List/Calendar switch remembered in `localStorage cs-plan-view`; Monday first, coloured dot per type, overdue outlined red, posted struck through, "+" on a day adds a topic with that date, clicking a topic opens its Short/post or the edit form, "No date yet" list underneath — Claude topic suggestions), Shorts, X & text posts, Post to Social Media, Settings. All menus are built.
Build order agreed: Overview + Content plan → X & text posts → Ready to post → Settings. Calendar view built 2026-12-11.
Client (Jeff) wants everything fully automatic; automation and the posting method are decided later (posting still needs the user's OK).
UI routes: `#/dashboard`, `#/plan`, `#/shorts/<slug>/<script|photos|render|review|captions>`, `#/posts`, `#/posts/<slug>`, `#/social/<platform>`,
`#/settings/<user|agent|connections|mobile|setup>`, `#/guide/<agent>` (not in the menu). Old links (`#/overview`, `#/ready`, `#/setup`, `#/shorts/<slug>`, `#<slug>`) redirect.

## Open items
1. **Posting**: Instagram + Facebook through Meta's official API (chosen by the user 2026-12-12, `docs/publish-meta.md`). Built and tested with a pretend Meta: `publish.py`, `meta.py`, `secretbox.py`, Publish window, Connect in Settings > Connections. Agus's test accounts + app exist (Development mode). Login and a test video worked with the real Meta on 2026-12-12 (`tests/trial_meta.py`: own folder `~/ClientStudio-trial`, port 3942, real connection). Open: Jeff's accounts + app (Live mode needs another login), first real post, then the "never posts" texts. The button is switched off until an account is connected. Every post needs a person's confirmation. **YouTube** (chosen by the user 2026-12-12, `docs/publish-youtube.md`): built; login and a neutral test video worked with the real YouTube on 2026-12-12 (Agus's own channel and Google Cloud project, `tests/trial_meta.py`). Jeff needs his own project. **X, LinkedIn, TikTok** (chosen by the user 2026-12-12: free ways only, `docs/publish-buffer.md`): built through Buffer's free plan; a neutral test video to X and TikTok was published through the real Buffer on 2026-12-15 (Agus's test accounts); Agus looked at both posts and found them fine. LinkedIn: Agus's own LinkedIn account is blocked, but the publish records of 2026-12-16 show LinkedIn posts as `published` through Buffer (profile "Bambang Prakoso"; not looked at on LinkedIn by me). Scheduling: slots + due list built 2026-12-16 (see Posting schedule); automatic posting of a confirmed slot and Autopilot: see their sections above. Checked 2026-12-12 before that choice: X pay-per-use, about USD 0.25 per set (prepaid); LinkedIn personal profile possible (login every 60 days), company Page needs approval; TikTok refuses apps for own use, paid way: Upload-Post (USD 16–24/mo). Every post needs confirmation; set the AI label correctly.
2. Pictures are found or made automatically (`pictures.py`). Choosing one by hand still works: Unsplash address (the server downloads only from images.unsplash.com) or upload. A free Pexels key would give more real photos (needs an account; not built).
3. Ideas not started: more styles beyond Editorial Orange.

## Reference course (Skool)
This project follows the Skool course **AI Profit Boardroom → "2: Beginner to Expert Roadmap 2026"**
(`https://www.skool.com/ai-profit-lab-7462/classroom`, needs the member login in Chrome). Read in full on 2026-12-11
(lesson text + linked Google Docs; not the videos, not the file attachments `Video Editing Skill`, `faceless-video.zip`,
`explainer-editor.zip`, not the bonus "Focus Protocol" course). Their tone (polarising, "rant", hype) and income talk do
**not** apply: the client content rules above always win.

| Week | What it teaches | Status in Client Studio |
|---|---|---|
| 1 Automate Anything | Pick one repeated task a week, describe it to an agent, test, save as a skill; human may keep the posting step | Same approach |
| 2 AI Videos | HeyGen avatar + ElevenLabs voice (paid, skipped). SOP "HeyGen Method": hook decides everything, facts only, no invented stories, no income talk, voice 1.1x, music under the voice, audible at half volume, mark AI as "altered content". Editing prompt: cut silences, loudnorm **-14 LUFS**, 1–3 word captions on a dark pill with key words in an orange highlight box, cut/punch-in every 2–5 s + soft whoosh, nothing static > 2 s, one big word per scene, show the real thing (page scrolls of the source site) not text cards, source tag on b-roll, thin progress bar, local fonts, QA 12–15 snapshot frames, repurpose into X/LinkedIn/FB posts | Have: facts-only rules, word-timed captions (`OrangeShort.tsx`), QC frame, AI label, local fonts, -14 LUFS loudness, music, key-word highlight, hook effects, site scrolls. Voice 1.1x tried and rejected by the user |
| 3 X Posts | One hook inside the tweet; each line on its own line with a blank line between; sentences ≤ 12 words; facts only; CTA tailored to the content; reject worn-out hook **structures**: "Stop paying for X", "X just killed Y", "You're using X wrong", "Everyone is sleeping on X", "I built X in Y time", "No X. No Y. No Z." | Have: ≤ 12 words, facts, link in reply, hook rule + banned hook structures (`agent/RULES.md` "Hooks"), posts made from an approved Short |
| 4 Shorts | ~30 s / ~75 words; **Hook (3–5 s) → secondary hook (curiosity) → deliver**; facts only from the official site; optionally 3 versions and pick one; every Short points to a funnel (link in bio / pinned comment); post daily, batch a week; AI label on; Instagram max 5 hashtags; Remotion is an accepted editor; posting via Blotato (paid) | Have: length, facts, compare mode, AI label, 5 hashtags, Remotion, hook + secondary hook, funnel CTA line, week plan ("Plan a week"). Not built: posting (see Open items) |

Suggested order (all free, user decides): 1) hook rules — **done 2026-12-11**: "Hooks" section in `agent/RULES.md`
(Shorts + posts), referenced from `post_prompt` / `post_revise_prompt` in server.py;
2) loudness — **done 2026-12-11**: after render `normalize_loudness()` brings audio to -14 LUFS / peak -1.5 dBTP (bundled ffmpeg `loudnorm`, 2-pass linear, video stream copied); QC checks -14 ±1 LUFS and peak ≤ -1 dBTP; 3) key-word highlight + cut effects — **done 2026-12-11** in `OrangeShort.tsx`: **hook only** (user found it too busy on every scene): one orange highlight box per caption line in scene 1 (number > accent headline > headline > chips/steps, or scene `highlight`), photo punch-in on scene 1, white flash + whoosh on the scene 1 → 2 change (`HOOK_CHANGES`); calm extras on every scene: thin orange underline under the key word in later scenes, thin orange progress bar along the top edge (`make_whoosh()` writes `WORK/public/sfx/whoosh-v1.wav`, our own synthesised sound; brief `"sfx": false` turns it off); 4) voice 1.1x — tried 2026-12-11 with samples, **user chose normal speed** (`rate` stays `+0%`); 5) funnel CTA — **done 2026-12-11**: captions end with one line on where to learn more/apply (TikTok/IG "link in bio", FB/LinkedIn the dreamsalesjobs.com link, X link only in the reply) in `agent/RULES.md` + `post_rules()`. 6) posts from a Short — **done 2026-12-11**: card "Posts from this Short" on the Short page (`/api/short-posts`). 7) week plan — **done 2026-12-11**: Suggest topics > "Plan a week" (dated topics, "Add all to plan"). 8) music — **done 2026-12-11** (user listened and approved it as is, on by default): `make_music()` in make_video.py synthesises our own 24 s seamless loop (Am-F-C-G pad + bass + soft arpeggio, no download/licence) to `WORK/public/music/calm-pad-v1.wav` once; `OrangeShort.tsx` `<Music>` plays it at volume 0.10 (~20 dB under the voice) as back-to-back Sequences (not `<Audio loop>`: its volume frame restarts each repeat, which broke the fade-out); brief `"music": false` turns it off. 9) site scrolls — **done 2026-12-11**: scene `bg: {page, url, section}` (max one, not the hook), Short page card "Capture page", `PageScroll` in OrangeShort.tsx (lightly dimmed, then 78% dark under the text, 3 px/frame scroll, address label). Note: on recruitment-facts the package sections sit next to the bonuses, so they are refused; blog pages work.

AgentOS (`C:\Proyek\agent-os`, localhost:3737) still exists with a parallel setup (skill `client-short`, `~/.agentic-os/claude-projects/claude-default`), but the user now prefers Client Studio.
