"""Client Studio — local dashboard for the Dream Sales Jobs Short workflow.

Runs on this computer (127.0.0.1); phone access over the home Wi-Fi is optional and off by default (phone.py). Python standard library + Pillow. Windows and macOS.
    python server.py   (Windows)   /   python3 server.py   (macOS)      -> http://127.0.0.1:3838

Code lives here; the video engine is ./engine (Remotion, scripts/make_video.py).
Client content (plan, posts, briefs, photos, audio, videos) lives in the work folder
~/ClientStudio (override with CLIENT_STUDIO_HOME), so updating the code never touches it.
It uses an AI agent CLI (Antigravity by default, or Claude Code / Codex; see agents.py) for writing.
Publishing (publish.py, meta.py) happens only after a person confirmed that exact video, caption and account.
"""
import datetime, io, ipaddress, json, os, re, secrets, shutil, signal, subprocess, sys, tempfile, threading, time, urllib.parse, urllib.request
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path

import agents
import autopilot
import formats
import maintenance
import phone
import pictures
import usher
import batch as makeweek
import publish
import reliability
import replies
import report
import rules
import schedule
import secretbox
import spelling
import wording

HOST = "127.0.0.1"                                   # never anything else: local only
PORT = int(os.environ.get("CLIENT_STUDIO_PORT") or 3838)   # tests run a second copy on another port
WINDOWS = os.name == "nt"
STUDIO = Path(__file__).resolve().parent
ENGINE = Path(os.environ.get("CLIENT_STUDIO_ENGINE") or STUDIO / "engine").expanduser().resolve()
WORK = Path(os.environ.get("CLIENT_STUDIO_HOME") or Path.home() / "ClientStudio").expanduser().resolve()
BRIEFS, OUT, IMAGES = WORK / "briefs", WORK / "out", WORK / "public" / "images"
TEMPLATE = ENGINE / "briefs" / "_template.json"
DATA, LOGS, AGENT_DIR = WORK / "data", WORK / "data" / "logs", STUDIO / "agent"
for d in (DATA, LOGS, AGENT_DIR, BRIEFS / ".resolved", IMAGES, WORK / "public" / "audio", OUT):
    d.mkdir(parents=True, exist_ok=True)
# "python" on Windows; on macOS the interpreter running the dashboard (python3 may be missing or another one)
PY = "python" if WINDOWS else sys.executable

SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
UNSPLASH_ID_RE = re.compile(r"(photo-[A-Za-z0-9_-]+)")
PHOTO_URL = "https://images.unsplash.com/{id}?w=1080&h=1920&fit=crop&crop=entropy&fm=jpg&q=82"
ENV = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "CLIENT_STUDIO_HOME": str(WORK)}


# ---------------------------------------------------------------- state ----
def read_json(path, default=None):
    for i in range(20):    # Windows: a file being replaced by another thread can refuse a read for a moment
        try:
            return json.loads(Path(path).read_text(encoding="utf-8-sig"))
        except PermissionError:
            time.sleep(0.02 * (i + 1))
        except (OSError, ValueError):
            return default
    return default


def write_json(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(f"{path}.{os.getpid()}-{threading.get_ident()}.tmp")    # own temp file per thread
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for i in range(20):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:          # Windows: the target is being read right now
            time.sleep(0.02 * (i + 1))
    os.replace(tmp, path)


def state_path(slug):
    return DATA / f"{slug}.json"


def get_state(slug):
    st = read_json(state_path(slug), None)
    if st is None:  # videos made before the studio existed
        brief = read_json(BRIEFS / f"{slug}.json", {}) or {}
        approved_copy = any(OUT.glob(f"{slug}-approved-v*.mp4"))
        st = {"scriptApproved": brief.get("status") == "approved",
              "videoApproved": approved_copy, "photoSearch": {}, "history": []}
    return st


def save_state(slug, st):
    write_json(state_path(slug), st)


STATE_LOCK = threading.RLock()     # read-modify-write of a Short's state from job / automatic-run threads


def log_event(slug, text):
    with STATE_LOCK:
        st = get_state(slug)
        st.setdefault("history", []).append({"at": time.strftime("%Y-%m-%d %H:%M"), "text": text})
        save_state(slug, st)


def bg_photos(scene):
    """The photo of a scene, or the two of a split screen ("photo" left, "photoB" right)."""
    bg = scene.get("bg") or {}
    return [p for p in (bg.get("photo"), bg.get("photoB")) if p]


def photo_names(brief):
    names = []
    for sc in brief.get("scenes", []):
        for p in bg_photos(sc):
            if p not in names:
                names.append(p)
    return names


PAGE_RE = re.compile(r"page-\d{1,2}\.jpg")
PAGE_CSS_HEIGHT = 1000        # CSS px of the page section captured (x 2.5 = 2500 px tall picture)


def page_scenes(brief):
    """Scenes whose background is a scrolling capture of a website page: [{file, url, section}]."""
    out = []
    for sc in brief.get("scenes", []):
        bg = sc.get("bg") or {}
        if bg.get("page") and not any(x["file"] == bg["page"] for x in out):
            out.append({"file": str(bg["page"]), "url": str(bg.get("url") or ""), "section": str(bg.get("section") or "")})
    return out


def stage_of(slug, brief, st):
    photos = photo_names(brief) + [x["file"] for x in page_scenes(brief)]
    missing = [p for p in photos if not (IMAGES / slug / p).exists()]
    has_video = (OUT / f"{slug}.mp4").exists()
    if st.get("videoStale") and has_video and st.get("scriptApproved"):     # a picture changed: the video still shows the old one
        return ("photos" if missing else "render"), missing
    if st.get("videoApproved") and has_video:
        return "ready", missing
    if has_video and brief.get("status") == "approved":
        return "review", missing
    if not st.get("scriptApproved"):
        return "script", missing
    if missing:
        return "photos", missing
    return "render", missing


STAGE_LABEL = {"script": "Script awaiting approval", "photos": "Waiting for photos",
               "render": "Ready to render", "review": "Video awaiting review",
               "ready": "Ready to post"}


def summary(slug):
    brief = read_json(BRIEFS / f"{slug}.json", {}) or {}
    st = get_state(slug)
    stage, missing = stage_of(slug, brief, st)
    video = OUT / f"{slug}.mp4"
    mtime = max([p.stat().st_mtime for p in (BRIEFS / f"{slug}.json", video, state_path(slug)) if p.exists()] or [0])
    choose = not brief and (cand_dir(slug) / "_compare.json").exists()
    if choose:
        mtime = (cand_dir(slug) / "_compare.json").stat().st_mtime
    return {"slug": slug, "title": brief.get("title") or (st.get("request") or {}).get("topic") or slug, "stage": stage,
            "stageLabel": "Choose a draft" if choose else STAGE_LABEL[stage], "missingPhotos": missing,
            "choose": choose, "updated": mtime, "job": job_info(slug), "auto": st.get("auto"), "hold": st.get("hold"),
            "stale": bool(st.get("videoStale"))}


def list_slugs():
    """Shorts with a brief, plus new Shorts whose compared drafts wait to be chosen."""
    slugs = {p.stem for p in BRIEFS.glob("*.json") if SLUG_RE.match(p.stem)}
    if CAND.is_dir():
        slugs |= {p.parent.name for p in CAND.glob("*/_compare.json")
                  if SLUG_RE.match(p.parent.name) and (read_json(p, {}) or {}).get("kind") == "draft"}
    return sorted(slugs)


def british_notes(brief):
    """American spellings in the script, the on-screen text and the captions of a Short: [{us, uk}] (a warning, never a stop)."""
    if not rule_on("british"):
        return []
    seen, out = set(), []

    def look(line):
        for us, uk in spelling.find(line):
            if (us, uk) not in seen:
                seen.add((us, uk))
                out.append({"us": us, "uk": uk, "line": line.strip()[:120]})
        return line
    wording.change_lines("short", brief, look)
    return out


def detail(slug):
    brief = read_json(BRIEFS / f"{slug}.json", None)
    if brief is None:
        info = compare_info(slug)
        if info is None or info.get("kind") != "draft":
            return None
        return summary(slug) | {"brief": None, "state": get_state(slug), "compare": info}
    st = get_state(slug)
    s = summary(slug)
    photos = []
    for name in photo_names(brief):
        f = IMAGES / slug / name
        photos.append({"file": name, "exists": f.exists(),
                       "kb": round(f.stat().st_size / 1024) if f.exists() else None,
                       "search": (st.get("photoSearch") or {}).get(name, ""),
                       "origin": (st.get("pictures") or {}).get(name)})
    text = lambda p: p.read_text(encoding="utf-8") if p.exists() else ""
    pages = [x | {"exists": (IMAGES / slug / x["file"]).exists(),
                  "kb": round((IMAGES / slug / x["file"]).stat().st_size / 1024) if (IMAGES / slug / x["file"]).exists() else None}
             for x in page_scenes(brief)]
    s.update({"brief": brief, "state": st, "photos": photos, "pages": pages,
              "posting": text(OUT / f"{slug}-posting.md"), "qc": text(OUT / f"{slug}-qc.md"),
              "hasVideo": (OUT / f"{slug}.mp4").exists(),
              "hasSheet": (OUT / f"{slug}-qc.jpg").exists(),
              "approvedCopies": sorted(p.name for p in OUT.glob(f"{slug}-approved-v*.mp4")),
              "shortPosts": short_posts(slug), "spelling": british_notes(brief), "voice": engine_voice()})
    return s


# ----------------------------------------------------------------- jobs ----
JOB_LOCK = threading.Lock()
JOB = {}          # the one running/last job: {id, slug, kind, running, ok, log, proc, started}
LAST = {}         # slug -> last finished job (without proc)


def job_info(slug=None):
    j = JOB if JOB and (slug is None or JOB.get("slug") == slug) else LAST.get(slug)
    if not j:
        return None
    return {k: j[k] for k in ("id", "slug", "kind", "running", "ok", "started", "label")} | {"log": j["log"][-400:]}


def busy():
    return bool(JOB and JOB.get("running"))


def run_process(job, log):
    """Run one command of the current job and feed its output (through the parser) into log. Returns ok."""
    parser, secret, log_all = job.get("parser"), job.get("secret"), log
    if secret:
        log = lambda line: log_all(line.replace(secret, "•••"))       # an API key never reaches the log
    proc = subprocess.Popen(job["cmd"], cwd=job["cwd"], env=job.get("env") or ENV,
                            stdin=subprocess.PIPE if job.get("stdin") else subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                            start_new_session=not WINDOWS)
    JOB.setdefault("procs", []).append(proc)
    if JOB.get("stopped"):          # stopped while this one was starting
        kill(proc)
    if job.get("stdin"):
        proc.stdin.write(job["stdin"].encode("utf-8"))
        proc.stdin.close()
    for raw in proc.stdout:
        line = raw.decode("utf-8", "replace").rstrip()
        for out in (parser.feed(line) if parser else [line]):
            if out:
                log(out)
    code = proc.wait()
    if parser:
        for out in parser.flush():
            log(out)
    if code != 0:
        log(f"[process exited with code {code}]")
    return code == 0 and not JOB.get("stopped")


def start_job(slug, kind, label, cmd, cwd, stdin_text=None, on_done=None, prepare=None, finish=None, env=None, work=None):
    """Run one job in the background: either cmd, or work(log) -> ok (which may start several processes with
    run_process). prepare(log) may return {cmd, cwd, stdin, env, parser} (runs in the job thread);
    finish(ok, log) may change the result (runs before on_done)."""
    with JOB_LOCK:
        if busy():
            return False, f"Another job is already running: {JOB['label']} ({JOB['slug']})."
        JOB.clear()
        JOB.update({"id": str(int(time.time() * 1000)), "slug": slug, "kind": kind, "label": label,
                    "running": True, "ok": None, "log": [], "started": time.time(), "procs": []})
    def run():
        log = JOB["log"]
        ok = False
        try:
            if work:
                ok = work(log.append) and not JOB.get("stopped")
            else:
                job = {"cmd": cmd, "cwd": cwd, "stdin": stdin_text, "env": env or ENV, "parser": None}
                if prepare:
                    job.update(prepare(log.append))
                if not JOB.get("stopped"):
                    ok = run_process(job, log.append)
        except Exception as e:  # noqa: BLE001
            log.append(f"[error] {e}")
            ok = False
        finally:
            try:
                if finish:
                    ok = finish(ok, log.append)
            except Exception as e:  # noqa: BLE001
                log.append(f"[error] {e}")
                ok = False
            JOB["ok"] = ok
            try:
                if on_done:
                    on_done(ok)
            except Exception as e:  # noqa: BLE001
                log.append(f"[error] {e}")
            JOB["running"] = False
            JOB.pop("procs", None)
            LAST[slug] = dict(JOB)
            (LOGS / f"{slug}-{kind}.log").write_text("\n".join(log) + "\n", encoding="utf-8")
    threading.Thread(target=run, daemon=True).start()
    return True, "started"


def kill(proc):
    if proc.poll() is not None:
        return
    if WINDOWS:
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    else:
        try:
            os.killpg(proc.pid, signal.SIGTERM)    # the job and everything it started
        except ProcessLookupError:
            pass


def stop_job():
    if not busy():
        return False
    JOB["stopped"] = True           # also stops a job that is still preparing (reading source pages)
    for proc in list(JOB.get("procs") or []):
        kill(proc)
    JOB["log"].append("[stopped from the dashboard]")
    return True


# ------------------------------------------------------------ AI agent ----
MAKE_VIDEO = f"{PY} {(ENGINE / 'scripts' / 'make_video.py').as_posix()}"
CHECK_POST = f"{PY} {(STUDIO / 'server.py').as_posix()} --check-post"


def agent_id():
    return get_settings()["agent"]


def agent_name():
    return agents.AGENTS[agent_id()]["name"]


def source_hosts():
    """Websites of the fact sources in Settings, with and without www."""
    hosts = {(urllib.parse.urlparse(u).hostname or "").removeprefix("www.") for u in get_settings()["sources"]} - {""}
    return hosts | {"www." + h for h in hosts}


def below_source(url):
    """A page under one of the fact sources (https://site/blog/ -> its articles): read along with it."""
    u = urllib.parse.urlparse(url)
    if re.search(r"/(page|category|tag|author)/|\.(pdf|jpe?g|png|gif|webp|svg|zip|mp4|mp3|docx?|xlsx?)$", u.path, re.I):
        return False
    for src in get_settings()["sources"]:
        top = urllib.parse.urlparse(src)
        base = top.path.rstrip("/") + "/"
        if top.hostname == u.hostname and u.path.startswith(base) and u.path.rstrip("/") != top.path.rstrip("/"):
            return True
    return False


# API keys (Settings > AI agent), sealed by secretbox.py. Never sent to the page, never logged.
KEYS_PATH, KEYS_LOCK = DATA / "_agent-keys.json", threading.Lock()


def saved_keys():
    keys = read_json(KEYS_PATH, {}) or {}
    return {a: v for a, v in keys.items() if a in agents.AGENTS and isinstance(v, str)}


def agent_key(aid, st=None):
    """The API key to use for this agent, or None for the signed-in account. Raises ValueError when it cannot be read."""
    if (st or get_settings())["agentAccess"].get(aid) != "key":
        return None
    try:
        return secretbox.unseal(saved_keys().get(aid))
    except secretbox.SecretError:
        raise ValueError(f"The saved API key of {agents.AGENTS[aid]['name']} cannot be read. Save it again in Settings > AI agent.") from None


def drop_unknown_model(st, aid):
    """An account and an API key do not offer the same models: after a switch, a chosen model that is missing becomes the default."""
    model = st["agentModels"].get(aid)
    if model:
        known = [x["id"] for x in agents.list_models(aid, key=agent_key(aid, st))]
        if known and model not in known:
            del st["agentModels"][aid]


def set_agent_key(aid, key):
    """Save (and use) a key, or with key None: delete it and go back to the signed-in account."""
    key = agents.check_key(aid, key) if key is not None else None
    with KEYS_LOCK:
        keys, st = saved_keys(), get_settings()
        st["agentAccess"].pop(aid, None)
        if key:
            try:
                keys[aid] = secretbox.seal(f"agent-{aid}", key)
            except secretbox.SecretError as e:
                raise ValueError(str(e)) from None
            st["agentAccess"][aid] = "key"
        else:
            secretbox.forget(keys.pop(aid, None))
        write_json(KEYS_PATH, keys)
        drop_unknown_model(st, aid)
        write_json(SETTINGS_PATH, st)


CAND = DATA / "candidates"      # compare mode: one folder per slug, one sub-folder per agent


def cand_dir(slug):
    return CAND / slug


def start_agent(slug, kind, label, prompt, outputs, inputs=None, urls=(), follow_max=0, commands=(), domains=(),
                on_done=None, aid=None, compare=None):
    """Run the chosen AI agent in a throw-away job folder (see agents.py).
    outputs: [(path in the job folder, check(obj) -> obj, destination Path, required)].
    Only those files come back, after check(); everything else is deleted with the job folder.
    compare: 2+ agent ids -> they all write at the same time, each in its own folder; their checked files go to
    data/candidates/<slug>/<agent>/ and the person picks one (pick_candidate)."""
    aids = list(dict.fromkeys(compare)) if compare else [aid or agent_id()]
    multi = len(aids) > 1
    names = [agents.AGENTS[a]["name"] for a in aids]

    def one(aid, log):
        name = agents.AGENTS[aid]["name"]
        if agents.base_cmd(aid) is None:
            log(f"[error] {name} is not installed on this computer. Choose another AI agent in Settings.")
            return False
        try:
            key = agent_key(aid)
        except ValueError as e:
            log(f"[error] {e}")
            return False
        st = get_settings()
        job = agents.make_job_folder(STUDIO, ENGINE, inputs or {}, {
            "{{USER}}": st["client"]["about"], "{{SOURCES}}": "\n".join(f"- {u}" for u in st["sources"]), "{{RULES}}": client_rules(),
            "{{VOICE}}": wording.prompt(st["voice"])})
        try:
            log(f"[{name}] works in a separate folder; only {', '.join(o[0] for o in outputs)} will be kept.")
            saved = []
            if urls:
                log("Reading the source pages…")
                saved = agents.save_sources(job, list(urls), follow=below_source if follow_max else None,
                                            follow_max=follow_max, log=log)
            if JOB.get("stopped"):
                return False
            RUN.read_only = aid in agents.STRUCTURED
            parser = agents.Parser(aid)
            text = prompt()
            if saved:
                text += "\n\nSource files in your working folder (exact names): " + ", ".join(f"sources/{n}" for n in saved)
            if RUN.read_only:
                text += "\nOnly open files inside your working folder (RULES.md, reference/, sources/, and the files named above)."
            by_arg = aid in agents.PROMPT_AS_ARGUMENT
            model = get_settings()["agentModels"].get(aid, "") if aid in agents.MODEL_CHOICE else ""
            if aid in agents.MODEL_CHOICE:
                log(f"[{name}] model: {model or 'default of the CLI'}")
            if key:
                log(f"[{name}] uses the saved API key")
            ok = run_process({"cmd": agents.command(aid, job, ENGINE, commands, source_hosts() | set(domains),
                                                    prompt=text if by_arg else "", model=model, key=key),
                              "cwd": str(job), "stdin": None if by_arg else text,
                              "env": agents.agent_env(aid, {**ENV, "CLIENT_STUDIO_HOME": str(job)}, key),
                              "parser": parser, "secret": key}, log)
            if JOB.get("stopped"):
                return False
            if aid in agents.STRUCTURED:
                agents.write_structured(job, parser.structured, {o[0] for o in outputs})
            for rel, check, dest, required in outputs:
                try:
                    obj = check(agents.read_output(job, rel))
                except ValueError as e:
                    log(f"[not saved] {rel}: {e}")
                    ok = ok and not required
                    continue
                write_json(cand_dir(slug) / aid / rel if multi else dest, obj)
                log(f"[saved] {rel}")
            return ok
        finally:
            shutil.rmtree(job, ignore_errors=True)

    def work(log):
        if not multi:
            return one(aids[0], log)
        shutil.rmtree(cand_dir(slug), ignore_errors=True)
        results, said = {}, {}

        def runner(aid):
            name, lines = agents.AGENTS[aid]["name"], []
            def alog(text):
                lines.append(text)
                log(text if text.startswith(f"› {name}") or text.startswith(f"[{name}]") else f"{name} · {text}")
            try:
                results[aid] = one(aid, alog)
            except Exception as e:  # noqa: BLE001
                alog(f"[error] {e}")
                results[aid] = False
            said[aid] = [x for x in lines if x and not x.startswith(("›", "[", "  (", "Reading the source"))][-3:]

        threads = [threading.Thread(target=runner, args=(a,), daemon=True) for a in aids]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        write_json(cand_dir(slug) / "_compare.json",
                   {"kind": kind, "at": time.strftime("%Y-%m-%d %H:%M"),
                    "agents": [{"id": a, "name": agents.AGENTS[a]["name"], "ok": bool(results.get(a)),
                                "summary": " ".join(said.get(a, []))[:1200],
                                "files": [o[0] for o in outputs if (cand_dir(slug) / a / o[0]).exists()]} for a in aids],
                    "outputs": [[o[0], str(o[2].relative_to(WORK)).replace("\\", "/")] for o in outputs]})
        log(f"[compare] {sum(bool(v) for v in results.values())} of {len(aids)} drafts ready. Choose one on this page.")
        return any(results.values())

    title = label.format(agent=" & ".join(names))
    if multi:
        title = title.replace(" is ", " are ", 1)
    return start_job(slug, kind, title, None, None, work=work, on_done=on_done)


def compare_info(slug):
    """The drafts waiting to be chosen (compare mode), or None."""
    info = read_json(cand_dir(slug) / "_compare.json", None)
    if not isinstance(info, dict):
        return None
    for a in info.get("agents", []):
        a["data"] = {rel: read_json(cand_dir(slug) / a["id"] / rel, None) for rel in a.get("files", [])}
    return info


def pick_candidate(slug, aid):
    """Use one agent's draft: copy its checked files to their real place. aid None = discard all drafts."""
    info = read_json(cand_dir(slug) / "_compare.json", None)
    if not isinstance(info, dict):
        raise ValueError("There are no drafts to choose from.")
    if busy() and JOB.get("slug") == slug:
        raise ValueError("Wait until the agents have finished.")
    names = ", ".join(a["name"] for a in info["agents"])
    if aid is None:
        shutil.rmtree(cand_dir(slug), ignore_errors=True)
        return None
    entry = next((a for a in info["agents"] if a["id"] == aid), None)
    if not entry or not entry.get("files"):
        raise ValueError("That agent has no draft to use.")
    for rel, dest in info["outputs"]:
        src = cand_dir(slug) / aid / rel
        target = (WORK / dest).resolve()
        if src.exists() and WORK in target.parents:
            write_json(target, read_json(src))
    shutil.rmtree(cand_dir(slug), ignore_errors=True)
    return f"Chose the {entry['name']} draft (compared: {names})"


# What the agent may hand back. Each check returns the cleaned object or raises ValueError.
def need(cond, why):
    if not cond:
        raise ValueError(why)


def check_brief(slug):
    def check(b):
        need(isinstance(b, dict), "a brief must be a JSON object")
        need(b.get("slug") == slug, f'"slug" must be "{slug}"')
        need(isinstance(b.get("scenes"), list) and b["scenes"], "no scenes")
        b["status"] = "draft"                      # only the person approves, in the dashboard
        return b
    return check


def check_photo_search(obj):
    need(isinstance(obj, dict), "must be a JSON object")
    return {k: str(v)[:200] for k, v in obj.items() if re.fullmatch(r"bg-\d{1,2}\.jpg", str(k))}


def check_post_content(kind):
    keys = {k for k, _ in POST_BLOCKS[kind]}
    def check(c):
        need(isinstance(c, dict) and isinstance(c.get("blocks"), list), 'needs "blocks"')
        blocks = []
        for blk in c["blocks"]:
            if not isinstance(blk, dict) or blk.get("key") not in keys or any(b["key"] == blk["key"] for b in blocks):
                continue                                     # unknown or repeated blocks are dropped
            blocks.append({"key": blk["key"], "label": str(blk.get("label") or blk["key"])[:80], "text": str(blk.get("text", ""))[:10000]})
        need(blocks, "no usable blocks")
        out = {"title": str(c.get("title") or "")[:200], "blocks": blocks,
               "facts": [f for f in c.get("facts") or [] if isinstance(f, dict)][:40],
               "sources": [x for x in c.get("sources") or [] if isinstance(x, dict)][:20]}
        return out
    return check


def week_days(start):
    """The 7 dates (YYYY-MM-DD) of a week plan that starts on `start`."""
    import datetime
    d0 = datetime.date.fromisoformat(start)
    return [(d0 + datetime.timedelta(days=i)).isoformat() for i in range(7)]


def check_suggestions(obj, week=None):
    """week: start date of a week plan; then every topic needs one of its 7 dates (others are dropped)."""
    need(isinstance(obj, dict) and isinstance(obj.get("items"), list), 'needs "items"')
    days, hosts = week_days(week) if week else [], source_hosts()
    items = []
    for it in obj["items"][:30]:
        if not isinstance(it, dict) or not str(it.get("topic", "")).strip() or it.get("type") not in ("short", "x", "text"):
            continue
        url = str(it.get("url") or "").strip()
        if url and urllib.parse.urlparse(url).hostname not in hosts:
            url = ""
        item = {"topic": str(it["topic"]).strip()[:200], "type": it["type"], "url": url[:300],
                "why": str(it.get("why") or "").strip()[:400]}
        if EARN_BLOCK_RE.search(item["topic"] + " " + item["why"]):    # pay topics are never made
            continue
        if week:
            if str(it.get("date") or "") not in days:
                continue
            item["date"] = it["date"]
        items.append(item)
    need(items, "no usable topics" + (f" with a date from {days[0]} to {days[-1]}" if week else ""))
    out = {"at": time.strftime("%Y-%m-%d %H:%M"), "items": sorted(items, key=lambda x: x.get("date", ""))}
    if week:
        out["week"] = week
    return out


def files_note(keep):
    return ("Only these files are kept: " + ", ".join(keep) +
            ". Everything else in your working folder is deleted afterwards. Do not render, download, post, install or delete anything.")


TEST_SLUG = "agent-test"


def start_agent_test(aid):
    """A tiny job that proves the agent runs, can write in its working folder, and hands the file back."""
    def check(obj):
        need(isinstance(obj, dict) and obj.get("ok") is True, 'expected {"ok": true, ...}')
        return {"ok": True, "agent": aid, "at": time.strftime("%Y-%m-%d %H:%M"), "said": str(obj.get("agent", ""))[:80]}
    prompt = lambda: ("You are being tested by the Client Studio dashboard (non-interactive). Do only this:\n"
                      'Create the file test/hello.json containing {"ok": true, "agent": "<your name>"} (UTF-8 JSON).\n'
                      "Then reply with one short line in English. Do not do anything else.")
    return start_agent(TEST_SLUG, "test", "Testing {agent}", prompt,
                       outputs=[("test/hello.json", check, DATA / "_agent-test.json", True)], aid=aid)


SOURCES_NOTE = ("sources/ holds the source pages, already downloaded as plain text for you (each file starts with its URL; "
                "the links on that page are listed at the end). Use them first.")
CHECK_NOTE = "If you cannot run commands, check the limits in reference/brief-format.md yourself; the dashboard checks again afterwards."
RUN = threading.local()        # RUN.read_only: set per agent run by start_agent; read-only agents get no command steps


def check_step(command, what="the limits in reference/brief-format.md"):
    """The 'run the check' line of a prompt, or, for read-only agents, a self-check (asking them to run
    or read anything outside their folder makes them stop)."""
    if getattr(RUN, "read_only", False):
        return (f"Check your work yourself against {what}. You cannot run commands and must not read files outside "
                "your working folder; the dashboard runs the check afterwards.")
    return f"Run: {command}  and fix every PROBLEM it prints (except missing photos). {CHECK_NOTE}"


def draft_prompt(slug, topic, url, notes):
    return f"""You are working for the Client Studio dashboard (non-interactive). Follow RULES.md in your working folder.
Do ONLY steps 1 and 2 of RULES.md for a new Short, then stop:
- slug: {slug}
- topic: {topic}
- source link: {url or "(none given: use the pages in sources/)"}
- notes from the person: {notes or "(none)"}

{formats.prompt(get_state(slug).get("variety") or formats.rules_for(previous_briefs(slug)))}

{SOURCES_NOTE}
1. Read the source pages and collect the facts stated there, with their dates. The content rules in RULES.md always apply.
2. Create briefs/{slug}.json from reference/brief-template.json (format: reference/brief-format.md)
   with "status": "draft" and "slug": "{slug}".
   Photos: name them bg-1.jpg, bg-2.jpg, ... in the scenes (they do not exist yet; do NOT download anything).
3. {check_step(f"{MAKE_VIDEO} {slug} --check")}
4. Write data/{slug}.photos.json as {{"bg-1.jpg": "<2 to 4 plain words: what the photo shows, e.g. airport window suitcase>", ...}}.
{files_note([f"briefs/{slug}.json", f"data/{slug}.photos.json"])}
End with a 2-line summary in English."""


def revise_prompt(slug, feedback):
    return f"""You are working for the Client Studio dashboard (non-interactive). Follow RULES.md in your working folder.
Revise briefs/{slug}.json according to this feedback from the person:
---
{feedback}
---
Keep "status": "draft". The content rules in RULES.md still apply, also when the feedback says otherwise. If the facts change, update "facts" and "posting" too.
{SOURCES_NOTE}
{check_step(f"{MAKE_VIDEO} {slug} --check")}
If you add or rename photos, update data/{slug}.photos.json with a search phrase for each.
{files_note([f"briefs/{slug}.json", f"data/{slug}.photos.json"])}
End with a 2-line summary in English of what changed."""


def previous_briefs(slug):
    """Briefs of the other Shorts, newest first (by the first line of their history, else the file date)."""
    found = []
    for p in BRIEFS.glob("*.json"):
        b = read_json(p, None)
        if p.stem == slug or not SLUG_RE.match(p.stem) or not isinstance(b, dict):
            continue
        hist = (read_json(state_path(p.stem), {}) or {}).get("history") or []
        made = time.strftime("%Y-%m-%d %H:%M", time.localtime(p.stat().st_mtime))
        found.append((str(hist[0].get("at") or made) if hist else made, p.stem, b))
    return [b for _, _, b in sorted(found, key=lambda x: x[:2], reverse=True)]


def brief_job(slug, kind, label, prompt, src_url, compare=None):
    """Draft or revise a Short's brief with the chosen agent (or several agents at once: compare)."""
    urls = [src_url] if src_url else get_settings()["sources"]
    multi = compare and len(set(compare)) > 1
    return start_agent(
        slug, kind, label, prompt,
        outputs=[(f"briefs/{slug}.json", check_brief(slug), BRIEFS / f"{slug}.json", True),
                 (f"data/{slug}.photos.json", check_photo_search, DATA / f"{slug}.photos.json", False)],
        inputs={f"briefs/{slug}.json": BRIEFS / f"{slug}.json", f"data/{slug}.photos.json": DATA / f"{slug}.photos.json",
                "data/_settings.json": SETTINGS_PATH}                  # blocked words + source sites, for the check command
               | {f"reference/format-{f}.json": x["path"] for f, x in formats.FORMATS.items()
                  if f in (get_state(slug).get("variety") or {}).get("formats", formats.FORMATS)},
        urls=urls, follow_max=0 if src_url else 8, commands=[MAKE_VIDEO],
        domains=[urllib.parse.urlparse(src_url).hostname] if src_url else [],
        on_done=after_compare(slug) if multi else after_agent(slug, compare and agents.AGENTS[compare[0]]["name"]),
        compare=compare)


def after_compare(slug):
    def done(ok):
        log_event(slug, "Drafts written by several agents: choose one" if ok else "No agent finished a draft")
    return done


def clean_compare(compare):
    """Agent ids ticked in the dialog: known ones only, no repeats. One id = that agent alone; 2+ = compare."""
    if not isinstance(compare, list):
        return None
    ids = [a for a in dict.fromkeys(str(x) for x in compare) if a in agents.AGENTS]
    return ids or None


def after_agent(slug, name=None):
    def done(ok):
        who = name or agent_name()
        search = read_json(DATA / f"{slug}.photos.json", None)
        with STATE_LOCK:
            st = get_state(slug)
            if isinstance(search, dict):
                st["photoSearch"] = {k: str(v) for k, v in search.items()}
            if ok:
                st.pop("designScenes", None)          # belonged to the previous script
                st.pop("voiceChecked", None)
                st.pop("pictureProblem", None)
            st.setdefault("history", []).append({"at": time.strftime("%Y-%m-%d %H:%M"),
                                                 "text": f"{who} finished the script" if ok else f"{who} failed or was stopped"})
            save_state(slug, st)
        if ok:
            auto_short(slug)
        elif (st.get("auto") or {}).get("step") == "fixing":
            auto_set(slug, "stopped", f"{who} could not finish the correction")
    return done


def make_slug(text):
    words = re.sub(r"[^a-z0-9\s-]", "", text.lower()).split()
    return "-".join(words[:7])[:60].strip("-")


# --------------------------------------------------------------- photos ----
def fit_jpeg(data):
    from PIL import Image, ImageOps
    img = Image.open(io.BytesIO(data))
    img = ImageOps.exif_transpose(img).convert("RGB")
    img = ImageOps.fit(img, (1080, 1920), Image.LANCZOS, centering=(0.5, 0.5))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85, optimize=True)
    return buf.getvalue()


def unsplash_id(text):
    m = UNSPLASH_ID_RE.search(text or "")
    if not m or "images.unsplash.com" not in text and not text.strip().startswith("photo-"):
        return None
    return m.group(1)


def download_photo(slug, name, source):
    pid = unsplash_id(source)
    if not pid:
        raise ValueError("Paste an image address from images.unsplash.com (right-click the photo → Copy image address).")
    url = PHOTO_URL.format(id=pid)
    req = urllib.request.Request(url, headers={"User-Agent": "client-studio/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        if "image" not in (r.headers.get("Content-Type") or ""):
            raise ValueError("That address did not return an image.")
        data = r.read(15 * 1024 * 1024)
    return save_photo(slug, name, data, f"Unsplash {pid}")


def mark_stale(slug):
    """A picture was added or changed while a video exists: that video must be made again before it can be used."""
    if not (OUT / f"{slug}.mp4").exists():
        return
    with STATE_LOCK:
        st = get_state(slug)
        st["videoStale"] = True
        save_state(slug, st)


def save_photo(slug, name, data, origin, info=None):
    """info: where it came from, shown on the Short page ({"from": "photo"|"ai", ...}); a person's own choice has none."""
    if not re.fullmatch(r"bg-\d+\.jpg", name):
        raise ValueError("Invalid photo name.")
    folder = IMAGES / slug
    folder.mkdir(parents=True, exist_ok=True)
    jpg = fit_jpeg(data)
    (folder / name).write_bytes(jpg)
    with STATE_LOCK:
        st = get_state(slug)
        st.setdefault("pictures", {})[name] = info or {"from": "person"}
        if info and info.get("url"):           # "Find another" must not bring the same photo back
            tried = st.setdefault("pictureTried", {}).setdefault(name, [])
            tried[:] = ([u for u in tried if u != info["url"]] + [info["url"]])[-30:]
        save_state(slug, st)
    mark_stale(slug)
    log_event(slug, f"Photo {name} saved ({origin}, {round(len(jpg) / 1024)} KB)")
    return round(len(jpg) / 1024)


# Page captures: phone-width picture of one section of a page on a fact-source site, made only when the person clicks.
CAPTURE_LOCK = threading.Lock()
# the capture stops just above the first of these (pay, bonus, commission, advance, money amounts, salary, earnings)
def capture_stop():
    return "|".join(f"(?:{r.pattern})" for r in (EARN_BLOCK_RE, MONEY_RE)) + r"|\bsalar(?:y|ies)\b|\bearnings?\b|\bincome\b"


def capture_page(slug, name):
    if not PAGE_RE.fullmatch(name):
        raise ValueError("Invalid capture name.")
    brief = read_json(BRIEFS / f"{slug}.json", None) or {}
    scene = next((x for x in page_scenes(brief) if x["file"] == name), None)
    if scene is None:
        raise ValueError("No scene uses this capture.")
    u = urllib.parse.urlparse(scene["url"])
    if u.scheme != "https" or u.hostname not in source_hosts():
        raise ValueError("Only pages on the fact-source sites in Settings can be captured.")
    node = shutil.which("node")
    if not node:
        raise ValueError("Node.js was not found (it is needed to capture pages). See Settings > Setup & help.")
    folder = IMAGES / slug
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / f".{name}.part"
    if not CAPTURE_LOCK.acquire(blocking=False):
        raise ValueError("Another page is being captured. Try again in a few seconds.")
    try:
        r = subprocess.run([node, str(ENGINE / "scripts" / "capture_page.mjs"), scene["url"], str(tmp), str(PAGE_CSS_HEIGHT),
                            scene["section"], capture_stop()], capture_output=True, text=True, encoding="utf-8", timeout=120,
                           cwd=str(ENGINE))
        if r.returncode != 0:
            raise ValueError((r.stderr.strip().splitlines() or ["The page could not be captured."])[-1][:300])
        info = json.loads(r.stdout.strip().splitlines()[-1])
        text = str(info.get("text") or "")
        hits = sorted({m.group(0) for rx in (EARN_BLOCK_RE, MONEY_RE, EARN_WARN_RE) for m in rx.finditer(text)})
        if hits or not text.strip():
            raise ValueError(f"Not saved: the captured part mentions {', '.join(hits)}. Choose another section."
                             if hits else "Not saved: the page text could not be checked.")
        os.replace(tmp, folder / name)
    except subprocess.TimeoutExpired:
        raise ValueError("The page took too long to capture. Try again.")
    finally:
        CAPTURE_LOCK.release()
        tmp.unlink(missing_ok=True)
    kb = round((folder / name).stat().st_size / 1024)
    where = f'"{scene["section"]}" on ' if scene["section"] else ""
    mark_stale(slug)
    log_event(slug, f"Page capture {name} saved ({where}{scene['url']}, {kb} KB)")
    return kb


# ---------------------------------------------------------------- render ----
def render(slug, auto=False):
    brief_path = BRIEFS / f"{slug}.json"
    brief = read_json(brief_path)
    st = get_state(slug)
    if not st.get("scriptApproved"):
        return False, "The script is not approved yet."
    _, missing = stage_of(slug, brief, st)
    if missing:
        return False, "Photos still missing: " + ", ".join(missing)
    if busy():
        return False, "Another job is already running."
    video = OUT / f"{slug}.mp4"
    if video.exists() and st.get("videoApproved"):   # never overwrite an approved video
        copies = list(OUT.glob(f"{slug}-approved-v*.mp4"))
        if all(c.stat().st_size != video.stat().st_size for c in copies):   # not saved yet
            n = 1
            while (OUT / f"{slug}-approved-v{n}.mp4").exists():
                n += 1
            shutil.copy2(video, OUT / f"{slug}-approved-v{n}.mp4")
        st["videoApproved"] = False
    st.pop("usher", None)               # belonged to the previous video
    if brief.get("status") != "approved":
        brief["status"] = "approved"
        write_json(brief_path, brief)
    st.setdefault("history", []).append({"at": time.strftime("%Y-%m-%d %H:%M"), "text": "Render started"})
    save_state(slug, st)
    fake = os.environ.get("CLIENT_STUDIO_FAKE_RENDER")      # tests only: no voice / Remotion
    cmd = [sys.executable, fake or str(ENGINE / "scripts" / "make_video.py"), slug]
    made_before = video.stat().st_mtime_ns if video.exists() else None

    def done(ok):
        if video.exists() and video.stat().st_mtime_ns != made_before:     # a new video, with the pictures as they are now
            with STATE_LOCK:
                cur = get_state(slug)
                if cur.pop("videoStale", None):
                    save_state(slug, cur)
        if not ok:
            log_event(slug, "Render failed, stopped or QC found problems: check the video and its QC report")
            return
        if not auto:
            log_event(slug, "Render finished")
            return
        if get_state(slug).get("designScenes"):         # good enough to look at, not to post without a person
            auto_set(slug, "held", note="Video made, but not approved automatically: " + missing_pictures(get_state(slug)))
            return
        if rule_on("usher"):                # an independent look at the finished video, then the approval
            auto_set(slug, "review")
            threading.Thread(target=usher_then_approve, args=(slug,), daemon=True).start()
        else:
            approve_automatically(slug)
    return start_job(slug, "render", "Making the video automatically" if auto else "Render video", cmd, str(ENGINE),
                     on_done=done)


def approve_automatically(slug, why="render and all QC checks passed"):
    with STATE_LOCK:
        st = get_state(slug)
        st["videoApproved"] = True
        st["auto"] = {"step": "done", "error": None}
        st.setdefault("history", []).append({"at": time.strftime("%Y-%m-%d %H:%M"), "text": f"Video approved automatically ({why})"})
        save_state(slug, st)


# ---------------------------------------------------- independent check ("usher", usher.py) ----
def usher_record(slug, data, note):
    with STATE_LOCK:
        st = get_state(slug)
        st["usher"] = {"at": time.strftime("%Y-%m-%d %H:%M"), **data}
        st.setdefault("history", []).append({"at": time.strftime("%Y-%m-%d %H:%M"), "text": note})
        save_state(slug, st)


def usher_skip(slug, reason):
    usher_record(slug, {"skipped": reason[:200]}, f"Independent check skipped: {reason[:200]}")
    return True                              # a skipped check never blocks


def usher_frames(slug, folder, log):
    """[{file, time, scene, now, first}] with the pictures saved in folder; [] when they could not be made."""
    folder = Path(folder)
    if agents.TESTING and os.environ.get("CLIENT_STUDIO_FAKE_FRAMES"):     # tests only: no ffmpeg
        from PIL import Image
        folder.mkdir(parents=True, exist_ok=True)
        out = []
        for i in range(3):
            Image.new("RGB", (270, 480), (30 + 60 * i, 40, 60)).save(folder / f"f{i}.jpg")
            out.append({"file": f"f{i}.jpg", "time": round(0.3 + 4 * i, 1), "scene": i, "now": "words of that moment", "first": i == 0})
        return out
    r = subprocess.run([sys.executable, str(ENGINE / "scripts" / "make_video.py"), slug, "--usher-frames", str(folder)],
                       cwd=str(ENGINE), env=ENV, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        log("[usher] frames failed: " + (r.stdout or r.stderr or "")[-200:].strip())
        return []
    return read_json(folder / "frames.json", []) or []


def run_usher(slug, on_done=None):
    """Job: five questions about the finished video, answered by a fresh read-only Antigravity run. Never blocks:
    whatever goes wrong is stored as "skipped". on_done(ok) gets False when the person pressed Stop."""
    if not (OUT / f"{slug}.mp4").exists():
        return False, "There is no video yet."
    brief = read_json(BRIEFS / f"{slug}.json", {}) or {}

    def work(log):
        job = Path(tempfile.mkdtemp(prefix="cs-agent-")).resolve()
        try:
            try:
                key = agent_key(pictures.AGENT)
            except ValueError as e:
                return usher_skip(slug, str(e))
            frames = usher_frames(slug, job / "frames", log)
            if not frames:
                return usher_skip(slug, "the video frames could not be made")
            (job / "facts.md").write_text(usher.facts_md(brief.get("facts")), encoding="utf-8")
            write_json(job / "script.json", usher.script_json(brief))
            viewer = get_settings()["voice"]["audience"] or "an English-speaking salesperson who is thinking about working abroad"
            parser = agents.Parser(pictures.AGENT)
            cmd = agents.picture_command(job, usher.prompt(frames, brief.get("facts"), None, viewer), usher.SCHEMA,
                                         get_settings()["agentModels"].get(pictures.AGENT, ""), key)
            if cmd is None:
                return usher_skip(slug, "Antigravity is not installed")
            if JOB.get("stopped"):
                return False
            run_process({"cmd": cmd, "cwd": str(job), "env": agents.agent_env(pictures.AGENT, {**ENV, "CLIENT_STUDIO_HOME": str(job)}, key),
                         "parser": parser, "secret": key}, log)
            if JOB.get("stopped"):
                return False
            try:
                result = usher.clean(parser.structured)
            except ValueError as e:
                return usher_skip(slug, "no usable answer: " + str(e))
            result["held"] = usher.held(result)
            usher_record(slug, result, usher.summary(result) + ("; a claim is not in the facts table" if result["held"] else ""))
            return True
        finally:
            shutil.rmtree(job, ignore_errors=True)
    return start_job(slug, "review", "Independent check of the video", None, None, work=work, on_done=on_done)


def usher_decide(slug):
    """After the check: hold the video when a claim is not in the facts table, else approve it (only a run that is
    waiting for this: a video a person approved, or anything else, stays as it is)."""
    st = get_state(slug)
    if st.get("videoApproved") or (st.get("auto") or {}).get("step") not in ("review", "held") or st.get("videoStale"):
        return
    if st.get("designScenes"):
        return auto_set(slug, "held", note="Video made, but not approved automatically: " + missing_pictures(st))
    u = st.get("usher") or {}
    if u.get("held"):
        bad = next((a["evidence"] for a in u["answers"] if a["q"] == 4 and not a["pass"]), "")
        return auto_set(slug, "held", note="Video made, but not approved automatically: the independent check found a claim that is not "
                        "in the facts table" + (f" ({bad})" if bad else ""))
    approve_automatically(slug, "render and all QC checks passed; independent check " + (
        "skipped" if u.get("skipped") or not u else f"{sum(a['pass'] for a in u['answers'])} of 5"))


def usher_then_approve(slug):
    try:
        stopped, ok, msg = [], False, "another job took too long"
        for _ in range(20):                  # another job may take the free moment first
            if not wait_free():
                break
            ok, msg = run_usher(slug, on_done=lambda ok: stopped.append(bool(JOB.get("stopped"))))
            if ok or not busy():
                break
        if not ok:
            usher_skip(slug, msg)
        else:
            wait_free()
        if any(stopped):
            return auto_set(slug, "stopped", "stopped from the dashboard during the independent check")
        usher_decide(slug)
    except Exception as e:  # noqa: BLE001
        try:
            usher_skip(slug, str(e)[:150])
            usher_decide(slug)
        except Exception:  # noqa: BLE001
            auto_set(slug, "stopped", str(e)[:300])


def missing_pictures(st):
    n = len(st.get("designScenes") or {})
    return f"{n} scene{' has' if n == 1 else 's have'} no picture of {'its' if n == 1 else 'their'} own" + (
        f" ({st['pictureProblem']})" if st.get("pictureProblem") else "")


# ------------------------------------------------------------ automatic run ----
# Everything after the AI writes a script runs by itself: rule check -> script approved -> pictures (scenes without a
# photo get a free photo or an AI picture, website scenes are captured) -> voice, render, QC -> video approved.
# Any failed check stops the run and leaves the Short for a person (st["auto"]["error"] says why). Posting stays manual.
def wait_free(limit=3600):
    t0 = time.time()
    while busy():
        if time.time() - t0 > limit:
            return False
        time.sleep(0.5)
    return True


def auto_set(slug, step, error=None, note=None):
    with STATE_LOCK:
        st = get_state(slug)
        st["auto"] = {"step": step, "error": error}
        if note or error:
            st.setdefault("history", []).append({"at": time.strftime("%Y-%m-%d %H:%M"),
                                                 "text": note or f"Automatic run stopped: {error}"})
        save_state(slug, st)


def brief_problems(slug):
    check = subprocess.run([sys.executable, str(ENGINE / "scripts" / "make_video.py"), slug, "--check"],
                           cwd=str(ENGINE), env=ENV, capture_output=True, text=True, encoding="utf-8")
    return [l.strip() for l in check.stdout.splitlines() if "PROBLEM" in l and "photo" not in l.lower()
            and "capture not found" not in l]


def wanted_pictures(slug, names):
    """{file: {"search", "text"}} for pictures.py: the agent's search phrase and what the voice says in that scene."""
    brief, search = read_json(BRIEFS / f"{slug}.json", {}) or {}, get_state(slug).get("photoSearch") or {}
    out = {}
    for sc in brief.get("scenes", []):
        for name in bg_photos(sc):
            if name not in names or name in out or not re.fullmatch(r"bg-\d+\.jpg", str(name)):
                continue
            text = re.sub(r"\s+", " ", str(sc.get("voiceover") or ""))[:300]
            if sc.get("type") == "versus":      # each half shows its own side
                side = sc.get("b" if name == (sc.get("bg") or {}).get("photoB") else "a")
                text = f"{text} (this picture stands only for: {str(side.get('label'))[:40] if isinstance(side, dict) else ''})"
            out[name] = {"search": re.sub(r"\s+", " ", str(search.get(name) or ""))[:200] or text[:100], "text": text}
    return out


def find_pictures(slug, names, again=False, on_done=None, settle=True):
    """Job: free photos from the internet, else pictures made by Antigravity, for these files. again = not the same photo.
    settle = take the closest free photo when no picture could be made. state.pictureProblem says why one is missing."""
    scenes = wanted_pictures(slug, names)
    if not scenes:
        return False, "No scene uses this picture."
    now = get_state(slug)
    tried = {n: list(v) for n, v in (now.get("pictureTried") or {}).items()} if again else {}
    tried["in use"] = [v["url"] for n, v in (now.get("pictures") or {}).items() if v.get("url") and (IMAGES / slug / n).exists()]

    def work(log):
        try:
            key = agent_key(pictures.AGENT)
        except ValueError as e:
            log(f"[error] {e}")
            return False
        job = Path(tempfile.mkdtemp(prefix="cs-agent-")).resolve()
        def run(text):
            parser = agents.Parser(pictures.AGENT)
            cmd = agents.picture_command(job, text, pictures.SCHEMA, get_settings()["agentModels"].get(pictures.AGENT, ""), key)
            if cmd is None:
                log("[pictures] Antigravity is not installed: no pictures can be chosen or made")
                return None
            if JOB.get("stopped"):
                return None
            run_process({"cmd": cmd, "cwd": str(job), "env": agents.agent_env(pictures.AGENT, {**ENV, "CLIENT_STUDIO_HOME": str(job)}, key),
                         "parser": parser, "secret": key}, log)
            return None if JOB.get("stopped") else parser.structured
        def save(name, data, info):
            kb = save_photo(slug, name, data, "made by AI" if info["from"] == "ai" else
                            ("closest free photo, " if info.get("closest") else "free photo, ") + info["source"], info)
            log(f"[saved] {name} ({'free photo: ' + info['title'] if info['from'] == 'photo' else 'made by AI'}, {kb} KB)")
        try:
            offline = agents.TESTING and os.environ.get("CLIENT_STUDIO_OFFLINE") == "1"
            why = {}
            done = pictures.find(scenes, job, run, save, log, tried, offline, settle, why)
            missing = [n for n in scenes if n not in done]
            with STATE_LOCK:
                st = get_state(slug)
                st.pop("pictureProblem", None)
                if missing and not again:
                    reasons = list(dict.fromkeys(why[n] for n in missing))
                    st["pictureProblem"] = next((r for r in reasons if r.startswith(pictures.QUOTA_NOTE)), reasons[0])
                save_state(slug, st)
            return not missing
        finally:
            shutil.rmtree(job, ignore_errors=True)
    return start_job(slug, "pictures", "Finding background pictures", None, None, work=work, on_done=on_done)


PICTURE_PAUSE = 45         # seconds before the second try


def auto_pictures(slug):
    """Capture website scenes and find or make the photos; a scene still without its picture gets the moving design
    background. False = the person pressed Stop."""
    brief = read_json(BRIEFS / f"{slug}.json")
    for n_try in range(2):              # what is still missing after the first time gets one more try
        missing = [n for n in photo_names(brief) if not (IMAGES / slug / n).exists()]
        if not missing:
            break
        if n_try and str(get_state(slug).get("pictureProblem")).startswith(pictures.QUOTA_NOTE):
            break                       # that takes hours, not seconds
        if n_try and not agents.TESTING:
            time.sleep(PICTURE_PAUSE)   # "no capacity" errors of the picture maker pass quickly
        stopped, ok, msg = [], False, "another job took too long"
        for _ in range(20):             # another job may take the free moment first: wait for the next one
            if not wait_free():
                break
            ok, msg = find_pictures(slug, missing, on_done=lambda ok: stopped.append(bool(JOB.get("stopped"))), settle=n_try > 0)
            if ok or not busy():
                break
        if ok:
            wait_free()
            if any(stopped):
                return False
        else:
            log_event(slug, f"Pictures were not searched: {msg}")
            with STATE_LOCK:
                st = get_state(slug)
                st["pictureProblem"] = "the pictures were not searched: " + msg.rstrip(".")
                save_state(slug, st)
            break
    for pg in page_scenes(brief):
        if not (IMAGES / slug / pg["file"]).exists():
            try:
                capture_page(slug, pg["file"])
            except ValueError as e:
                log_event(slug, f"Website capture {pg['file']} skipped ({e}); a design background is used instead")
    design_fallback(slug)


def design_fallback(slug):
    """Scenes whose picture is still missing get the moving design background. state.designScenes remembers which
    picture they wanted, so "Find pictures" can try again later."""
    with STATE_LOCK:
        brief, st = read_json(BRIEFS / f"{slug}.json"), get_state(slug)
        changed, wanted = 0, st.get("designScenes") or {}
        have = [n for n in photo_names(brief) if (IMAGES / slug / n).exists()]
        for i, sc in enumerate(brief.get("scenes", [])):
            bg = sc.get("bg") or {}
            gone = [n for n in (*bg_photos(sc), bg.get("page")) if n and not (IMAGES / slug / str(n)).exists()]
            if gone:
                if bg_photos(sc):
                    wanted[str(i)] = bg
                if sc.get("type") == "versus":       # only the half without a picture becomes plain
                    sc["bg"] = ({"color": "navy"} if bg.get("photo") in gone or not bg.get("photo") else {"photo": bg["photo"]}) | (
                        {"photoB": bg["photoB"]} if bg.get("photoB") and bg["photoB"] not in gone else {})
                    changed += 1
                    continue
                # the hook is never a plain card while the Short has any photo: it borrows the last one
                sc["bg"] = {"photo": have[-1], "zoom": [1.22, 1.12]} if i == 0 and have else {"color": "navy"}
                changed += 1
        if not changed:
            return
        write_json(BRIEFS / f"{slug}.json", brief)
        st["designScenes"] = wanted
        save_state(slug, st)
    log_event(slug, f"{changed} scene(s) without a photo use the moving design background (the hook: another photo of this Short)")


def restore_wanted(slug):
    """Undo design_fallback for the scenes that wanted a photo."""
    with STATE_LOCK:
        brief, st = read_json(BRIEFS / f"{slug}.json"), get_state(slug)
        wanted = st.pop("designScenes", None) or {}
        for i, sc in enumerate(brief.get("scenes", [])):
            if str(i) in wanted:
                sc["bg"] = wanted[str(i)]
        if wanted:
            write_json(BRIEFS / f"{slug}.json", brief)
            save_state(slug, st)


VARIETY_FIXES = 2         # times the agent may correct a script that looks like the last Shorts


def variety_problems(slug):
    rules = get_state(slug).get("variety")
    return formats.problems(read_json(BRIEFS / f"{slug}.json", {}), rules) if rules else []


def fix_variety(slug, problems):
    """Let the agent correct its own draft. False = no tries left (or it could not start): the run stops with the reason."""
    with STATE_LOCK:
        st = get_state(slug)
        done = st["variety"].get("fixes", 0)
        if done >= VARIETY_FIXES:
            return False
        st["variety"]["fixes"] = done + 1
        save_state(slug, st)
    auto_set(slug, "fixing", note="Script sent back by the variety check: " + "; ".join(problems)[:400])
    req = st.get("request") or {}
    feedback = ("The dashboard's check refused this script. Fix every point and keep what is good:\n- " + "\n- ".join(problems)
                + "\n\n" + formats.prompt(st["variety"])
                + f"\nThe original request: {req.get('topic', '')}. Notes: {req.get('notes') or '(none)'}")
    ok, msg = brief_job(slug, "revise", "{agent} is correcting the script", lambda: revise_prompt(slug, feedback),
                        req.get("url", ""))
    if not ok:
        log_event(slug, f"The correction did not start: {msg}")
    return ok


def run_auto_short(slug):
    try:
        if not wait_free():
            return auto_set(slug, "stopped", "another job took too long")
        auto_set(slug, "checking")
        problems = brief_problems(slug)
        same = variety_problems(slug)
        if same and fix_variety(slug, same + [p.split("PROBLEM:", 1)[-1].strip() for p in problems]):
            return None             # the corrected script starts this run again
        problems = same + problems
        if problems:
            return auto_set(slug, "stopped", "the script has problems: " + "; ".join(problems)[:600])
        if fix_voice("short", slug):
            return None             # continues when the lines are rewritten
        with STATE_LOCK:
            st = get_state(slug)
            st["scriptApproved"] = True
            st.pop("voiceChecked", None)
            st.pop("variety", None)         # passed once: later revisions by a person are free
            save_state(slug, st)
        auto_set(slug, "pictures", note="Script approved automatically (all rule checks passed)")
        if auto_pictures(slug) is False:
            return auto_set(slug, "stopped", "stopped from the dashboard while looking for pictures")
        if not wait_free():
            return auto_set(slug, "stopped", "another job took too long")
        auto_set(slug, "render")
        ok, msg = render(slug, auto=True)
        if not ok:
            auto_set(slug, "stopped", msg)
    except Exception as e:  # noqa: BLE001
        auto_set(slug, "stopped", str(e)[:300])


# --- voice check (wording.py): lines with a word to avoid go back to the agent once, then the run goes on
VOICE_REL, VOICE_FIX = "data/voice-fix.json", DATA / "_voice-fix.json"


def check_voice_fix(obj):
    need(isinstance(obj, dict) and isinstance(obj.get("lines"), list), 'needs "lines"')
    return {"lines": [{"id": x["id"], "text": " ".join(str(x.get("text") or "").split())} for x in obj["lines"]
                      if isinstance(x, dict) and isinstance(x.get("id"), int)][:200]}


def fix_voice(kind, slug):
    """Start the rewrite of lines that use a word to avoid. False = nothing to do (or it was already done once)."""
    short = kind == "short"
    path = BRIEFS / f"{slug}.json" if short else post_content_path(slug)
    avoid = get_settings()["voice"]["avoid"]
    lines = wording.find(kind, read_json(path, {}) or {}, avoid)
    if not lines:
        return False
    if short:
        with STATE_LOCK:
            st = get_state(slug)
            if st.get("voiceChecked"):
                return False
            st["voiceChecked"] = True
            save_state(slug, st)
        auto_set(slug, "wording")
    say = log_event if short else post_log
    words = ", ".join(dict.fromkeys(w for x in lines for w in x["words"]))

    def done(ok):
        stopped = JOB.get("stopped")
        try:
            if ok:
                use_voice_fix(kind, slug, path, lines, avoid, say)
            elif not stopped:
                say(slug, f"Voice check: the lines with “{words}” could not be rewritten and stay as they were")
        finally:
            VOICE_FIX.unlink(missing_ok=True)
            if short and stopped:
                auto_set(slug, "stopped", "stopped from the dashboard while improving the wording")
            elif short:
                auto_short(slug)
            elif stopped:
                post_log(slug, "Voice check stopped from the dashboard: not approved automatically")
            else:
                auto_approve_post(slug)

    for _ in range(10):                # another job may take the free moment first
        if not wait_free():
            break
        ok, msg = start_agent(slug, "voice", "{agent} is improving the wording",
                              lambda: wording.fix_prompt(lines, VOICE_REL) + "\n" + files_note([VOICE_REL]),
                              outputs=[(VOICE_REL, check_voice_fix, VOICE_FIX, True)], on_done=done)
        if ok:
            return True
    say(slug, "Voice check skipped: another job was running")
    return False


def use_voice_fix(kind, slug, path, lines, avoid, say):
    """Put the good new lines in place. All are taken back if the script or post would break a rule it kept before."""
    new = {x["id"]: x["text"] for x in (read_json(VOICE_FIX, {}) or {}).get("lines", [])}
    swap = {}
    for x in lines:
        text = new.get(x["id"], "")
        why = wording.refuse(x, text, avoid) or "; ".join(text_rules("it", text)[0])
        if why:
            JOB["log"].append(f"[voice] line {x['id']} stays as it was: {why}")
        else:
            swap[x["text"]] = text
    if swap:
        before = read_json(path, {})
        bad = lambda: brief_problems(slug) if kind == "short" else check_post(post_meta(slug)["type"], read_json(path, {}))[0]
        had = bad()
        write_json(path, wording.change_lines(kind, before, lambda line: swap.get(line, line)))
        if set(bad()) - set(had):
            write_json(path, before)
            swap = {}
            JOB["log"].append("[voice] the new lines break a rule: the old ones are back")
    if swap:
        say(slug, f"Voice check: {len(swap)} of {len(lines)} line(s) rewritten: "
            + "; ".join(f"“{a.strip()[:120]}” → “{b.strip()[:120]}”" for a, b in swap.items())[:900])
    else:
        say(slug, "Voice check: no better wording found, the lines stay as they were")


def auto_post(slug):
    """After a post is written: voice check, then automatic approval."""
    content = read_json(post_content_path(slug), None)
    if content and wording.find("post", content, get_settings()["voice"]["avoid"]):
        threading.Thread(target=lambda: fix_voice("post", slug) or auto_approve_post(slug), daemon=True).start()
    else:
        auto_approve_post(slug)


def auto_short(slug):
    threading.Thread(target=run_auto_short, args=(slug,), daemon=True).start()


def auto_approve_post(slug):
    meta = post_meta(slug)
    content = read_json(post_content_path(slug), None)
    if not meta or content is None:
        return
    problems, _, _ = check_post(meta["type"], content)
    if problems:
        post_log(slug, "Not approved automatically: " + "; ".join(problems)[:500])
    else:
        post_set_status(slug, "approved", "Post approved automatically (all client-rule checks passed)")
        if meta["type"] == "carousel":
            threading.Thread(target=auto_carousel, args=(slug,), daemon=True).start()


# ---------------------------------------------------------------- draft ----
def start_draft(slug, topic, link, notes, compare=None):
    domains = []
    if link:
        u = urllib.parse.urlparse(link)
        if not u.hostname or u.scheme not in ("http", "https"):
            return False, "Invalid source link."
        domains.append(u.hostname)
    if busy():
        return False, f"Another job is already running: {JOB['label']} ({JOB['slug']})."
    save_state(slug, {"scriptApproved": False, "videoApproved": False, "photoSearch": {},
                      "request": {"topic": topic, "url": link, "notes": notes},
                      "variety": formats.rules_for(previous_briefs(slug)),
                      "history": [{"at": time.strftime("%Y-%m-%d %H:%M"), "text": "Draft requested: " + topic}]})
    return brief_job(slug, "draft", "{agent} is writing the script", lambda: draft_prompt(slug, topic, link, notes), link,
                     compare=compare)


# --------------------------------------------------------- content plan ----
PLAN_PATH, SUGG_PATH = DATA / "_plan.json", DATA / "_suggestions.json"
PLAN_LOCK = threading.Lock()
PLAN_ID_RE = re.compile(r"^p[0-9a-z]{6,20}$")
REPLY_ID_RE = re.compile(r"^r[0-9]{10,16}$")
SUGGEST_SLUG = "content-plan"
TYPES = {"short": "Short", "x": "X post", "text": "Text post"}
PLATFORMS = ["youtube", "tiktok", "instagram", "facebook", "x", "linkedin"]
PLATFORM_NAMES = {"youtube": "YouTube Shorts", "tiktok": "TikTok", "instagram": "Instagram", "facebook": "Facebook",
                  "x": "X", "linkedin": "LinkedIn"}
PLAN_STATUS = ["idea", "progress", "ready", "posted"]
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def plan_load():
    return (read_json(PLAN_PATH, {}) or {}).get("items", [])


def plan_save(items):
    write_json(PLAN_PATH, {"items": items})


def plan_clean(b, base=None):
    it = dict(base or {})
    if "topic" in b or base is None:
        topic = str(b.get("topic") or "").strip()
        if not topic:
            raise ValueError("Please enter a topic.")
        it["topic"] = topic[:200]
    if "type" in b or base is None:
        t = b.get("type") or "short"
        if t not in TYPES:
            raise ValueError("Unknown content type.")
        it["type"] = t
    if "platforms" in b or base is None:
        p = b.get("platforms") or []
        it["platforms"] = [x for x in PLATFORMS if x in p]
    if "date" in b or base is None:
        d = str(b.get("date") or "").strip()
        if d and not DATE_RE.match(d):
            raise ValueError("Date must look like 2026-12-15.")
        it["date"] = d
    if "url" in b or base is None:
        u = str(b.get("url") or "").strip()
        if u and urllib.parse.urlparse(u).scheme not in ("http", "https"):
            raise ValueError("Invalid source link.")
        it["url"] = u[:500]
    if "notes" in b or base is None:
        it["notes"] = str(b.get("notes") or "").strip()[:1000]
    if "status" in b or base is None:
        s = b.get("status") or "idea"
        if s not in PLAN_STATUS:
            raise ValueError("Unknown status.")
        it["status"] = s
    return it


def plan_add(b):
    it = plan_clean(b)
    it["id"] = "p" + format(int(time.time() * 1000), "x")
    it["created"] = time.strftime("%Y-%m-%d %H:%M")
    with PLAN_LOCK:
        items = plan_load()
        while any(x["id"] == it["id"] for x in items):
            it["id"] += "a"
        items.append(it)
        plan_save(items)
    return it


def plan_update(pid, b):
    with PLAN_LOCK:
        items = plan_load()
        i = next((i for i, x in enumerate(items) if x["id"] == pid), None)
        if i is None:
            raise KeyError(pid)
        items[i] = plan_clean(b, items[i])
        plan_save(items)
        return items[i]


def plan_delete(pid):
    with PLAN_LOCK:
        items = plan_load()
        if not any(x["id"] == pid for x in items):
            raise KeyError(pid)
        plan_save([x for x in items if x["id"] != pid])


def plan_view():
    """Plan items plus the live stage of the linked Short or post."""
    out = []
    for it in plan_load():
        it = dict(it)
        slug = it.get("slug")
        if slug and it.get("type") == "short" and (BRIEFS / f"{slug}.json").exists():
            s = summary(slug)
            it["link"] = {"route": f"shorts/{slug}", "stage": s["stage"], "stageLabel": s["stageLabel"]}
        elif slug and it.get("type") in ("x", "text") and post_meta_path(slug).exists():
            s = post_summary(slug)
            it["link"] = {"route": f"posts/{slug}", "stage": s["stage"], "stageLabel": s["stageLabel"]}
        out.append(it)
    return sorted(out, key=lambda x: (x.get("date") or "9999", x.get("created", "")))


def plan_start(pid):
    items = plan_load()
    it = next((x for x in items if x["id"] == pid), None)
    if it is None:
        raise KeyError(pid)
    kind = it["type"]
    if kind not in ("short", "x", "text"):
        return False, None, f"{TYPES[kind]} is not built yet."
    route = "shorts" if kind == "short" else "posts"
    exists = (lambda sl: (BRIEFS / f"{sl}.json").exists()) if kind == "short" else (lambda sl: post_meta_path(sl).exists())
    if it.get("slug") and exists(it["slug"]):
        return True, f"{route}/{it['slug']}", None
    slug = free_slug(it["topic"])
    if kind == "short":
        ok, msg = start_draft(slug, it["topic"], it.get("url", ""), it.get("notes", ""))
    else:
        ok, msg = start_post_draft(slug, kind, it["topic"], it.get("url", ""), it.get("notes", ""), pid)
    if ok:
        with PLAN_LOCK:
            items = plan_load()
            for x in items:
                if x["id"] == pid:
                    x["slug"], x["status"] = slug, "progress" if x.get("status") == "idea" else x.get("status")
            plan_save(items)
    return ok, f"{route}/{slug}" if ok else None, msg


# ---------------------------------------------------- make this week (batch.py) ----
# The topics of one week in the plan go through the automatic run one after another. One thread, one item at a time (one JOB).
# A failed or held item never stops the batch. Nothing is posted. A restart marks a running batch "interrupted"; it is never resumed by itself.
BATCH_PATH = DATA / "_batch.json"
BATCH = {"stop": False, "thread": None}
BATCH_LOCK = threading.RLock()
BATCH_GAP = 150                                    # seconds with no job running before an item counts as stalled (the picture pause is 45 s)
BATCH_SETTLE = 2 if agents.TESTING else 8          # seconds a post must be quiet before it counts as finished


def batch_load():
    return read_json(BATCH_PATH, None)


def batch_made(it):
    slug = it.get("slug")
    if not slug:
        return False
    return (BRIEFS / f"{slug}.json").exists() if it.get("type") == "short" else post_meta_path(slug).exists()


def batch_running():
    t = BATCH["thread"]
    return bool(t and t.is_alive())


def batch_save(rec):
    with BATCH_LOCK:
        write_json(BATCH_PATH, rec)


def batch_wait_short(slug):
    """Wait until the automatic run of this Short is over. Returns (state, note): done | held | failed | stopped."""
    idle = None
    while True:
        time.sleep(0.3 if agents.TESTING else 1)
        if BATCH["stop"]:
            return "stopped", "stopped from the dashboard"
        st = get_state(slug)
        a, step = st.get("auto") or {}, (st.get("auto") or {}).get("step")
        if a.get("error") or step == "stopped":
            return "failed", (a.get("error") or "stopped")[:200]
        if step == "done":
            return "done", ""
        if step == "held":
            return "held", ("a claim is not in the facts table" if (st.get("usher") or {}).get("held") else missing_pictures(st))[:200]
        last = LAST.get(slug) or {}
        if not busy() and last.get("ok") is False and not last.get("running"):
            if last.get("kind") in ("draft", "revise") and not step:
                return "failed", "the script was not written"
            if last.get("kind") == "render":
                return "failed", "the video did not pass the quality check"
        if busy():
            idle = None
            continue
        idle = idle or time.time()
        if time.time() - idle > BATCH_GAP:
            return "failed", "stalled: nothing was running"


def batch_wait_post(slug):
    quiet = None
    while True:
        time.sleep(0.3 if agents.TESTING else 1)
        if BATCH["stop"]:
            return "stopped", "stopped from the dashboard"
        if busy():
            quiet = None
            continue
        quiet = quiet or time.time()
        if time.time() - quiet < BATCH_SETTLE:
            continue
        if (post_meta(slug) or {}).get("status") == "approved":
            return "done", ""
        if read_json(post_content_path(slug), None) is not None:
            return "held", "not approved automatically: open it to see why"
        return "failed", "the post was not written"


def run_batch(rec):
    try:
        for e in rec["items"]:
            if BATCH["stop"]:
                break
            if e["state"] != "waiting":
                continue
            e["state"] = "working"
            batch_save(rec)
            ok, route, msg = False, None, "another job took too long"
            for _ in range(30):                    # another job may take the free moment first
                if not wait_free() or BATCH["stop"]:
                    break
                try:
                    ok, route, msg = plan_start(e["pid"])
                except KeyError:
                    ok, route, msg = False, None, "the topic was removed from the plan"
                    break
                if ok or not busy():
                    break
            if BATCH["stop"] and not ok:
                e["state"] = "waiting"
                break
            if not ok:
                e["state"], e["note"] = "failed", str(msg)[:200]
                batch_save(rec)
                continue
            e["slug"] = route.split("/")[-1]
            batch_save(rec)
            e["state"], e["note"] = (batch_wait_short if e["type"] == "short" else batch_wait_post)(e["slug"])
            if e["state"] == "stopped":
                e["state"] = "failed"
            if e["type"] == "short" and str(get_state(e["slug"]).get("pictureProblem") or "").startswith(pictures.QUOTA_NOTE):
                rec["quotaOut"] = True
                e["note"] = (e["note"] + "; " if e["note"] else "") + "picture quota used up, free photos used"
            batch_save(rec)
        rec["status"] = "stopped" if BATCH["stop"] else "done"
    except Exception as ex:  # noqa: BLE001
        rec["status"], rec["error"] = "stopped", str(ex)[:300]
    finally:
        for e in rec["items"]:
            if e["state"] == "working":
                e["state"], e["note"] = "failed", e["note"] or "interrupted"
        rec["finishedAt"] = time.strftime("%Y-%m-%d %H:%M")
        rec["summary"] = makeweek.summary(rec)
        batch_save(rec)
        try:        # one desktop note when the week is made (Windows; nothing is posted by it)
            NOTIFIER.send("Client Studio · Week made" if rec["status"] == "done" else "Client Studio · Batch stopped",
                          rec["summary"], icon="info", dedup_key=f"batch:{rec['id']}")
        except Exception:  # noqa: BLE001
            pass


def batch_launch(rec):
    BATCH["stop"] = False
    batch_save(rec)
    BATCH["thread"] = threading.Thread(target=run_batch, args=(rec,), daemon=True)
    BATCH["thread"].start()


def batch_view():
    rec = batch_load()
    if rec:
        for e in rec["items"]:
            if e["state"] == "working" and e.get("slug") and e["type"] == "short":
                e["auto"] = (get_state(e["slug"]).get("auto") or {}).get("step")
    return {"batch": rec, "running": batch_running(), "weeks": makeweek.weeks(plan_load(), batch_made, time.strftime("%Y-%m-%d"))}


def batch_start(week):
    """(ok, message). Builds the list from the plan and starts the thread."""
    try:
        week = makeweek.monday(str(week))
    except ValueError:
        return False, "Choose a week."
    with BATCH_LOCK:
        if batch_running() or busy():
            return False, "Another job is already running." if not batch_running() else "A batch is already running."
        items = makeweek.select(plan_load(), week, batch_made)
        if not makeweek.todo(items):
            return False, "Nothing is open to make in that week."
        batch_launch(makeweek.new_record(week, items))
    return True, "started"


def batch_continue():
    with BATCH_LOCK:
        rec = batch_load()
        if batch_running() or busy():
            return False, "Another job is already running."
        if not rec or rec.get("status") not in ("stopped", "interrupted") or not makeweek.todo(rec["items"]):
            return False, "There is nothing to continue."
        rec.update({"status": "running", "finishedAt": None, "summary": None})
        rec.pop("error", None)
        batch_launch(rec)
    return True, "started"


def batch_boot():
    """A batch that was running when Client Studio stopped is not resumed by itself."""
    rec = batch_load()
    if rec and rec.get("status") == "running":
        rec["status"] = "interrupted"
        for e in rec["items"]:
            if e["state"] == "working":
                e["state"], e["note"] = "failed", "interrupted when Client Studio stopped"
        rec["finishedAt"] = time.strftime("%Y-%m-%d %H:%M")
        rec["summary"] = makeweek.summary(rec)
        batch_save(rec)


def free_slug(text):
    base = make_slug(text) or "item"
    slug, n = base, 2
    while (BRIEFS / f"{slug}.json").exists() or state_path(slug).exists() or post_meta_path(slug).exists():
        slug, n = f"{base}-{n}", n + 1
    return slug


def suggest_prompt(n, notes, week=None):
    days = week_days(week) if week else []
    week_rule = f"""
   Week plan: exactly one topic per day, {len(days)} topics, dated {", ".join(days)} ("date" field).
   About 4 "short", 2 "x" and 1 "text"; spread the types over the week (not two of the same type in a row when you can avoid it).
   Vary the angle from day to day (package, roles, first week, checks before you go, life in Hoi An...).""" if week else ""
    existing = "\n".join(f"- {x['topic']}" for x in plan_load()) or "(none yet)"
    videos = "\n".join(f"- {summary(s)['title']}" for s in list_slugs()) or "(none yet)"
    return f"""You are working for the Client Studio dashboard (non-interactive). Do NOT write a video brief and do NOT make a video.
Task: {f"plan one week of content, {days[0]} to {days[-1]}" if week else f"suggest {n} content topics"} for this client: {client_about()}
The content is faceless and posted to {", ".join(PLATFORM_NAMES.values())}.

1. Read the pages in sources/ (already downloaded as plain text for you; each file starts with its URL).
   Use only pages of these sites.
2. Every topic must be fully answerable with facts stated on one of those pages.
3. No topic may break one of these rules:
{client_rules()}
4. Mix the types: mostly "short", some "x" (standalone X post) and a few "text" (LinkedIn/Facebook post). No long videos.{week_rule}
5. Skip anything already planned or made:
Planned:
{existing}
Already made:
{videos}
Notes from the person: {notes or "(none)"}

Write data/_suggestions.json as UTF-8 JSON (no BOM), exactly this shape:
{{"at": "<YYYY-MM-DD HH:MM>", "items": [{{"topic": "<short English title>", "type": "short|x|text",{' "date": "<YYYY-MM-DD>",' if week else ""}
  "url": "<the page the facts come from>", "why": "<one English sentence: why this helps candidates>"}}]}}
{files_note(["data/_suggestions.json"])}
End with a 1-line summary in English."""


# ------------------------------------------------------- comment replies ----
# data/_replies.json = {"batches": [{id, platform, post, at, status writing|ready|failed, items: [{id, comment, reply, lead, why, note,
# status draft|done|skipped}]}]}. Problems and warnings of a reply are worked out when it is shown (rules may change). Nothing is posted.
REPLIES_PATH, REPLY_OUT = DATA / "_replies.json", DATA / "_replies-out.json"
REPLIES_SLUG, REPLY_REL = "replies", "data/replies-out.json"
REPLY_STATUS = ("draft", "done", "skipped")


def reply_batches():
    return (read_json(REPLIES_PATH, {}) or {}).get("batches") or []


def reply_check(platform, text):
    """(problems, warnings) of one reply."""
    text = text or ""
    if not text.strip():
        return [], []
    problems, warnings = text_rules("This reply", text)
    if URL_RE.search(text):
        problems.append("This reply has a link. Replies never have links.")
    for said in replies.promises(text):
        problems.append(f"This reply says “{said}”. Never promise a job or an outcome.")
    limit = replies.LIMITS[platform]
    count = x_weight(text) if platform == "x" else len(text)
    if count > limit:
        problems.append(f"This reply is {count}/{limit} characters.")
    if "#" in text and platform != "x":
        warnings.append("This reply has a hashtag.")
    return problems, warnings


def reply_view(batch):
    j = job_info(REPLIES_SLUG)
    status = batch.get("status")
    if status == "writing" and not (j and j.get("running")):
        status = "failed"
    items = []
    for it in batch.get("items", []):
        problems, warnings = reply_check(batch["platform"], it.get("reply", ""))
        items.append({**it, "problems": problems, "warnings": warnings,
                      "count": x_weight(it.get("reply", "")) if batch["platform"] == "x" else len(it.get("reply", "")),
                      "limit": replies.LIMITS[batch["platform"]]})
    return {**batch, "status": status, "items": items, "platformName": replies.PLATFORMS[batch["platform"]]}


def reply_save(fn):
    """fn(batches) changes the list in place; the file is written under the lock."""
    with STATE_LOCK:
        batches = reply_batches()
        res = fn(batches)
        write_json(REPLIES_PATH, {"batches": batches[:replies.MAX_BATCHES]})
        return res


def reply_find(batches, bid):
    for b in batches:
        if b.get("id") == bid:
            return b
    raise KeyError(bid)


def use_reply_answer(bid):
    """The agent is done: put its replies next to the comments (the comments themselves are never taken from the agent)."""
    answer = {x["id"]: x for x in (read_json(REPLY_OUT, {}) or {}).get("replies", [])}

    def fill(batches):
        batch = reply_find(batches, bid)
        for it in batch["items"]:
            a = answer.get(it["id"]) or {}
            text = a.get("reply", "")
            if EARN_BLOCK_RE.search(it["comment"]) or MONEY_RE.search(it["comment"]):    # a pay question is never answered
                text, note = "", replies.PAY_NOTE
            else:
                note = a.get("note", "") or ("" if text else replies.FALLBACK_NOTE)
            it.update({"reply": text, "lead": bool(a.get("lead")), "why": a.get("why", ""), "note": note})
        batch["status"] = "ready"
    reply_save(fill)


def start_replies(platform, post, comments):
    batch = {"id": "r" + str(int(time.time() * 1000)), "platform": platform, "post": post, "at": time.strftime("%Y-%m-%d %H:%M"),
             "status": "writing",
             "items": [{"id": i, "comment": c, "reply": "", "lead": False, "why": "", "note": "", "status": "draft"}
                       for i, c in enumerate(comments, 1)]}

    def done(ok):
        try:
            if ok:
                use_reply_answer(batch["id"])
            else:
                reply_save(lambda bs: reply_find(bs, batch["id"]).update(status="failed"))
        finally:
            REPLY_OUT.unlink(missing_ok=True)

    def add(batches):
        batches.insert(0, batch)
    reply_save(add)
    ok, msg = start_agent(REPLIES_SLUG, "replies", "{agent} is writing replies",
                          lambda: replies.prompt(batch, client_rules(), voice_rules(), REPLY_REL) + "\n" + files_note([REPLY_REL]),
                          outputs=[(REPLY_REL, lambda o: replies.check_answer(o, need), REPLY_OUT, True)],
                          urls=get_settings()["sources"], follow_max=8, on_done=done)
    if not ok:
        reply_save(lambda bs: bs.remove(batch) if batch in bs else None)
        return None, msg
    return batch["id"], None


def reply_edit(bid, item_id, body):
    """A hand edit of one reply and/or its status. Returns the item as it is shown."""
    def change(batches):
        batch = reply_find(batches, bid)
        it = next((x for x in batch["items"] if x["id"] == item_id), None)
        if it is None:
            raise KeyError(item_id)
        if "reply" in body:
            text = str(body["reply"] or "").replace("\r\n", "\n").strip()
            if len(text) > replies.MAX_COMMENT:
                raise ValueError(f"A reply can have at most {replies.MAX_COMMENT} characters.")
            it["reply"] = text
        if "status" in body:
            if body["status"] not in REPLY_STATUS:
                raise ValueError("Unknown status.")
            it["status"] = body["status"]
        return reply_view(batch)["items"][batch["items"].index(it)]
    return reply_save(change)


# ------------------------------------------------------------- settings ----
SETTINGS_PATH = DATA / "_settings.json"
SPEECH_VOICES = [
    {"id": "en-GB-OliverNeural", "label": "Oliver (British, male, default)"},
    {"id": "en-GB-HollieNeural", "label": "Hollie (British, female)"},
]
DEFAULT_SPEECH_VOICE = "en-GB-OliverNeural"
ALLOWED_SPEECH_VOICES = {v["id"] for v in SPEECH_VOICES}
DEFAULT_SETTINGS = {
    "client": {
        "name": "Jeff Goodwin",
        "brand": "Dream Sales Jobs",
        "about": "Jeff Goodwin / Dream Sales Jobs (dreamsalesjobs.com) recruits English-speaking salespeople from Australia, "
                 "New Zealand and the UK for 2 on-site sales roles in Hoi An, Vietnam.",
    },
    "sources": ["https://dreamsalesjobs.com/recruitment-facts", "https://dreamsalesjobs.com/blog/"],
    "blockedWords": [],
    "agent": agents.DEFAULT_AGENT,        # which AI agent CLI writes: antigravity (default) | claude | codex
    "agentModels": {},                    # {agent id: model id} chosen in Settings; missing = that CLI's own default
    "agentAccess": {},                    # {agent id: "key"} = use the saved API key; missing = the signed-in account
    "rules": {"removed": [], "own": []},  # see rules.py
    "voice": wording.DEFAULT,             # see wording.py
    "speechVoice": DEFAULT_SPEECH_VOICE,  # edge-tts speaking voice for newly rendered Shorts
}


def get_settings():
    st = read_json(SETTINGS_PATH, {}) or {}
    out = json.loads(json.dumps(DEFAULT_SETTINGS))
    out["client"].update({k: v for k, v in (st.get("client") or {}).items() if k in out["client"]})
    for key in ("sources", "blockedWords"):
        if isinstance(st.get(key), list):
            out[key] = st[key]
    if st.get("agent") in agents.AGENTS:
        out["agent"] = st["agent"]
    models = st.get("agentModels") if isinstance(st.get("agentModels"), dict) else {}
    if isinstance(st.get("agentModel"), str) and "antigravity" not in models:     # older settings: one Antigravity model
        models = {**models, "antigravity": st["agentModel"]}
    out["agentModels"] = {a: m for a, m in models.items()
                          if a in agents.MODEL_CHOICE and isinstance(m, str) and m and agents.MODEL_RE.fullmatch(m)}
    access, keys = st.get("agentAccess") if isinstance(st.get("agentAccess"), dict) else {}, saved_keys()
    out["agentAccess"] = {a: "key" for a, v in access.items() if v == "key" and a in keys}
    out["rules"] = rules.saved(st)
    out["voice"] = wording.saved(st)
    if st.get("speechVoice") in ALLOWED_SPEECH_VOICES:
        out["speechVoice"] = st["speechVoice"]
    return out


def rule_on(rid):
    return rid not in get_settings()["rules"]["removed"]


def check_source(u):
    """A fact source may be any public web page. (agents.public_url looks the address up again before every download.)"""
    pu = urllib.parse.urlparse(u)
    host = pu.hostname or ""
    try:
        public = ipaddress.ip_address(host).is_global
    except ValueError:
        public = "." in host and not host.endswith((".local", ".localhost", ".internal", ".lan", ".home"))
    if pu.scheme not in ("http", "https") or not public or pu.username or pu.password:
        raise ValueError(f"Not a public web page: {u[:80]}. A source looks like https://example.com/page")
    return u[:300]


def clean_settings(b):
    cur = get_settings()
    c = b.get("client") or {}
    for key, limit in (("name", 80), ("brand", 80), ("about", 800)):
        if key in c:
            val = str(c[key] or "").strip()
            if not val:
                raise ValueError(f"{key.capitalize()} cannot be empty.")
            cur["client"][key] = val[:limit]
    if "sources" in b:
        srcs = []
        for u in b.get("sources") or []:
            u = str(u).strip()
            if not u:
                continue
            u = check_source(u)
            if u not in srcs:
                srcs.append(u)
        if not srcs:
            raise ValueError("Keep at least one fact source.")
        cur["sources"] = srcs[:20]
    if "blockedWords" in b:
        words = []
        for w in b.get("blockedWords") or []:
            w = str(w).strip()
            if w and len(w) <= 40 and w.lower() not in (x.lower() for x in words):
                words.append(w)
        cur["blockedWords"] = words[:50]
    if "rules" in b:
        cur["rules"] = rules.clean(b["rules"])
    if "voice" in b:
        cur["voice"] = wording.clean(b["voice"], cur["voice"])
        for key in ("audience", "beliefs", "examples", "use"):       # the AI must not learn to talk about pay from the voice
            m = EARN_BLOCK_RE.search("\n".join(cur["voice"][key]) if key == "use" else cur["voice"][key])
            if m:
                raise ValueError(f"The writing voice mentions “{m.group(0)}”. Never talk about pay, also not in examples.")
    if "speechVoice" in b:
        if b["speechVoice"] not in ALLOWED_SPEECH_VOICES:
            raise ValueError("Unknown video voice.")
        cur["speechVoice"] = b["speechVoice"]
    if "agent" in b:
        if b["agent"] not in agents.AGENTS:
            raise ValueError("Unknown AI agent.")
        cur["agent"] = b["agent"]
    switched = set()                     # agents that sign in another way from now on
    if isinstance(b.get("agentAccess"), dict):
        for aid, way in b["agentAccess"].items():
            if aid not in agents.AGENTS or way not in ("local", "key"):
                raise ValueError("Unknown AI agent setting.")
            if way == "key" and aid not in saved_keys():
                raise ValueError(f"Save an API key for {agents.AGENTS[aid]['name']} first.")
            if way != cur["agentAccess"].pop(aid, "local"):
                switched.add(aid)
            if way == "key":
                cur["agentAccess"][aid] = "key"
    if isinstance(b.get("agentModels"), dict):
        for aid, m in b["agentModels"].items():
            if aid not in agents.MODEL_CHOICE:
                continue
            m = str(m or "").strip()
            if not m:
                cur["agentModels"].pop(aid, None)
                continue
            known = [x["id"] for x in agents.list_models(aid, key=agent_key(aid, cur))]
            if not agents.MODEL_RE.fullmatch(m) or (known and m not in known and aid not in switched):
                raise ValueError(f"That model is not available for {agents.AGENTS[aid]['name']}.")
            cur["agentModels"][aid] = m
    for aid in switched:
        drop_unknown_model(cur, aid)
    return cur


def engine_voice():
    return get_settings()["speechVoice"]


def blocked_word_hits(text):
    hits = []
    for w in get_settings()["blockedWords"]:
        if re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", text, re.I):
            hits.append(w)
    return hits


def client_about():
    return get_settings()["client"]["about"]


def voice_rules():
    return wording.prompt(get_settings()["voice"])


def client_rules():
    """Every active rule from Settings, as the AI gets it."""
    st = get_settings()
    return rules.lines(st["rules"], st["blockedWords"])


# ---------------------------------------------------------- text posts ----
# data/posts/<slug>.json          dashboard state: title, type, status, request, planId, history
# data/posts/<slug>.content.json  written by the AI agent (and edited in the dashboard): blocks, facts, sources
POSTS = DATA / "posts"
POSTS.mkdir(parents=True, exist_ok=True)
POST_BLOCKS = {
    "x": [("x1", "X post 1"), ("x2", "X post 2"), ("x3", "X post 3"), ("reply", "X first reply (link)")],
    "text": [("linkedin", "LinkedIn post"), ("facebook", "Facebook post")],
    "carousel": [("s1", "Slide 1 · hook")] + [(f"s{n}", f"Slide {n} · step {n - 1}") for n in range(2, 7)]
                + [("s7", "Slide 7 · save and follow"), ("caption", "Instagram caption")],
}
SLIDE_KEYS = [f"s{n}" for n in range(1, 8)]
SLIDE_WORDS, SLIDE_LINE, CAPTION_LIMIT, CAPTION_TAGS = 5, 100, 2200, 5
POST_NAMES = {"x": "X post set", "text": "LinkedIn + Facebook text post", "carousel": "Instagram carousel (7 slides + caption)"}
POST_STAGE = {"writing": "Being written", "choose": "Choose a draft", "draft": "Draft awaiting approval", "approved": "Approved · ready to post",
              "failed": "Draft failed"}
X_LIMIT, LINKEDIN_LIMIT, FACEBOOK_LIMIT = 280, 3000, 5000
URL_RE = re.compile(r"https?://\S+|\b(?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|net|org|io|co|au|uk|nz|vn|gov)(?:/\S*)?", re.I)
# Never talk about pay: any of these words blocks a post / a Short (figure or not). Same list as make_video.py.
EARN_BLOCK_RE = re.compile(r"\bOTE\b|on[- ]target|commission|\bbonus(?:es)?\b|\badvance[sd]?\b|\bincentives?\b|\buncapped\b"
                           r"|\bsalar(?:y|ies)\b|\bearnings?\b|\bincome\b|\b(?:36|42)\s?k\b|(?:USD|US\$|\$)\s?1,?000\b", re.I)
EARN_WARN_RE = re.compile(r"\bsalar(?:y|ies)\b|\bearn(?:s|ing|ings)?\b|\bincome\b|\bper (?:month|year)\b.*\b(?:USD|AUD|GBP|NZD|\$)", re.I)
MONEY_RE = re.compile(r"(?:\$|USD|AUD|GBP|NZD|VND|£|€)\s?\d|\d[\d,.]*\s?(?:USD|AUD|GBP|NZD|VND|dong)\b", re.I)
HEDGE_RE = re.compile(r"\b(?:about|around|roughly|approx\w*|advertised|listed|from|up to)\b", re.I)


def post_meta_path(slug):
    return POSTS / f"{slug}.json"


def post_content_path(slug):
    return POSTS / f"{slug}.content.json"


def x_weight(text):
    """Character count the way X weighs it: links 23, most Latin text 1, other symbols/emoji 2."""
    import unicodedata
    text = unicodedata.normalize("NFC", text or "")
    n = 0
    for m in URL_RE.finditer(text):
        n += 23
    rest = URL_RE.sub("", text)
    for ch in rest:
        cp = ord(ch)
        n += 1 if (cp <= 4351 or 8192 <= cp <= 8205 or 8208 <= cp <= 8223 or 8242 <= cp <= 8247) else 2
    return n


def text_rules(label, t):
    """Client rules for any text that goes online (post blocks and captions). Returns (problems, warnings)."""
    problems = [f"{label} uses “{w}”, which is blocked in Settings." for w in blocked_word_hits(t)]
    problems += [f"{label} mentions “{m.group(0)}”. Never talk about pay (commission, bonus, advance, salary, earnings, income)."
                 for m in EARN_BLOCK_RE.finditer(t)]
    warnings = [f"{label} mentions “{m.group(0)}”. Make sure there is no income promise." for m in EARN_WARN_RE.finditer(t)]
    warnings += [f"{label}: “{line.strip()[:60]}” has a price. Say about / advertised / listed."
                 for line in (t.splitlines() if rule_on("prices") else []) if MONEY_RE.search(line) and not HEDGE_RE.search(line)]
    warnings += [f"{label} uses “{w}”, a word to avoid (Settings > Writing voice)." for w in wording.hits(get_settings()["voice"]["avoid"], t)]
    if rule_on("british"):
        warnings += spelling.warnings(label, t)
    return problems, warnings


def slide_rules(key, label, t):
    """A carousel slide is 3 lines: headline (5 words or less), the one key word of it, one short line."""
    problems, warnings = [], []
    lines = [x.strip() for x in t.splitlines() if x.strip()]
    if len(lines) != 3:
        problems.append(f"{label} needs 3 lines: headline, key word, one short line (now {len(lines)}).")
    else:
        head, key_word, line = lines
        words = head.split()
        norm = lambda w: re.sub(r"[^\w']", "", w.lower())
        if len(words) > SLIDE_WORDS:
            problems.append(f"{label}: the headline has {len(words)} words (at most {SLIDE_WORDS}).")
        if len(key_word.split()) != 1 or norm(key_word) not in [norm(w) for w in words]:
            problems.append(f"{label}: the key word must be one word from the headline.")
        if len(line) > SLIDE_LINE:
            problems.append(f"{label}: the short line is {len(line)}/{SLIDE_LINE} characters.")
    if key == "s7" and "save" not in t.lower():
        warnings.append(f"{label} should ask people to save the post.")
    return problems, warnings


def block_rules(key, label, t):
    """Rules for one block (x1, x2, x3, reply, linkedin, facebook, carousel slides and caption), also for a text changed in the Publish window.
    Returns (problems, warnings, count)."""
    problems, warnings = [], []
    if not t.strip():
        return [f"{label} is empty."], [], None
    if key in SLIDE_KEYS:
        problems, warnings = slide_rules(key, label, t)
        count = len(t)
    elif key == "caption":
        count = len(t)
        if count > CAPTION_LIMIT:
            problems.append(f"{label} is {count}/{CAPTION_LIMIT} characters.")
        if t.count("#") > CAPTION_TAGS:
            problems.append(f"{label} has more than {CAPTION_TAGS} hashtags. Instagram: at most {CAPTION_TAGS}.")
        if URL_RE.search(t):
            warnings.append(f"{label} has a link. Links in Instagram captions cannot be tapped: say “link in bio”.")
        p, w = text_rules(label, t)
        return problems + p, warnings + w, count
    elif key in ("x1", "x2", "x3", "reply"):
        count = x_weight(t)
        if count > X_LIMIT:
            problems.append(f"{label} is {count}/{X_LIMIT} characters (X counting).")
        if key != "reply" and rule_on("xlink") and URL_RE.search(t):
            problems.append(f"{label} has a link. Links go only in the first reply.")
        if key != "reply" and re.search(r"[→•➜✓]", t):
            warnings.append(f"{label} uses arrows/bullets that X counts double. Use \"-\".")
        if key != "reply" and t.count("#") > 2:
            warnings.append(f"{label} has more than 2 hashtags.")
    else:
        count = len(t)
        limit = LINKEDIN_LIMIT if key == "linkedin" else FACEBOOK_LIMIT
        if count > limit:
            problems.append(f"{label} is {count}/{limit} characters.")
    p, w = text_rules(label, t)
    if key == "reply" and rule_on("xlink") and not URL_RE.search(t):
        p.append("The X first reply needs the source link.")
    return problems + p, warnings + w, count


def check_post(kind, content):
    """Client rules for a text post. Returns (problems, warnings, counts per block)."""
    problems, warnings, counts = [], [], {}
    blocks = {b.get("key"): (b.get("text") or "") for b in (content or {}).get("blocks", [])}
    for key, label in POST_BLOCKS[kind]:
        p, w, n = block_rules(key, label, blocks.get(key, "").strip())
        problems += p
        warnings += w
        if n is not None:
            counts[key] = n
    if rule_on("facts"):
        facts = (content or {}).get("facts") or []
        if not facts:
            problems.append("No facts listed. Every claim needs a source.")
        elif any(not (f.get("claim") and f.get("source")) for f in facts):
            problems.append("Some facts have no source.")
        sources = (content or {}).get("sources") or []
        if not sources:
            problems.append("No sources listed.")
        elif any(not (s.get("url") and DATE_RE.match(str(s.get("checked") or ""))) for s in sources):
            problems.append("Every source needs a link and a checked date (YYYY-MM-DD).")
    return problems, list(dict.fromkeys(warnings)), counts


def post_meta(slug):
    return read_json(post_meta_path(slug), None)


def post_summary(slug):
    meta = post_meta(slug) or {}
    content = read_json(post_content_path(slug), None)
    status = meta.get("status", "draft")
    j = job_info(slug)
    if j and j.get("running"):
        stage = "writing"
    elif (cand_dir(slug) / "_compare.json").exists():
        stage = "choose"
    elif content is None:
        stage = "writing" if status == "writing" else "failed"
    else:
        stage = "approved" if status == "approved" else "draft"
    mtime = max([p.stat().st_mtime for p in (post_meta_path(slug), post_content_path(slug)) if p.exists()] or [0])
    return {"slug": slug, "title": (content or {}).get("title") or meta.get("title") or slug, "type": meta.get("type", "x"),
            "stage": stage, "stageLabel": POST_STAGE[stage], "updated": mtime, "job": j, "hold": meta.get("hold")}


def list_posts():
    return sorted(p.stem for p in POSTS.glob("*.json") if SLUG_RE.match(p.stem))


def post_detail(slug):
    meta = post_meta(slug)
    if meta is None:
        return None
    content = read_json(post_content_path(slug), None)
    d = post_summary(slug)
    problems, warnings, counts = check_post(meta["type"], content) if content else ([], [], {})
    info = compare_info(slug)
    if info:
        for a in info["agents"]:
            c = a["data"].get(post_rel(slug))
            a["problems"], a["warnings"], a["counts"] = check_post(meta["type"], c) if c else ([], [], {})
    d.update({"meta": meta, "content": content, "problems": problems, "warnings": warnings, "counts": counts, "compare": info,
              "blockSpec": [{"key": k, "label": l} for k, l in POST_BLOCKS[meta["type"]]]})
    if meta["type"] == "carousel":
        d["images"] = carousel_images(slug, meta, content)
    return d


# ------------------------------------------------------- carousel images ----
# The slides are rendered to out/<slug>-slide-1..7.png by engine/scripts/make_carousel.py (Remotion "OrangeCarousel", 1080x1350).
# meta["images"] = {at, hash}: the hash of the slide texts the pictures were made from, so a changed text shows "out of date".
def carousel_hash(content):
    import hashlib
    blocks = {b.get("key"): (b.get("text") or "").strip() for b in (content or {}).get("blocks", [])}
    return hashlib.sha1("\n--\n".join(blocks.get(k, "") for k in SLIDE_KEYS).encode("utf-8")).hexdigest()[:16]


def slide_files(slug):
    return [f"{slug}-slide-{n}.png" for n in range(1, len(SLIDE_KEYS) + 1)]


def carousel_images(slug, meta, content):
    made = (meta or {}).get("images") or {}
    files = [f for f in slide_files(slug) if (OUT / f).exists()]
    complete = len(files) == len(SLIDE_KEYS)
    return {"files": [f"/media/{slug}/{f}?v={int((OUT / f).stat().st_mtime)}" for f in files] if complete else [],
            "made": made.get("at") if complete else None,
            "stale": complete and made.get("hash") != carousel_hash(content)}


def start_carousel_images(slug):
    """Render the 7 slides of an approved-or-draft carousel with no rule problems. Returns (ok, message)."""
    meta, content = post_meta(slug), read_json(post_content_path(slug), None)
    if not meta or meta.get("type") != "carousel" or content is None:
        return False, "There is no carousel draft yet."
    problems, _, _ = check_post("carousel", content)
    if problems:
        return False, "Fix these first:\n- " + "\n- ".join(problems)
    if busy():
        return False, f"Another job is already running: {JOB['label']} ({JOB['slug']})."
    made_from = carousel_hash(content)
    fake = os.environ.get("CLIENT_STUDIO_FAKE_CAROUSEL")        # tests only: no Remotion
    cmd = [sys.executable, fake or str(ENGINE / "scripts" / "make_carousel.py"), slug]

    def done(ok):
        m = post_meta(slug) or {}
        if ok:
            m["images"] = {"at": time.strftime("%Y-%m-%d %H:%M"), "hash": made_from}
            write_json(post_meta_path(slug), m)
            post_log(slug, "Slides made (7 pictures)")
        else:
            post_log(slug, "Making the slides failed or was stopped")
    return start_job(slug, "carousel", "Making the slides", cmd, str(ENGINE), env=ENV, on_done=done)


def auto_carousel(slug):
    """After a carousel was approved automatically: make its pictures too (no person needed, nothing is posted)."""
    for _ in range(10):
        if not wait_free():
            return
        if start_carousel_images(slug)[0] or not busy():
            return


def post_log(slug, text):
    meta = post_meta(slug) or {}
    meta.setdefault("history", []).append({"at": time.strftime("%Y-%m-%d %H:%M"), "text": text})
    write_json(post_meta_path(slug), meta)


def post_rules(kind):
    if kind == "x":
        return f"""Blocks (keys in this order): "x1", "x2", "x3" = three different standalone X posts (not a thread), each one an
alternative way to tell the topic, ending with a short question; "reply" = the first reply that carries the source link.
- Each block max {X_LIMIT} characters the way X counts them (links count 23; emoji and symbols like arrows/bullets count 2: use "-").
- At most 2 hashtags per post (0-1 is better).
- "reply" says in a few words what they will find at the link (e.g. "Both roles and confirmed terms: <link>"). No promises."""
    if kind == "carousel":
        keys = ", ".join(f'"{k}"' for k in SLIDE_KEYS)
        return f"""Blocks (keys in this order): {keys} = the 7 slides of an Instagram carousel, then "caption" = the Instagram caption.
Every slide block is exactly 3 lines of plain text (no markdown, no numbering):
  line 1 = the headline, {SLIDE_WORDS} words or less; line 2 = ONE word of that headline (the key word, shown in orange);
  line 3 = one short line that explains the headline, at most {SLIDE_LINE} characters.
- Slide 1 is the hook: a question people ask or a surprising fact, no more than {SLIDE_WORDS} words. Follow the "Hooks" section of RULES.md.
- Slides 2 to 6: one step or one fact each, in a logical order, so the person learns something on every swipe.
- Slide 7: ask people to save the post and follow for more (the headline or the line must say "save").
- The slides carry the whole story; the caption (max {CAPTION_LIMIT} characters, at most {CAPTION_TAGS} hashtags, 2-3 is better) adds one hook line,
  a short summary, one line with where to learn more ("link in bio", no clickable link) and a question. Never promise jobs, pay or results.
- Every number, name and claim on a slide must be in "facts"."""
    return f"""Blocks (keys in this order): "linkedin" = a LinkedIn post (professional, first person as Jeff the recruiter,
short paragraphs, a list with "-", a question at the end, source link at the end, 2-3 hashtags, max {LINKEDIN_LIMIT} characters);
"facebook" = a shorter, friendlier Facebook post (3-6 short lines, a question, the source link).
- Both end with one short line saying where to learn more or apply, with the source link (e.g. "Details: <link>").
  Never promise jobs, pay or results."""


SHORT_REF = "reference/short-brief.json"   # an approved Short's brief, given to the agent for "posts from this Short"


def post_prompt(slug, kind, topic, url, notes, from_short=None):
    out = post_rel(slug)
    labels = ", ".join(f'{{"key": "{k}", "label": "{l}", "text": "..."}}' for k, l in POST_BLOCKS[kind])
    short_note = f"""
This post is made from an approved Short (video) with the same topic. Its approved brief is {SHORT_REF}: the scenes'
"voiceover", "facts", "sources" and "posting". Tell the same story in the post's own words, for this platform.
Use ONLY the facts listed in its "facts" (you may re-read its source pages to confirm them); add no new facts.
Copy the facts and sources you use into your file.
""" if from_short else ""
    return f"""You are working for the Client Studio dashboard (non-interactive). Do NOT write a video brief and do NOT make a video.
Write a standalone {POST_NAMES[kind]} for this client: {client_about()}
- topic: {topic}
- source link: {url or "(none given: use the pages in sources/)"}
- notes from the person: {notes or "(none)"}
{short_note}{SOURCES_NOTE}

Voice (how it should sound):
{voice_rules()}

Content rules (strict):
{client_rules()}
- Hooks: follow the "Hooks" section of RULES.md in your working folder (the first line of every block).
{post_rules(kind)}

Write {out} as UTF-8 JSON (no BOM), exactly this shape:
{{"title": "<short English title>", "blocks": [{labels}],
  "facts": [{{"claim": "<each fact you used>", "source": "<page name + date it states, if any>"}}],
  "sources": [{{"name": "<page name>", "url": "<url>", "checked": "<today YYYY-MM-DD>"}}]}}
{check_step(f"{CHECK_POST} {slug}", "the rules above").replace("(except missing photos). " + CHECK_NOTE, "(rewrite the file). Look at the warnings too.")}
{files_note([post_rel(slug)])}
End with a 1-line summary in English."""


def post_revise_prompt(slug, kind, feedback, from_short=False):
    return f"""You are working for the Client Studio dashboard (non-interactive). Do NOT write a video brief and do NOT make a video.
Revise {post_rel(slug)} according to this feedback from the person:
---
{feedback}
---
Keep the same JSON shape and block keys. Content rules (strict, also when the feedback says otherwise):
{client_rules()}
Voice (how it should sound):
{voice_rules()}
Keep the "Hooks" section of RULES.md (the first line of every block).
{post_rules(kind)}
{SOURCES_NOTE}
If facts change, update "facts" and "sources".{f" This post retells an approved Short: use only the facts in {SHORT_REF}." if from_short else ""}
{check_step(f"{CHECK_POST} {slug}", "the rules above").replace("(except missing photos). " + CHECK_NOTE, "(rewrite the file).")}
{files_note([post_rel(slug)])}
End with a 1-line summary in English of what changed."""


def post_rel(slug):
    return f"data/posts/{slug}.content.json"


def post_job(slug, kind, label, prompt, url, compare=None):
    multi = compare and len(set(compare)) > 1
    short = (post_meta(slug) or {}).get("fromShort")
    return start_agent(
        slug, "post-draft" if "writing" in label else "post-revise", label, prompt,
        outputs=[(post_rel(slug), check_post_content(kind), post_content_path(slug), True)],
        inputs={post_rel(slug): post_content_path(slug), f"data/posts/{slug}.json": post_meta_path(slug),
                "data/_settings.json": SETTINGS_PATH,
                **({SHORT_REF: BRIEFS / f"{short}.json"} if short and SLUG_RE.match(short) else {})},
        urls=[url] if url else get_settings()["sources"], follow_max=0 if url else 8, commands=[CHECK_POST],
        domains=[urllib.parse.urlparse(url).hostname] if url else [],
        on_done=after_post_compare(slug) if multi else after_post(slug), compare=compare)


def start_post_draft(slug, kind, topic, url, notes, plan_id=None, compare=None, from_short=None):
    if kind not in POST_BLOCKS:
        return False, "Unknown post type."
    if url and urllib.parse.urlparse(url).scheme not in ("http", "https"):
        return False, "Invalid source link."
    if busy():
        return False, f"Another job is already running: {JOB['label']} ({JOB['slug']})."
    write_json(post_meta_path(slug), {"title": topic, "type": kind, "status": "writing", "planId": plan_id,
                                      **({"fromShort": from_short} if from_short else {}),
                                      "request": {"topic": topic, "url": url, "notes": notes},
                                      "created": time.strftime("%Y-%m-%d %H:%M"),
                                      "history": [{"at": time.strftime("%Y-%m-%d %H:%M"), "text": "Draft requested: " + topic}]})
    return post_job(slug, kind, "{agent} is writing the post",
                    lambda: post_prompt(slug, kind, topic, url, notes, from_short=from_short), url, compare=compare)


SHORT_POST_KINDS = {"x": "x", "text": "text", "carousel": "carousel"}   # post type -> slug suffix


def short_post_slug(short, kind):
    return f"{short}-{SHORT_POST_KINDS[kind]}"


def short_posts(short):
    """Posts already made from this Short: {kind: {slug, status}}."""
    out = {}
    for kind in SHORT_POST_KINDS:
        meta = post_meta(short_post_slug(short, kind))
        if meta and meta.get("fromShort") == short:
            out[kind] = {"slug": short_post_slug(short, kind), "status": meta.get("status", "draft")}
    return out


def start_posts_from_short(short, kind, compare=None):
    """X set or LinkedIn + Facebook post that retells an approved Short, using only that brief's facts."""
    if kind not in SHORT_POST_KINDS:
        return False, "Unknown post type.", None
    brief = read_json(BRIEFS / f"{short}.json", None)
    if brief is None:
        return False, "Short not found.", None
    if not get_state(short).get("scriptApproved") and brief.get("status") != "approved":
        return False, "Approve the Short's script first: posts may only use approved facts.", None
    slug = short_post_slug(short, kind)
    if post_meta_path(slug).exists():
        return False, "Posts of this type were already made from this Short. Open them to revise.", slug
    if busy():
        return False, f"Another job is already running: {JOB['label']} ({JOB['slug']}).", None
    pages, hosts = [x.get("url") or "" for x in brief.get("sources", [])], source_hosts()
    url = next((u for u in pages if urllib.parse.urlparse(u).hostname in hosts), pages[0] if pages else "")
    ok, msg = start_post_draft(slug, kind, brief.get("title") or short, url, f"Made from the Short '{short}'",
                               compare=compare, from_short=short)
    if not ok:
        post_meta_path(slug).unlink(missing_ok=True)
    return ok, msg, slug


def after_post_compare(slug):
    def done(ok):
        post_log(slug, "Drafts written by several agents: choose one" if ok else "No agent finished a draft")
    return done


def after_post(slug):
    def done(ok):
        meta = post_meta(slug) or {}
        if meta.get("status") == "writing":
            meta["status"] = "draft"
        meta.setdefault("history", []).append({"at": time.strftime("%Y-%m-%d %H:%M"),
                                               "text": f"{agent_name()} finished the draft" if ok else f"{agent_name()} failed or was stopped"})
        write_json(post_meta_path(slug), meta)
        if ok:
            auto_post(slug)
    return done


def post_set_status(slug, status, note):
    meta = post_meta(slug)
    meta["status"] = status
    meta.setdefault("history", []).append({"at": time.strftime("%Y-%m-%d %H:%M"), "text": note})
    write_json(post_meta_path(slug), meta)
    pid = meta.get("planId")
    if pid:   # keep the plan row in step
        with PLAN_LOCK:
            items = plan_load()
            for x in items:
                if x["id"] == pid and x.get("status") != "posted":
                    x["status"] = "ready" if status == "approved" else "progress"
            plan_save(items)


def check_post_cli(slug):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    meta = post_meta(slug)
    if meta is None:
        print(f"PROBLEM: no post called {slug}")
        return 1
    content = read_json(post_content_path(slug), None)
    if content is None:
        print(f"PROBLEM: {post_content_path(slug)} is missing or not valid JSON")
        return 1
    problems, warnings, counts = check_post(meta["type"], content)
    for k, v in counts.items():
        print(f"count {k}: {v}")
    for p in problems:
        print("PROBLEM:", p)
    for w in warnings:
        print("warning:", w)
    print("OK" if not problems else f"{len(problems)} problem(s)")
    return 1 if problems else 0


# ---------------------------------------------------------- ready to post ----
# Collects approved content per platform. The user posts by hand and marks it, or confirms "Publish" (publish.py).
POSTED_PATH = DATA / "_posted.json"
POSTED_LOCK = threading.Lock()
PLATFORM_ORDER = ["youtube", "tiktok", "instagram", "facebook", "x", "linkedin"]


def platform_of(heading):
    h = heading.lower()
    for key, words in (("youtube", ("youtube",)), ("tiktok", ("tiktok",)), ("instagram", ("instagram",)),
                       ("facebook", ("facebook",)), ("linkedin", ("linkedin",)), ("x", ("x post", "x first", "x reply"))):
        if any(h.startswith(w) or w in h for w in words):
            return key
    return None


def posting_blocks(md):
    return [(m.group(1).strip(), m.group(2)) for m in re.finditer(r"^## (.+)\n```\n([\s\S]*?)\n```", md or "", re.M)]


def ready_items():
    posted = read_json(POSTED_PATH, {}) or {}
    items = []
    for slug in list_slugs():
        s = summary(slug)
        if s["stage"] != "ready":
            continue
        md = (OUT / f"{slug}-posting.md").read_text(encoding="utf-8") if (OUT / f"{slug}-posting.md").exists() else ""
        plats = {}
        for head, text in posting_blocks(md):
            pf = platform_of(head)
            if pf:
                plats.setdefault(pf, []).append({"label": head, "text": text})
        if len(plats.get("youtube", [])) == 1 and plats.get("facebook"):      # the posting pack has only a title for YouTube
            plats["youtube"].append({"label": "YouTube description", "text": plats["facebook"][0]["text"]})
        items.append({"kind": "short", "slug": slug, "title": s["title"], "type": "short", "route": f"shorts/{slug}",
                      "video": f"/media/{slug}/{slug}.mp4", "updated": s["updated"], "platforms": plats, "hold": s["hold"]})
    for slug in list_posts():
        s = post_summary(slug)
        if s["stage"] != "approved":
            continue
        content = read_json(post_content_path(slug), {}) or {}
        labels = dict(POST_BLOCKS[s["type"]])
        plats = {}
        for blk in content.get("blocks", []):
            k = blk.get("key")
            pf = "x" if k in ("x1", "x2", "x3", "reply") else k if k in ("linkedin", "facebook") else "instagram" if k == "caption" else None
            if pf:
                plats.setdefault(pf, []).append({"label": labels.get(k, k), "text": blk.get("text", "")})
        items.append({"kind": "post", "slug": slug, "title": s["title"], "type": s["type"], "route": f"posts/{slug}",
                      "video": None, "updated": s["updated"], "platforms": plats, "hold": s["hold"],
                      **({"images": carousel_images(slug, post_meta(slug), content)["files"]} if s["type"] == "carousel" else {})})
    for it in items:
        rec = posted.get(f"{it['kind']}:{it['slug']}", {})
        it["platforms"] = {pf: {"texts": it["platforms"][pf], "posted": rec.get(pf)}
                           for pf in PLATFORM_ORDER if pf in it["platforms"]}
        key = f"{it['kind']}:{it['slug']}"
        for pf in PUBLISHER.platforms_of(key):
            if pf in it["platforms"]:
                it["platforms"][pf]["publish"] = PUBLISHER.view(key, pf)
        it["done"] = bool(it["platforms"]) and all(v["posted"] for v in it["platforms"].values())
    return sorted(items, key=lambda x: (x["done"], -x["updated"]))


# ------------------------------------------------------------- run report ----
def run_report(now=None):
    """Counts of the last 7 days for the one-line report on the Dashboard. Only reads; nothing here starts or posts anything."""
    now = now or datetime.datetime.now()
    start = report.since(now)
    made = {}                                         # (kind, slug) -> made in the window (the approval is in the history)
    lines = 0
    for slug in list_slugs():
        hist = get_state(slug).get("history") or []
        if any(h.get("at", "") >= start and h.get("text", "").startswith("Video approved") for h in hist):
            made[("short", slug)] = True
        lines += sum(report.voice_lines(h.get("text")) for h in hist if h.get("at", "") >= start)
    for slug in list_posts():
        hist = post_meta(slug).get("history") or []
        if any(h.get("at", "") >= start and h.get("text", "").startswith("Post approved") for h in hist):
            made[("post", slug)] = True
        lines += sum(report.voice_lines(h.get("text")) for h in hist if h.get("at", "") >= start)
    ready = {(x["kind"], x["slug"]): x for x in ready_items()}
    items = [ready[k] for k in made if k in ready]
    batches = [b for b in reply_batches() if b.get("status") == "ready" and b.get("at", "") >= start]
    posted = sum(1 for rec in (read_json(POSTED_PATH, {}) or {}).values() for at in rec.values() if (at or "") >= start)
    c = {"shorts": sum(1 for x in items if x["kind"] == "short"), "posts": sum(1 for x in items if x["kind"] == "post"),
         "platform_posts": sum(len(x["platforms"]) for x in items),
         "replies": sum(1 for b in batches for it in b["items"]                 # only replies that can be copied (no link, promise, pay...)
                        if (it.get("reply") or "").strip() and not reply_check(b["platform"], it["reply"])[0]),
         "leads": sum(1 for b in batches for it in b["items"] if it.get("lead")), "lines": lines, "posted": posted}
    return {**c, "text": report.sentence(c)[0], "since": start}


# ------------------------------------------------------- posting schedule ----
# data/_schedule.json = {"slots": [{kind, slug, platform, at "YYYY-MM-DD HH:MM"}]}: one slot per ready item and platform.
# Only a plan: the person still clicks Publish or posts by hand (schedule.py).
SCHEDULE_PATH, SCHEDULE_LOCK = DATA / "_schedule.json", threading.Lock()


def schedule_slots():
    return (read_json(SCHEDULE_PATH, {}) or {}).get("slots") or []


def schedule_save(slots):
    cutoff = schedule.fmt(datetime.datetime.now() - datetime.timedelta(days=schedule.KEEP_DAYS))
    write_json(SCHEDULE_PATH, {"slots": sorted((x for x in slots if x["at"] >= cutoff), key=lambda x: (x["at"], x["platform"]))})


def slot_tz(at):
    try:
        return schedule.tz_info(schedule.parse_at(at))
    except ValueError:
        return schedule.tz_info()


def not_ready_slot(sl):
    """A confirmed (or tried) slot whose item is not ready: shown with the reason. None = not shown."""
    if not sl.get("confirm") and not sl.get("auto"):
        return None
    short = sl["kind"] == "short"
    if not (BRIEFS / f"{sl['slug']}.json" if short else post_content_path(sl["slug"])).exists():
        return None
    info = summary(sl["slug"]) if short else post_summary(sl["slug"])
    why = ("A picture was changed after the video was made. Render it again." if short and info.get("stale")
           else "It was edited or its approval was removed. Approve it again.")
    return {**{k: v for k, v in sl.items() if k != "confirm"}, "confirmed": bool(sl.get("confirm")),
            "title": info["title"], "type": "short" if short else info["type"],
            "route": f"{'shorts' if short else 'posts'}/{sl['slug']}", "status": "notready",
            "why": why + " It will not be posted as it is.", "posted": None, "hold": info.get("hold"), "tz": slot_tz(sl["at"])}


def schedule_view():
    """Slots with their item and status, and the (item, platform) pairs that have no slot yet."""
    now = datetime.datetime.now()
    items = {(it["kind"], it["slug"]): it for it in ready_items()}
    slots, have = [], set()
    for sl in schedule_slots():
        it = items.get((sl["kind"], sl["slug"]))
        v = (it or {}).get("platforms", {}).get(sl["platform"])
        if v is None:                      # not ready (approval removed, deleted). A time a person confirmed stays visible.
            gone = not_ready_slot(sl)
            if gone:
                have.add((sl["kind"], sl["slug"], sl["platform"]))
                slots.append(gone)
            continue
        have.add((sl["kind"], sl["slug"], sl["platform"]))
        slots.append({**{k: v_ for k, v_ in sl.items() if k != "confirm"}, "confirmed": bool(sl.get("confirm")),
                      "title": it["title"], "type": it["type"], "route": it["route"],
                      "status": "held" if it.get("hold") and not v["posted"] else schedule.status_of(sl["at"], now, v["posted"]),
                      "posted": v["posted"], "hold": it.get("hold"), "tz": slot_tz(sl["at"])})
    left = [{"kind": it["kind"], "slug": it["slug"], "platform": pf, "title": it["title"], "type": it["type"], "route": it["route"]}
            for it in sorted(items.values(), key=lambda x: x["updated"]) for pf, v in it["platforms"].items()
            if not v["posted"] and not it.get("hold") and (it["kind"], it["slug"], pf) not in have]
    return {"now": schedule.fmt(now), "tz": schedule.tz_info(now), "slots": slots, "unscheduled": left, "times": schedule.DEFAULT_TIMES,
            "due": sum(1 for x in slots if x["status"] in ("due", "overdue"))}


def schedule_plan_week():
    """A slot for every ready item and platform that has none: one per platform and day, from today, 7 days."""
    with SCHEDULE_LOCK:
        view = schedule_view()
        slots = schedule_slots()
        taken = {(x["platform"], x["at"][:10]) for x in slots}
        pairs = [(x["kind"], x["slug"], x["platform"]) for x in view["unscheduled"]]
        new = schedule.plan_week(pairs, taken, datetime.date.today())
        schedule_save(slots + [{"kind": k, "slug": s_, "platform": pf, "at": at} for k, s_, pf, at in new])
    return len(new), len(pairs) - len(new)


def schedule_set(kind, slug, platform, at):
    item = next((x for x in ready_items() if x["kind"] == kind and x["slug"] == slug), None)
    if kind not in ("short", "post") or item is None or platform not in item["platforms"]:
        raise ValueError("This item is not ready for that platform.")
    if item["platforms"][platform]["posted"]:
        raise ValueError("This is already posted.")
    if item.get("hold"):
        raise ValueError("This is on hold for review. Release the hold before you give it a time.")
    when = schedule.fmt(schedule.parse_at(at))
    with SCHEDULE_LOCK:
        slots = [x for x in schedule_slots() if (x["kind"], x["slug"], x["platform"]) != (kind, slug, platform)]
        schedule_save(slots + [{"kind": kind, "slug": slug, "platform": platform, "at": when}])
    return when


# ------------------------------------------------------- hold for review ----
# state.hold (Short) / meta.hold (post) = {"at", "note"}: a person keeps it unpublished until it has been reviewed (for example by the client).
# A held item cannot be published (publish.py), gets no time in the schedule, and is not planned by "Plan the week". Nothing else changes.
def hold_set(kind, slug, on, note=""):
    if kind not in ("short", "post") or not SLUG_RE.match(slug or ""):
        raise ValueError("Unknown Short or post.")
    note = " ".join(str(note or "").split())[:200]
    when = {"at": time.strftime("%Y-%m-%d %H:%M"), "note": note}
    text = ("Put on hold for review" + (f": {note}" if note else "")) if on else "Released from hold"
    if on:                      # a hold wins over a confirmed automatic post: the confirmation is taken back
        for sl in [x for x in schedule_slots() if x["kind"] == kind and x["slug"] == slug and x.get("confirm")]:
            slot_change(sl, confirm=None, auto=None)
    with STATE_LOCK:
        if kind == "short":
            if not (BRIEFS / f"{slug}.json").exists():
                raise ValueError("Unknown Short or post.")
            st = get_state(slug)
            if bool(st.get("hold")) == bool(on):
                return st.get("hold")
            if on:
                st["hold"] = when
            else:
                st.pop("hold", None)
            save_state(slug, st)
            log_event(slug, text)
        else:
            meta = post_meta(slug)
            if meta is None:
                raise ValueError("Unknown Short or post.")
            if bool(meta.get("hold")) == bool(on):
                return meta.get("hold")
            if on:
                meta["hold"] = when
            else:
                meta.pop("hold", None)
            write_json(post_meta_path(slug), meta)
            post_log(slug, text)
    return when if on else None


# ------------------------------------------------ automatic posting (user decision 2026-12-16, option A) ----
# A person confirms ONE slot (sees the platform, account, time and exact text); at that time the dashboard publishes it through the
# normal Publish path, but only if everything is still exactly what was confirmed (fingerprint of video, text, account and time).
# Safe by design: an edit, a new video, a hold, a changed account or a time moved = no post. A slot is tried once (no retry loop);
# if the dashboard was off for more than AUTO_LATE the post is NOT sent late. Failed or stopped slots wait for a person.
AUTO_LATE = datetime.timedelta(hours=3)


def slot_pair(kind, slug, platform):
    if kind not in ("short", "post") or platform not in PLATFORM_ORDER or not SLUG_RE.match(slug or ""):
        raise ValueError("Unknown item or platform.")
    sl = next((x for x in schedule_slots() if (x["kind"], x["slug"], x["platform"]) == (kind, slug, platform)), None)
    if sl is None:
        raise ValueError("This has no time yet. Give it a time first.")
    return f"{kind}:{slug}", sl


def item_title(kind, slug):
    if kind == "short":
        return (read_json(BRIEFS / f"{slug}.json", {}) or {}).get("title") or slug
    return ((read_json(post_content_path(slug), {}) or {}).get("title")
            or (post_meta(slug) or {}).get("title") or slug)


def slot_change(sl, only_auto=None, **values):
    """Update one slot (found by item, platform and time) under the lock; None removes a key."""
    with SCHEDULE_LOCK:
        slots = schedule_slots()
        changed = False
        for x in slots:
            if (x["kind"], x["slug"], x["platform"], x["at"]) == (sl["kind"], sl["slug"], sl["platform"], sl["at"]):
                if only_auto is not None and (x.get("auto") or {}).get("state") != only_auto:
                    continue
                for k, v_ in values.items():
                    if v_ is None:
                        x.pop(k, None)
                    else:
                        x[k] = v_
                changed = True
        if changed:
            schedule_save(slots)
        return changed


def slot_preview(kind, slug, platform):
    """Exactly what would be posted at the slot's time. Nothing is saved."""
    key, sl = slot_pair(kind, slug, platform)
    if platform not in PUBLISHER.platforms_of(key):
        raise ValueError("This cannot be posted automatically on that platform.")
    if schedule.parse_at(sl["at"]) + AUTO_LATE < datetime.datetime.now():
        raise ValueError("This time is more than 3 hours ago. Give it a new time first.")
    plan = PUBLISHER.slot_plan(key, platform, sl["at"])
    if plan["blocked"]:
        raise ValueError(plan["blocked"])
    plan.pop("cid", None)
    plan["tz"] = slot_tz(sl["at"])
    return plan


def slot_confirm(kind, slug, platform, fp, by=None):
    plan = slot_preview(kind, slug, platform)
    if plan["problems"]:
        raise ValueError("It has problems and cannot be posted: " + " ".join(plan["problems"]))
    if not fp or plan["fp"] != fp:
        raise ValueError("It changed while you were looking at it. Look at it again.")
    _, sl = slot_pair(kind, slug, platform)
    if sl["at"] != plan["at"]:
        raise ValueError("The time was changed. Look at it again.")
    slot_change(sl, confirm={"at": schedule.fmt(datetime.datetime.now()), "fp": fp, "id": secrets.token_hex(6), **({"by": by} if by else {})}, auto=None)
    return plan


def slot_cancel(kind, slug, platform):
    _, sl = slot_pair(kind, slug, platform)
    slot_change(sl, confirm=None, auto=None)


def auto_publish_tick(now=None):
    """Called every few seconds by a thread. Posts confirmed slots whose time has come; at most one try per slot."""
    now = now or datetime.datetime.now()
    for sl in schedule_slots():
        if not sl.get("confirm") or (sl.get("auto") or {}).get("state"):
            continue
        try:
            when = schedule.parse_at(sl["at"])
        except ValueError:
            continue
        if when > now:
            continue
        stamp = schedule.fmt(now)
        confirm_tok = (sl.get("confirm") or {}).get("id") or (sl.get("confirm") or {}).get("at") or ""
        pf = sl["platform"]
        pf_name = PLATFORM_NAMES.get(pf, pf)
        title = item_title(sl["kind"], sl["slug"])
        if now - when > AUTO_LATE:
            reason = "The time passed while Client Studio was not running, so it was not posted late."
            slot_change(sl, auto={"state": "missed", "at": stamp, "reason": reason})
            NOTIFIER.notify_slot(sl, "missed", reason, title, pf_name, confirm_token=confirm_tok)
            continue
        slot_change(sl, auto={"state": "starting", "at": stamp})
        key = f"{sl['kind']}:{sl['slug']}"
        try:
            plan = PUBLISHER.slot_plan(key, pf, sl["at"])
            if plan["fp"] != sl["confirm"]["fp"]:
                reason = "It was changed after you confirmed it. Look at it and confirm again."
                slot_change(sl, confirm=None, auto={"state": "changed", "at": stamp, "reason": reason})
                NOTIFIER.notify_slot(sl, "changed", reason, title, pf_name, confirm_token=confirm_tok)
                continue
            if plan["blocked"] or plan["problems"]:
                raise ValueError(plan["blocked"] or " ".join(plan["problems"]))
            PUBLISHER.start(plan["cid"], [pf], {pf: plan["caption"]}, plan["postTitle"], plan["reply"],
                            slot_at=sl["at"], slot_confirm=confirm_tok)
            slot_change(sl, only_auto="starting", auto={"state": "started", "at": stamp})
        except ValueError as e:
            reason = str(e)[:300]
            slot_change(sl, auto={"state": "stopped", "at": stamp, "reason": reason})
            NOTIFIER.notify_slot(sl, "stopped", reason, title, pf_name, confirm_token=confirm_tok)
        except Exception as e:  # noqa: BLE001      one slot must never stop the others
            reason = f"Unexpected problem ({type(e).__name__})."
            slot_change(sl, auto={"state": "stopped", "at": stamp, "reason": reason})
            NOTIFIER.notify_slot(sl, "stopped", reason, title, pf_name, confirm_token=confirm_tok)


def auto_publish_loop():
    every = max(1.0, float(os.environ.get("CLIENT_STUDIO_TICK") or 30))
    while True:
        time.sleep(every)
        try:
            autopilot_tick()
        except Exception as e:  # noqa: BLE001
            print(f"Autopilot check failed: {type(e).__name__}", flush=True)
        try:
            auto_publish_tick()
        except Exception as e:  # noqa: BLE001
            print(f"Automatic posting check failed: {type(e).__name__}", flush=True)


# --------------------------------------------------------------- autopilot ----
# autopilot.py has the rules. A person switches it on once (naming platforms; the connected accounts are the consent). Then every
# 30 s autopilot_tick() plans ready items and confirms each slot itself, only for consented platforms and only when every normal
# check passes; once a day autopilot_cycle() fills the plan and makes the week. A failure blocks that platform until a person
# switches it on again. Pause all takes back every confirmation that has not started. Nothing here skips a check.
AP_PATH, AP_LOCK = DATA / "_autopilot.json", threading.Lock()
AP_CYCLE = {"running": False}
AP_TRIED = {}                 # (slot key, time) -> when it was last looked at, so a slot with a problem is not re-checked every 30 s
AP_RETRY = max(1.0, float(os.environ.get("CLIENT_STUDIO_AP_RETRY") or 600))
AP_NO_CYCLE = os.environ.get("CLIENT_STUDIO_AP_CYCLE") == "0"      # tests only: the daily cycle never starts by itself


def ap_load():
    return autopilot.clean(read_json(AP_PATH, {}))


def ap_edit(fn):
    with AP_LOCK:
        st = ap_load()
        r = fn(st)
        write_json(AP_PATH, st)
        return r


def ap_watch(conns):
    """Block a platform after a failure of a slot Autopilot confirmed; let a changed item be confirmed again."""
    st = ap_load()
    if not st["on"]:
        return
    for sl in schedule_slots():
        key = f"{sl['kind']}:{sl['slug']}:{sl['platform']}:{sl['at']}"
        state, pf = (sl.get("auto") or {}).get("state"), sl["platform"]
        if state == "changed":
            slot_change(sl, auto=None)            # edited on purpose after the confirmation: look at it again
            continue
        by_ap = (sl.get("confirm") or {}).get("by") == "autopilot"
        reason = ""
        if by_ap and state in ("stopped", "missed"):
            reason = (sl.get("auto") or {}).get("reason") or state
        elif by_ap and state == "started":
            rec = PUBLISHER.rec(f"{sl['kind']}:{sl['slug']}", pf) or {}
            if rec.get("status") in ("failed", "needs_reconnect", "unknown"):
                reason = f"the post ended as {rec['status']}: " + str(rec.get("error") or "check the platform")
        if not reason:
            continue
        def act(st2, key=key, pf=pf, reason=reason):
            if autopilot.seen(st2, key):
                return False
            return autopilot.block(st2, pf, reason)
        if ap_edit(act):
            NOTIFIER.send(f"Client Studio · Autopilot stopped on {PLATFORM_NAMES.get(pf, pf)}", f"{item_title(sl['kind'], sl['slug'])}: {reason}",
                          icon="warning", dedup_key="ap:" + key)


def autopilot_tick(now=None):
    now = now or datetime.datetime.now()
    st = ap_load()
    if not st["on"]:
        return
    conns = PUBLISHER.connections()
    ap_watch(conns)
    st = ap_load()
    if st["paused"]:
        return
    if not AP_NO_CYCLE and autopilot.cycle_due(st, now) and not AP_CYCLE["running"] and not busy() and not batch_running():
        threading.Thread(target=autopilot_cycle, daemon=True).start()
    if schedule_view()["unscheduled"]:
        schedule_plan_week()
    for sl in schedule_slots():
        if sl.get("confirm") or (sl.get("auto") or {}).get("state"):
            continue
        pf = sl["platform"]
        if not autopilot.allowed(st, pf, conns)[0]:
            continue
        try:
            when = schedule.parse_at(sl["at"])
        except ValueError:
            continue
        if when <= now + datetime.timedelta(minutes=1):       # the time went by before it could be confirmed: plan it again
            schedule_clear(sl["kind"], sl["slug"], pf)
            continue
        tried = (sl["kind"], sl["slug"], pf, sl["at"])
        if time.time() - AP_TRIED.get(tried, 0) < AP_RETRY:
            continue
        AP_TRIED[tried] = time.time()
        try:
            plan = slot_preview(sl["kind"], sl["slug"], pf)
        except ValueError:
            continue                                            # held, not connected, carousel...: a person decides
        if plan["problems"]:
            ap_edit(lambda s_, t=item_title(sl["kind"], sl["slug"]), p=PLATFORM_NAMES.get(pf, pf), why=" ".join(plan["problems"])[:200]:
                    None if autopilot.seen(s_, f"problem:{t}:{p}:{why}") else autopilot.note(s_, f"Not confirmed, {t} on {p}: {why}"))
            continue
        try:
            slot_confirm(sl["kind"], sl["slug"], pf, plan["fp"], by="autopilot")
        except ValueError:
            continue
        AP_TRIED.pop(tried, None)
        ap_edit(lambda s_, t=item_title(sl["kind"], sl["slug"]), p=PLATFORM_NAMES.get(pf, pf), a=sl["at"]:
                autopilot.note(s_, f"Confirmed: {t} on {p} at {a}"))


def start_week_suggestions(week, n=10):
    return start_agent(SUGGEST_SLUG, "suggest", "{agent} is planning a week", lambda: suggest_prompt(n, "", week),
                       outputs=[("data/_suggestions.json", lambda o: check_suggestions(o, week), SUGG_PATH, True)],
                       urls=get_settings()["sources"], follow_max=12)


AP_DEFAULT_PLATFORMS = {"short": ["youtube", "tiktok", "instagram", "facebook"], "x": ["x"], "text": ["linkedin", "facebook"]}


def autopilot_cycle():
    """Fill the coming week's plan when it is thin, make the week, plan it. Never posts; the tick confirms the slots."""
    if AP_CYCLE["running"]:
        return
    AP_CYCLE["running"] = True
    today = datetime.date.today()
    def step(s, note_text=""):
        ap_edit(lambda st: st.update(cycle={"day": today.isoformat(), "at": autopilot.stamp(), "step": s, **({"note": note_text} if note_text else {})}))
    try:
        week = autopilot.target_week(today)
        step("starting")
        days = week_days(week)
        open_items = [i for i in plan_load() if i.get("date") in days and i.get("status") in ("idea", "progress")]
        if len(open_items) < 3:
            step("topics")
            wait_free()
            ok, msg = start_week_suggestions(week)
            if ok:
                wait_free()
                sg = read_json(SUGG_PATH, {}) or {}
                have = {str(i.get("topic", "")).strip().lower() for i in plan_load()}
                added = 0
                if sg.get("week") == week:
                    for s in sg.get("items", []):
                        if s["topic"].strip().lower() in have:
                            continue
                        plan_add({"topic": s["topic"], "type": s["type"], "url": s.get("url", ""), "notes": s.get("why", ""),
                                  "date": s.get("date", ""), "status": "idea", "platforms": AP_DEFAULT_PLATFORMS.get(s["type"], [])})
                        added += 1
                    write_json(SUGG_PATH, {})
                ap_edit(lambda st: autopilot.note(st, f"Plan for the week of {week}: {added} topic(s) added from the suggestions"))
            else:
                ap_edit(lambda st: autopilot.note(st, f"Could not ask for topics: {msg}"))
        step("making")
        wait_free()
        ok, msg = batch_start(week)
        if ok:
            while batch_running():
                time.sleep(3)
                if ap_load()["paused"] or not ap_load()["on"]:
                    break
        else:
            ap_edit(lambda st: autopilot.note(st, f"Nothing to make: {msg}"))
        step("planning")
        schedule_plan_week()
        rec = batch_load() or {}
        step("done", rec.get("summary") or "")
        ap_edit(lambda st: autopilot.note(st, "Cycle finished. " + (rec.get("summary") or "")))
    except Exception as e:  # noqa: BLE001
        step("error", f"{type(e).__name__}: {str(e)[:200]}")
        ap_edit(lambda st: autopilot.note(st, f"Cycle stopped by a problem ({type(e).__name__})"))
    finally:
        AP_CYCLE["running"] = False


def autopilot_view():
    return {**autopilot.view(ap_load(), PUBLISHER.connections()), "cycleRunning": AP_CYCLE["running"]}


def autopilot_pause(on):
    """Pause all: nothing new is confirmed, a running batch stops, and every confirmation that has not started is taken back."""
    AP_TRIED.clear()
    ap_edit(lambda st: (st.update(paused=bool(on)), autopilot.note(st, "Paused by a person" if on else "Resumed by a person")))
    taken = 0
    if on:
        for sl in schedule_slots():
            if sl.get("confirm") and (sl.get("auto") or {}).get("state") not in ("starting", "started"):
                slot_change(sl, confirm=None, auto=None)
                taken += 1
        if batch_running():
            BATCH["stop"] = True
            stop_job()
        ap_edit(lambda st: autopilot.note(st, f"{taken} confirmation(s) taken back"))
    return taken


def schedule_clear(kind, slug, platform):
    with SCHEDULE_LOCK:
        schedule_save([x for x in schedule_slots() if (x["kind"], x["slug"], x["platform"]) != (kind, slug, platform)])


def mark_posted(kind, slug, platform, on, by_dashboard=False):
    """by_dashboard: it was just published, so it is recorded even if the Short is not at "ready" any more."""
    if kind not in ("short", "post") or platform not in PLATFORM_ORDER or not SLUG_RE.match(slug or ""):
        raise ValueError("Unknown item or platform.")
    item = next((x for x in ready_items() if x["kind"] == kind and x["slug"] == slug), None)
    if not by_dashboard and (item is None or platform not in item["platforms"]):
        raise ValueError("This item is not ready for that platform.")
    with POSTED_LOCK:
        posted = read_json(POSTED_PATH, {}) or {}
        rec = posted.setdefault(f"{kind}:{slug}", {})
        if on:
            rec[platform] = time.strftime("%Y-%m-%d %H:%M")
        else:
            rec.pop(platform, None)
        write_json(POSTED_PATH, posted)
    names = {"youtube": "YouTube", "tiktok": "TikTok", "instagram": "Instagram", "facebook": "Facebook", "x": "X", "linkedin": "LinkedIn"}
    note = f"Published on {names[platform]}" if by_dashboard else f"Marked as posted on {names[platform]}" if on else f"Unmarked as posted on {names[platform]}"
    if kind == "short":
        log_event(slug, note)
    else:
        post_log(slug, note)
    # keep the plan row in step: posted once every platform is done
    item = next((x for x in ready_items() if x["kind"] == kind and x["slug"] == slug), None)
    if item is None:
        return None
    with PLAN_LOCK:
        items = plan_load()
        changed = False
        for x in items:
            if x.get("slug") == slug and (x["type"] == "short") == (kind == "short"):
                want = "posted" if item["done"] else ("ready" if x.get("status") == "posted" else x.get("status"))
                if x.get("status") != want:
                    x["status"], changed = want, True
        if changed:
            plan_save(items)
    return item


def publish_log(key, text):
    kind, _, slug = key.partition(":")
    (log_event if kind == "short" else post_log)(slug, text)


NOTIFIER = reliability.Notifier(DATA, read_json, write_json)


def on_publish_fail(key, pf, rec, status, error, recovered=False):
    kind, _, slug = key.partition(":")
    stamp = schedule.fmt(datetime.datetime.now())
    dedup = None
    for sl in schedule_slots():
        if (sl["kind"], sl["slug"], sl["platform"]) != (kind, slug, pf):
            continue
        if (sl.get("auto") or {}).get("state") not in ("starting", "started"):
            continue
        if rec.get("slotAt") and sl["at"] != rec["slotAt"]:
            continue
        tok = (rec.get("slotConfirm") or (sl.get("confirm") or {}).get("id")
               or (sl.get("confirm") or {}).get("at") or (sl.get("auto") or {}).get("at") or "")
        slot_change(sl, confirm=None, auto={"state": "stopped", "at": stamp, "reason": str(error)[:300]})
        dedup = reliability.slot_key(sl, tok)
        break
    if rec.get("fromSlot") or rec.get("recovered") or recovered:
        NOTIFIER.notify_publish(key, pf, rec, status, error, item_title(kind, slug), PLATFORM_NAMES.get(pf, pf), dedup_key=dedup)


PUBLISHER = publish.Publisher(
    DATA, OUT, ENGINE, read_json, write_json,
    ready_item=lambda key: next((x for x in ready_items() if f"{x['kind']}:{x['slug']}" == key), None),
    rule_on=rule_on,
    text_rules=text_rules,
    post_rules=lambda key, label, text: block_rules(key, label, text)[:2],
    mark=lambda key, pf: mark_posted(*key.split(":", 1), pf, True, by_dashboard=True),
    log=publish_log, port=PORT, on_fail=on_publish_fail)


# ------------------------------------------------------------------ http ----
MIME = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
        ".jpg": "image/jpeg", ".png": "image/png", ".mp4": "video/mp4", ".md": "text/markdown; charset=utf-8",
        ".svg": "image/svg+xml", ".woff2": "font/woff2"}


class Handler(BaseHTTPRequestHandler):
    server_version = "ClientStudio/1.0"

    def log_message(self, fmt, *args):  # quiet console
        if getattr(self, "path", "").startswith("/auth/"):
            return                          # the address holds a one-time login code
        if not (self.path.startswith(("/api/videos", "/api/video/", "/media/"))
                or (self.command == "GET" and self.path.startswith(("/api/plan", "/api/posts", "/api/post/", "/api/ready")))):
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    # --- helpers
    def send_json(self, data, code=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def fail(self, msg, code=400):
        self.send_json({"ok": False, "error": msg}, code)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def json_body(self):
        try:
            return json.loads(self.body() or b"{}")
        except ValueError:
            return {}

    def same_origin(self):
        origin = self.headers.get("Origin")
        if getattr(self.server, "phone", False):
            return origin in (None, f"http://{self.server.phone_host}")
        return origin in (None, f"http://{HOST}:{PORT}", f"http://localhost:{PORT}")

    def own_host(self):
        """The request names this computer itself (blocks DNS-rebinding tricks)."""
        return (self.headers.get("Host") or "") in (f"{HOST}:{PORT}", f"localhost:{PORT}")

    def drain(self):
        n = int(self.headers.get("Content-Length") or 0)
        if 0 < n <= 1_000_000:
            self.rfile.read(n)              # read the refused body, so the reply is not cut off (Windows)

    def send_html(self, html, code=200, headers=()):
        body = html.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        for k, v in headers:
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def phone_gate(self):
        """True = go on. Requests through the phone (Wi-Fi) listener need a home-network address, the listener's own
        Host header and a phone session (given after the access code). Local requests pass unchanged."""
        if not getattr(self.server, "phone", False):
            return True
        ip = self.client_address[0]
        path = urllib.parse.urlparse(self.path).path
        if not phone.private_ip(ip) or (self.headers.get("Host") or "") != self.server.phone_host or not PHONE.running():
            self.drain()
            self.fail("Forbidden", 403)
            return False
        if self.command == "POST" and path == "/phone/login":
            if not self.same_origin():
                self.drain()
                self.fail("Forbidden", 403)
                return False
            form = dict(urllib.parse.parse_qsl(self.body()[:2000].decode("utf-8", "replace")))
            tok, err = PHONE.login(ip, form.get("code", ""), self.headers.get("User-Agent", ""))
            if not tok:
                self.send_html(phone.login_page(err), 401)
                return False
            self.send_response(303)
            self.send_header("Location", "/")
            self.send_header("Set-Cookie", f"{phone.COOKIE}={tok}; Path=/; Max-Age={phone.SESSION_DAYS * 86400}; HttpOnly; SameSite=Strict")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return False
        if not PHONE.session_ok(self.headers.get("Cookie")):
            self.drain()
            if path.startswith(("/api/", "/media/")):
                self.fail("Type the access code on the phone first (reload the page).", 401)
            else:
                self.send_html(phone.login_page())
            return False
        if path.startswith(("/api/phone", "/api/publish", "/api/meta", "/api/youtube", "/api/buffer", "/api/agents/key", "/api/startup", "/api/notify", "/api/batch/", "/api/autopilot", "/auth/")) or "/open-folder/" in path + "/":
            self.drain()
            self.fail("This works only on the computer itself.", 403)
            return False
        return True

    def send_file(self, path):
        if not path.is_file():
            return self.fail("Not found", 404)
        size = path.stat().st_size
        ctype = MIME.get(path.suffix.lower(), "application/octet-stream")
        rng = self.headers.get("Range")
        start, end = 0, size - 1
        if rng and rng.startswith("bytes="):
            a, _, b = rng[6:].partition("-")
            start = int(a) if a else max(0, size - int(b))
            end = min(int(b), size - 1) if a and b else end
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        with path.open("rb") as f:
            f.seek(start)
            left = end - start + 1
            while left > 0:
                chunk = f.read(min(1 << 20, left))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError):
                    return
                left -= len(chunk)

    # --- routes
    def do_GET(self):
        if not self.phone_gate():
            return
        url = urllib.parse.urlparse(self.path)
        parts = [urllib.parse.unquote(p) for p in url.path.strip("/").split("/") if p]
        if not parts:
            return self.send_file(STUDIO / "static" / "index.html")
        if parts[0] == "static" and len(parts) == 2 and re.fullmatch(r"[\w.-]+", parts[1]):
            return self.send_file(STUDIO / "static" / parts[1])
        if parts == ["api", "phone"]:
            return self.send_json(PHONE.status())
        if parts == ["api", "videos"]:
            return self.send_json({"videos": sorted((summary(s) for s in list_slugs()), key=lambda v: -v["updated"]),
                                   "job": job_info(), "engine": str(ENGINE), "agent": agent_name()})
        if len(parts) == 3 and parts[:2] == ["api", "video"] and SLUG_RE.match(parts[2]):
            d = detail(parts[2])
            return self.send_json(d) if d else self.fail("Brief not found", 404)
        if parts == ["api", "posts"]:
            return self.send_json({"posts": sorted((post_summary(x) for x in list_posts()), key=lambda v: -v["updated"]),
                                   "job": job_info()})
        if len(parts) == 3 and parts[:2] == ["api", "post"] and SLUG_RE.match(parts[2]):
            d = post_detail(parts[2])
            return self.send_json(d) if d else self.fail("Post not found", 404)
        if parts == ["api", "report"]:
            return self.send_json(run_report())
        if parts == ["api", "batch"]:
            return self.send_json(batch_view())
        if parts == ["api", "autopilot"]:
            return self.send_json(autopilot_view())
        if parts == ["api", "schedule"]:
            return self.send_json(schedule_view())
        if parts in (["api", "schedule.ics"], ["api", "schedule.html"]):
            kind = parts[1].split(".")[1]
            slots = schedule_view()["slots"]
            names = {k: v for k, v in PLATFORM_NAMES.items()}
            if kind == "ics":
                stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                data = schedule.to_ics([x for x in slots if x["status"] not in ("posted", "held", "notready")], names, stamp).encode("utf-8")
                ctype = "text/calendar; charset=utf-8"
            else:
                now = datetime.datetime.now()
                generated = f"{now:%d %B %Y, %H:%M} ({schedule.tz_info(now)['offset']})"
                data = schedule.to_html(slots, names, "Dream Sales Jobs: posting plan", generated).encode("utf-8")
                ctype = "text/html; charset=utf-8"
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Disposition", f'attachment; filename="posting-plan-{time.strftime("%Y%m%d")}.{kind}"')
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)
            return
        if parts == ["api", "ready"]:
            st = PUBLISHER.status()
            if getattr(self.server, "phone", False):          # version 1: publishing only on the computer itself
                st["platforms"] = []
            return self.send_json({"items": ready_items(), "publish": st})
        if len(parts) == 4 and parts[:3] == ["api", "publish", "preview"]:
            video = PUBLISHER.preview(parts[3].removesuffix(".mp4"))
            return self.send_file(video) if video else self.fail("Not found", 404)
        # --- connections (Settings > Connections), computer only (phone_gate refuses them from a phone)
        links = {"meta": PUBLISHER.client, "youtube": PUBLISHER.youtube, "buffer": PUBLISHER.buffer}
        if len(parts) == 2 and parts[0] == "api" and parts[1] in links:
            return self.send_json(links[parts[1]].status()) if self.own_host() else self.fail("Forbidden", 403)
        if len(parts) == 3 and parts[0] == "auth" and parts[1] in ("meta", "youtube") and parts[2] == "callback":   # back from facebook.com / google.com
            if not self.own_host():
                return self.fail("Forbidden", 403)
            links[parts[1]].finish_login(dict(urllib.parse.parse_qsl(url.query)))
            self.send_response(303)
            self.send_header("Location", f"http://{HOST}:{PORT}/#/settings/connections")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if parts == ["api", "setup"]:
            checks = maintenance.setup_checks(ENGINE, WORK, agents.detect(agent_id()))
            return self.send_json({"checks": checks, "update": maintenance.update_status(STUDIO),
                                   "startup": reliability.startup_status(),
                                   "notify": {"supported": NOTIFIER.supported()},
                                   "system": {"os": platform_name(), "studio": maintenance.short_path(STUDIO),
                                              "work": maintenance.short_path(WORK)}})
        if parts == ["api", "update"]:
            return self.send_json(maintenance.update_status(STUDIO, fetch=True))
        if parts == ["api", "diagnostics.zip"]:
            checks = maintenance.setup_checks(ENGINE, WORK, agents.detect(agent_id()))
            data = maintenance.diagnostics_zip(STUDIO, ENGINE, WORK, LOGS, checks, [agents.detect(a) for a in agents.AGENTS],
                                               get_settings(), job_info())
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition", f'attachment; filename="client-studio-diagnostics-{time.strftime("%Y%m%d-%H%M")}.zip"')
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)
            return
        if parts == ["api", "agents", "models"]:
            fresh = "fresh=1" in (urllib.parse.urlparse(self.path).query or "")
            aid = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query)).get("agent") or agent_id()
            if aid not in agents.AGENTS:
                return self.fail("Unknown AI agent.")
            try:
                key = agent_key(aid)
            except ValueError as e:
                return self.fail(str(e), 409)
            return self.send_json({"agent": aid, "choice": aid in agents.MODEL_CHOICE,
                                   "models": agents.list_models(aid, fresh, key),
                                   "current": get_settings()["agentModels"].get(aid, "")})
        if parts == ["api", "agents"]:
            fresh = "fresh=1" in (urllib.parse.urlparse(self.path).query or "")
            found = {}
            threads = [threading.Thread(target=lambda a=a: found.__setitem__(a, agents.detect(a, fresh))) for a in agents.AGENTS]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            return self.send_json({"use": agent_id(), "agents": [{**found[a], "hasKey": a in saved_keys()} for a in agents.AGENTS],
                                   "lastTest": read_json(DATA / "_agent-test.json", None), "job": job_info(TEST_SLUG)})
        if parts == ["api", "settings"]:
            return self.send_json({"settings": get_settings(), "builtinRules": [{k: r.get(k, False) for k in ("id", "text", "auto", "locked")} for r in rules.BUILTIN],
                                   "speechVoices": SPEECH_VOICES,
                                   "info": {"engine": str(ENGINE), "address": f"http://{HOST}:{PORT}",
                                            "voice": engine_voice(), "data": str(DATA)}})
        if parts == ["api", "plan"]:
            return self.send_json({"items": plan_view(), "suggestions": read_json(SUGG_PATH, {}) or {},
                                   "job": job_info(SUGGEST_SLUG)})
        if parts == ["api", "replies"]:
            return self.send_json({"batches": [reply_view(b) for b in reply_batches()], "job": job_info(REPLIES_SLUG)})
        if len(parts) == 3 and parts[0] == "media" and SLUG_RE.match(parts[1]):
            slug, name = parts[1], parts[2]
            allowed = {f"{slug}.mp4": OUT / f"{slug}.mp4", f"{slug}-qc.jpg": OUT / f"{slug}-qc.jpg"}
            if name in allowed:
                return self.send_file(allowed[name])
            if name in slide_files(slug) and (post_meta(slug) or {}).get("type") == "carousel":
                return self.send_file(OUT / name)
            if re.fullmatch(r"bg-\d+\.jpg", name) or PAGE_RE.fullmatch(name):
                return self.send_file(IMAGES / slug / name)
        return self.fail("Not found", 404)

    def post_action(self, slug, action):
        meta = post_meta(slug)
        if meta is None:
            return self.fail("Post not found", 404)
        if busy() and JOB.get("slug") == slug:
            return self.fail(f"Wait for {agent_name()} to finish first.", 409)
        kind = meta["type"]
        if action == "save":
            content = read_json(post_content_path(slug), None)
            if content is None:
                return self.fail("There is no draft to edit yet.")
            texts = self.json_body().get("blocks") or {}
            for blk in content.get("blocks", []):
                if blk.get("key") in texts:
                    blk["text"] = str(texts[blk["key"]])[:10000]
            write_json(post_content_path(slug), content)
            if meta.get("status") == "approved":
                post_set_status(slug, "draft", "Edited by hand (approval removed)")
            else:
                post_log(slug, "Edited by hand")
            return self.send_json({"ok": True})
        if action == "revise":
            fb = (self.json_body().get("feedback") or "").strip()
            if not fb:
                return self.fail("Describe what should change first.")
            if read_json(post_content_path(slug), None) is None:
                return self.fail("There is no draft to revise yet.")
            if busy():
                return self.fail(f"Another job is already running: {JOB['label']} ({JOB['slug']}).", 409)
            post_set_status(slug, "draft", "Revision requested: " + fb[:120])
            url = (meta.get("request") or {}).get("url", "")
            ok, msg = post_job(slug, kind, "{agent} is revising the post",
                               lambda: post_revise_prompt(slug, kind, fb, bool(meta.get("fromShort"))), url)
            return self.send_json({"ok": ok, "error": None if ok else msg}, 200 if ok else 409)
        if action == "redraft":
            if busy():
                return self.fail(f"Another job is already running: {JOB['label']} ({JOB['slug']}).", 409)
            r = meta.get("request") or {}
            ok, msg = start_post_draft(slug, kind, r.get("topic") or meta.get("title", slug), r.get("url", ""),
                                       r.get("notes", ""), meta.get("planId"), from_short=meta.get("fromShort"))
            return self.send_json({"ok": ok, "error": None if ok else msg}, 200 if ok else 409)
        if action == "open-folder":
            opener = ["explorer"] if WINDOWS else ["open"] if sys.platform == "darwin" else ["xdg-open"]
            subprocess.Popen([*opener, str(OUT)])
            return self.send_json({"ok": True})
        if action == "images":
            if kind != "carousel":
                return self.fail("Only carousels have slides.")
            ok, msg = start_carousel_images(slug)
            return self.send_json({"ok": ok, "error": None if ok else msg}, 200 if ok else 409)
        if action == "approve":
            content = read_json(post_content_path(slug), None)
            if content is None:
                return self.fail("There is no draft yet.")
            problems, _, _ = check_post(kind, content)
            if problems:
                return self.fail("Fix these first:\n- " + "\n- ".join(problems))
            post_set_status(slug, "approved", "Post approved")
            return self.send_json({"ok": True})
        if action == "unapprove":
            post_set_status(slug, "draft", "Approval removed")
            return self.send_json({"ok": True})
        return self.fail("Not found", 404)

    def do_POST(self):
        if not self.phone_gate():
            return
        if not self.same_origin():
            self.drain()
            return self.fail("Forbidden", 403)
        url = urllib.parse.urlparse(self.path)
        parts = [p for p in url.path.strip("/").split("/") if p]
        q = dict(urllib.parse.parse_qsl(url.query))
        if parts == ["api", "stop"]:
            return self.send_json({"ok": stop_job()})
        if parts == ["api", "batch", "start"]:
            ok, msg = batch_start(self.json_body().get("week") or "")
            return self.send_json({"ok": ok, "error": None if ok else msg}, 200 if ok else 409)
        if parts == ["api", "batch", "continue"]:
            ok, msg = batch_continue()
            return self.send_json({"ok": ok, "error": None if ok else msg}, 200 if ok else 409)
        if parts[:2] == ["api", "autopilot"] and len(parts) == 3:
            b = self.json_body()
            if parts[2] == "enable":
                try:
                    with AP_LOCK:
                        st = ap_load()
                        want = autopilot.enable(st, b.get("platforms"), PUBLISHER.connections())
                        write_json(AP_PATH, st)
                except ValueError as e:
                    return self.fail(str(e))
                return self.send_json({"ok": True, "platforms": want})
            AP_TRIED.clear()
            if parts[2] == "disable":
                ap_edit(lambda st: autopilot.disable(st))
                return self.send_json({"ok": True})
            if parts[2] == "pause":
                return self.send_json({"ok": True, "taken": autopilot_pause(b.get("on") is not False)})
            if parts[2] == "unblock":
                pf = str(b.get("platform") or "")
                if not ap_edit(lambda st: autopilot.unblock(st, pf)):
                    return self.fail("That platform is not blocked.", 409)
                return self.send_json({"ok": True})
            if parts[2] == "run":
                st = ap_load()
                if not st["on"] or st["paused"]:
                    return self.fail("Autopilot is not running.", 409)
                if AP_CYCLE["running"] or busy() or batch_running():
                    return self.fail("Another job is already running.", 409)
                threading.Thread(target=autopilot_cycle, daemon=True).start()
                return self.send_json({"ok": True})
            return self.fail("Not found", 404)
        if parts == ["api", "batch", "stop"]:
            if not batch_running():
                return self.fail("No batch is running.", 409)
            BATCH["stop"] = True
            stop_job()
            return self.send_json({"ok": True})
        if parts == ["api", "phone"]:                         # computer only (phone_gate refuses it from a phone)
            PHONE.set_enabled(bool(self.json_body().get("enabled")))
            return self.send_json({"ok": True, **PHONE.status()})
        if parts == ["api", "phone", "new-code"]:
            PHONE.new_code()
            return self.send_json({"ok": True, **PHONE.status()})
        if len(parts) == 3 and parts[:2] == ["api", "pick"] and SLUG_RE.match(parts[2]):
            slug, b = parts[2], self.json_body()
            info = read_json(cand_dir(slug) / "_compare.json", None) or {}
            try:
                note = pick_candidate(slug, None if b.get("discard") else str(b.get("agent") or ""))
            except ValueError as e:
                return self.fail(str(e), 409)
            if info.get("kind") == "post-draft":
                meta = post_meta(slug) or {}
                if meta.get("status") == "writing":       # chosen -> draft; discarded -> "No draft, write it again"
                    meta["status"] = "draft"
                    write_json(post_meta_path(slug), meta)
                post_log(slug, note or "All compared drafts were discarded")
                if note:
                    auto_post(slug)
            elif note:
                search = read_json(DATA / f"{slug}.photos.json", None)
                with STATE_LOCK:
                    st = get_state(slug)
                    if isinstance(search, dict):
                        st["photoSearch"] = {k: str(v) for k, v in search.items()}
                    st.setdefault("history", []).append({"at": time.strftime("%Y-%m-%d %H:%M"), "text": note})
                    save_state(slug, st)
                auto_short(slug)
            return self.send_json({"ok": True})
        if parts == ["api", "draft"]:
            b = self.json_body()
            topic, link, notes = (b.get("topic") or "").strip(), (b.get("url") or "").strip(), (b.get("notes") or "").strip()
            if not topic:
                return self.fail("Please enter a topic.")
            slug = make_slug(b.get("slug") or topic)
            if not SLUG_RE.match(slug or ""):
                return self.fail("Invalid short name (slug).")
            if (BRIEFS / f"{slug}.json").exists() or (cand_dir(slug) / "_compare.json").exists():
                return self.fail(f"Brief '{slug}' already exists. Use another short name.")
            ok, msg = start_draft(slug, topic, link, notes, compare=clean_compare(b.get("agents")))
            return self.send_json({"ok": ok, "slug": slug, "error": None if ok else msg}, 200 if ok else 409)

        # --- content plan
        if parts == ["api", "plan"]:
            try:
                item = plan_add(self.json_body())
            except ValueError as e:
                return self.fail(str(e))
            return self.send_json({"ok": True, "item": item})
        if parts == ["api", "suggest"]:
            b = self.json_body()
            n = max(3, min(15, int(b.get("count") or 10)))
            notes = (b.get("notes") or "").strip()[:500]
            week = str(b.get("week") or "").strip() or None
            if week:
                try:
                    week_days(week)
                except ValueError:
                    return self.fail("Week start must be a date like 2026-12-14.")
            ok, msg = start_agent(SUGGEST_SLUG, "suggest", "{agent} is planning a week" if week else "{agent} is suggesting topics",
                                  lambda: suggest_prompt(n, notes, week),
                                  outputs=[("data/_suggestions.json", lambda o: check_suggestions(o, week), SUGG_PATH, True)],
                                  urls=get_settings()["sources"], follow_max=12)
            return self.send_json({"ok": ok, "error": None if ok else msg}, 200 if ok else 409)
        if parts == ["api", "replies", "draft"]:
            try:
                platform, post_text, comments = replies.clean_new(self.json_body())
            except ValueError as e:
                return self.fail(str(e))
            bid, msg = start_replies(platform, post_text, comments)
            return self.send_json({"ok": bool(bid), "id": bid, "error": msg}, 200 if bid else 409)
        if len(parts) == 4 and parts[:2] == ["api", "replies"] and REPLY_ID_RE.match(parts[2]) and parts[3] in ("item", "delete"):
            bid = parts[2]
            try:
                if parts[3] == "delete":
                    if busy() and JOB.get("slug") == REPLIES_SLUG:
                        return self.fail("Wait until the replies are written (or stop the job).", 409)
                    reply_save(lambda bs: bs.remove(reply_find(bs, bid)))
                    return self.send_json({"ok": True})
                b = self.json_body()
                if not isinstance(b.get("item"), int):
                    return self.fail("Unknown reply.")
                return self.send_json({"ok": True, "item": reply_edit(bid, b["item"], b)})
            except KeyError:
                return self.fail("Reply not found", 404)
            except ValueError as e:
                return self.fail(str(e))
        if parts == ["api", "suggestions", "dismiss"]:
            topic = (self.json_body().get("topic") or "").strip()
            sg = read_json(SUGG_PATH, {}) or {}
            sg["items"] = [s for s in sg.get("items", []) if s.get("topic") != topic]
            write_json(SUGG_PATH, sg)
            return self.send_json({"ok": True})
        if len(parts) in (3, 4) and parts[:2] == ["api", "plan"] and PLAN_ID_RE.match(parts[2]):
            pid, sub = parts[2], (parts[3] if len(parts) == 4 else "")
            try:
                if sub == "":
                    return self.send_json({"ok": True, "item": plan_update(pid, self.json_body())})
                if sub == "delete":
                    plan_delete(pid)
                    return self.send_json({"ok": True})
                if sub == "start":
                    ok, route, msg = plan_start(pid)
                    return self.send_json({"ok": ok, "route": route, "error": None if ok else msg}, 200 if ok else 409)
            except KeyError:
                return self.fail("Plan item not found", 404)
            except ValueError as e:
                return self.fail(str(e))
            return self.fail("Not found", 404)

        if parts == ["api", "update"]:
            if busy():
                return self.fail("Wait until the current job has finished.", 409)
            try:
                res = maintenance.install_update(STUDIO, ENGINE)
            except ValueError as e:
                return self.fail(str(e))
            return self.send_json({"ok": True, **res})
        if parts == ["api", "startup"]:
            b = self.json_body()
            if not self.headers.get("Origin") or not self.own_host():
                return self.fail("Forbidden", 403)
            try:
                return self.send_json({"ok": True, **reliability.set_startup(bool(b.get("enabled")), STUDIO)})
            except ValueError as e:
                return self.fail(str(e), 409)
        if parts == ["api", "notify", "test"]:
            self.json_body()
            if not self.headers.get("Origin") or not self.own_host():
                return self.fail("Forbidden", 403)
            try:
                NOTIFIER.send_test()
            except ValueError as e:
                return self.fail(str(e), 409)
            return self.send_json({"ok": True})
        if parts == ["api", "agents", "key"]:                 # like the Meta secrets: only from the page on this computer
            b = self.json_body()
            if not self.headers.get("Origin") or not self.own_host():
                return self.fail("Forbidden", 403)
            if b.get("agent") not in agents.AGENTS:
                return self.fail("Unknown AI agent.")
            if busy():
                return self.fail("Wait until the current job has finished.", 409)
            try:
                set_agent_key(b["agent"], None if b.get("remove") else b.get("key") or "")
            except ValueError as e:
                return self.fail(str(e))
            return self.send_json({"ok": True})
        if parts == ["api", "agents", "test"]:
            aid = self.json_body().get("agent")
            if aid not in agents.AGENTS:
                return self.fail("Unknown AI agent.")
            ok, msg = start_agent_test(aid)
            return self.send_json({"ok": ok, "error": None if ok else msg}, 200 if ok else 409)
        if parts == ["api", "settings"]:
            try:
                st = clean_settings(self.json_body())
            except ValueError as e:
                return self.fail(str(e))
            write_json(SETTINGS_PATH, st)
            return self.send_json({"ok": True, "settings": st})
        if parts == ["api", "hold"]:
            b = self.json_body()
            try:
                return self.send_json({"ok": True, "hold": hold_set(b.get("kind"), b.get("slug"), bool(b.get("hold")), b.get("note"))})
            except ValueError as e:
                return self.fail(str(e), 404 if "Unknown" in str(e) else 400)
        if parts == ["api", "schedule", "plan"]:
            made, left = schedule_plan_week()
            return self.send_json({"ok": True, "planned": made, "left": left})
        if len(parts) == 3 and parts[:2] == ["api", "schedule"] and parts[2] in ("set", "clear"):
            b = self.json_body()
            try:
                if parts[2] == "set":
                    when = schedule_set(b.get("kind"), b.get("slug"), b.get("platform"), b.get("at"))
                    return self.send_json({"ok": True, "at": when, "tz": slot_tz(when)})
                if b.get("kind") not in ("short", "post") or b.get("platform") not in PLATFORM_ORDER or not SLUG_RE.match(b.get("slug") or ""):
                    return self.fail("Unknown item or platform.")
                schedule_clear(b["kind"], b["slug"], b["platform"])
                return self.send_json({"ok": True})
            except ValueError as e:
                return self.fail(str(e))
        if parts == ["api", "ready", "mark"]:
            b = self.json_body()
            try:
                item = mark_posted(b.get("kind"), b.get("slug"), b.get("platform"), bool(b.get("posted")))
                if b.get("posted"):
                    PUBLISHER.marked_by_hand(f"{b['kind']}:{b['slug']}", b["platform"])
            except ValueError as e:
                return self.fail(str(e))
            return self.send_json({"ok": True, "item": item})

        # --- connection to Meta, YouTube or Buffer. Like publishing: a request without Origin is refused
        if len(parts) == 3 and parts[0] == "api" and parts[1] in ("meta", "youtube", "buffer"):
            b, what, site = self.json_body(), parts[2], parts[1]
            link = {"meta": PUBLISHER.client, "youtube": PUBLISHER.youtube, "buffer": PUBLISHER.buffer}[site]
            if not self.headers.get("Origin") or not self.own_host():
                return self.fail("Forbidden", 403)
            try:
                if what in ("app", "connect", "choose", "disconnect") and PUBLISHER.busy():
                    raise ValueError("Something is being published right now. Wait until it is finished.")
                if what == "app" and site == "buffer":
                    link.save_key(b.get("key"))
                elif what == "app" and site == "youtube":
                    link.save_app(b.get("clientId"), b.get("clientSecret"))
                elif what == "app":
                    link.save_app(b.get("appId"), b.get("configId"), b.get("appSecret"))
                elif what == "connect" and site != "buffer":
                    return self.send_json({"ok": True, "url": link.login_url()})
                elif what == "choose" and site == "buffer":
                    link.choose(b.get("platform"), b.get("account"))
                elif what == "choose" and site == "meta":
                    link.choose(b.get("pageId"))
                elif what == "test":
                    link.test()
                elif what == "disconnect":
                    link.disconnect(bool(b.get("forgetApp")))
                else:
                    return self.fail("Not found", 404)
            except ValueError as e:
                return self.fail(str(e), 409)
            return self.send_json({"ok": True, **link.status()})

        # --- publish a Short or a text post. Only from the dashboard page itself: a request without Origin is refused
        if len(parts) == 3 and parts[:2] == ["api", "publish"]:
            b, what = self.json_body(), parts[2]
            if not self.headers.get("Origin"):
                return self.fail("Forbidden", 403)
            slug, pf = str(b.get("slug") or ""), b.get("platform")
            try:
                if what == "start":
                    PUBLISHER.start(str(b.get("confirmId") or ""), b.get("platforms"), b.get("captions"), b.get("title"),
                                    b.get("reply"))
                    return self.send_json({"ok": True})
                if not SLUG_RE.match(slug):
                    return self.fail("Unknown Short or post.")
                key = f"{'post' if b.get('kind') == 'post' else 'short'}:{slug}"
                if what == "prepare":
                    return self.send_json({"ok": True, **PUBLISHER.prepare(key)})
                if what in ("slot-preview", "slot-confirm", "slot-cancel"):
                    kind = "post" if b.get("kind") == "post" else "short"
                    if what == "slot-cancel":
                        slot_cancel(kind, slug, pf)
                        return self.send_json({"ok": True})
                    if what == "slot-preview":
                        return self.send_json({"ok": True, **slot_preview(kind, slug, pf)})
                    return self.send_json({"ok": True, **slot_confirm(kind, slug, pf, str(b.get("fp") or ""))})
                if pf not in PUBLISHER.platforms_of(key):
                    return self.fail("Unknown platform.")
                todo = {"retry": PUBLISHER.retry, "check": PUBLISHER.check, "not-there": PUBLISHER.not_there}.get(what)
                if not todo:
                    return self.fail("Not found", 404)
                todo(key, pf)
            except ValueError as e:
                return self.fail(str(e), 409)
            return self.send_json({"ok": True})

        # --- text posts
        if parts == ["api", "posts", "draft"]:
            b = self.json_body()
            topic = (b.get("topic") or "").strip()
            if not topic:
                return self.fail("Please enter a topic.")
            slug = free_slug(topic)
            ok, msg = start_post_draft(slug, b.get("type") or "x", topic, (b.get("url") or "").strip(),
                                       (b.get("notes") or "").strip()[:1000], compare=clean_compare(b.get("agents")))
            return self.send_json({"ok": ok, "slug": slug, "error": None if ok else msg}, 200 if ok else 409)
        if len(parts) == 4 and parts[:2] == ["api", "post"] and SLUG_RE.match(parts[2]):
            return self.post_action(parts[2], parts[3])
        if len(parts) == 4 and parts[:2] == ["api", "short-posts"] and SLUG_RE.match(parts[2]) and parts[3] in SHORT_POST_KINDS:
            ok, msg, slug = start_posts_from_short(parts[2], parts[3], compare=clean_compare(self.json_body().get("agents")))
            return self.send_json({"ok": ok, "slug": slug, "error": None if ok else msg}, 200 if ok else 409)

        if len(parts) != 3 or parts[0] != "api" or not SLUG_RE.match(parts[2]):
            return self.fail("Not found", 404)
        action, slug = parts[1], parts[2]
        brief_path = BRIEFS / f"{slug}.json"
        if not brief_path.exists():
            return self.fail("Brief not found", 404)
        st = get_state(slug)

        if action in ("revise", "usher-fix"):
            fb = (self.json_body().get("feedback") or "").strip() if action == "revise" else usher.fix_feedback(st.get("usher"))
            if not fb:
                return (self.fail("Describe what should change first.") if action == "revise"
                        else self.fail("The independent check found nothing to fix.", 409))
            if action == "usher-fix" and busy():
                return self.fail(f"Another job is already running: {JOB['label']} ({JOB['slug']}).", 409)
            if st.get("scriptApproved"):
                st["scriptApproved"] = False
            st.pop("variety", None)             # what the person asks for wins over the variety check
            brief = read_json(brief_path)
            if brief.get("status") != "draft":
                brief["status"] = "draft"
                write_json(brief_path, brief)
            st.setdefault("history", []).append({"at": time.strftime("%Y-%m-%d %H:%M"), "text": "Revision requested: " + fb[:120] if action == "revise" else "Revision requested from the independent check"})
            save_state(slug, st)
            src = (st.get("request") or {}).get("url") or ""
            ok, msg = brief_job(slug, "revise", "{agent} is revising the script", lambda: revise_prompt(slug, fb), src)
            return self.send_json({"ok": ok, "error": None if ok else msg}, 200 if ok else 409)

        if action == "approve-script":
            if busy() and JOB.get("slug") == slug:
                return self.fail(f"Wait for {agent_name()} to finish first.", 409)
            check = subprocess.run([sys.executable, str(ENGINE / "scripts" / "make_video.py"), slug, "--check"],
                                   cwd=str(ENGINE), env=ENV, capture_output=True, text=True, encoding="utf-8")
            problems = [l.strip() for l in check.stdout.splitlines() if "PROBLEM" in l and "photo" not in l.lower()
                        and "capture not found" not in l]
            if problems:
                return self.fail("The brief still has problems:\n" + "\n".join(problems))
            st["scriptApproved"] = True
            st.setdefault("history", []).append({"at": time.strftime("%Y-%m-%d %H:%M"), "text": "Script approved"})
            save_state(slug, st)
            return self.send_json({"ok": True})

        if action == "photo":
            name = q.get("file", "")
            try:
                if q.get("mode") == "upload":
                    data = self.body()
                    if not data or len(data) > 25 * 1024 * 1024:
                        return self.fail("File is empty or too large (max 25 MB).")
                    kb = save_photo(slug, name, data, "upload")
                else:
                    kb = download_photo(slug, name, (self.json_body().get("source") or "").strip())
            except ValueError as e:
                return self.fail(str(e))
            except Exception as e:  # noqa: BLE001
                return self.fail(f"Could not save the photo: {e}")
            return self.send_json({"ok": True, "kb": kb})

        if action == "pictures":                # find or make them: one file, or every missing one
            one = q.get("file", "")
            if not st.get("scriptApproved"):
                return self.fail("The script is not approved yet.")
            if busy():
                return self.fail("Another job is already running.", 409)
            if one:
                ok, msg = find_pictures(slug, [one], again=True)
            else:
                restore_wanted(slug)
                names = [n for n in photo_names(read_json(brief_path)) if not (IMAGES / slug / n).exists()]
                def found(ok):
                    design_fallback(slug)
                    now = get_state(slug)
                    if not now.get("designScenes") and (now.get("auto") or {}).get("step") == "held":
                        auto_short(slug)            # everything is there now: make the video again and finish the run
                ok, msg = find_pictures(slug, names, on_done=found)
                if not ok:
                    design_fallback(slug)
            return self.send_json({"ok": ok, "error": None if ok else msg}, 200 if ok else 409)

        if action == "page":
            if busy() and JOB.get("slug") == slug:
                return self.fail(f"Wait for {agent_name()} to finish first.", 409)
            try:
                kb = capture_page(slug, q.get("file", ""))
            except ValueError as e:
                return self.fail(str(e))
            return self.send_json({"ok": True, "kb": kb})

        if action == "render":
            ok, msg = render(slug)
            return self.send_json({"ok": ok, "error": None if ok else msg}, 200 if ok else 409)

        if action == "usher":                   # "Check again": the independent check only, nothing is rendered
            if not (OUT / f"{slug}.mp4").exists():
                return self.fail("There is no video yet.")
            if busy():
                return self.fail("Another job is already running.", 409)
            ok, msg = run_usher(slug, on_done=lambda ok: ok and usher_decide(slug))
            return self.send_json({"ok": ok, "error": None if ok else msg}, 200 if ok else 409)

        if action == "approve-video":
            if not (OUT / f"{slug}.mp4").exists():
                return self.fail("There is no video yet.")
            if st.get("videoStale"):
                return self.fail("A picture was changed after this video was made. Render it again first.", 409)
            st["videoApproved"] = True
            st.setdefault("history", []).append({"at": time.strftime("%Y-%m-%d %H:%M"), "text": "Video approved"})
            save_state(slug, st)
            return self.send_json({"ok": True})

        if action == "open-folder":
            opener = ["explorer"] if WINDOWS else ["open"] if sys.platform == "darwin" else ["xdg-open"]
            subprocess.Popen([*opener, str(OUT)])
            return self.send_json({"ok": True})

        return self.fail("Not found", 404)


PHONE = phone.Phone(DATA, PORT, Handler)


def platform_name():
    import platform
    return {"darwin": "macOS", "win32": "Windows"}.get(sys.platform, sys.platform) + " " + platform.release()


def main():
    reliability.ensure_stdio()
    if len(sys.argv) == 3 and sys.argv[1] == "--check-post":
        sys.exit(check_post_cli(sys.argv[2]) if SLUG_RE.match(sys.argv[2]) else 2)
    if not (ENGINE / "scripts" / "make_video.py").exists():
        sys.exit(f"Video engine not found at {ENGINE}")
    if reliability.already_running(HOST, PORT):
        return
    print(f"Work folder (client content): {WORK}", flush=True)
    try:
        srv = ThreadingHTTPServer((HOST, PORT), Handler)
    except OSError as e:
        time.sleep(0.2)
        if reliability.already_running(HOST, PORT):
            return
        sys.exit(f"Could not start on http://{HOST}:{PORT} ({e.strerror or e}).")
    print(f"Client Studio running at http://{HOST}:{PORT}  (Ctrl+C to stop)", flush=True)
    PHONE.boot()
    PUBLISHER.boot()
    batch_boot()
    reliability.recover_slots(
        schedule_slots, slot_change, PUBLISHER.rec, publish.ACTIVE,
        schedule.fmt(datetime.datetime.now()), NOTIFIER.notify_slot,
        item_title, lambda pf: PLATFORM_NAMES.get(pf, pf),
    )
    threading.Thread(target=auto_publish_loop, daemon=True).start()
    st = PHONE.status()
    if st["running"]:
        print(f"Mobile access (home Wi-Fi) on: {st['url']}  (access code in Settings > Mobile access)", flush=True)
    elif st["enabled"]:
        print(f"Mobile access is switched on but could not start: {st['error']}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
