# Design: publish to X, LinkedIn and TikTok through Buffer

Status (2026-12-15): built, tested against a pretend Buffer (`tests/fake_buffer.py`), and **tried once with the real Buffer**: one neutral
test video to X (with a reply) and TikTok, both reported as published at the first try (about 2 minutes and 1 minute).
LinkedIn is not tried: Agus's own LinkedIn account is blocked. That is a problem of the account, not of Buffer or Client Studio.

Why Buffer: Agus wants free ways only. X's own API is paid per post, TikTok refuses apps for own use, and LinkedIn's company Pages need
an approval. Buffer's free plan has an API and 3 accounts, exactly the three that were missing. Instagram, Facebook and YouTube stay on
their own official APIs.

It follows `publish-meta.md`: same Publish window, same confirmation, same record in `data/_publish.json`, same protection
against double posts. Only the differences are written here. `buffer.py` is the only file that talks to Buffer.

## What Buffer's pages say (read 2026-12-12)

| Topic | Finding | Effect |
|---|---|---|
| Free plan | 3 channels, 10 scheduled posts per channel at one time, 1 scheduled thread, API included | Enough for one post a day per platform |
| API limits (free) | 150 requests in 15 minutes, 600 a day, 1,000 per channel in 30 days; 30 uploads a minute | One publish is about 10 requests |
| Video | Uploaded from this computer (`tus`), up to 1 GB, 100 MB per request | No public address needed |
| AI label | `isAiGenerated` for X and TikTok. **Nothing for LinkedIn** | Always `true`; see LinkedIn below |
| X | Post and reply as `thread`; 280 characters (X counting) for a free X account | Same rule check as the X posts |
| TikTok | Caption with a video: 2,200 (an emoji counts as 2). Needs a TikTok business account | Checked before publishing |
| Key | Made by the person at Buffer, works for the whole Buffer account | Sealed like the other secrets |

## Steps

1. Upload the video (not for a text post) -> asset id.
2. `createPost` with `saveToDraft: true`: a draft nobody sees. A lost answer here can only leave a spare draft at Buffer.
3. `editPost` on that draft with `mode: shareNow`. This is the publish call: `sent` is saved before it. A draft that was sent cannot be
   sent again, so one draft is at most one post.
4. Ask `post` until the status is `sent` (published) or `error`. Still `draft` three times in a row = not published, "Try again"
   uses the same draft.

`error` on a post without a reply = failed, with Buffer's words. On X **with** a reply it becomes "not certain": the post can be online while
only the reply failed, so a person looks first.

## What is posted

- **X**: ONE of the options from the posting pack (chosen in the window, can be changed), with the video, and the link in the first reply.
- **LinkedIn**: the LinkedIn text with the video. There is no AI label through Buffer, so the text must say it: "Video made with AI
  tools." is added in the window, and a video text without the word "AI" is refused.
- **TikTok**: the caption with the video.
- **Text posts** (X & text posts): X and LinkedIn can be published too, without a video. Their Facebook text is still posted by hand.

## Connection

`data/_buffer.json`: names and ids of the accounts in plain text, the key sealed (`secretbox.py`). Routes: `GET /api/buffer`,
`POST /api/buffer/app {key}|choose {platform, account}|test|disconnect`; computer only, `Origin` required. With several accounts for one
platform the person chooses. "Check again" reads the list again. The person's steps are in the app: `#/guide/buffer` (`static/guides.js`).

## Real test

2026-12-15, `tests/trial_meta.py`, Agus's test accounts on Buffer's free plan. The key and the accounts were accepted, and both posts got a link back.
Agus looked at both posts (AI label, sound, reply with the link) and found them fine.
Still to try: LinkedIn (profile, and a company Page on the free plan) and text posts without a video.

Channels are connected at `publish.buffer.com/settings/channels`, only there: Buffer's API documents no way to do it. A key without
channels is accepted, and Client Studio then says that Buffer has no account yet.

## Sources

buffer.com/pricing, developers.buffer.com (hosting-media, posts-and-scheduling, error-handling, api-limits, character-limits, reference)
