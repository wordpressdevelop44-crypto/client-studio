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
import argparse, asyncio, hashlib, json, math, os, re, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # engine code (Remotion project)
# Work folder: briefs/, public/ (images, audio), out/. Client Studio passes CLIENT_STUDIO_HOME so client
# content lives outside the code; without it the engine works in its own folder as before.
WORK = Path(os.environ["CLIENT_STUDIO_HOME"]).expanduser() if os.environ.get("CLIENT_STUDIO_HOME") else ROOT
PUBLIC = WORK / "public"
# Automated tests set CLIENT_STUDIO_TEST=1: no copies into AgentOS or the Obsidian vault.
TESTING = os.environ.get("CLIENT_STUDIO_TEST") == "1"
FPS, TRANSITION, BUFFER, LAST_HOLD = 30, 16, 22, 18
SCENE_TYPES = {"title", "steps", "chips", "checklist"}
DEFAULT_VOICE, DEFAULT_RATE = "en-US-AndrewMultilingualNeural", "+0%"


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
        bg = s.get("bg", {})
        if "photo" in bg:
            if not (PUBLIC / "images" / brief["slug"] / bg["photo"]).exists():
                problems.append(f"scene {i}: photo not found: public/images/{brief['slug']}/{bg['photo']}")
        elif bg.get("color") not in ("navy", "cream"):
            problems.append(f'scene {i}: bg needs "photo" or "color": navy|cream')
        words += len(s.get("voiceover", "").split())
    if words and not 45 <= words <= 110:
        problems.append(f"voiceover is {words} words; aim for ~60-85 (25-35 s)")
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


def step_voice(brief, force=False):
    slug = brief["slug"]
    voice, rate = brief.get("voice", DEFAULT_VOICE), brief.get("rate", DEFAULT_RATE)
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
        if not force and hit and hit["key"] == key and mp3.exists():
            caps, dur = hit["captions"], hit["durationMs"]
            say(f" - {sid}: reuse voice ({dur} ms)")
        else:
            say(f" - {sid}: generating voice")
            caps, dur = asyncio.run(tts_scene(scene["voiceover"], voice, rate, mp3))
            caps = align_punctuation(scene["voiceover"], caps)
            cache[sid] = {"key": key, "captions": caps, "durationMs": dur}
        frames = math.ceil(dur / 1000 * FPS) + BUFFER + (LAST_HOLD if i == n - 1 else 0)
        resolved.append({**scene, "audioFile": f"audio/{slug}/{sid}.mp3", "durationInFrames": frames, "captions": caps})

    cache_path.write_text(json.dumps(cache, indent=2, ensure_ascii=False), encoding="utf-8")
    props = {"slug": slug, "sourceLine": brief["sourceLine"], "scenes": resolved}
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
    sheet = WORK / "out" / f"{slug}-qc.jpg"
    contact_sheet(video, sheet, duration, slug)

    checks = [
        ("Size 1080x1920", vstream.get("width") == 1080 and vstream.get("height") == 1920,
         f"{vstream.get('width')}x{vstream.get('height')}"),
        ("Length 20-60 s", 20 <= duration <= 60, f"{duration:.1f} s"),
        ("Has audio", has_audio, "yes" if has_audio else "no"),
        ("Voice not silent (mean > -35 dB)", mean_db is not None and mean_db > -35, f"{mean_db} dB"),
        ("Contact sheet created", sheet.exists(), sheet.name),
    ]
    lines = [f"# QC — {brief['title']}", "", "| Check | Result | Value |", "|---|---|---|"]
    lines += [f"| {n} | {'PASS' if ok else 'FAIL'} | {v} |" for n, ok, v in checks]
    lines += ["", "## Still needs a human", "- Watch the full video with sound",
              "- Every number on screen matches the facts table below",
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
    a = ap.parse_args()
    try:
        brief = load_brief(a.slug)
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
