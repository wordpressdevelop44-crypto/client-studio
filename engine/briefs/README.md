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
- Every photo in `bg.photo` must already exist in `public/images/<slug>/` (the script never downloads).
- 3–8 scenes, ~60–85 words of voiceover in total (25–35 s).

## Top-level fields
| Field | What |
|---|---|
| `slug` | lowercase-with-dashes, same as the file name |
| `status` | `draft` or `approved` |
| `title` | internal title |
| `voice` / `rate` | edge-tts voice (default `en-US-AndrewMultilingualNeural`, `+0%`) |
| `sourceLine` | small line shown on every scene, e.g. `Source: Dream Sales Jobs · Recruitment Facts · updated 1 Dec 2026` |
| `sources` | `[{name, url, checked}]` |
| `facts` | `[{claim, source}]` — every number/claim on screen or in the voiceover |
| `vaultNote` | client note in the vault, e.g. `Proyek/Klien - Relokasi Australia.md` |
| `scenes` | see below |
| `posting` | `youtubeTitle`, `tiktok`, `instagram` (max 5 hashtags), `facebook`, `linkedin`, `x` (3 posts), `xReply` |

## Scenes
Every scene has `type`, `pill` (orange tag at the top), `bg`, `voiceover`, `headline`.

- `bg`: `{ "photo": "bg-1.jpg" }` (optional `zoom: [from, to]`, `panX: [from, to]`) or `{ "color": "navy" }` / `{ "color": "cream" }`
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

Transitions are picked automatically (photo→photo zoom-blur, into a card push-up, card→photo curtain).
