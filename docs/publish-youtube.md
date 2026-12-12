# Design: publish Shorts to YouTube from the local app

Status (2026-12-12): built and tested against a pretend YouTube on this computer (`tests/fake_youtube.py`).
Login and one neutral test video worked **with the real YouTube** the same day, on Agus's own channel. Open: Jeff's own Google
account and project.

**Result of the trial** (16.8 s video): published at the first try in about 2 minutes. Public for another account, shown as a Short, with
YouTube's "AI" label, right title. The project is in Personal mode and not verified by Google: the video was not locked to private.
Not checked: the sound. YouTube's channel name and title lie over the lowest ~310 px; our texts stay above 470 px since the layout fix
of the same day (the trial video is older and is covered).
Google refused the API at first ("not switched on") although a project with that name had it on. Settings > Connections now has a
button that opens the project of the saved Client ID, and shows Google's own words.

It follows `publish-meta.md`: same Publish window, same confirmation, same record in `data/_publish.json`, same protection
against double posts. Only the differences are written here. `youtube.py` is the only file that talks to Google.

## What Google's documentation says (read 2026-12-12)

| Topic | Finding | Effect |
|---|---|---|
| Uploads from unverified projects | Since 2 Nov 2026 they are no longer locked to private | No audit needed within the normal quota |
| Quota | 100 uploads a day per project; other calls 10,000 units a day | Far above our use |
| AI label | `status.containsSyntheticMedia` | Always sent as `true`, no switch |
| Audience | `status.selfDeclaredMadeForKids` | Always `false` |
| Personal mode (Google Auth Platform) | Only the Google account that created the app can log in; no review, no 7-day expiry, no warning screen. Chosen once per project | The account of the channel must create the project. **Jeff needs his own project** |
| Login | Desktop app, return address on `127.0.0.1`, PKCE | No public address needed |
| Refresh token | Ends when access is removed, or after six months without use | "Needs reconnecting" in Settings |
| Text | Title 100 characters, description 5,000, no `<` or `>` | Checked before publishing |

Scope: `https://www.googleapis.com/auth/youtube`. The narrower `youtube.upload` cannot switch a video to public.

## Steps

1. `videos.insert` (resumable) with `privacyStatus: private`. A broken upload continues where it stopped, in the same upload
   session, so it cannot become two videos. The session address works like a key and is never saved.
2. `videos.list` about once a minute until `uploadStatus` is `processed`.
3. `videos.update` with `privacyStatus: public`. This is the publish call: `sent` is saved before it. The whole `status` part is sent
   again, because an update replaces it.
4. No clear answer: ask `videos.list`. Public = published. Still private three times in a row = not published, "Try again" uses
   the same video.

A try that stops halfway can leave a **private** video on the channel. Nobody else sees it; delete it in YouTube Studio if it is in the way.

The posting pack has only a title for YouTube. The description starts as the Facebook caption (it has the real link) and can be
changed in the Publish window.

## Connection

`data/_youtube.json`: client id, channel name and id in plain text; client secret and refresh token sealed (`secretbox.py`). The access
token (about an hour) is kept in memory only. Routes: `GET /api/youtube`, `POST /api/youtube/app|connect|test|disconnect`,
`GET /auth/youtube/callback`; computer only, `Origin` required. Meta and YouTube are connected separately, and the Publish window shows
only connected platforms. The person's steps are in the app: `#/guide/youtube` (`static/guides.js`).

## First real test (done 2026-12-12; the same steps for Jeff)

1. Agus does the steps of `#/guide/youtube` with the Google account of a **test** channel. He types the secret himself.
2. `python tests/trial_meta.py` (port 3942, own folder): publish the neutral test video to the test channel, after his OK.
3. Look at: public for someone who is not logged in, shown as a Short, AI label, title and description, sound.

## Sources
`developers.google.com/youtube/v3/`: `docs/videos/insert`, `docs/videos/update`, `docs/videos`, `docs/errors`, `revision_history`,
`guides/using_resumable_upload_protocol`; `developers.google.com/identity/protocols/oauth2/native-app`;
`support.google.com/cloud/answer/15549945` and `15544987`.
