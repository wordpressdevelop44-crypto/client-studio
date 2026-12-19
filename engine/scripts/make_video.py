"""
make_video.py — one command from brief to a QC'd Short.

    python scripts/make_video.py <slug>              # voice -> render -> qc -> pack
    python scripts/make_video.py <slug> --step voice # only one step (voice|render|qc|pack)
    python scripts/make_video.py <slug> --check      # validate the brief, change nothing

Reads   briefs/<slug>.json            (written by you or the agent, see briefs/README.md)
Writes  public/audio/<slug>/scene-N.mp3
        briefs/.resolved/<slug>.json  (brief + timings, passed to Remotion as props)
        out/<slug>.mp4, out/<slug>-qc.jpg, out/<slug>-qc.md, out/<slug>-posting.md
        a row in the client's note in the Obsidian vault (pack step)

Safety rules built in:
- Rendering needs "status": "approved" in the brief (the person approves the script first).
- Missing photos stop the run; nothing is downloaded by this script.
- Nothing is posted anywhere.
"""
import argparse, asyncio, hashlib, json, math, os, re, shutil, subprocess, sys, urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # engine code (Remotion project)
# Work folder: briefs/, public/ (images, audio), out/. Client Studio passes CLIENT_STUDIO_HOME so client
# content lives outside the code; without it the engine works in its own folder as before.
WORK = Path(os.environ["CLIENT_STUDIO_HOME"]).expanduser() if os.environ.get("CLIENT_STUDIO_HOME") else ROOT
PUBLIC = WORK / "public"
# Automated tests set CLIENT_STUDIO_TEST=1: no copies into AgentOS or the Obsidian vault.
TESTING = os.environ.get("CLIENT_STUDIO_TEST") == "1"
FPS, TRANSITION, BUFFER, LAST_HOLD = 30, 16, 22, 18
SCENE_TYPES = {"title", "steps", "chips", "checklist", "number", "step", "answer", "myth", "versus"}

# Client rule: never talk about pay. Any of these words anywhere in the brief (script, on-screen text, captions, facts)
# stops the run, figure or not, because no person reads the script before the video is made.
# Keep in step with EARN_BLOCK_RE in server.py (tests compare the two).
EARN_BLOCK_RE = re.compile(r"\bOTE\b|on[- ]target|commission|\bbonus(?:es)?\b|\badvance[sd]?\b|\bincentives?\b|\buncapped\b"
                           r"|\bsalar(?:y|ies)\b|\bearnings?\b|\bincome\b|\b(?:36|42)\s?k\b|(?:USD|US\$|\$)\s?1,?000\b", re.I)
SKIP_KEYS = {"url", "slug", "vaultNote", "page", "photo", "photoB", "audioFile"}


def texts_of(obj, key=""):
    """Every piece of text in the brief that a viewer could see or hear (not links or file names)."""
    if key in SKIP_KEYS:
        return
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from texts_of(v, k)
    elif isinstance(obj, list):
        for v in obj:
            yield from texts_of(v, key)


def settings():
    try:
        st = json.loads((WORK / "data" / "_settings.json").read_text(encoding="utf-8-sig"))
        return st if isinstance(st, dict) else {}
    except (OSError, ValueError):
        return {}


def source_hosts():
    """Websites of the fact sources in Settings, with and without www (same as source_hosts in server.py)."""
    hosts = {(urllib.parse.urlparse(str(u)).hostname or "").removeprefix("www.")
             for u in settings().get("sources") or ["https://dreamsalesjobs.com/"]} - {""}
    return hosts | {"www." + h for h in hosts}


def blocked_words(brief):
    """Pay words from the client rule plus the extra blocked words the person set in Settings."""
    extra = [w for w in settings().get("blockedWords") or [] if str(w).strip()]
    hits = set()
    for text in texts_of(brief):
        hits |= {m.group(0) for m in EARN_BLOCK_RE.finditer(text)}
        hits |= {w for w in extra if re.search(r"\b" + re.escape(str(w)) + r"\b", text, re.I)}
    return sorted({h.lower(): h for h in hits}.values(), key=str.lower)    # one entry per word, any case
# Facts come from a page, never from a person. "Jeff Goodwin confirmed no fee" is an invented attribution (seen 2026-12-19:
# a real draft wrote it and the independent check held the video). Organisations and places are fine ("the page says").
ATTRIB_VERBS = (r"(?:confirm(?:s|ed)?|said|says|told|tells|explain(?:s|ed)?|stated?|states|promis(?:es|ed)|guarantee[sd]?|"
                r"assur(?:es|ed)|announced?|announces|reveal(?:s|ed)|admit(?:s|ted)|insists?|insisted)")
NOT_A_PERSON = {"dream", "sales", "jobs", "recruitment", "facts", "relocation", "checklist", "hoi", "an", "da", "nang", "vietnam",
                "australia", "new", "zealand", "uk", "au", "nz", "embassy", "government", "immigration", "the", "this", "that",
                "both", "every", "most", "some", "many", "employer", "employers", "candidates", "applicants", "visa", "work",
                "permit", "guide", "page", "site", "website", "team", "company", "official", "officials", "ministry", "gov"}
PERSON_ATTRIB = re.compile(r"\b([A-Z][a-z]+(?: [A-Z][a-z]+)+) " + ATTRIB_VERBS + r"\b")


def attributions(brief):
    """Quotes the script puts in a named person's mouth: ['Jeff Goodwin confirmed', ...]. Only the scenes (what is heard or seen)."""
    names = [str(n).strip() for n in [(settings().get("client") or {}).get("name")] if n]
    own = re.compile(r"\b(?:" + "|".join(re.escape(n) + r"|" + re.escape(n.split()[0]) for n in names) + r")\b(?: [A-Z][a-z]+)? " + ATTRIB_VERBS + r"\b"
                     + r"|\b(?i:according to) (?:" + "|".join(re.escape(n) + r"|" + re.escape(n.split()[0]) for n in names) + r")\b") if names else None
    hits = set()
    for sc in brief.get("scenes", []):
        for text in texts_of({k: v for k, v in sc.items() if k != "bg"}):
            for m in PERSON_ATTRIB.finditer(text):
                if not {w.lower() for w in m.group(1).split()} & NOT_A_PERSON:
                    hits.add(m.group(0))
            if own:
                hits |= {m.group(0) for m in own.finditer(text)}
    return sorted(hits)


DEFAULT_VOICE, DEFAULT_RATE = "en-GB-OliverNeural", "+0%"  # 1.1x was tried 2026-12-11; user kept normal
ALLOWED_VOICES = {"en-GB-OliverNeural", "en-GB-HollieNeural"}


def speech_voice():
    """The speaking voice chosen in Settings (speechVoice); missing or unknown -> Oliver."""
    v = settings().get("speechVoice")
    return v if v in ALLOWED_VOICES else DEFAULT_VOICE


class BriefError(Exception):
    pass


def say(msg):
    print(msg, flush=True)


# ------------------------------------------------------------------ brief

def load_brief(slug):
    path = WORK / "briefs" / f"{slug}.json"
    if not path.exists():
        raise BriefError(f"Brief not found: {path}")
    # utf-8-sig: Notepad / PowerShell often save JSON with a BOM
    brief = json.loads(path.read_text(encoding="utf-8-sig"))
    if brief.get("slug") != slug:
        raise BriefError(f'"slug" in the brief must be "{slug}"')
    return brief


def scene_problems(s):
    """What the newer scene types need before they can be drawn."""
    out, kind = [], s.get("type")
    if kind == "number":
        if not isinstance(s.get("value"), str) or not 1 <= len(s["value"]) <= 11:
            out.append('a number scene needs "value": the number as text, at most 11 characters ("2,200,000")')
        if s.get("unit") is not None and (not isinstance(s["unit"], str) or len(s["unit"]) > 5):
            out.append('"unit" must be short text, at most 5 characters ("VND")')
    elif kind == "step":
        n, of = s.get("n"), s.get("of")
        if type(n) is not int or type(of) is not int or not 2 <= of <= 5 or not 1 <= n <= of:
            out.append('a step scene needs whole numbers "n" and "of" (2-5 stops, n not above of)')
    elif kind == "answer":
        if not isinstance(s.get("question"), str) or not 5 <= len(s["question"]) <= 80:
            out.append('an answer scene needs "question": the same short question, at most 80 characters')
        parts = s.get("parts") or []
        if not isinstance(parts, list) or len(parts) > 3 or not all(isinstance(p, dict) and p.get("text") for p in parts):
            out.append('"parts" is a list of at most 3 {"text": ...}')
    elif kind == "myth":
        if not isinstance(s.get("claim"), str) or not 8 <= len(s["claim"]) <= 80:
            out.append('a myth scene needs "claim": the wrong idea in one sentence, at most 80 characters')
        if s.get("verdict") is not None and (not isinstance(s["verdict"], str) or not 1 <= len(s["verdict"]) <= 16):
            out.append('"verdict" must be short text, at most 16 characters ("Not quite")')
    elif kind == "versus":
        for k in ("a", "b"):
            side = s.get(k) if isinstance(s.get(k), dict) else {}
            label, points = side.get("label"), side.get("points") or []
            if not isinstance(label, str) or not 1 <= len(label) <= 24 or max(map(len, label.split() or [""])) > 14:
                out.append(f'"{k}" needs a "label": at most 24 characters, no word longer than 14')
            if not isinstance(points, list) or len(points) > 3 or not all(
                    isinstance(p, dict) and isinstance(p.get("text"), str) and 1 <= len(p["text"]) <= 40 for p in points):
                out.append(f'"{k}.points" is a list of at most 3 {{"text": ...}}, each at most 40 characters')
        if s.get("focus") not in (None, "a", "b"):
            out.append('"focus" is "a", "b" or left out')
    return out


def validate(brief):
    problems = []
    for key in ("title", "sourceLine", "sources", "facts", "scenes"):
        if not brief.get(key):
            problems.append(f'missing "{key}"')
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", brief.get("slug", "")):
        problems.append("slug must be lowercase-with-dashes")
    scenes = brief.get("scenes", [])
    if not 3 <= len(scenes) <= 8:
        problems.append(f"use 3-8 scenes (found {len(scenes)})")
    words = 0
    for i, s in enumerate(scenes, 1):
        if s.get("type") not in SCENE_TYPES:
            problems.append(f"scene {i}: type must be one of {sorted(SCENE_TYPES)}")
        if not s.get("voiceover", "").strip():
            problems.append(f"scene {i}: empty voiceover")
        if not s.get("pill"):
            problems.append(f'scene {i}: missing "pill"')
        if not s.get("headline"):
            problems.append(f'scene {i}: missing "headline"')
        problems += [f"scene {i}: {p}" for p in scene_problems(s)]
        bg = s.get("bg", {})
        if "photo" in bg:
            if not (PUBLIC / "images" / brief["slug"] / bg["photo"]).exists():
                problems.append(f"scene {i}: photo not found: public/images/{brief['slug']}/{bg['photo']}")
            if bg.get("photoB") and s.get("type") != "versus":
                problems.append(f'scene {i}: only a versus scene can have "photoB"')
        elif "page" in bg:
            if not re.fullmatch(r"page-\d{1,2}\.jpg", str(bg["page"])):
                problems.append(f'scene {i}: "page" must be named page-1.jpg, page-2.jpg ...')
            host = urllib.parse.urlparse(str(bg.get("url") or "")).hostname or ""
            if host not in source_hosts():
                problems.append(f'scene {i}: a page background needs "url" on a fact-source site from Settings')
            elif not any(str(s.get("url", "")).split("#")[0].rstrip("/") == str(bg["url"]).split("#")[0].rstrip("/")
                         for s in brief.get("sources", [])):
                problems.append(f'scene {i}: the page "url" must also be listed in "sources"')
            if not (PUBLIC / "images" / brief["slug"] / str(bg["page"])).exists():
                problems.append(f"scene {i}: website capture not found: public/images/{brief['slug']}/{bg['page']} "
                                "(click Capture page in the dashboard)")
        elif bg.get("color") not in ("navy", "cream"):
            problems.append(f'scene {i}: bg needs "photo", "page" or "color": navy|cream')
        if bg.get("photoB") and not (PUBLIC / "images" / brief["slug"] / str(bg["photoB"])).exists():
            problems.append(f"scene {i}: photo not found: public/images/{brief['slug']}/{bg['photoB']}")
        words += len(s.get("voiceover", "").split())
        left = [t for t in texts_of({k: v for k, v in s.items() if k != "bg"}) if re.search(r"<[^<>]+>", t)]
        if left:
            problems.append(f"scene {i}: placeholder text left in: {left[0]}")
    page_at = [i for i, s in enumerate(scenes, 1) if "page" in (s.get("bg") or {})]
    if len(page_at) > 1:
        problems.append(f"use at most one website (page) scene; found scenes {page_at}")
    if 1 in page_at:
        problems.append("scene 1 (the hook) cannot be a website scene: use a photo")
    if words and not 45 <= words <= 110:
        problems.append(f"voiceover is {words} words; aim for ~60-85 (25-35 s)")
    for a in attributions(brief):
        problems.append(f"says “{a}…”: facts come from the source page, not from a person. Write what the page says instead "
                        "(\"the recruitment facts page says…\") and never put words in a named person's mouth")
    for w in blocked_words(brief):
        problems.append(f"mentions “{w}”: never talk about pay (commission, bonus, advance, salary, earnings, income, OTE) "
                        "or use a word blocked in Settings. Rewrite that part without it")
    return problems, words


# ------------------------------------------------------------------ voice

def align_punctuation(text, caps):
    """edge-tts drops punctuation; copy each word back from the script when they line up."""
    words = text.split()
    norm = lambda w: re.sub(r"[^\w']", "", w).lower()
    if len(words) != len(caps) or any(norm(w) != norm(c["text"]) for w, c in zip(words, caps)):
        say("   ! could not align punctuation for this scene; captions keep the TTS words")
        return caps
    for w, c in zip(words, caps):
        c["text"] = (" " if c["text"].startswith(" ") else "") + w
    return caps


async def tts_scene(text, voice, rate, out_mp3):
    import edge_tts  # local import so --check works without it

    for attempt in range(1, 5):
        try:
            comm = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
            caps, audio, max_end = [], [], 0
            async for ch in comm.stream():
                if ch["type"] == "audio":
                    audio.append(ch["data"])
                elif ch["type"] == "WordBoundary":
                    s = round(ch["offset"] / 10000)
                    e = s + round(ch["duration"] / 10000)
                    max_end = max(max_end, e)
                    caps.append({"text": ("" if not caps else " ") + ch["text"], "startMs": s, "endMs": e,
                                 "timestampMs": round((s + e) / 2), "confidence": 1.0})
            if not audio or not caps:
                raise RuntimeError("empty TTS result")
            out_mp3.write_bytes(b"".join(audio))
            return caps, max_end
        except Exception as e:  # network hiccups are common
            say(f"   attempt {attempt} failed: {e}")
            await asyncio.sleep(2 * attempt)
    raise RuntimeError(f"TTS failed for {out_mp3.name}")


WHOOSH_FILE, WHOOSH_VERSION = "sfx/whoosh-v1.wav", 1


def make_whoosh(path, rate=48000, seconds=0.55, seed=7):
    """A soft stereo whoosh made from filtered noise (our own sound: no download, no licence).
    The filter opens and closes while the sound pans left -> right; peak about -6 dBFS."""
    import random, struct, wave

    rnd = random.Random(seed)
    n = int(rate * seconds)
    out, lp1, lp2 = [], 0.0, 0.0
    for i in range(n):
        x = i / n
        env = math.sin(math.pi * min(1.0, x / 0.85)) ** 2 if x < 0.85 else 0.0   # swell, then fade
        fc = 250 + 2600 * math.sin(math.pi * x) ** 1.5                            # filter sweep up and down
        a = 1 - math.exp(-2 * math.pi * fc / rate)
        noise = rnd.uniform(-1, 1)
        lp1 += a * (noise - lp1)          # low-pass
        lp2 += (a * 0.25) * (lp1 - lp2)   # lower low-pass; the difference is a soft band-pass
        s = (lp1 - lp2) * env
        pan = 0.2 + 0.6 * x
        out.append((s * math.cos(pan * math.pi / 2), s * math.sin(pan * math.pi / 2)))
    peak = max(max(abs(l), abs(r)) for l, r in out) or 1.0
    gain = 0.5 / peak  # -6 dBFS
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<hh", int(l * gain * 32767), int(r * gain * 32767)) for l, r in out))


MUSIC_FILE = "music/calm-pad-v1.wav"   # bump the version when make_music changes, so old files are not reused
MUSIC_SECONDS = 24.0                    # length of the loop make_music writes (4 chords x 2 bars at 80 bpm)
MUSIC_VOLUME = 0.10                     # under the voice: about 20 dB quieter, still audible at half phone volume


def make_music(path, rate=32000, bpm=80, seed=11):
    """Our own calm background loop (no download, no licence): a warm pad, a soft bass and a gentle plucked
    arpeggio over Am - F - C - G, two bars per chord (24 s at 80 bpm). Seamless: notes that run past the end
    wrap round to the start, so the file can loop under a Short of any length. Peak about -6 dBFS."""
    import random, struct, wave

    rnd = random.Random(seed)
    beat = 60 / bpm
    chord_len = 8 * beat                                  # 2 bars of 4/4
    chords = [(57, 60, 64, 69), (53, 57, 60, 65), (48, 55, 60, 64), (55, 59, 62, 67)]   # Am F C G (MIDI)
    n = int(rate * chord_len * len(chords))
    left, right = [0.0] * n, [0.0] * n
    table_n = 4096
    sine = [math.sin(2 * math.pi * i / table_n) for i in range(table_n + 1)]
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)

    def add(start, seconds, freq, amp, env, harmonics=(1.0,), detune=0.0, pan=0.5):
        s0, length = int(start * rate), int(seconds * rate)
        gl, gr = amp * math.cos(pan * math.pi / 2), amp * math.sin(pan * math.pi / 2)
        for side, gain, f in ((left, gl, freq * (1 - detune)), (right, gr, freq * (1 + detune))):
            steps = [f * (h + 1) * table_n / rate for h in range(len(harmonics))]
            phases = [rnd.uniform(0, table_n) for _ in harmonics]
            for i in range(length):
                v = 0.0
                for h, w in enumerate(harmonics):
                    p = phases[h] % table_n
                    v += w * sine[int(p)]
                    phases[h] += steps[h]
                side[(s0 + i) % n] += gain * env(i / rate, seconds) * v

    def pad_env(t, d):                    # slow swell in, long overlap into the next chord
        return min(1.0, t / 1.6) * min(1.0, (d - t) / 1.6)

    def pluck_env(t, d):                  # soft attack, quick decay
        return min(1.0, t / 0.01) * math.exp(-t * 5.5)

    for c, notes in enumerate(chords):
        start = c * chord_len
        for j, m in enumerate(notes):     # pad: overlaps 1.2 s into the next chord
            add(start, chord_len + 1.2, hz(m), 0.16, pad_env, (1.0, 0.35, 0.12), detune=0.0018, pan=0.25 + 0.5 * j / 3)
        add(start, chord_len + 1.2, hz(notes[0] - 12), 0.22, pad_env, (1.0, 0.2))           # bass: root, an octave down
        arp = [notes[1] + 12, notes[2] + 12, notes[3] + 12, notes[2] + 12]
        for k in range(16):               # eighth notes, every other bar a little softer
            amp = 0.075 if (k // 8) == 0 else 0.06
            add(start + k * beat / 2, 1.2, hz(arp[k % 4]), amp, pluck_env, (1.0, 0.25), pan=0.35 + 0.3 * (k % 4) / 3)

    lp_l = lp_r = 0.0                     # gentle low-pass: keeps it warm, out of the voice's way
    a = 1 - math.exp(-2 * math.pi * 2600 / rate)
    for i in range(n - rate, n):          # warm the filter on the loop's last second, so the start joins the end
        lp_l += a * (left[i] - lp_l)
        lp_r += a * (right[i] - lp_r)
    for i in range(n):
        lp_l += a * (left[i] - lp_l); left[i] = lp_l
        lp_r += a * (right[i] - lp_r); right[i] = lp_r
    peak = max(max(abs(x) for x in left), max(abs(x) for x in right)) or 1.0
    gain = 0.5 / peak                     # -6 dBFS
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<hh", int(l * gain * 32767), int(r * gain * 32767))
                               for l, r in zip(left, right)))


def step_voice(brief, force=False):
    slug = brief["slug"]
    voice, rate = speech_voice(), brief.get("rate", DEFAULT_RATE)
    say(f"   voice: {voice} ({rate})")
    audio_dir = PUBLIC / "audio" / slug
    audio_dir.mkdir(parents=True, exist_ok=True)
    cache_path = audio_dir / "voice-cache.json"
    cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}

    resolved = []
    n = len(brief["scenes"])
    for i, scene in enumerate(brief["scenes"]):
        sid = f"scene-{i + 1}"
        mp3 = audio_dir / f"{sid}.mp3"
        key = hashlib.sha1(f"{voice}|{rate}|{scene['voiceover']}".encode()).hexdigest()
        hit = cache.get(sid)
        if not force and hit and hit.get("key") == key and hit.get("voice", voice) == voice and mp3.exists():
            caps, dur = hit["captions"], hit["durationMs"]
            say(f" - {sid}: reuse voice ({dur} ms)")
        else:
            say(f" - {sid}: generating voice")
            caps, dur = asyncio.run(tts_scene(scene["voiceover"], voice, rate, mp3))
            caps = align_punctuation(scene["voiceover"], caps)
            cache[sid] = {"key": key, "voice": voice, "captions": caps, "durationMs": dur}
        frames = math.ceil(dur / 1000 * FPS) + BUFFER + (LAST_HOLD if i == n - 1 else 0)
        res = {**scene, "audioFile": f"audio/{slug}/{sid}.mp3", "durationInFrames": frames, "captions": caps}
        if (scene.get("bg") or {}).get("page"):   # the composition needs the picture's height to scroll it
            from PIL import Image
            with Image.open(PUBLIC / "images" / slug / scene["bg"]["page"]) as im:
                res["bg"] = {**scene["bg"], "pageWidth": im.width, "pageHeight": im.height}
        for bg_key, out_key in (("photo", "light"), ("photoB", "lightB")):  # bright photos get a stronger dark layer behind the text
            if not (scene.get("bg") or {}).get(bg_key):
                continue
            from PIL import Image, ImageStat
            with Image.open(PUBLIC / "images" / slug / scene["bg"][bg_key]) as im:
                grey = im.convert("L")
                part = grey.crop((0, int(grey.height * 0.25), grey.width, int(grey.height * 0.7)))
                res["bg"] = {**res["bg"], out_key: round(ImageStat.Stat(part).mean[0])}
        resolved.append(res)

    cache_path.write_text(json.dumps(cache, indent=2, ensure_ascii=False), encoding="utf-8")
    props = {"slug": slug, "sourceLine": brief["sourceLine"], "scenes": resolved}
    if brief.get("sfx", True):  # "sfx": false in the brief = no whoosh at scene changes
        whoosh = PUBLIC / WHOOSH_FILE
        if not whoosh.exists():
            make_whoosh(whoosh)
        props["whoosh"] = WHOOSH_FILE
    if brief.get("music", True):  # "music": false in the brief = no background music
        music = PUBLIC / MUSIC_FILE
        if not music.exists():
            say("   making the background music (once, about 30 s)")
            make_music(music)
        props["music"] = MUSIC_FILE
        props["musicVolume"] = MUSIC_VOLUME
        props["musicSeconds"] = MUSIC_SECONDS
    out = WORK / "briefs" / ".resolved" / f"{slug}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(props, indent=2, ensure_ascii=False), encoding="utf-8")
    total = sum(s["durationInFrames"] for s in resolved) - (n - 1) * TRANSITION
    say(f"   voice ready: {n} scenes, {total / FPS:.1f} s -> {out.relative_to(WORK)}")
    return props


# ------------------------------------------------------------------ render / qc

def npx(*args, capture=False):
    exe = shutil.which("npx.cmd") or shutil.which("npx")
    if not exe:
        raise RuntimeError("npx not found (install Node.js)")
    return subprocess.run([exe, *args], cwd=ROOT, text=True, encoding="utf-8", errors="replace",
                          capture_output=capture)


def step_render(brief, allow_draft=False):
    if brief.get("status") != "approved" and not allow_draft:
        raise BriefError('Brief is not approved yet. After the person approves the script, set "status": "approved".')
    slug = brief["slug"]
    props = WORK / "briefs" / ".resolved" / f"{slug}.json"
    if not props.exists():
        raise BriefError("Run the voice step first.")
    out = WORK / "out" / f"{slug}.mp4"
    out.parent.mkdir(parents=True, exist_ok=True)
    say(f" - rendering out/{out.name} (a few minutes)")
    r = npx("remotion", "render", "OrangeShort", str(out), f"--props={props}", f"--public-dir={PUBLIC}", "--log=error")
    if r.returncode != 0:
        raise RuntimeError("Remotion render failed (see output above)")
    say(f"   rendered out/{out.name}")
    normalize_loudness(out, slug)


# Social apps (Instagram, TikTok, YouTube) play audio at about -14 LUFS. edge-tts comes out near -19,
# so without this the Short sounds quieter than the videos around it.
TARGET_LUFS, TARGET_TP, LUFS_TOLERANCE = -14.0, -1.5, 1.0


def measure_loudness(video):
    """Integrated loudness (LUFS) and true peak (dBTP) with ffmpeg's loudnorm analysis; None if it fails."""
    r = npx("remotion", "ffmpeg", "-hide_banner", "-nostats", "-i", str(video), "-vn",
            "-af", f"loudnorm=I={TARGET_LUFS}:TP={TARGET_TP}:LRA=11:print_format=json", "-f", "null", "-", capture=True)
    m = re.search(r'\{[^{}]*"input_i"[^{}]*\}', (r.stderr or "") + (r.stdout or ""))
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
        return {k: float(d[k]) for k in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")}
    except (ValueError, KeyError):
        return None


def normalize_loudness(video, slug):
    """Bring the audio to about -14 LUFS with peaks under -1.5 dBTP. The picture is copied, not re-encoded."""
    m = measure_loudness(video)
    if not m:
        say("   ! could not measure loudness; audio left as rendered")
        return
    lufs, tp = m["input_i"], m["input_tp"]
    if lufs < -70:
        say("   ! audio is silent; nothing to normalise")
        return
    if abs(lufs - TARGET_LUFS) <= 0.5 and tp <= TARGET_TP:
        say(f"   loudness already OK: {lufs:.1f} LUFS, peak {tp:.1f} dBTP")
        return
    af = (f"loudnorm=I={TARGET_LUFS}:TP={TARGET_TP}:LRA=11:measured_I={lufs}:measured_TP={tp}"
          f":measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}"
          f":linear=true:print_format=summary")
    tmp = video.with_name(f".{slug}-loud.mp4")
    r = npx("remotion", "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(video), "-map", "0:v:0",
            "-map", "0:a:0", "-c:v", "copy", "-af", af, "-ar", "48000", "-c:a", "aac", "-b:a", "320k",
            "-movflags", "+faststart", str(tmp), capture=True)
    if r.returncode != 0 or not tmp.exists() or tmp.stat().st_size == 0:
        tmp.unlink(missing_ok=True)
        say(f"   ! loudness step failed; audio left as rendered ({(r.stderr or '').strip()[:200]})")
        return
    os.replace(tmp, video)
    after = measure_loudness(video)
    say(f"   loudness {lufs:.1f} -> {after['input_i']:.1f} LUFS, peak {after['input_tp']:.1f} dBTP" if after
        else f"   loudness normalised (was {lufs:.1f} LUFS)")


def audio_mean_db(video, slug):
    import array, math as m, wave

    wav = WORK / "out" / f".{slug}-qc.wav"
    npx("remotion", "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(video), "-vn",
        "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav), capture=True)
    if not wav.exists():
        return None
    try:
        with wave.open(str(wav), "rb") as w:
            samples = array.array("h", w.readframes(w.getnframes()))
        if not samples:
            return None
        rms = m.sqrt(sum(s * s for s in samples) / len(samples))
        return round(20 * m.log10(rms / 32768), 1) if rms > 0 else -120.0
    finally:
        wav.unlink(missing_ok=True)


def contact_sheet(video, sheet, duration, slug, cols=6, every=1.5, width=216):
    from PIL import Image

    tmp = WORK / "out" / f".{slug}-frames"
    tmp.mkdir(exist_ok=True)
    frames = []
    t = 0.5
    while t < duration:
        f = tmp / f"{len(frames):03d}.jpg"
        npx("remotion", "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{t:.2f}", "-i", str(video),
            "-frames:v", "1", "-vf", f"scale={width}:-1", str(f), capture=True)
        if f.exists():
            frames.append(f)
        t += every
    if frames:
        imgs = [Image.open(f) for f in frames]
        w, h = imgs[0].size
        rows = math.ceil(len(imgs) / cols)
        board = Image.new("RGB", (cols * w, rows * h), "black")
        for i, im in enumerate(imgs):
            board.paste(im, ((i % cols) * w, (i // cols) * h))
            im.close()
        board.save(sheet, quality=85)
    shutil.rmtree(tmp, ignore_errors=True)


def usher_frames(brief, outdir, width=540):
    """Frames for the independent check ("usher"): the first frame plus one per scene at 70% of that scene (its text
    has landed by then). Saved as <outdir>/f<N>.jpg with <outdir>/frames.json = [{file, time, scene, said}] where
    "said" is the voice-over of that scene up to that moment and "now" the words spoken around it. Returns the list."""
    slug = brief["slug"]
    video = WORK / "out" / f"{slug}.mp4"
    props = WORK / "briefs" / ".resolved" / f"{slug}.json"
    if not video.exists() or not props.exists():
        raise BriefError("Render first.")
    scenes = json.loads(props.read_text(encoding="utf-8"))["scenes"]
    info = npx("remotion", "ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(video), capture=True)
    duration = float(json.loads(info.stdout or "{}").get("format", {}).get("duration", 0))
    plan, start = [(0, 0.8, 0.8)], 0      # 0.8 s: the hook's text has landed by then (0.3 s was too early)
    for i, sc in enumerate(scenes):
        dur = sc["durationInFrames"]
        plan.append((i, (start + 0.7 * dur) / FPS, 0.7 * dur / FPS))
        start += dur - TRANSITION
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    out = []
    for n, (i, t, into) in enumerate(plan):
        t = max(0.1, min(t, max(duration - 0.2, 0.1)))
        f = outdir / f"f{n}.jpg"
        npx("remotion", "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{t:.2f}", "-i", str(video),
            "-frames:v", "1", "-vf", f"scale={width}:-1", str(f), capture=True)
        if not f.exists():
            continue
        caps = scenes[i].get("captions") or []
        ms = into * 1000
        near = [c["text"].strip() for c in caps if c.get("startMs", 0) <= ms + 600 and c.get("endMs", 0) >= ms - 1500]
        out.append({"file": f.name, "time": round(t, 1), "scene": i + 1, "now": " ".join(near)[:160],
                    "first": n == 0})
    (outdir / "frames.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    return out


def step_qc(brief):
    slug = brief["slug"]
    video = WORK / "out" / f"{slug}.mp4"
    if not video.exists():
        raise BriefError("Render first.")
    info = npx("remotion", "ffprobe", "-v", "error", "-show_entries", "format=duration:stream=width,height,codec_type",
               "-of", "json", str(video), capture=True)
    meta = json.loads(info.stdout or "{}")
    duration = float(meta.get("format", {}).get("duration", 0))
    vstream = next((s for s in meta.get("streams", []) if s.get("codec_type") == "video"), {})
    has_audio = any(s.get("codec_type") == "audio" for s in meta.get("streams", []))
    # Remotion's bundled ffmpeg only has the "scale" filter, so measure loudness
    # in Python from a WAV and build the contact sheet with Pillow.
    mean_db = audio_mean_db(video, slug)
    loud = measure_loudness(video) if has_audio else None
    lufs, tp = (loud["input_i"], loud["input_tp"]) if loud else (None, None)
    sheet = WORK / "out" / f"{slug}-qc.jpg"
    contact_sheet(video, sheet, duration, slug)

    checks = [
        ("Size 1080x1920", vstream.get("width") == 1080 and vstream.get("height") == 1920,
         f"{vstream.get('width')}x{vstream.get('height')}"),
        ("Length 20-60 s", 20 <= duration <= 60, f"{duration:.1f} s"),
        ("Has audio", has_audio, "yes" if has_audio else "no"),
        ("Voice not silent (mean > -35 dB)", mean_db is not None and mean_db > -35, f"{mean_db} dB"),
        (f"Loudness about {TARGET_LUFS:.0f} LUFS (social apps)", lufs is not None and abs(lufs - TARGET_LUFS) <= LUFS_TOLERANCE,
         f"{lufs:.1f} LUFS" if lufs is not None else "not measured"),
        ("Peaks under -1 dBTP (no distortion)", tp is not None and tp <= -1.0,
         f"{tp:.1f} dBTP" if tp is not None else "not measured"),
        ("Contact sheet created", sheet.exists(), sheet.name),
    ]
    lines = [f"# QC — {brief['title']}", "", "| Check | Result | Value |", "|---|---|---|"]
    lines += [f"| {n} | {'PASS' if ok else 'FAIL'} | {v} |" for n, ok, v in checks]
    lines += ["", "## Still needs a human", "- Watch the full video with sound",
              "- Every number on screen matches the facts table below (the independent check looks at this too, but only from a few frames)",
              "- Turn on the AI-generated content label when posting", "", "## Facts used", "| Claim | Source |", "|---|---|"]
    lines += [f"| {f['claim']} | {f['source']} |" for f in brief["facts"]]
    (WORK / "out" / f"{slug}-qc.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for n, ok, v in checks:
        say(f"   {'PASS' if ok else 'FAIL'}  {n}: {v}")
    say(f"   look at out/{sheet.name} for the frames")
    return all(ok for _, ok, _ in checks)


# ------------------------------------------------------------------ pack

def vault_root():
    cfg = Path.home() / ".agentic-os" / "config.json"
    if cfg.exists():
        root = json.loads(cfg.read_text(encoding="utf-8")).get("vaultRoot")
        if root and Path(root).exists():
            return Path(root)
    return None


def step_pack(brief):
    slug = brief["slug"]
    p = brief.get("posting", {})
    out = [f"# Posting pack — {brief['title']}", "",
           f"Video: `out/{slug}.mp4` · nothing has been posted · turn on the AI-generated label on every platform", ""]
    labels = [("youtubeTitle", "YouTube Shorts title"), ("tiktok", "TikTok caption"), ("instagram", "Instagram Reels caption"),
              ("facebook", "Facebook Reels caption"), ("linkedin", "LinkedIn post")]
    for key, label in labels:
        if p.get(key):
            out += [f"## {label}", "```", p[key], "```", ""]
    for i, x in enumerate(p.get("x", []), 1):
        out += [f"## X post {i}", "```", x, "```", ""]
    if p.get("xReply"):
        out += ["## X first reply (link)", "```", p["xReply"], "```", ""]
    out += ["## Sources"] + [f"- {s.get('name')}: {s.get('url')} (checked {s.get('checked', '?')})" for s in brief["sources"]]
    path = WORK / "out" / f"{slug}-posting.md"
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    say(f"   posting pack -> out/{path.name}")

    # Show the finished video in AgentOS → Video → Workspace ("Finished Videos").
    # ~/.agentic-os survives AgentOS updates, unlike the app's own code.
    video = WORK / "out" / f"{slug}.mp4"
    agentos = Path.home() / ".agentic-os"
    if TESTING:
        return
    if video.exists() and agentos.exists():
        dest = Path.home() / ".agentic-os" / "video-projects" / slug
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copy2(video, dest / f"{slug}.mp4")
        shutil.copy2(path, dest / path.name)
        qc = WORK / "out" / f"{slug}-qc.md"
        if qc.exists():
            shutil.copy2(qc, dest / qc.name)
        say(f"   AgentOS: copied to Video → Workspace ({dest})")

    # Review files in AgentOS → Claude → Workspace, project "client-shorts"
    # (AgentOS skips linked folders, so these are small copies, not the video).
    if not agentos.exists():
        return
    review = Path.home() / ".agentic-os" / "claude-projects" / "client-shorts" / slug
    review.mkdir(parents=True, exist_ok=True)
    for f in (WORK / "briefs" / f"{slug}.json", path, WORK / "out" / f"{slug}-qc.md", WORK / "out" / f"{slug}-qc.jpg"):
        if f.exists():
            shutil.copy2(f, review / f.name)
    say(f"   AgentOS: review files in Claude → Workspace → client-shorts/{slug}")

    vault = vault_root()
    note_rel = brief.get("vaultNote")
    if not vault or not note_rel:
        say("   (vault note not updated: no vault or no \"vaultNote\" in brief)")
        return
    note = vault / note_rel
    if not note.exists():
        say(f"   (vault note not found: {note})")
        return
    text = note.read_text(encoding="utf-8")
    if f"| {slug} |" in text:
        say("   vault note already lists this video")
        return
    from datetime import date
    row = f"| {date.today().isoformat()} | {slug} | {brief['title']} | Orange | Waiting for QC |"
    lines = text.rstrip("\n").split("\n")
    # append after the last row of the table under the videos heading
    # The note may already use its original (Indonesian) heading; reuse it so rows stay in one table.
    headings = [brief.get("vaultHeading") or "## Videos made", "## Video yang sudah dibuat"]
    start = next((i for i, l in enumerate(lines) if l.strip() in headings), None)
    if start is None:
        lines += ["", headings[0], "| Date | Slug | Topic | Style | Status |", "|---|---|---|---|---|", row]
    else:
        idx = start
        for i in range(start + 1, len(lines)):
            if lines[i].startswith("|"):
                idx = i
            elif lines[i].strip() and idx > start:
                break
        lines.insert(idx + 1, row)
    note.write_text("\n".join(lines) + "\n", encoding="utf-8")
    say(f"   vault: added row to {note_rel}")


# ------------------------------------------------------------------ main

def main():
    ap = argparse.ArgumentParser(description="Brief -> voice -> render -> QC -> posting pack")
    ap.add_argument("slug")
    ap.add_argument("--step", choices=["voice", "render", "qc", "pack"])
    ap.add_argument("--check", action="store_true", help="only validate the brief")
    ap.add_argument("--force-voice", action="store_true", help="regenerate all voice files")
    ap.add_argument("--allow-draft", action="store_true", help="render a draft brief (preview only)")
    ap.add_argument("--usher-frames", metavar="DIR", help="save the frames for the independent check in DIR")
    a = ap.parse_args()
    try:
        brief = load_brief(a.slug)
        if a.usher_frames:                  # only needs the finished video: the pictures may be gone from the folder
            say(f"   {len(usher_frames(brief, a.usher_frames))} frame(s) saved")
            return
        problems, words = validate(brief)
        say(f"Brief: {brief.get('title')} · {len(brief.get('scenes', []))} scenes · {words} words · status={brief.get('status', 'draft')}")
        if problems:
            for p in problems:
                say(f"   PROBLEM: {p}")
            sys.exit(2)
        say("   brief OK")
        if a.check:
            return
        steps = [a.step] if a.step else ["voice", "render", "qc", "pack"]
        if "voice" in steps:
            say("[1/4] Voice");  step_voice(brief, a.force_voice)
        if "render" in steps:
            say("[2/4] Render"); step_render(brief, a.allow_draft)
        ok = True
        if "qc" in steps:
            say("[3/4] QC");     ok = step_qc(brief)
        if "pack" in steps:
            say("[4/4] Posting pack"); step_pack(brief)
        say("DONE" if ok else "DONE WITH QC FAILURES - check out/<slug>-qc.md")
    except BriefError as e:
        say(f"STOPPED: {e}")
        sys.exit(2)


if __name__ == "__main__":
    main()
