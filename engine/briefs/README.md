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
| `rate` | edge-tts speaking speed (`+0%` = normal speed). The speaking voice itself is chosen in Settings → User & rules (`speechVoice`: default `en-GB-OliverNeural`, alternative `en-GB-HollieNeural`); any `voice` field in an older brief is ignored |
| `format` | the story format, see `formats/<id>.json`: `price-tour`, `one-question`, `step-by-step`, `myth-or-fact`, `a-or-b`, `check-first` |
| `opening` / `ending` | how it starts (`question`, `number`, `situation`, `myth`) and ends (`question`, `tip`, `guide`) |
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
  `sources` and on one of the fact-source sites in Settings. In the video the page is shown lightly dimmed, then darkens under the text while it scrolls
  (3 px per frame) with an address label (`dreamsalesjobs.com/...`) under the pill. At most one website scene per Short, not the hook.
- `headline`: list of lines `{ "text": "...", "accent": true, "size": 136, "cue": "covered" }` — `accent` = peach/orange line, `size` optional (keep long lines ≤ ~12 characters at default size)

| type | extra fields | use for |
|---|---|---|
| `title` | `kicker`, `sub`, `note` (each `{text, cue}`), `place`: `"low"` puts the text low so the photo's subject stays free | hook, a single fact, ending |
| `number` | `value` (text, ≤ 11 characters: `"2,200,000"`), `unit` (≤ 5: `"VND"`), `valueCue`, `sub` | one listed number, very large, low on a full photo; the `headline` (one line, ≤ ~18 characters) says what it is |
| `step` | `n`, `of` (2–5 stops), `sub` | one stop of a journey; a line with numbered dots moves on from scene to scene |
| `answer` | `question` (≤ 80 characters, the same in every answer scene), `sub`, `parts: [{text, cue}]` (≤ 3) | one part of the answer while the question stays pinned at the top |
| `myth` | `claim` (≤ 80 characters), `verdict` (≤ 16, default "Not quite"), `verdictCue` (when the claim is crossed out), `sub` | a wrong idea, crossed out; the `headline` is the fact |
| `versus` | `a`, `b`: `{label, points: [{text, cue}]}` (label ≤ 24 characters, words ≤ 14; ≤ 3 points of ≤ 40), `focus`: `"a"` / `"b"`; `bg: {"photo": left, "photoB": right}` | split screen; `focus` widens one side and shows only its points. `headline` = one line, ≤ ~16 characters |
| `steps` | `sub`, `steps: [{n, text, hot, cue}]` | a big number + 2–4 steps (works on a photo too) |
| `chips` | `sub`, `chips: [{label, hot, cue}]` | 3–5 short items (visa, permit…) |
| `checklist` | `items: [{text, cue}]` | "check first" list, only in the `check-first` format |

### `cue` = when it appears
- a word from that scene's voiceover: `"covered"` (first word that starts with it)
- with an offset in frames: `"week+10"`, `"deal-4"`
- a frame number: `4` (30 frames = 1 second)
- left out: appears automatically, staggered from the start

### Story formats
One example per format in `formats/`. The dashboard does not allow the format of the last 2 Shorts, the background order of the
last Short, or more than one plain card in a new Short (`formats.py`). `_template.json` is only a sample of the older scene types.

Transitions are picked automatically (photo→photo zoom-blur, into a card push-up, card→photo curtain). The hook gets extra punch: a punch-in on its photo, and the change out of the hook (scene 1 → 2) gets a short white flash and (unless `"sfx": false`) a soft whoosh. Later changes keep the plain transitions.

### Highlighted word in the captions
Each caption line marks at most one word as it is spoken: in the hook (scene 1) with an orange box, in later scenes with a thin
orange underline. The word is a number first, else a word from the accent headline line, the other headline lines, then
chips / steps / checklist items. A thin orange progress bar runs along the top edge for the whole Short. To choose the words yourself, add
`"highlight": ["covered", "visa"]` to the scene (use words that are really said in its voiceover).
