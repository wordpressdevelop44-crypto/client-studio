# Briefs — one file per Short

A brief is everything needed to make one client-style ("Editorial Orange") Short.
Copy `_template.json` to `<slug>.json`, fill it in, then:

```powershell
cd C:\Ghatfan\Coba\short-explainer
python scripts/make_video.py <slug> --check   # validate only
python scripts/make_video.py <slug>           # voice -> render -> QC -> posting pack
python scripts/make_video.py <slug> --step render   # redo one step (voice|render|qc|pack)
```

Outputs: `out/<slug>.mp4`, `out/<slug>-qc.jpg` (frames), `out/<slug>-qc.md` (checks + facts),
`out/<slug>-posting.md` (captions for every platform), and a row in the client note in the Obsidian vault.

## Rules the script enforces
- `"status": "approved"` is required to render. Draft first, get the script approved, then switch it.
- Every photo in `bg.photo` and capture in `bg.page` must already exist in `public/images/<slug>/` (the script never downloads).
- 3–8 scenes, ~60–85 words of voiceover in total (25–35 s).

## Top-level fields
| Field | What |
|---|---|
| `slug` | lowercase-with-dashes, same as the file name |
| `status` | `draft` or `approved` |
| `title` | internal title |
| `voice` / `rate` | edge-tts voice (default `en-US-AndrewMultilingualNeural`, `+0%` = normal speed) |
| `sourceLine` | small line shown on every scene, e.g. `Source: Dream Sales Jobs · Recruitment Facts · updated 1 Dec 2026` |
| `sources` | `[{name, url, checked}]` |
| `facts` | `[{claim, source}]` — every number/claim on screen or in the voiceover |
| `sfx` | optional, default `true`: a soft whoosh when the hook ends (scene 1 → 2). `false` = no sound effect |
| `music` | optional, default `true`: calm background music under the voice (our own loop `public/music/calm-pad-v1.wav`, made by `make_music()`; about 20 dB under the voice, 1 s fade in, 1.5 s fade out). `false` = no music |
| `vaultNote` | client note in the vault, e.g. `Proyek/Klien - Relokasi Australia.md` |
| `scenes` | see below |
| `posting` | `youtubeTitle`, `tiktok`, `instagram` (max 5 hashtags), `facebook`, `linkedin`, `x` (3 posts), `xReply` |

## Scenes
Every scene has `type`, `pill` (orange tag at the top), `bg`, `voiceover`, `headline`.

- `bg`: `{ "photo": "bg-1.jpg" }` (optional `zoom: [from, to]`, `panX: [from, to]`) or `{ "color": "navy" }` / `{ "color": "cream" }`
  or a website section: `{ "page": "page-1.jpg", "url": "https://dreamsalesjobs.com/...", "section": "Heading text" }`.
  The dashboard's **Capture page** button saves a phone-width picture of that section (`scripts/capture_page.mjs`, Remotion's own
  headless Chrome, 1000 CSS px = 1080×2500 px). It stops just above the first pay / bonus / commission / advance / money text and
  refuses the capture if less than one phone screen is left, or if the captured text still has such words. `url` must be in
  `sources` and on dreamsalesjobs.com. In the video the page is shown lightly dimmed, then darkens under the text while it scrolls
  (3 px per frame) with an address label (`dreamsalesjobs.com/...`) under the pill. At most one website scene per Short, not the hook.
- `headline`: list of lines `{ "text": "...", "accent": true, "size": 136, "cue": "covered" }` — `accent` = peach/orange line, `size` optional (keep long lines ≤ ~12 characters at default size)

| type | extra fields | use for |
|---|---|---|
| `title` | `kicker`, `sub`, `note` (each `{text, cue}`) | hook, a single fact, closing question |
| `steps` | `sub`, `steps: [{n, text, hot, cue}]` | a big number + 2–4 steps (navy card works well) |
| `chips` | `sub`, `chips: [{label, hot, cue}]` | 3–5 short items (visa, permit…) |
| `checklist` | `items: [{text, cue}]` | "check first" list (cream card) |

### `cue` = when it appears
- a word from that scene's voiceover: `"covered"` (first word that starts with it)
- with an offset in frames: `"week+10"`, `"deal-4"`
- a frame number: `4` (30 frames = 1 second)
- left out: appears automatically, staggered from the start

Transitions are picked automatically (photo→photo zoom-blur, into a card push-up, card→photo curtain). The hook gets extra punch: a punch-in on its photo, and the change out of the hook (scene 1 → 2) gets a short white flash and (unless `"sfx": false`) a soft whoosh. Later changes keep the plain transitions.

### Highlighted word in the captions
Each caption line marks at most one word as it is spoken: in the hook (scene 1) with an orange box, in later scenes with a thin
orange underline. The word is a number first, else a word from the accent headline line, the other headline lines, then
chips / steps / checklist items. A thin orange progress bar runs along the top edge for the whole Short. To choose the words yourself, add
`"highlight": ["covered", "visa"]` to the scene (use words that are really said in its voiceover).
