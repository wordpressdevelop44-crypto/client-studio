# Design: publish Shorts to Instagram and Facebook from the local app

Status (2026-12-12): **build steps 1, 2 and 3 are done** (`secretbox.py`, `meta.py`, `publish.py`, Settings > Connections, the
Publish window). Login and one neutral test video worked **with the real Meta** on 2026-12-12, on Agus's test accounts in
Development mode. Steps 4 (Jeff's accounts, Live mode) and 5 (texts) are open.

**Result of the trial** (`tests/trial_meta.py`, 16.8 s video): both platforms published at the first try, about 1 minute for
Instagram and 2 for Facebook. Caption, picture and the "AI content" label are visible on both; both links work. The upload copy
was accepted as it is. Not checked: what someone without a role in the app sees, and the sound.
Facebook's own name and caption lie over the lowest ~330 px of the video and covered our word captions and source line. Fixed
the same day in `OrangeShort.tsx` (`SOURCE_BOTTOM`, `CAPTION_BOTTOM`); videos made before that need a new render.

**Test set-up (Agus's own, not Jeff's):** Page `TestingPost` linked to Instagram `@6ud8.oy`; Meta app `Testing`, App ID
`1811161043296182`, Configuration ID `1170665232484361`, Development mode, no business portfolio, user access token, the five
permissions of section 7. The App Secret is not written down anywhere; Agus types it into Settings himself.

YouTube works the same way since 2026-12-12: see `publish-youtube.md`.

Plan A only: the local, single-client app. It replaces the SaaS parts of `HANDOFF/` (PostgreSQL, Redis, workspaces,
Next.js) for this feature. `HANDOFF/` stays as background for a possible later product.

## 1. Goal and scope

A person clicks **Publish** on a finished Short, checks it, confirms, and the dashboard sends it to Instagram Reels and
Facebook Page Reels through Meta's official API with the AI label on.

| In version 1 | Not in version 1 |
|---|---|
| One Facebook Page and its linked Instagram professional account | Several clients or accounts |
| Shorts (video + caption) | Facebook text posts (possible later) |
| Publish now | Scheduled publishing |
| Retry per platform, protection against double posts | YouTube, TikTok, LinkedIn, X (still by hand) |
| "Mark as posted" by hand stays as it is | Editing or deleting posts that are already live |

Rules that stay true:
- The server stays on `127.0.0.1`. The computer calls Meta; nothing on the internet calls the computer.
- **Nothing is published without a person confirming that exact video, caption and account.** (Since 2026-12-16 the confirmation may be given
  once for a scheduled slot instead of at the time of posting: see "Automatic posting of a confirmed slot" in AGENTS.md. The same exact-match rule holds.) The automatic run still stops
  at *Ready to post*.
- Without a connected account, everything else works as today.

## 2. What Meta's documentation says (read 2026-12-12)

| Topic | Finding | Effect on this design |
|---|---|---|
| Local file upload | Both platforms accept a file sent to `rupload.facebook.com`. Instagram offers it only to apps using **Facebook Login for Business** | No public video address or hosting for the video |
| Development mode | Content made in this mode "can only be seen by role users" | Good for tests. **Real posts need the app in Live mode** |
| App Review | Standard Access is enough for accounts the app's own people own or manage | Expected not to be needed. Confirm with the first Live post |
| AI label | `is_ai_generated` exists on both platforms | Always sent as `true`, no switch to turn it off |
| Limits per 24 h | Instagram 100 posts (one section says 50), Facebook 30 Reels | Far above our use |
| Video length | Instagram 3 s to 15 min, Facebook 3 to 90 s | Our ~30 s Shorts fit |
| Page token | One made from a long-lived login (~60 days) has no fixed end date but can be revoked | Reconnecting should be rare, but must be handled |
| API version | v27.0 (4 Nov 2026) | One constant in the code |

This corrects `HANDOFF/panduan-setup-publish-pemilik.md`, stage C: a Development-mode test is **not** visible to the public.

**Seen in the Meta dashboard (2026-12-12):**
- `http://localhost` return addresses are allowed automatically, **only in Development mode**, and cannot be added to the
  list. A Live app therefore needs another way to log in: most likely a System User token (needs a business portfolio).
- Meta now calls "Instagram API with Facebook login" the old method. It still works, but new features come only to
  "Unified login", which requires a business portfolio. Compare both before setting up Jeff's accounts.

- Second trial the same day: a real Short made by the automatic run (34 s, 22 MB), from topic to both test accounts. Instagram's
  upload server failed at random with `{"debug_info": {"type": "ProcessingFailedError"}}` (2 of 5 uploads of the same good file).
  The upload is now repeated by itself, up to 5 times with a new id; nothing is visible at that stage.
- The internet connection to Meta sometimes hangs before it opens (about 1 in 4 on Agus's computer). `meta.py` opens it again, up
  to 5 times; nothing has been sent at that point, so this can never cause a double post.

**Not stated in the pages read; answers from the trial:**
1. ~~Whether `http://localhost:3838/...` is accepted as a login return address.~~ Yes, in Development mode (see above).
2. Whether switching to Live needs a privacy policy address (likely). **Still open.**
3. Which token Instagram wants for upload and publish (Meta's pages disagree: user or Page token). The Page token works for everything.
4. Exact field names: `instagram_business_account` on the Page, `permalink` (Instagram), `permalink_url` (Facebook, without the domain).

## 3. What the person sees

**Settings > Connections** (computer only)
- *Not connected*: short explanation and a **Connect** button.
- *Connected*: Page name, Instagram name, date connected, **Test connection**, **Disconnect**.
- *Needs reconnecting*: the reason in plain words and a **Reconnect** button.

**Post to Social Media**, on the Instagram and Facebook pages
- One **Publish to …** button per Short, on every platform page. It is switched off, with the reason next to it, on platforms
  without an API, when no account is connected, and on a phone. The window opens with only that platform ticked.
- It opens a dialog (our own `<dialog>`, not the browser's pop-up) with the video, a tick box for each platform with the
  exact account name, an editable caption for each, the line "AI-content label: on", and any problems found.
- The button names the action: **Publish to Instagram and Facebook**. Cancel has the focus.
- Progress per platform: *Preparing → Uploading → Meta is processing → Published*, then a link to the post.
- Failure: a plain reason and **Try again** for that platform only.

Texts saying the dashboard never posts must change with this: `static/index.html:49`, `static/app.js` (lines 249, 889,
997, 1016), `README.md:4`, the docstring in `server.py:9`, and the posting notes in `AGENTS.md`.

## 4. How it fits into the code

```
Post to Social Media ──► server.py routes ──► publish.py  (checks, upload copy, steps, retry, resume)
Settings      ──►                      ├─► meta.py     (login, Graph API calls; the only file that talks to Meta)
                                       └─► secretbox.py (encrypt/decrypt with the operating system)
WORK/data/_meta.json      connection: names and ids in plain text, secrets encrypted
WORK/data/_publish.json   one record per Short and platform
WORK/data/publish/        temporary upload copies, removed after success
```

Python standard library only: no new packages.

- **Not part of `JOB`.** Publishing has its own single worker and lock, so a render and an upload can run together. It is
  safe because the upload uses a frozen copy, never `out/<slug>.mp4` itself.
- **`mark_posted()` is reused** after success, so the Posted list and the content plan stay in step. The
  rules for manual marking do not change.

### Routes

| Route | Does |
|---|---|
| `GET /api/meta` | Connection status. Never returns a token or the app secret |
| `POST /api/meta/app` `{appId, configId, appSecret}` | Saves the Meta app details, secret encrypted |
| `POST /api/meta/connect` | Returns the Facebook login address with a one-time `state` |
| `GET /auth/meta/callback` | Checks `state`, swaps the code for tokens, then shows Settings |
| `POST /api/meta/choose` `{pageId}` | Picks the Page when there are several |
| `POST /api/meta/test` · `/api/meta/disconnect` `{forgetApp?}` | Checks the connection (publishes nothing) · revokes it at Meta and deletes the local tokens, with `forgetApp` also the app details |
| `POST /api/publish/prepare` `{slug}` | Runs the checks, freezes the copy, returns the preview and a one-time `confirmId` |
| `GET /api/publish/preview/<confirmId>.mp4` | The frozen copy, shown in the window |
| `POST /api/publish/start` `{confirmId, platforms, captions}` | Starts publishing exactly what was previewed |
| `POST /api/publish/retry` `{slug, platform}` | Tries one failed platform again |
| `POST /api/publish/check` · `/api/publish/not-there` `{slug, platform}` | When not certain: ask Meta again (never publishes) · the person says the post is not there |
| `GET /api/ready` | Also returns the publish state per platform |

`confirmId` lasts 15 minutes, works once, and is tied to the video fingerprint, platforms and accounts. If any of these
changes, the person has to look again. Captions are re-checked when publishing starts.

## 5. Checks before publishing

Blocking:
- The Short is at stage *ready* and not already posted on that platform, by hand or by the dashboard.
- Caption not empty; no pay words (`EARN_BLOCK_RE`); no blocked words from Settings; Instagram has at most 5 hashtags.
- Video is 9:16, 3 to 90 seconds, H.264, with sound, and below 300 MB.

Warnings: the existing income and price warnings (`EARN_WARN_RE`, `MONEY_RE`). `check_post()` takes a whole text post, so
its per-text part moves into a small shared function used by both.

**Upload copy.** Our finished videos have two edit lists and ~272 kbps sound. Instagram asks for no edit lists and
128 kbps. The bundled ffmpeg can fix both without touching the picture (tried 2026-12-12 on a copy of
`check-before-sales-job-abroad.mp4`: 0 edit lists, 131 kbps, `moov` first, 16.4 MB):

```
-c:v copy -c:a aac -b:a 128k -ar 48000 -use_editlist 0 -movflags +faststart
```

In that copy the picture starts 0.07 s late, which should not be noticeable (no lips on screen), but watch it once. Key frames
are up to ~8 s apart while Facebook asks for 2 to 5 s. If Meta rejects it, the copy must be re-encoded.

## 6. Publishing steps

**Instagram**
1. `POST /{ig-id}/media` with `upload_type=resumable`, `media_type=REELS`, `caption`, `share_to_feed=true`, `is_ai_generated=true` → container id.
2. `POST https://rupload.facebook.com/ig-api-upload/{version}/{container-id}` with headers `offset` and `file_size`, then the file.
3. Read `status_code` once a minute until `FINISHED` (Meta suggests up to 5 minutes; then show "still processing", keep checking up to 30).
4. `POST /{ig-id}/media_publish` with `creation_id` → post id.

**Facebook**
1. `POST /{page-id}/video_reels` with `upload_phase=start` → video id.
2. `POST https://rupload.facebook.com/video-upload/{version}/{video-id}` with the same headers, then the file.
3. `POST /{page-id}/video_reels` with `upload_phase=finish`, `video_state=PUBLISHED`, `description`, `is_ai_generated=true`.
4. Read `/{video-id}?fields=status` until `publish_status` is `published`.

Instagram runs first, then Facebook. A failure in one does not stop the other.

### Record per platform

```json
{"short:<slug>": {"instagram": {
  "status": "processing", "account": "<ig id>", "videoSha256": "…", "caption": "…",
  "containerId": "…", "postId": null, "link": null, "attempts": 1, "error": null,
  "events": [{"at": "2026-12-14 09:00", "text": "Upload finished"}]}}}
```

`preparing → uploading → processing → publishing → published`, or `failed`, `unknown`, `needs_reconnect`.

### No double posts
1. The record is saved **before** each call to Meta, and every id Meta returns is saved at once.
2. If the answer to the final publish call is lost, the status becomes `unknown`. The dashboard asks Meta about that same
   container or video. It never sends a second publish call until Meta confirms that the first did not go through.
3. If Meta cannot give a clear answer, the person checks the account and clicks "Mark as posted" or "It is not there".
   Trying again uses the same Meta upload, which cannot appear twice as two posts.
4. After a restart, unfinished records are checked the same way. Anything that had not reached the publish call becomes
   `failed` and waits for a click: **a restart never publishes by itself.**

### Errors

| Kind | Behaviour |
|---|---|
| Network problem, Meta busy, rate limit | Up to 3 automatic tries with growing pauses, only before the final publish call |
| Login expired or revoked (error 190) | `needs_reconnect` for that platform |
| Video or caption refused, missing permission | No automatic retry; show Meta's reason in plain words |
| Instagram container older than 24 h | Start again with a new container |

## 7. Security

- **Password:** typed only on facebook.com. The dashboard never sees it.
- **App secret and tokens:** encrypted by the operating system for this user account (Windows DPAPI through `ctypes`, macOS
  Keychain). This replaces the `.env` idea in `HANDOFF/`, where the key would sit next to the data. A copied
  `_meta.json` is useless on another computer. Another program running as the same user could still read them.
- Agus types the app secret into Settings himself. It is never sent through chat or shown again.
- Tokens never appear in logs, error texts, API answers, the diagnostics zip or AI job folders. `meta.py` removes them from
  every error before passing it on.
- `state` is random, works once and expires after 10 minutes. The return page accepts only requests for `localhost:3838`
  or `127.0.0.1:3838`.
- Publish and connection routes **require** the `Origin` header. `same_origin()` today also accepts requests without one.
- **Mobile access:** connection settings are refused from a phone, and so is publishing in version 1 (`phone_gate()` gets
  `/api/meta`, `/auth/meta` and `/api/publish`).
- `meta.py` connects only to `graph.facebook.com` and `rupload.facebook.com`.
- Only these permissions: `instagram_basic`, `instagram_content_publish`, `pages_show_list`, `pages_read_engagement`,
  `pages_manage_posts`. No messages, ads or comments. (`ads_management` and `ads_read` may be demanded if the Page role
  comes through Business Manager: stop and ask Agus first.)

**If the local return address is refused:** create a System User token in Meta Business settings and have Agus paste it once
into Settings > Connections. Meta's docs say such tokens do not expire by default. The rest of the design stays the same. No
public server and no tunnel.

## 8. Build order

Each step ends with a check together with Agus.

| Step | Result | Needs from Agus |
|---|---|---|
| 0. Accounts | Page, Instagram professional account, Meta app | Section 9 |
| 1. Trial script | Answers the four open questions; one test Reel on each platform in Development mode, visible only to app roles | App ready; OK before each test post |
| 2. Connect | `secretbox.py`, `meta.py`, Settings > Connections | Click Connect once |
| 3. Publish | `publish.py`, dialog, progress, double-post protection | Nothing: works against a fake Meta |
| 4. First real post | App in Live mode, one Short public on both platforms | Confirm the post; look at it from an account outside the app |
| 5. Finish | Texts, `README.md`, `AGENTS.md` updated | Read through |

Step 3 can be built before the accounts are ready. Step 2 is safer after step 1, because step 1 decides how login works.

**Automatic tests** (offline, `tests/fake_meta.py`, as with `fake_agent.py`): full success; one platform fails; lost answer
at the publish call gives no second post; restart in the middle; double click; expired login; changed video after the
preview; pay word and 6 hashtags refused; AI label always sent; missing or foreign `Origin` and phone refused; no token in
any log, answer or diagnostics zip. They are in `tests/test_publish.py`. `python tests/demo_publish.py` opens a throw-away dashboard (port 3940) to try the
window by hand. `CLIENT_STUDIO_META_URL` points to the fake and is accepted only for `127.0.0.1` with
`CLIENT_STUDIO_TEST=1`.

## 9. Preparation by Agus and Jeff

1. Facebook Page for Dream Sales Jobs, where Agus may create content.
2. Instagram changed to a professional account and linked to that Page.
3. A Meta app with Facebook Login for Business and the Instagram API. **Recommended: owned by Jeff's business portfolio, Agus
   as admin**, so the client keeps his own access if the work changes hands.
4. The Facebook account that clicks Connect has a role in that app.
5. Before step 4: a privacy policy address, if Meta asks for one.

Development-mode test posts may become visible when the app goes Live: delete them first.

## 10. Decisions

| # | Question | Recommendation |
|---|---|---|
| 1 | Who owns the Meta app? | Jeff's business portfolio, Agus as admin |
| 2 | Edit the caption in the publish dialog? | Yes, with the same rule checks |
| 3 | Publish from the phone? | No in version 1 |
| 4 | Scheduled posts? | Later. They need a computer that is switched on |

## Sources

Meta for Developers, read 2026-12-12 (all under `https://developers.facebook.com/docs/`):
`instagram-platform/content-publishing/`, `.../content-publishing/resumable-uploads/`,
`instagram-platform/instagram-graph-api/reference/ig-user/media/`, `.../reference/ig-container/`,
`instagram-platform/overview/`, `video-api/guides/reels-publishing/`, `development/build-and-test/app-modes/`,
`facebook-login/security/`, `facebook-login/facebook-login-for-business/`,
`facebook-login/guides/access-tokens/get-long-lived/`, `graph-api/changelog/`.
