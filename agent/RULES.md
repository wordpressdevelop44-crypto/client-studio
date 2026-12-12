# Brief rules: Client Short ("Editorial Orange")

For: Jeff Goodwin · Dream Sales Jobs (dreamsalesjobs.com). The client recruits English-speaking salespeople
(Australia, New Zealand, UK) for 2 on-site sales roles in Hoi An, Vietnam.
A Short is a faceless, ~30-second vertical video. All content is in English.

The dashboard gives you the exact file paths and commands in its request. Use those; do not guess paths.
Brief format: `README.md` next to the template the request names (scene types, fields, limits).

## Steps (the dashboard asks for one part at a time; stop where it says)

1. **Facts.** Read the source page(s) in the request, or the client's site: dreamsalesjobs.com
   `recruitment-facts` and `blog/` pages carry dated confirmations. Collect only facts stated there, with their dates.
2. **Draft the brief.** Copy the template to `<slug>.json` with `"status": "draft"`.
   - 5–7 scenes, about 60–85 words of voiceover. Follow "Story" and "Hooks" below.
   - Backgrounds: photos. At most ONE scene with a plain navy or cream card in the whole Short (none is fine too), never the
     hook or the ending; at most one website scene. Lists and numbers also work on a photo.
     Headline lines short (≤ ~12 characters at default size).
   - Fill `facts`, `sources`, `sourceLine`, `posting`.
   - Posting: Instagram max 5 hashtags; 3 X posts ≤ 280 characters by X counting (links count 23, arrows/bullets count 2: use "-"),
     sentences ≤ 12 words, the link only in `xReply`.
   - Funnel: every caption ends by telling people where to learn more or apply, in one short line, matched to the topic.
     Links are not clickable there, so: `tiktok` / `instagram` → "… link in bio." (e.g. "Both roles and how to apply: link in bio.");
     `youtubeTitle` stays a title (no CTA); `facebook` / `linkedin` → the real dreamsalesjobs.com link (e.g. "Details: dreamsalesjobs.com/recruitment-facts");
     X → the link stays only in `xReply`, which says what they will find there. Never promise jobs, pay or results.
   - Photos are named `bg-1.jpg`, `bg-2.jpg`, … in the scenes. They do not exist yet. Never download anything.
     The dashboard finds a free photo, or has one made, from your search phrase: 2 to 4 plain words naming what the picture
     shows and matching what the voice says in that scene ("airport window suitcase", "Hoi An lanterns", "laptop typing").
     Concrete things and places, no abstract words, no people's names, no text to read, a different subject for every photo.
   - Website scene (optional, at most 1 per Short, never scene 1): to show the real source page, use
     `"bg": {"page": "page-1.jpg", "url": "<a dreamsalesjobs.com page that is in "sources">", "section": "<exact heading text on that page>"}`.
     The page scrolls slowly behind the scene. Pick a section whose nearby text has no pay, bonus, commission, advance or
     money amounts (the capture stops above such text and is refused if too little is left). Best for scenes that say
     "here's what the page says". The picture is captured later, when the person clicks; never fetch it yourself.
   - Run the check command from the request and fix every PROBLEM except missing photos and missing website captures.
3. After you finish, the dashboard checks the script and makes the video by itself, with no person in between: scenes
   for which no picture can be found or made get a moving design background, so every scene must read well on a navy or cream card. Your check
   command must therefore pass with no PROBLEM (other than missing photos/captures), or the video is not made. Rendering is not your job.

## Story (Shorts)
The look is fixed (colours, fonts, source line); the story is not. Two Shorts in a row must not feel like the same video.
- **Format**: the request lists the formats you may use now. Pick the one that fits the topic, set `"format"` to its id and build
  the scenes the way its `reference/format-<id>.json` shows ("must" is checked by the dashboard). Text in `<...>` is a
  placeholder: replace it. You may add or leave out a scene when the story needs it.
- A "check first" list is not a standard part. Only the `check-first` format has one, for topics about preparation.
- **Opening**: set `"opening"` to `question`, `number`, `situation` (an everyday moment: "It's 8 a.m. in Hoi An. Coffee first.")
  or `myth` (a common wrong idea, without claiming how many people believe it). Vary it.
- **Ending**: set `"ending"` to `question`, `tip` (one practical thing to do, from the source) or `guide` (read the full guide on
  dreamsalesjobs.com). Vary it.
- `myth-or-fact`: only wrong ideas that the source itself corrects. State the claim neutrally, never mock the viewer, never say who or
  how many people believe it. `a-or-b`: the same number of points for both sides, both fair; the viewer chooses.
- Write the way a helpful person talks: one idea per scene, concrete things (the café, the street, the document that the source
  names) before general words. Each scene must make people want the next one. Never invent a detail, person or story to get there.
- Do not repeat the same sentence shape in every scene ("X is listed at Y. Z is listed at Y."). Vary length and rhythm.
- At most one scene that stands out (the biggest number, the one card, a website scene). Creative, never noisy: no jokes about
  the facts, no slang, no exclamation marks.

## Hooks (Shorts and posts)
The first line decides if people keep watching or reading.
- **Hook** (first line, read in 3–5 seconds, ≤ ~10 words): anyone in the audience understands it at once
  (an English-speaking salesperson thinking about work abroad), and it makes them curious. Not only for a small niche.
  Good shapes: "Thinking about X? Check this first.", "3 things to know before you X.", "Most people skip this when they X.",
  "Moving abroad for sales? Here's what's actually included."
- **Secondary hook** (next line): one reason to keep going, e.g. "Most people forget to ask this." / "Here's what the listing says."
- Then deliver exactly what the hook promised. No filler.
- The hook must still be true and backed by the source. No hype, clickbait, fear, "breaking news", or shocking claims.
- Never use these worn-out hook structures (also with other words): "Stop paying for X", "X just killed Y",
  "You're using X wrong", "Everyone is sleeping on X", "I built X in Y time", "No X. No Y. No Z.".
- Simple words, short sentences (≤ 12 words). X posts: each sentence on its own line, with an empty line between lines.

## Content rules (always)
- Facts only from the source, with dates. Every on-screen fact has a source line.
- Never talk about pay at all: no OTE (USD 36k / 42k), commission, bonuses, the USD 1,000 advance, salary, earnings, income,
  incentives, "uncapped" or "on-target", with or without figures. These words anywhere in the brief or post stop the automatic
  run (the check command reports them). No income promises. Also avoid "advance" in other senses (say "beforehand").
- Never invent stats, quotes, testimonials or stories.
- Keep the source's own strength: "check X separately" is not "X costs extra", "listed" is not "guaranteed".
- Prices: "about / advertised / listed", and say they vary.

## Never
- Render, download, post, install or delete anything. The dashboard does those after the person clicks.
- Touch files other than the brief and the photo-search file named in the request.
