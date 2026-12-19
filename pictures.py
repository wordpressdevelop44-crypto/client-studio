"""Background pictures for a Short, found or made without a person (called by server.py).

For every scene that names a photo (bg-N.jpg) and has none yet:
  1. search Openverse for real, portrait, public-domain (CC0 / PDM) photos: free, no account, no credit needed;
  2. Antigravity looks at a numbered sheet of the candidates and picks the one that fits the scene;
  3. when none fits, Antigravity makes a picture with its own image generator.
  4. when that fails too (picture quota used up), the closest free photo is used.
A scene that still has nothing gets the moving design background, and the video waits for a person (server.py).

Antigravity runs read-only (agents.picture_command). Nothing it answers is trusted: a number must be on our own
candidate list, and a file must be a fresh image in its own output folder or in the job folder.
"""
import io, json, re, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import agents

API = "https://api.openverse.org/v1/images/"
# Collections of real stock photos and museum pictures. Flickr is left out: mostly news and private snapshots.
COLLECTIONS = "stocksnap,rawpixel,wikimedia,wordpress"
AGENT = "antigravity"           # the only agent here that can make pictures
PER_SCENE = 6                   # candidates on one sheet
MIN_HEIGHT = 1200               # of the original, in pixels
MAX_BYTES = 25 * 1024 * 1024
HEADERS = {"User-Agent": "client-studio-dashboard/1.0"}
SMALL_WORDS = set("a an the of on in at by for with and or to from near under over into through".split())
SCHEMA = {"type": "object", "required": ["pictures"], "properties": {"pictures": {"type": "array", "items": {
    "type": "object", "required": ["name", "choice", "path", "closest", "problem"], "properties": {
        "name": {"type": "string"}, "choice": {"type": "integer"}, "path": {"type": "string"},
        "closest": {"type": "integer"}, "problem": {"type": "string"}}}}}}


def fetch(url, limit=MAX_BYTES, timeout=30):
    """Bytes of a public https address (never this computer or the home network)."""
    if not url.startswith("https://") or not agents.public_url(url):
        raise ValueError("not a public https address")
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=timeout) as r:
        if not r.geturl().startswith("https://") or not agents.public_url(r.geturl()):
            raise ValueError("redirected to a non-public address")
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError("file too large")
    return data


def queries(phrase):
    """The phrase itself, then its neighbouring word pairs: long phrases often find nothing."""
    words = [w for w in re.findall(r"[A-Za-z0-9'-]+", phrase) if w.lower() not in SMALL_WORDS][:6]
    out = [" ".join(words)] + [" ".join(words[i:i + 2]) for i in range(len(words) - 1)]
    return [q for q in dict.fromkeys(out) if q][:5]


def search(phrase, skip=()):
    """Up to PER_SCENE candidates [{url, thumb, title, page, source, license}], best match first. skip: addresses not wanted."""
    found, seen = [], set(skip)
    for q in queries(phrase):
        args = {"q": q, "license": "cc0,pdm", "aspect_ratio": "tall", "category": "photograph", "source": COLLECTIONS,
                "mature": "false", "page_size": 20}
        hits = json.loads(fetch(API + "?" + urllib.parse.urlencode(args), 3_000_000)).get("results") or []
        for h in hits:
            url, thumb = str(h.get("url") or ""), str(h.get("thumbnail") or "")
            if (h.get("license") not in ("cc0", "pdm") or (h.get("height") or 0) < MIN_HEIGHT or url in seen
                    or not url.startswith("https://") or not thumb.startswith("https://")):
                continue
            seen.add(url)
            found.append({"url": url, "thumb": thumb, "title": str(h.get("title") or "")[:120], "license": h["license"],
                          "page": str(h.get("foreign_landing_url") or "")[:500], "source": str(h.get("source") or "")[:40]})
            if len(found) >= PER_SCENE:
                return found
    return found


def sheet(cands):
    """(JPEG with numbered thumbnails, the candidates on it). Number n on the sheet = item n-1 of the list."""
    from PIL import Image, ImageDraw, ImageFont, ImageOps
    def thumb(c):
        try:
            return c, ImageOps.fit(Image.open(io.BytesIO(fetch(c["thumb"], 5_000_000))).convert("RGB"), (360, 640))
        except Exception:  # noqa: BLE001      one broken thumbnail is simply not offered
            return c, None
    with ThreadPoolExecutor(4) as pool:
        good = [(c, im) for c, im in pool.map(thumb, cands) if im]
    if not good:
        return None, []
    cols = min(3, len(good))
    page = Image.new("RGB", (cols * 370, -(-len(good) // cols) * 650), "white")
    draw, font = ImageDraw.Draw(page), ImageFont.load_default(size=56)
    for i, (_, im) in enumerate(good):
        x, y = (i % cols) * 370, (i // cols) * 650
        page.paste(im, (x + 5, y + 5))
        draw.rectangle([x + 5, y + 5, x + 75, y + 75], fill="black")
        draw.text((x + 22, y + 6), str(i + 1), fill="white", font=font)
    buf = io.BytesIO()
    page.save(buf, "JPEG", quality=85)
    return buf.getvalue(), [c for c, _ in good]


def prompt(scenes, sheets, no_ai=False):
    """scenes: {file: {"search", "text"}}; sheets: {file: how many candidates are on pictures/<file>}."""
    lines = []
    for name, s in scenes.items():
        what = (f"candidate sheet: pictures/{name} with photos numbered 1 to {sheets[name]}" if sheets.get(name)
                else "no candidates: make a picture")
        lines.append(f"- {name}: wanted: {s['search']}. The voice says: \"{s['text']}\" ({what})")
    return f"""You are called by a program: nobody can answer questions. This is not a coding task. Do not write a plan and do not
ask for confirmation; the request is final. Choose the background pictures of a vertical video about working abroad in
Hoi An, Vietnam (for English-speaking salespeople). White headlines are laid over the pictures.

Pictures needed:
{chr(10).join(lines)}

For each picture:
1. If there is a candidate sheet, open that file and look at it. Choose the number of the photo that clearly shows what is
   wanted and fits what the voice says. It must be a modern, good-looking colour photo, without readable text, logos, flags or
   recognisable faces, and not of a different country or place than the scene is about. Never choose the same photo twice.
2. If no candidate is clearly right, choice is 0 and you make the picture: call the built-in image-generator subagent once
   for it (one picture, no second version). Vertical 9:16, realistic editorial travel photo, natural light, calm upper half.
   No text, letters, logos, flags, money, readable documents or recognisable faces. Show people only from behind or far away.
   Show the general subject; never imitate a specific real office, hotel, person or landmark.
3. Always give "closest": the number of the best candidate for this scene that follows the rules in step 1 about text, logos, flags,
   faces and places. It may differ in details, but its main subject must suit the scene and look professional behind it. Be strict:
   0 when the main subject is something else (an animal, a bare wall, an unrelated object), or when a certain town or country is
   wanted and the photo does not clearly look like it. 0 is a good answer: a person then looks at the scene.
   It is used only when no picture could be made. Never give the same photo for two scenes.
4. When a picture could not be made, "path" is "" and "problem" is the exact error message; otherwise "problem" is "".
{NO_AI_NOTE if no_ai else ""}Do not run commands and do not read or write any other files.
Answer with one entry per picture: "name" (as above), "choice" (the number, or 0) and "path" (the full path of the picture
you made, or "" when you chose a number), "closest" and "problem"."""


QUOTA_RE = re.compile(r"quota|exhausted|\b429\b", re.I)
RESET_RE = re.compile(r"reset\w*\s+(?:after|in)\s+(?:(\d+)\s*h[a-z]*)?\s*(?:(\d+)\s*m)?", re.I)


def quota_note(problem):
    """A plain sentence when the picture quota is used up, else ""."""
    if not QUOTA_RE.search(problem or ""):
        return ""
    m = RESET_RE.search(problem)
    wait = int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 if m else 0
    note_quota(problem)
    return QUOTA_NOTE + (f" (free again around {time.strftime('%H:%M', time.localtime(time.time() + wait))})" if 0 < wait < 86400 else "")


QUOTA_NOTE = "Antigravity's picture quota is used up"
NO_AI_NOTE = """IMPORTANT: Antigravity's picture quota is used up right now. Never call the image-generator: it would fail and waste minutes.
Where no candidate is clearly right, "choice" is 0, "path" is "" and "problem" is "picture quota used up"; "closest" still counts.
"""
QUOTA_UNTIL = [0.0]         # until when the quota stays out (from the last time it was seen); in memory, a restart tries once


def note_quota(problem):
    m = RESET_RE.search(problem or "")
    wait = int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 if m else 0
    if 0 < wait < 86400:
        QUOTA_UNTIL[0] = time.time() + wait
    elif not quota_out():
        QUOTA_UNTIL[0] = time.time() + 3 * 3600


def quota_out():
    return time.time() < QUOTA_UNTIL[0]


def made_folder():
    """Where Antigravity keeps the pictures it makes."""
    return Path.home() / ".gemini" / "antigravity-cli" / "brain"


IMAGE_TYPES = (".jpg", ".jpeg", ".png", ".webp")


def base_name(stem):
    """"hoi_an_street_final_1797059445650" -> "hoi_an_street": the name without its time stamp."""
    return re.sub(r"(_(final|v?\d+))+$", "", stem.lower())


def locate(path, since):
    """Agents sometimes copy the long folder or file name of their own picture wrong (seen 2026-12-12: 2 of 4).
    Then look for the new picture with that name in Antigravity's folder. Returns the path to use."""
    p = Path(str(path))
    if not str(path).strip() or p.is_file() or p.suffix.lower() not in IMAGE_TYPES:
        return p
    new = [f for f in made_folder().glob("*/*") if f.suffix.lower() in IMAGE_TYPES and f.is_file() and f.stat().st_mtime >= since - 5]
    same = [f for f in new if f.name.lower() == p.name.lower()] or [f for f in new if base_name(f.stem) == base_name(p.stem)]
    return max(same, key=lambda f: f.stat().st_mtime) if same else p


def made_picture(path, job, since):
    """Bytes of a picture the agent says it made, or ValueError."""
    p = locate(path, since).resolve()
    if not any(root.resolve() in p.parents for root in (made_folder(), Path(job))):
        raise ValueError("the picture is not in Antigravity's own folder")
    if p.suffix.lower() not in IMAGE_TYPES or not p.is_file():
        raise ValueError("no picture at that place")
    if p.stat().st_mtime < since - 5 or p.stat().st_size > MAX_BYTES:
        raise ValueError("not a new picture")
    return p.read_bytes()


def find(scenes, job, run, save, log, skip=None, offline=False, settle=True, why=None):
    """Find or make the pictures. scenes: {file: {"search", "text"}}, job: an empty folder,
    run(prompt) -> the agent's structured answer or None, save(file, bytes, info) keeps one (may raise).
    settle: take the closest free photo when no picture could be made (always done when the quota is used up).
    why: a dict that gets {file: reason} for the pictures not found.
    Returns {file: info} of the pictures saved; info = {"from": "photo"|"ai", ...}."""
    why = {} if why is None else why
    skip, cands, sheets = skip or {}, {}, {}
    (Path(job) / "pictures").mkdir(parents=True, exist_ok=True)
    used = {u for urls in skip.values() for u in urls}
    for name, s in scenes.items():
        cands[name] = []
        if not offline:
            try:
                jpg, cands[name] = sheet(search(s["search"], used))
                if jpg:
                    (Path(job) / "pictures" / name).write_bytes(jpg)
            except Exception as e:  # noqa: BLE001      no internet or a busy service: the picture is made instead
                log(f"[pictures] photo search failed for {name}: {str(e)[:120]}")
        sheets[name] = len(cands[name])
        log(f"[pictures] {name}: “{s['search']}” · {sheets[name]} free photo(s) to choose from")
    since = time.time()
    if quota_out():
        log("[pictures] the picture quota is still used up: only free photos are chosen, nothing is made")
    answer = run(prompt(scenes, sheets, quota_out())) or {}
    done, closest = {}, {}

    def free_photo(name, n, **extra):
        c = cands[name][n - 1]
        if any(d.get("url") == c["url"] for d in done.values()):
            raise ValueError("this photo is already used in another scene")
        info = {"from": "photo", **{k: c[k] for k in ("url", "page", "title", "source", "license")}, **extra}
        save(name, fetch(c["url"]), info)
        done[name] = info

    def number(a, key, name):
        n = a.get(key)
        return n if type(n) is int and 1 <= n <= len(cands[name]) else 0
    for a in answer.get("pictures") or []:
        name = a.get("name") if isinstance(a, dict) else None
        if name not in scenes or name in done or name in closest:
            continue
        problem = " ".join(str(a.get("problem") or "").split())
        try:
            if number(a, "choice", name):
                free_photo(name, number(a, "choice", name))
            elif not a.get("path") and problem:
                raise ValueError(quota_note(problem) or "it could not be made: " + problem)
            elif not a.get("path"):
                raise ValueError("no photo was chosen and no picture was made")
            else:
                info = {"from": "ai"}
                save(name, made_picture(a["path"], job, since), info)
                done[name] = info
        except Exception as e:  # noqa: BLE001
            why[name], closest[name] = quota_note(problem) or str(e)[:160], number(a, "closest", name)
            log(f"[pictures] {name}: {why[name]}")
    for name, n in closest.items():             # last, so a photo that was really chosen keeps its scene
        if n and (settle or why[name].startswith(QUOTA_NOTE)):
            try:
                free_photo(name, n, closest=True)
                log(f"[pictures] {name}: the closest free photo is used instead")
                del why[name]
            except Exception as e:  # noqa: BLE001
                log(f"[pictures] {name}: the closest free photo was not used either: {str(e)[:160]}")
    for name in scenes:
        if name not in done:
            why.setdefault(name, "no answer from Antigravity")
    return done
