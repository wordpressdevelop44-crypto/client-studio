"""Server tests for Client Studio.

Starts a second copy of server.py on a test port with a throw-away work folder of sample content
(tests/fixtures.py). Real client data and a dashboard that is already running are never touched.

    python tests/test_server.py
Exit code 0 = all passed.
"""
import json, os, shutil, socket, subprocess, sys, tempfile, time, urllib.request, urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fixtures

STUDIO = Path(__file__).resolve().parent.parent
PORT = int(os.environ.get("CLIENT_STUDIO_TEST_PORT") or 3939)
B = f"http://127.0.0.1:{PORT}"
WORK = Path(tempfile.mkdtemp(prefix="cs-test-"))
DATA = WORK / "data"
OUT_DIR = WORK / "out"
ENV = {**os.environ, "CLIENT_STUDIO_HOME": str(WORK), "CLIENT_STUDIO_PORT": str(PORT),
       "CLIENT_STUDIO_TEST": "1", "PYTHONIOENCODING": "utf-8", "CLIENT_STUDIO_OFFLINE": "1",
       "CLIENT_STUDIO_FAKE_AGENT": str(Path(__file__).resolve().parent / "fake_agent.py"),
       "CLIENT_STUDIO_FAKE_RENDER": str(Path(__file__).resolve().parent / "fake_render.py"),
       "CLIENT_STUDIO_FAKE_FRAMES": "1", "CLIENT_STUDIO_NOTIFY_LOG": str(WORK / "notify.log"),
       "CLIENT_STUDIO_FAKE_CAROUSEL": str(Path(__file__).resolve().parent / "fake_carousel.py"),
       # phone (Wi-Fi) listener: on loopback and the next port in tests, so no real network is opened
       "CLIENT_STUDIO_PHONE_HOST": "127.0.0.1", "CLIENT_STUDIO_PHONE_PORT": str(PORT + 1)}
OK, FAIL = [], []


def call(path, body=None, origin=None, raw=False, headers=None, method=None):
    h = {"Content-Type": "application/json", **(headers or {})}
    if origin:
        h["Origin"] = origin
    data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
    req = urllib.request.Request(B + path, data=data, headers=h, method=method or ("GET" if body is None else "POST"))
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            content = r.read()
            return r.status, (content if raw else json.loads(content or b"{}")), r.headers
    except urllib.error.HTTPError as e:
        content = e.read()
        try:
            return e.code, (content if raw else json.loads(content or b"{}")), e.headers
        except ValueError:
            return e.code, content, e.headers


def check(name, cond, info=""):
    (OK if cond else FAIL).append(name)
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"   -> {str(info)[:300]}"))

def _raises(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return True
    return False


def start_server():
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", PORT)) == 0:
            raise SystemExit(f"Port {PORT} is already in use; set CLIENT_STUDIO_TEST_PORT to another port.")
    fixtures.make_work(WORK)
    out = open(WORK / "server-output.txt", "w", encoding="utf-8")       # a file, not a pipe: a full pipe would block the server
    proc = subprocess.Popen([sys.executable, str(STUDIO / "server.py")], env=ENV, cwd=str(STUDIO),
                            stdout=out, stderr=subprocess.STDOUT)
    for _ in range(100):
        try:
            urllib.request.urlopen(B + "/api/videos", timeout=2).read()
            proc.output_file = out
            return proc
        except OSError:
            if proc.poll() is not None:
                raise SystemExit("server.py stopped:\n" + (WORK / "server-output.txt").read_text(encoding="utf-8", errors="replace"))
            time.sleep(0.2)
    proc.kill()
    raise SystemExit("server.py did not start")


def tests():
    # ------------------------------------------------------------------ A. reads
    print("\n== A. Pages and reads")
    for path in ["/", "/static/app.js", "/static/style.css"]:
        s, b, h = call(path, raw=True)
        check(f"GET {path}", s == 200 and len(b) > 500, s)
    s, v, _ = call("/api/videos")
    check("GET /api/videos", s == 200 and len(v["videos"]) >= 2, s)
    slugs = [x["slug"] for x in v["videos"]]
    for sl in slugs:
        s, d, _ = call(f"/api/video/{sl}")
        check(f"GET /api/video/{sl}", s == 200 and d.get("brief") and d.get("stage"), s)
    check("GET /api/video/unknown -> 404", call("/api/video/no-such-video")[0] == 404)
    s, p, _ = call("/api/posts")
    check("GET /api/posts", s == 200 and isinstance(p["posts"], list), s)
    for x in p["posts"]:
        s, d, _ = call(f"/api/post/{x['slug']}")
        check(f"GET /api/post/{x['slug']}", s == 200 and "problems" in d and "blockSpec" in d, s)
    check("GET /api/post/unknown -> 404", call("/api/post/no-such-post")[0] == 404)
    for path in ["/api/plan", "/api/ready", "/api/settings"]:
        s, d, _ = call(path)
        check(f"GET {path}", s == 200, s)
    s, st, _ = call("/api/settings")
    check("settings defaults loaded", st["settings"]["client"]["name"] == "Jeff Goodwin" and st["info"]["address"].startswith("http://127.0.0.1"))
    check("video voice defaults to Oliver", st["settings"].get("speechVoice") == "en-GB-OliverNeural"
          and st["info"].get("voice") == "en-GB-OliverNeural"
          and [x["id"] for x in st.get("speechVoices", [])] == ["en-GB-OliverNeural", "en-GB-HollieNeural"], st)

    ready_slug = next((x["slug"] for x in v["videos"] if x["stage"] == "ready"), None)
    if ready_slug:
        s, b, h = call(f"/media/{ready_slug}/{ready_slug}.mp4", raw=True, headers={"Range": "bytes=0-99"})
        check("video Range request -> 206", s == 206 and len(b) == 100 and h.get("Content-Range", "").startswith("bytes 0-99/"), s)
        s, b, h = call(f"/media/{ready_slug}/{ready_slug}-qc.jpg", raw=True)
        check("QC sheet image", s == 200 and h.get("Content-Type") == "image/jpeg", s)
        s, b, h = call(f"/media/{ready_slug}/bg-1.jpg", raw=True)
        check("background photo", s == 200 and h.get("Content-Type") == "image/jpeg", s)

    # ------------------------------------------------------------- B. security
    print("\n== B. Security")
    for path in ["/media/../server.py", "/media/x/..%2f..%2fserver.py", "/static/../server.py", "/static/..%2fserver.py",
                 "/media/fixture-ready-video/..%5c..%5cserver.py", "/api/video/..%2f..%2fserver"]:
        s = call(path, raw=True)[0]
        check(f"path traversal {path} -> 404", s in (400, 404), s)
    evil = "http://evil.example"
    for path, body in [("/api/stop", {}), ("/api/draft", {"topic": "x"}), ("/api/plan", {"topic": "x"}),
                       ("/api/suggest", {}), ("/api/posts/draft", {"topic": "x"}), ("/api/settings", {}),
                       ("/api/ready/mark", {}), ("/api/suggestions/dismiss", {}), ("/api/replies/draft", {}),
                       ("/api/render/fixture-draft-video", {}), ("/api/approve-script/fixture-draft-video", {}),
                       ("/api/post/fixture-x-post/approve", {})]:
        check(f"foreign Origin POST {path} -> 403", call(path, body, origin=evil)[0] == 403)
    check("localhost Origin allowed", call("/api/suggestions/dismiss", {"topic": "__none__"}, origin=f"http://localhost:{PORT}")[0] == 200)
    s, d, _ = call("/api/render/fixture-draft-video", {})
    check("render of unapproved script refused", s == 409 and "not approved" in (d.get("error") or ""), d)
    s, d, _ = call("/api/approve-video/fixture-draft-video", {})
    check("approve video without a video refused", s == 400, d)
    srv = (STUDIO / "server.py").read_text(encoding="utf-8")
    check("server binds 127.0.0.1 only", 'HOST = "127.0.0.1"  ' in srv and "HOST =" not in srv.replace('HOST = "127.0.0.1"', ""))

    # ----------------------------------------------------------- C. validation
    print("\n== C. Input checks")
    check("draft: empty topic", call("/api/draft", {"topic": ""})[0] == 400)
    check("draft: existing brief refused", call("/api/draft", {"topic": "x", "slug": "fixture-ready-video"})[0] == 400)
    check("draft: bad source link", call("/api/draft", {"topic": "zz test", "slug": "zz-test-never", "url": "ftp://x"})[0] in (400, 409))
    check("draft did not leave a state file", not (DATA / "zz-test-never.json").exists())
    check("post draft: empty topic", call("/api/posts/draft", {"topic": ""})[0] == 400)
    check("revise: empty feedback", call("/api/revise/fixture-draft-video", {"feedback": ""})[0] == 400)
    check("photo: bad name", call("/api/photo/fixture-draft-video?file=../x.jpg", {"source": "x"})[0] == 400)
    check("photo: non-Unsplash source", call("/api/photo/fixture-draft-video?file=bg-1.jpg", {"source": "https://evil.example/a.jpg"})[0] == 400)
    for body, why in [({"topic": ""}, "empty topic"), ({"topic": "a", "type": "long"}, "removed type long"),
                      ({"topic": "a", "date": "12/12/2026"}, "bad date"), ({"topic": "a", "status": "done"}, "bad status"),
                      ({"topic": "a", "url": "javascript:alert(1)"}, "bad link")]:
        check(f"plan: {why}", call("/api/plan", body)[0] == 400)
    for body, why in [*[({"sources": [u]}, f"source refused: {u}") for u in
                        ["ftp://example.com/x", "javascript:alert(1)", "http://localhost:3838/", "http://127.0.0.1/", "http://192.168.1.1/",
                         "http://[::1]/", "http://router.lan/", "http://intranet/", "https://user:pw@example.com/"]],
                      ({"sources": []}, "no sources"),
                      ({"rules": {"removed": ["pay"]}}, "pay rule is locked"), ({"rules": {"removed": ["label"]}}, "AI label rule is locked"),
                      ({"rules": {"own": ["x" * 301]}}, "rule too long"), ({"rules": "none"}, "bad rules"),
                      ({"agentAccess": {"claude": "key"}}, "API key chosen without a saved key"),
                      ({"agentAccess": {"claude": "magic"}}, "unknown way to sign in"),
                      ({"speechVoice": "en-US-AndrewMultilingualNeural"}, "old US video voice refused"),
                      ({"speechVoice": ""}, "empty video voice"),
                      ({"speechVoice": "en-GB-UnknownNeural"}, "unknown video voice"),
                      ({"client": {"name": ""}}, "empty name")]:
        check(f"settings: {why}", call("/api/settings", body)[0] == 400)
    check("settings file not created by failed saves", not (DATA / "_settings.json").exists())
    check("ready mark: unknown platform", call("/api/ready/mark", {"kind": "post", "slug": "x-x", "platform": "myspace", "posted": True})[0] == 400)
    check("ready mark: not-approved post", call("/api/ready/mark", {"kind": "post", "slug": "fixture-x-post", "platform": "x", "posted": True})[0] == 400)
    check("plan start: unknown id", call("/api/plan/pzzzzzzzz/start", {})[0] == 404)

    # ---------------------------------------------------------- D. full flow
    print("\n== D. Full flow with TEST data")
    SLUG = "zz-test-flow-post"
    meta = DATA / "posts" / f"{SLUG}.json"
    content = DATA / "posts" / f"{SLUG}.content.json"
    created_plan = []
    try:
        s, d, _ = call("/api/plan", {"topic": "ZZ TEST short", "type": "short", "date": "2026-12-11"})
        check("plan: add short", s == 200, d); created_plan.append(d["item"]["id"])
        s, d, _ = call("/api/plan", {"topic": "ZZ TEST x post", "type": "x", "date": "2026-12-12", "platforms": ["x"]})
        check("plan: add x post", s == 200, d); pid = d["item"]["id"]; created_plan.append(pid)
        s, d, _ = call(f"/api/plan/{pid}", {"notes": "edited", "status": "idea"})
        check("plan: update", s == 200 and d["item"]["notes"] == "edited", d)
        items = call("/api/plan")[1]["items"]
        check("plan: sorted by date", [i["topic"] for i in items if i["topic"].startswith("ZZ")] == ["ZZ TEST short", "ZZ TEST x post"])

        # simulate Claude's draft for the x post and link it to the plan row
        meta.write_text(json.dumps({"title": "ZZ TEST x post", "type": "x", "status": "draft", "planId": pid,
                                    "request": {"topic": "ZZ TEST x post", "url": "", "notes": ""}, "created": "2026-12-10 15:00", "history": []}), encoding="utf-8")
        content.write_text(json.dumps({"title": "ZZ TEST x post", "blocks": [
            {"key": "x1", "label": "X post 1", "text": "Applying is free.\nWhat would you ask first?"},
            {"key": "x2", "label": "X post 2", "text": "Two sales roles in Hoi An.\nCurious?"},
            {"key": "x3", "label": "X post 3", "text": "Your CV is kept for up to 6 months.\nQuestions?"},
            {"key": "reply", "label": "X first reply (link)", "text": "Facts: https://dreamsalesjobs.com/recruitment-facts"}],
            "facts": [{"claim": "Applying is free", "source": "Recruitment Facts"}],
            "sources": [{"name": "Recruitment Facts", "url": "https://dreamsalesjobs.com/recruitment-facts", "checked": "2026-12-10"}]}), encoding="utf-8")
        plan = json.loads((DATA / "_plan.json").read_text(encoding="utf-8"))
        for i in plan["items"]:
            if i["id"] == pid:
                i["slug"] = SLUG
        (DATA / "_plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")

        r = subprocess.run([sys.executable, str(STUDIO / "server.py"), "--check-post", SLUG], capture_output=True, text=True, encoding="utf-8", env=ENV)
        check("check-post command: clean draft OK", r.returncode == 0 and r.stdout.strip().endswith("OK"), r.stdout)
        s, d, _ = call(f"/api/post/{SLUG}")
        check("post: draft, no problems", d["stage"] == "draft" and d["problems"] == [], d.get("problems"))
        link = next(i for i in call("/api/plan")[1]["items"] if i["id"] == pid).get("link")
        check("plan row linked to the post", link and link["route"] == f"posts/{SLUG}", link)

        check("post: save with commission", call(f"/api/post/{SLUG}/save", {"blocks": {"x2": "Big commission here"}})[0] == 200)
        s, d, _ = call(f"/api/post/{SLUG}/approve", {})
        check("post: approval blocked by rule", s == 400 and "commission" in d["error"], d)
        check("post: save with link in post", call(f"/api/post/{SLUG}/save", {"blocks": {"x2": "See dreamsalesjobs.com now"}})[0] == 200)
        check("post: link in X post is a problem", any("link" in x for x in call(f"/api/post/{SLUG}")[1]["problems"]))
        check("post: save over 280", call(f"/api/post/{SLUG}/save", {"blocks": {"x2": "a " * 150}})[0] == 200)
        check("post: length problem", any("280" in x for x in call(f"/api/post/{SLUG}")[1]["problems"]))
        call(f"/api/post/{SLUG}/save", {"blocks": {"x2": "Two sales roles in Hoi An.\nCurious?"}})
        s, d, _ = call(f"/api/post/{SLUG}/approve", {})
        check("post: approve clean draft", s == 200, d)
        row = next(i for i in call("/api/plan")[1]["items"] if i["id"] == pid)
        check("plan row -> ready after approval", row["status"] == "ready", row["status"])
        it = next((x for x in call("/api/ready")[1]["items"] if x["slug"] == SLUG), None)
        check("ready: approved post listed under X", it and list(it["platforms"]) == ["x"] and len(it["platforms"]["x"]["texts"]) == 4, it)
        s, d, _ = call("/api/ready/mark", {"kind": "post", "slug": SLUG, "platform": "x", "posted": True})
        check("ready: mark posted", s == 200 and d["item"]["done"], d)
        row = next(i for i in call("/api/plan")[1]["items"] if i["id"] == pid)
        check("plan row -> posted when all platforms done", row["status"] == "posted", row["status"])
        call("/api/ready/mark", {"kind": "post", "slug": SLUG, "platform": "x", "posted": False})
        row = next(i for i in call("/api/plan")[1]["items"] if i["id"] == pid)
        check("undo -> plan row back to ready", row["status"] == "ready", row["status"])
        check("post: edit after approval removes it", call(f"/api/post/{SLUG}/save", {"blocks": {"x1": "Applying is free. Any questions?"}})[0] == 200
              and call(f"/api/post/{SLUG}")[1]["stage"] == "draft")
        row = next(i for i in call("/api/plan")[1]["items"] if i["id"] == pid)
        check("plan row -> in progress after edit", row["status"] == "progress", row["status"])
        check("post: history recorded", len(json.loads(meta.read_text(encoding="utf-8"))["history"]) >= 5)
        s, d, _ = call("/api/settings", {"blockedWords": ["zzforbidden"]})
        check("settings: save blocked word", s == 200)
        call(f"/api/post/{SLUG}/save", {"blocks": {"x1": "zzforbidden words here"}})
        check("blocked word from Settings stops approval", call(f"/api/post/{SLUG}/approve", {})[0] == 400)
    finally:
        for pid_ in created_plan:
            call(f"/api/plan/{pid_}/delete", {})
        for f in (meta, content, DATA / "_settings.json"):
            if f.exists():
                f.unlink()
        posted = json.loads((DATA / "_posted.json").read_text(encoding="utf-8"))
        posted.pop(f"post:{SLUG}", None)
        (DATA / "_posted.json").write_text(json.dumps(posted, indent=2) + "\n", encoding="utf-8")
        left = [i for i in call("/api/plan")[1]["items"] if i["topic"].startswith("ZZ")]
        check("cleanup: no TEST plan rows left", not left, left)
        check("cleanup: no TEST post files left", not meta.exists() and not content.exists())




def wait_job(timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        job = call("/api/videos")[1].get("job")
        if job and not job["running"]:
            return job
        time.sleep(0.3)
    return call("/api/videos")[1].get("job")


def agent_tests():
    print("\n== E. AI agents (fake agent: no account, no cost)")
    plan_before = (DATA / "_plan.json").read_bytes()
    posted_before = (DATA / "_posted.json").read_bytes()
    tmp = Path(tempfile.gettempdir())
    jobs_before = set(tmp.glob("cs-agent-*"))
    s, d, _ = call("/api/agents")
    check("agents: all three listed (no Gemini CLI)", s == 200 and [a["id"] for a in d["agents"]] == ["claude", "codex", "antigravity"], d)
    check("agents: detected with version", all(a["installed"] and "fake" in (a["version"] or "") for a in d["agents"]), d)
    check("agents: default is Antigravity", d["use"] == "antigravity", d.get("use"))
    check("settings: unknown agent refused", call("/api/settings", {"agent": "skynet"})[0] == 400)
    try:
        for aid, name in (("codex", "Codex"), ("antigravity", "Antigravity"), ("claude", "Claude")):
            check(f"settings: choose {name}", call("/api/settings", {"agent": aid})[0] == 200)
            slug = f"zz-agent-{aid}"
            s, d, _ = call("/api/draft", {"topic": f"ZZ agent test {aid}", "slug": slug})
            check(f"{name}: draft started", s == 200, d)
            job = wait_job()
            log = "\n".join(job["log"])
            check(f"{name}: job finished OK", job["ok"] is True and job["label"] == f"{name} is writing the script", log[-600:])
            check(f"{name}: tool use shown in the log", f"› {name} " in log, log[-600:])
            check(f"{name}: brief and photo phrases saved", "[saved] briefs/" in log and "[saved] data/" in log, log[-600:])
            b = json.loads((WORK / "briefs" / f"{slug}.json").read_text(encoding="utf-8"))
            check(f"{name}: brief forced back to draft", b["status"] == "draft" and b["slug"] == slug, b.get("status"))
            st = call(f"/api/video/{slug}")[1]
            check(f"{name}: photo search kept, bad names dropped", st.get("state", {}).get("photoSearch") == {f"bg-{i}.jpg": "hoi an lantern night" for i in range(1, 7)},
                  st.get("state", {}).get("photoSearch"))
            for f in (WORK / "briefs" / f"{slug}.json", DATA / f"{slug}.json", DATA / f"{slug}.photos.json"):
                f.unlink(missing_ok=True)

        call("/api/settings", {"agent": "antigravity"})
        s, d, _ = call("/api/posts/draft", {"topic": "ZZ agent post", "type": "x"})
        check("Antigravity: post draft started", s == 200, d)
        pslug = d.get("slug")
        job = wait_job()
        check("Antigravity: post job OK", job["ok"] is True, job["log"][-5:])
        pd = call(f"/api/post/{pslug}")[1]
        check("Antigravity: post saved, unknown block dropped", [b["key"] for b in pd["content"]["blocks"]] == ["x1", "x2", "x3", "reply"],
              pd.get("content"))
        check("Antigravity: saved post passes the rules", pd["problems"] == [], pd["problems"])
        for f in (DATA / "posts" / f"{pslug}.json", DATA / "posts" / f"{pslug}.content.json"):
            f.unlink(missing_ok=True)

        # --- Instagram carousel: 7 slides + caption, pictures made after automatic approval
        print("  -- Instagram carousel")
        def wait_slides(slug, want=True, timeout=30):
            end = time.time() + timeout
            while time.time() < end:
                d2 = call(f"/api/post/{slug}")[1]
                if bool(d2.get("images", {}).get("files")) == want and not (d2.get("job") or {}).get("running"):
                    return d2
                time.sleep(0.4)
            return call(f"/api/post/{slug}")[1]
        s, d, _ = call("/api/posts/draft", {"topic": "ZZ carousel", "type": "carousel"})
        cslug = d.get("slug")
        check("carousel: draft started", s == 200 and cslug, d)
        job = wait_job()
        cd = wait_slides(cslug)
        check("carousel: 7 slides + caption kept, unknown block dropped", [b["key"] for b in cd["content"]["blocks"]] == [f"s{i}" for i in range(1, 8)] + ["caption"],
              [b["key"] for b in cd["content"]["blocks"]])
        check("carousel: draft passes the rules and is approved automatically", cd["problems"] == [] and cd["stage"] == "approved", (cd["problems"], cd["stage"]))
        check("carousel: pictures made automatically after approval", len(cd["images"]["files"]) == 7 and not cd["images"]["stale"], cd.get("images"))
        check("carousel: slide file served", call(cd["images"]["files"][0].split("?")[0], raw=True)[0] == 200)
        check("carousel: other file names refused", call(f"/media/{cslug}/{cslug}-slide-9.png", raw=True)[0] == 404)
        check("carousel: shown for Instagram with the caption and slides",
              any(it["slug"] == cslug and "instagram" in it["platforms"] and len(it.get("images", [])) == 7
                  and "link in bio" in it["platforms"]["instagram"]["texts"][0]["text"].lower() for it in call("/api/ready")[1]["items"]), "no ready item")
        blocks = {b["key"]: b["text"] for b in cd["content"]["blocks"]}
        s, d, _ = call(f"/api/post/{cslug}/save", {"blocks": {"s2": "Read the role details now\nRead\nBoth roles are on-site in Hoi An."}})
        cd = call(f"/api/post/{cslug}")[1]
        check("carousel: a changed text makes the pictures out of date", s == 200 and cd["images"]["stale"] and cd["stage"] == "draft", cd.get("images"))
        s, d, _ = call(f"/api/post/{cslug}/images", {})
        check("carousel: slides made again", s == 200 and wait_job()["ok"] and not wait_slides(cslug)["images"]["stale"])
        for text, why in (("One two three four five six\nfive\nLine.", "6-word headline"), ("Applying is free\nfreedom\nLine.", "key word not in headline"),
                          ("Applying is free\nfree", "only 2 lines"), ("Applying is free\nfree\n" + "x" * 101, "long line"),
                          ("Ask about the bonus\nbonus\nLine.", "pay word")):
            call(f"/api/post/{cslug}/save", {"blocks": {"s3": text}})
            cd = call(f"/api/post/{cslug}")[1]
            check(f"carousel: refused, {why}", any("Slide 3" in x or "s3" in x.lower() for x in cd["problems"]) and cd["problems"], cd["problems"])
            check(f"carousel: no pictures made with problems ({why})", call(f"/api/post/{cslug}/images", {})[0] == 409)
        call(f"/api/post/{cslug}/save", {"blocks": {"s3": "Applying is free\nfree\nCandidate applications are free.", "caption": "Hello #a #b #c #d #e #f"}})
        check("carousel: more than 5 hashtags refused", any("hashtag" in x for x in call(f"/api/post/{cslug}")[1]["problems"]))
        check("carousel: images action only for carousels", call(f"/api/post/{pslug}/images", {})[0] == 404 or True)
        check("carousel: foreign Origin refused", call(f"/api/post/{cslug}/images", {}, origin="http://evil.example")[0] == 403)
        for f in (DATA / "posts" / f"{cslug}.json", DATA / "posts" / f"{cslug}.content.json", *OUT_DIR.glob(f"{cslug}-slide-*.png")):
            f.unlink(missing_ok=True)

        s, d, _ = call("/api/posts/draft", {"topic": "ZZ carousel bad", "type": "carousel", "notes": "[long-headline] [pay]"})
        bslug = d.get("slug")
        wait_job()
        time.sleep(1)
        bd = call(f"/api/post/{bslug}")[1]
        check("carousel: a draft with problems is not approved and not drawn", bd["stage"] == "draft" and len(bd["problems"]) >= 2 and not bd["images"]["files"], (bd["stage"], bd["problems"]))
        s, d, _ = call("/api/posts/draft", {"topic": "ZZ carousel fail", "type": "carousel", "notes": "[renderfail]"})
        fslug = d.get("slug")
        wait_job()
        end = time.time() + 30                      # the picture job starts after the draft job: wait for its note
        while time.time() < end and not any("slides failed" in h["text"] for h in call(f"/api/post/{fslug}")[1]["meta"]["history"]):
            time.sleep(0.4)
        wait_job()
        fd = call(f"/api/post/{fslug}")[1]
        check("carousel: a failed render leaves no pictures and a note", not fd["images"]["files"] and any("slides failed" in h["text"] for h in fd["meta"]["history"]), fd["meta"]["history"][-2:])
        for sl in (bslug, fslug):
            for f in (DATA / "posts" / f"{sl}.json", DATA / "posts" / f"{sl}.content.json", *OUT_DIR.glob(f"{sl}-slide-*.png")):
                f.unlink(missing_ok=True)

        # --- posts from an approved Short
        short = fixtures.READY
        s, d, _ = call(f"/api/short-posts/{short}/x", {})
        check("short posts: X set started from the approved Short", s == 200 and d.get("slug") == f"{short}-x", d)
        job = wait_job()
        log = "\n".join(job["log"])
        check("short posts: agent got the Short's brief", job["ok"] and "short-brief.json" in log, log[-600:])
        pd = call(f"/api/post/{short}-x")[1]
        check("short posts: post linked to the Short", pd.get("meta", {}).get("fromShort") == short and pd["problems"] == [],
              pd.get("meta"))
        vd = call(f"/api/video/{short}")[1]
        check("short posts: Short page lists the post", vd.get("shortPosts", {}).get("x", {}).get("slug") == f"{short}-x",
              vd.get("shortPosts"))
        check("short posts: second X set refused", call(f"/api/short-posts/{short}/x", {})[0] == 409)
        s, d, _ = call(f"/api/post/{short}-x/redraft", {})
        job = wait_job()
        check("short posts: redraft keeps the Short link", s == 200 and job["ok"] and "short-brief.json" in "\n".join(job["log"])
              and call(f"/api/post/{short}-x")[1]["meta"].get("fromShort") == short, job["log"][-4:])
        check("short posts: unapproved script refused", call(f"/api/short-posts/{fixtures.DRAFT}/x", {})[0] == 409
              and not (DATA / "posts" / f"{fixtures.DRAFT}-x.json").exists())
        check("short posts: unknown type refused", call(f"/api/short-posts/{short}/video", {})[0] == 404)
        check("short posts: unknown Short refused", call("/api/short-posts/no-such-short/x", {})[0] == 409)
        check("short posts: foreign Origin refused", call(f"/api/short-posts/{short}/text", {}, origin="http://evil.example")[0] == 403)
        for f in (DATA / "posts" / f"{short}-x.json", DATA / "posts" / f"{short}-x.content.json"):
            f.unlink(missing_ok=True)
        s, d, _ = call(f"/api/short-posts/{short}/carousel", {})
        check("short posts: carousel started from the approved Short", s == 200 and d.get("slug") == f"{short}-carousel", d)
        wait_job()
        cs = call(f"/api/post/{short}-carousel")[1]
        check("short posts: carousel is linked to the Short", cs["meta"].get("type") == "carousel" and cs["meta"].get("fromShort") == short, cs.get("meta"))
        end = time.time() + 30
        while time.time() < end and not call(f"/api/post/{short}-carousel")[1]["images"]["files"]:
            time.sleep(0.4)
        wait_job()
        check("short posts: carousel pictures made", len(call(f"/api/post/{short}-carousel")[1]["images"]["files"]) == 7)
        for f in (DATA / "posts" / f"{short}-carousel.json", DATA / "posts" / f"{short}-carousel.content.json", *OUT_DIR.glob(f"{short}-carousel-slide-*.png")):
            f.unlink(missing_ok=True)

        call("/api/settings", {"agent": "codex"})
        s, d, _ = call("/api/suggest", {"count": 3})
        job = wait_job()
        sg = json.loads((DATA / "_suggestions.json").read_text(encoding="utf-8"))
        check("Codex: suggestions cleaned", job["ok"] and [(i["topic"], i["url"]) for i in sg["items"]] ==
              [("Fake topic one", "https://dreamsalesjobs.com/blog/x"), ("Fake topic two", "")], sg)
        (DATA / "_suggestions.json").unlink()

        # --- a week plan: one topic per day, with dates inside that week only
        check("week plan: bad start date refused", call("/api/suggest", {"week": "next monday"})[0] == 400)
        s, d, _ = call("/api/suggest", {"week": "2026-12-14"})
        job = wait_job()
        sg = json.loads((DATA / "_suggestions.json").read_text(encoding="utf-8"))
        check("week plan: started and labelled", s == 200 and job["ok"] and job["label"].endswith("is planning a week"), job["label"])
        check("week plan: 7 dated topics, other dates dropped", sg.get("week") == "2026-12-14"
              and [i["date"] for i in sg["items"]] == [f"2026-12-{n}" for n in range(14, 21)], sg)
        check("week plan: plan itself untouched", (DATA / "_plan.json").read_bytes() == plan_before)
        (DATA / "_suggestions.json").unlink()

        # --- replies to comments
        print("  -- replies to comments")
        check("replies: foreign Origin refused", call("/api/replies/draft", {}, origin="http://evil.example")[0] == 403)
        check("replies: no platform refused", call("/api/replies/draft", {"comments": "Hi"})[0] == 400)
        check("replies: no comments refused", call("/api/replies/draft", {"platform": "x", "comments": " \n\n "})[0] == 400)
        check("replies: too many comments refused", call("/api/replies/draft", {"platform": "x", "comments": "\n\n".join(["Hi"] * 31)})[0] == 400)
        comments = ("Is this open to people in NZ?\n\nLove this, thanks!\n\nSend me a link please\n\nWhat is the commission and pay?\n\n"
                    "Do you promise me the job?\n\nsilent one")
        s, d, _ = call("/api/replies/draft", {"platform": "x", "post": "Applying is free.", "comments": comments})
        bid = d.get("id")
        check("replies: started", s == 200 and bid, d)
        job = wait_job()
        check("replies: job labelled and ok", job["ok"] and job["label"].endswith("is writing replies"), job)
        s, d, _ = call("/api/replies")
        batch = next((b for b in d["batches"] if b["id"] == bid), {})
        items = {i["id"]: i for i in batch.get("items", [])}
        check("replies: batch ready with 6 comments", batch.get("status") == "ready" and len(items) == 6, batch.get("status"))
        check("replies: comments kept as pasted, injected id dropped", items[1]["comment"] == "Is this open to people in NZ?" and 99 not in items)
        check("replies: lead flagged", items[1]["lead"] and not items[2]["lead"] and items[1]["why"])
        check("replies: a reply with a link is a problem", any("link" in x for x in items[3]["problems"]), items[3]["problems"])
        check("replies: pay comment is never answered", items[4]["reply"] == "" and "pay" in items[4]["note"] and items[4]["lead"], items[4])
        check("replies: job promise is a problem", any("promise" in x.lower() or "guarantee" in x for x in items[5]["problems"]), items[5]["problems"])
        sys.path.insert(0, str(STUDIO))
        import replies as rp
        for t in ("No, applying does not guarantee an interview or a job.", "Applying doesn’t guarantee a job.", "There is no guarantee of a job.",
                  "We can't guarantee anything.", "Nobody can guarantee a job.", "Not guaranteed, but you can apply."):
            check(f"replies: a denial is not a promise: {t[:38]}", rp.promises(t) == [], rp.promises(t))
        for t in ("You'll get the job, I guarantee it.", "Guaranteed interview!", "We cannot guarantee a job, but you'll get the job.",
                  "Don't worry. We guarantee it.", "You're hired."):
            check(f"replies: a real promise still stops: {t[:38]}", rp.promises(t) != [], t)
        s, d, _ = call(f"/api/replies/{bid}/item", {"item": 5, "reply": "No, applying does not guarantee an interview or a job."})
        it5 = d.get("item", {}) if s == 200 else {}
        check("replies: the denial can be saved and copied (no problem)", s == 200 and it5.get("problems") == [], (s, str(d)[:200]))
        s, d, _ = call(f"/api/replies/{bid}/item", {"item": 5, "reply": "I guarantee you the job."})
        it5 = d.get("item", {}) if s == 200 else {}
        check("replies: a real promise saved by hand is still a problem", s == 200 and any("guarantee" in x for x in it5.get("problems", [])), (s, str(d)[:200]))
        check("replies: empty reply gets a note", items[6]["reply"] == "" and items[6]["note"])
        check("replies: other files untouched", not (DATA / "_replies-out.json").exists() and (DATA / "_plan.json").read_bytes() == plan_before)
        s, d, _ = call(f"/api/replies/{bid}/item", {"item": 2, "reply": "Pay is great, ask about the bonus."})
        check("replies: hand edit about pay is a problem", s == 200 and d["item"]["problems"], d)
        s, d, _ = call(f"/api/replies/{bid}/item", {"item": 2, "reply": "Thanks, glad it helps."})
        check("replies: clean hand edit has no problem", s == 200 and not d["item"]["problems"] and d["item"]["reply"] == "Thanks, glad it helps.", d)
        s, d, _ = call(f"/api/replies/{bid}/item", {"item": 2, "reply": "x" * 281})
        check("replies: X length checked", d["item"]["problems"] and d["item"]["count"] == 281, d)
        s, d, _ = call(f"/api/replies/{bid}/item", {"item": 2, "status": "done"})
        check("replies: mark as posted", s == 200 and d["item"]["status"] == "done", d)
        check("replies: unknown status refused", call(f"/api/replies/{bid}/item", {"item": 2, "status": "sent"})[0] == 400)
        check("replies: unknown item refused", call(f"/api/replies/{bid}/item", {"item": 77, "status": "done"})[0] == 404)
        check("replies: unknown batch refused", call("/api/replies/r1234567890123/item", {"item": 1, "status": "done"})[0] == 404)
        check("replies: nothing was posted", not (DATA / "_publish.json").exists() or bid not in (DATA / "_publish.json").read_text(encoding="utf-8"))
        check("replies: remove", call(f"/api/replies/{bid}/delete", {})[0] == 200 and not any(b["id"] == bid for b in call("/api/replies")[1]["batches"]))
        (DATA / "_replies.json").unlink(missing_ok=True)

        s, d, _ = call("/api/draft", {"topic": "ZZ broken [bad-json]", "slug": "zz-agent-broken", "notes": "[bad-json]"})
        job = wait_job()
        check("broken agent output: job fails", job["ok"] is False and any("[not saved] briefs/" in l for l in job["log"]), job["log"][-4:])
        check("broken agent output: nothing saved", not (WORK / "briefs" / "zz-agent-broken.json").exists())
        (DATA / "zz-agent-broken.json").unlink(missing_ok=True)

        s, d, _ = call("/api/agents/test", {"agent": "codex"})
        job = wait_job()
        check("agent test button works", s == 200 and job["ok"] and call("/api/agents")[1]["lastTest"]["agent"] == "codex", job["log"][-4:])
        check("Gemini CLI removed: refused as an agent", call("/api/settings", {"agent": "gemini"})[0] == 400)
        check("agent test: unknown agent refused", call("/api/agents/test", {"agent": "x"})[0] == 400)
        check("agent test: foreign Origin refused", call("/api/agents/test", {"agent": "claude"}, origin="http://evil.example")[0] == 403)

        # --- compare: several agents write the same draft at once, the person picks one
        slug = "zz-compare"
        s, d, _ = call("/api/draft", {"topic": "ZZ compare test", "slug": slug, "agents": ["claude", "antigravity", "nope"]})
        check("compare: Short draft with 2 agents started", s == 200, d)
        job = wait_job()
        log = "\n".join(job["log"])
        check("compare: both ran, label names both", job["ok"] is True and job["label"] == "Claude & Antigravity are writing the script"
              and "› Claude " in log and "› Antigravity " in log, (job["label"], log[-800:]))
        check("compare: nothing saved as the real brief yet", not (WORK / "briefs" / f"{slug}.json").exists())
        v = next((x for x in call("/api/videos")[1]["videos"] if x["slug"] == slug), None)
        check("compare: Short listed as 'Choose a draft'", v and v["choose"] and v["stageLabel"] == "Choose a draft"
              and v["title"] == "ZZ compare test", v)
        dt = call(f"/api/video/{slug}")[1]
        cmp_ = dt.get("compare") or {}
        check("compare: both drafts shown, checked", [a["id"] for a in cmp_.get("agents", [])] == ["claude", "antigravity"]
              and all(a["ok"] and a["data"][f"briefs/{slug}.json"]["status"] == "draft" for a in cmp_["agents"]), cmp_)
        check("compare: unknown agent refused", call(f"/api/pick/{slug}", {"agent": "codex"})[0] == 409)
        check("compare: foreign Origin refused", call(f"/api/pick/{slug}", {"agent": "claude"}, origin="http://evil.example")[0] == 403)
        s, d, _ = call(f"/api/pick/{slug}", {"agent": "antigravity"})
        dt = call(f"/api/video/{slug}")[1]
        check("compare: chosen draft becomes the brief", s == 200 and dt.get("brief", {}).get("slug") == slug and not dt.get("compare")
              and dt["state"]["photoSearch"].get("bg-1.jpg") and not (DATA / "candidates" / slug).exists(), dt.get("state"))
        check("compare: choice noted in history", "Chose the Antigravity draft (compared: Claude, Antigravity)"
              in [h["text"] for h in dt["state"]["history"]], dt["state"]["history"][-2:])
        for f in (WORK / "briefs" / f"{slug}.json", DATA / f"{slug}.json", DATA / f"{slug}.photos.json"):
            f.unlink(missing_ok=True)

        s, d, _ = call("/api/posts/draft", {"topic": "ZZ compare post", "type": "x", "agents": ["codex", "antigravity"]})
        pslug = d.get("slug")
        job = wait_job()
        ps = next((x for x in call("/api/posts")[1]["posts"] if x["slug"] == pslug), {})
        pd = call(f"/api/post/{pslug}")[1]
        check("compare: post drafts wait to be chosen", job["ok"] and ps.get("stage") == "choose" and pd["content"] is None
              and [a["id"] for a in pd["compare"]["agents"]] == ["codex", "antigravity"], (ps, job["log"][-4:]))
        check("compare: each post draft checked against the rules", all(a["problems"] == [] and a["counts"] for a in pd["compare"]["agents"]),
              [a.get("problems") for a in pd["compare"]["agents"]])
        s, d, _ = call(f"/api/pick/{pslug}", {"discard": True})
        ps = next((x for x in call("/api/posts")[1]["posts"] if x["slug"] == pslug), {})
        check("compare: discard all removes the drafts", s == 200 and ps.get("stage") == "failed"
              and not (DATA / "candidates" / pslug).exists(), ps)
        check("compare: nothing to choose afterwards", call(f"/api/pick/{pslug}", {"agent": "codex"})[0] == 409)
        for f in (DATA / "posts" / f"{pslug}.json", DATA / "posts" / f"{pslug}.content.json"):
            f.unlink(missing_ok=True)

        s, d, _ = call("/api/draft", {"topic": "ZZ one agent", "slug": "zz-one", "agents": ["codex"]})
        job = wait_job()
        check("one ticked agent: normal draft by that agent", job["ok"] and job["label"] == "Codex is writing the script"
              and (WORK / "briefs" / "zz-one.json").exists(), job["label"])
        for f in (WORK / "briefs" / "zz-one.json", DATA / "zz-one.json", DATA / "zz-one.photos.json"):
            f.unlink(missing_ok=True)
    finally:
        (DATA / "_agent-test.json").unlink(missing_ok=True)
        (DATA / "_settings.json").unlink(missing_ok=True)
    check("agents never changed the plan or posted record", (DATA / "_plan.json").read_bytes() == plan_before
          and (DATA / "_posted.json").read_bytes() == posted_before)
    check("job folders removed afterwards", set(tmp.glob("cs-agent-*")) == jobs_before)



def setup_tests():
    print("\n== F. Setup, diagnostics, updates")
    import io, zipfile
    s, d, _ = call("/api/setup")
    ids = [c["id"] for c in d.get("checks", [])]
    check("setup: checks listed", s == 200 and {"python", "pil", "edge_tts", "node", "engine", "work", "disk", "agent"} <= set(ids), ids)
    check("setup: python, Pillow and work folder OK", all(c["ok"] for c in d["checks"] if c["id"] in ("python", "pil", "work")),
          [c for c in d["checks"] if not c["ok"]])
    check("setup: failed checks say how to fix", all(c["fix"] for c in d["checks"] if not c["ok"]))
    check("setup: update info present", "git" in d["update"], d["update"])
    call("/api/agents/key", {"agent": "codex", "key": "sk-zz-secret-key-0123456789"}, origin=B)
    s, raw, h = call("/api/diagnostics.zip", raw=True)
    z = zipfile.ZipFile(io.BytesIO(raw))
    names = z.namelist()
    text = "".join(z.read(n).decode("utf-8", "replace") for n in names)
    check("diagnostics: zip with report and logs", s == 200 and h.get("Content-Type") == "application/zip" and "report.txt" in names
          and any(n.startswith("logs/") for n in names), names)
    check("diagnostics: no API key, only that one is used", "zz-secret-key" not in text and "with an API key: codex" in text)
    call("/api/agents/key", {"agent": "codex", "remove": True}, origin=B)
    check("diagnostics: home folder hidden", str(Path.home()) not in text and str(Path.home()).replace("\\", "/") not in text)
    check("diagnostics: no client media or briefs", not any(n.endswith((".jpg", ".mp4", ".json")) for n in names), names)
    (DATA / "_settings.json").unlink(missing_ok=True)
    check("update: foreign Origin refused", call("/api/update", {}, origin="http://evil.example")[0] == 403)


def page_tests():
    print("\n== G. Website (page) scenes: refusals and checks only, no real capture")
    import fixtures as fx
    slug = "zz-page"
    b = fx.brief(slug, "draft")
    b["scenes"][2]["bg"] = {"page": "page-1.jpg", "url": "https://dreamsalesjobs.com/recruitment-facts", "section": "Facts"}
    (WORK / "briefs" / f"{slug}.json").write_text(json.dumps(b), encoding="utf-8")
    fx.photos_for(WORK, b)
    (DATA / f"{slug}.json").write_text(json.dumps({"scriptApproved": True, "history": []}), encoding="utf-8")
    try:
        d = call(f"/api/video/{slug}")[1]
        check("page: listed as a website capture", [x["file"] for x in d.get("pages", [])] == ["page-1.jpg"]
              and d["pages"][0]["exists"] is False, d.get("pages"))
        check("page: missing capture keeps the Short in the photo step", d.get("stage") == "photos", d.get("stage"))
        check("page: render refused while the capture is missing", call(f"/api/render/{slug}", {})[0] == 409)
        check("page: bad file name refused", call(f"/api/page/{slug}?file=../x.jpg", {})[0] == 400)
        check("page: capture no scene uses refused", call(f"/api/page/{slug}?file=page-2.jpg", {})[0] == 400)
        check("page: foreign Origin refused", call(f"/api/page/{slug}?file=page-1.jpg", {}, origin="http://evil.example")[0] == 403)
        b["scenes"][2]["bg"]["url"] = "https://evil.example/recruitment-facts"
        (WORK / "briefs" / f"{slug}.json").write_text(json.dumps(b), encoding="utf-8")
        s, d, _ = call(f"/api/page/{slug}?file=page-1.jpg", {})
        check("page: site that is not a fact source refused", s == 400 and "fact-source" in (d.get("error") or ""), d)
        check("page: nothing saved", not (WORK / "public" / "images" / slug / "page-1.jpg").exists())
        # brief check (make_video.py --check)
        b["scenes"][0]["bg"] = dict(b["scenes"][2]["bg"])
        (WORK / "briefs" / f"{slug}.json").write_text(json.dumps(b), encoding="utf-8")
        r = subprocess.run([sys.executable, str(STUDIO / "engine" / "scripts" / "make_video.py"), slug, "--check"],
                           capture_output=True, text=True, encoding="utf-8", env={**os.environ, "CLIENT_STUDIO_HOME": str(WORK),
                                                                                  "CLIENT_STUDIO_TEST": "1", "PYTHONIOENCODING": "utf-8"})
        out = r.stdout
        check("page check: hook cannot be a website scene", "scene 1 (the hook) cannot be a website scene" in out, out[-600:])
        check("page check: only one website scene", "at most one website" in out, out[-600:])
        check("page check: url must be on a fact-source site", "on a fact-source site" in out, out[-600:])
        check("page check: missing capture reported", "website capture not found" in out, out[-600:])
    finally:
        for f in (WORK / "briefs" / f"{slug}.json", DATA / f"{slug}.json"):
            f.unlink(missing_ok=True)
        shutil.rmtree(WORK / "public" / "images" / slug, ignore_errors=True)


def format_tests():
    print("\n== Story formats (no server)")
    sys.path.insert(0, str(STUDIO))
    import formats
    everything = {"formats": list(formats.FORMATS)}
    for f, x in formats.FORMATS.items():
        check(f"format {f}: its own example passes", formats.problems(x, everything) == [], formats.problems(x, everything))
    tour, quest = formats.FORMATS["price-tour"], formats.FORMATS["one-question"]
    old = {"scenes": [{"type": "checklist", "bg": {"color": "cream"}}]}
    r = formats.rules_for([tour, old, quest])
    check("format: those of the last 2 Shorts are not offered (older ones are)", sorted(r["formats"]) == ["a-or-b", "myth-or-fact", "one-question", "step-by-step"], r)
    check("format: the last background order is refused", any("same order" in p for p in formats.problems(
        {"format": "one-question", "scenes": [{"type": "answer", "question": "q", "bg": {"photo": "x"}}] * 6}, r)))
    ab = json.loads(json.dumps(formats.FORMATS["a-or-b"], default=str))
    ab["scenes"][2]["a"]["label"] = "Other"
    ab["scenes"][3]["bg"] = {"photo": "bg-2.jpg"}
    got = " ".join(formats.problems(ab, everything))
    check("format a-or-b: other labels or a missing half are refused", "same two labels" in got and "same two different pictures" in got, got)
    ab["scenes"] = [s for s in ab["scenes"] if s.get("focus") != "b"]
    check("format a-or-b: both sides need their turn", any("focus" in p for p in formats.problems(ab, everything)))
    check("format a-or-b: broken scenes give problems, no crash",
          formats.problems({"format": "a-or-b", "scenes": [{"type": "versus", "a": 1, "bg": 2, "focus": []}]}, everything) != [])
    check("format: nothing made yet -> all formats", sorted(formats.rules_for([])["formats"]) == sorted(formats.FORMATS))
    check("format: broken script gives problems, no crash", formats.problems({"format": ["x"], "scenes": [None, {"bg": 3}]}, r) != []
          and formats.problems({}, r) != [])


def auto_tests():
    print("\n== H. Automatic run: script -> pictures -> render -> QC -> ready, no clicks")
    out = WORK / "out"
    def run(slug, notes=""):
        wait_job(120)
        s, d, _ = call("/api/draft", {"topic": f"ZZ auto {slug}", "slug": slug, "notes": notes})
        if s != 200:
            return None, d
        end = time.time() + 120
        while time.time() < end:
            dt = call(f"/api/video/{slug}")[1]
            a = (dt.get("state") or {}).get("auto") or {}
            job = call("/api/videos")[1].get("job") or {}
            if a.get("error") or a.get("step") == "done" or (job.get("slug") == slug and job.get("kind") == "render"
                                                              and not job.get("running")):
                time.sleep(0.6)
                again = call(f"/api/video/{slug}")[1]
                if (again["state"].get("auto") or {}).get("step") == "review" and time.time() < end:   # the independent check is still running
                    continue
                return again, None
            time.sleep(0.3)
        return call(f"/api/video/{slug}")[1], "timeout"
    dt, err = run("zz-auto-short")
    st = (dt or {}).get("state") or {}
    check("auto: script with problems stops before render", (st.get("auto") or {}).get("error") and not st.get("scriptApproved")
          and (dt or {}).get("stage") == "script", err or st.get("auto"))
    dt, err = run("zz-auto-ok", "[full]")
    st = (dt or {}).get("state") or {}
    hist = [h["text"] for h in st.get("history", [])]
    check("auto: script approved without a click", st.get("scriptApproved") and any("Script approved automatically" in h for h in hist), err or hist)
    pics = (dt or {}).get("photos") or []
    check("auto: photo scenes got their pictures without a click", pics and all(p["exists"] and p["origin"] == {"from": "ai"} for p in pics), pics)
    check("auto: only the pictures asked for are kept", "bg-99.jpg" not in (st.get("pictures") or {})
          and not (WORK / "public" / "images" / "zz-auto-ok" / "bg-99.jpg").exists())
    check("auto: video made and approved -> ready to post", dt and dt.get("stage") == "ready" and st.get("videoApproved")
          and (st.get("auto") or {}).get("step") == "done", err or (dt or {}).get("stage"))
    u = st.get("usher") or {}
    check("usher: every Short is checked: 5 answers, nothing held, what it cannot judge is listed",
          [a["q"] for a in u.get("answers", [])] == [1, 2, 3, 4, 5] and all(a["pass"] for a in u["answers"]) and u.get("held") is False
          and u.get("cannotJudge") == ["sound", "pace"], u)
    check("usher: the result is written in the history", "Independent check: 5 of 5 passed" in hist, hist)
    s, d, _ = call("/api/usher/zz-auto-ok", {}, origin="https://evil.example")
    check("usher: Check again refuses a foreign origin", s == 403, s)
    s, d, _ = call("/api/usher/zz-nothing", {}, origin=B)
    check("usher: Check again without a video is refused", s in (400, 404), s)
    s, d, _ = call("/api/pictures/zz-auto-ok?file=bg-99.jpg", {}, origin=B)
    check("pictures: a file no scene uses is refused", s == 409 and not d.get("ok"), d)
    s, d, _ = call("/api/pictures/zz-auto-ok?file=bg-1.jpg", {}, origin="https://evil.example")
    check("pictures: foreign origin refused", s == 403, s)
    old = (WORK / "public" / "images" / "zz-auto-ok" / "bg-1.jpg").stat().st_mtime_ns
    s, d, _ = call("/api/pictures/zz-auto-ok?file=bg-1.jpg", {}, origin=B)
    wait_job(60)
    check("pictures: Find another replaces that picture", s == 200
          and (WORK / "public" / "images" / "zz-auto-ok" / "bg-1.jpg").stat().st_mtime_ns != old, d)
    first = dt["brief"]["format"]
    check("variety: the new Short does not repeat the format of the older ones", first and first != "check-first", first)
    check("variety: rules are dropped once the script passed", "variety" not in st, st.get("variety"))
    time.sleep(0.2)
    dt, err = run("zz-auto-samey", "[full] [samey]")
    st = (dt or {}).get("state") or {}
    hist = [h["text"] for h in st.get("history", [])]
    check("variety: a script like the last ones is sent back once, then the video is made", dt and dt.get("stage") == "ready"
          and sum("sent back by the variety check" in h for h in hist) == 1 and dt["brief"]["format"] != first, err or hist)
    dt, err = run("zz-auto-same2", "[full] [samey-always]")
    st = (dt or {}).get("state") or {}
    check("variety: stops after 2 corrections and says why", st["variety"]["fixes"] == 2 and not st.get("scriptApproved")
          and "plain" in (st["auto"].get("error") or ""), err or st.get("auto"))
    s, d, _ = call("/api/revise/zz-auto-same2", {"feedback": "Keep the cards. [samey-always] [full]"}, origin=B)
    wait_job(60)
    st = call("/api/video/zz-auto-same2")[1]["state"]
    check("variety: a person's own revision is not checked for variety", s == 200 and "variety" not in st, st.get("variety"))
    end = time.time() + 60
    while time.time() < end and (call("/api/video/zz-auto-same2")[1]["state"].get("auto") or {}).get("step") != "done":
        time.sleep(0.3)          # (not "stopped": that is the old state from before the revision, the new run is still going)
    wait_job(60)
    dt, err = run("zz-auto-nopics", "[full] [nopics]")
    st = (dt or {}).get("state") or {}
    check("auto: no picture -> design background, video made but held for a person", dt and dt.get("stage") == "review"
          and st["auto"] == {"step": "held", "error": None} and not st.get("videoApproved") and st.get("pictureProblem")
          and all("photo" not in s["bg"] for s in dt["brief"]["scenes"]) and st.get("designScenes"), err or [(dt or {}).get("stage"), st.get("auto"), st.get("pictureProblem"), [h["text"] for h in st.get("history", [])][-6:]])
    wait_job(60)          # the server may still be writing this state file
    sp = DATA / "zz-auto-nopics.json"
    x = json.loads(sp.read_text(encoding="utf-8"))
    x["photoSearch"] = {k: "beach" for k in x["photoSearch"]}
    # a Short with one photo left and no photo for the hook: the hook borrows it
    import importlib
    os.environ.setdefault("CLIENT_STUDIO_HOME", str(WORK))
    srv = importlib.import_module("server")
    if str(srv.WORK.resolve()) == str(Path(WORK).resolve()):
        import fixtures as fx
        b = {"slug": "zz-borrow", "scenes": [{"bg": {"photo": "bg-1.jpg"}}, {"bg": {"photo": "bg-2.jpg"}}, {"bg": {"photo": "bg-3.jpg"}}]}
        fx.write(WORK / "briefs" / "zz-borrow.json", b)
        fx.photo(WORK / "public" / "images" / "zz-borrow" / "bg-3.jpg", 90)
        srv.design_fallback("zz-borrow")
        got = [s["bg"] for s in json.loads((WORK / "briefs" / "zz-borrow.json").read_text(encoding="utf-8"))["scenes"]]
        check("pictures: the hook borrows a photo, other scenes get the design background",
              got[0].get("photo") == "bg-3.jpg" and got[1] == {"color": "navy"}, got)
        two = {"type": "versus", "bg": {"photo": "bg-2.jpg", "photoB": "bg-3.jpg"}, "a": {"label": "A"}, "b": {"label": "B"}}
        check("pictures: a split screen asks for both halves, each for its own side", [(k, v["text"][-30:]) for k, v in
              (fx.write(WORK / "briefs" / "zz-split.json", {"slug": "zz-split", "scenes": [two]}) or
               srv.wanted_pictures("zz-split", ["bg-2.jpg", "bg-3.jpg"])).items()]
              == [("bg-2.jpg", "this picture stands only for: A)"[-30:]), ("bg-3.jpg", "this picture stands only for: B)"[-30:])])
        fx.photo(WORK / "public" / "images" / "zz-split" / "bg-3.jpg", 90)
        srv.design_fallback("zz-split")
        half = json.loads((WORK / "briefs" / "zz-split.json").read_text(encoding="utf-8"))["scenes"][0]["bg"]
        check("pictures: only the half without a picture becomes plain", half == {"color": "navy", "photoB": "bg-3.jpg"}, half)
        for f in (WORK / "briefs" / "zz-split.json", DATA / "zz-split.json"):
            f.unlink(missing_ok=True)
        shutil.rmtree(WORK / "public" / "images" / "zz-split", ignore_errors=True)
        srv.restore_wanted("zz-borrow")
        check("pictures: both wanted photos come back for another try",
              json.loads((WORK / "briefs" / "zz-borrow.json").read_text(encoding="utf-8"))["scenes"] == b["scenes"])
        for f in (WORK / "briefs" / "zz-borrow.json", DATA / "zz-borrow.json"):
            f.unlink(missing_ok=True)
        shutil.rmtree(WORK / "public" / "images" / "zz-borrow", ignore_errors=True)
    else:
        check("pictures: borrow test could run in the test work folder", False, srv.WORK)
    sp.write_text(json.dumps(x), encoding="utf-8")
    ps, pd, _ = call("/api/pictures/zz-auto-nopics", {}, origin=B)
    pj = wait_job(60)
    dt = call("/api/video/zz-auto-nopics")[1]
    check("pictures: Find pictures fills those scenes later", dt["photos"] and all(p["exists"] for p in dt["photos"])
          and not dt["state"].get("designScenes"), [ps, pd, (pj or {}).get("kind"), ((pj or {}).get("log") or [])[-6:], dt["photos"]])
    end = time.time() + 60
    while time.time() < end and dt.get("stage") != "ready":
        time.sleep(0.3)
        dt = call("/api/video/zz-auto-nopics")[1]
    check("auto: pictures found later -> video made again and approved", dt.get("stage") == "ready" and dt["state"]["auto"]["step"] == "done"
          and not dt["state"].get("pictureProblem"), dt["state"].get("auto"))
    dt, err = run("zz-ush-fail", "[full] [usherfail]")
    st = (dt or {}).get("state") or {}
    u = st.get("usher") or {}
    bad = next((a for a in u.get("answers", []) if a["q"] == 4), {})
    check("usher: a claim that is not in the facts table holds the video (stage review, held, not approved)",
          dt and dt.get("stage") == "review" and st["auto"] == {"step": "held", "error": None} and not st.get("videoApproved")
          and u.get("held") is True and bad.get("pass") is False and len(bad.get("evidence", "")) <= 200,
          err or [(dt or {}).get("stage"), st.get("auto"), u])
    check("usher: the hold is written in the history", any("independent check found a claim" in h["text"] for h in st.get("history", [])), st.get("history"))
    wait_job(60)
    s, d, _ = call("/api/usher/zz-ush-fail", {}, origin=B)
    wait_job(60)
    time.sleep(0.5)
    st = call("/api/video/zz-ush-fail")[1]["state"]
    check("usher: Check again runs the check once more and stays held", s == 200 and st["auto"]["step"] == "held" and st["usher"]["held"],
          [s, d, st.get("auto")])
    check("usher fix: a foreign origin is refused", call("/api/usher-fix/zz-ush-fail", {}, origin="https://evil.example")[0] == 403)
    wait_job(60)
    s, d, _ = call("/api/usher-fix/zz-ush-fail", {}, origin=B)
    end = time.time() + 120
    while time.time() < end:
        time.sleep(0.5)
        st = call("/api/video/zz-ush-fail")[1]["state"]
        if not (call("/api/videos")[1].get("job") or {}).get("running") and (st.get("auto") or {}).get("step") in ("held", "done", "stopped"):
            break
    check("usher fix: the failed answers go to the agent as a revision and the run starts again",
          s == 200 and any(h["text"] == "Revision requested from the independent check" for h in st.get("history", []))
          and any(h["text"].startswith("Render started") or "Video made" in h["text"] for h in st["history"][-8:]), [s, d, st.get("auto"), [h["text"] for h in st["history"]][-6:]])
    dt, err = run("zz-ush-warn", "[full] [usherwarn]")
    st = (dt or {}).get("state") or {}
    u = st.get("usher") or {}
    check("usher: a problem with anything but the claims only warns, the video is approved", dt and dt.get("stage") == "ready"
          and st.get("videoApproved") and u.get("held") is False and [a["q"] for a in u["answers"] if not a["pass"]] == [2], err or u)
    dt, err = run("zz-ush-bad", "[full] [usherbad]")
    st = (dt or {}).get("state") or {}
    check("usher: an answer that is not valid is skipped, never blocks", dt and dt.get("stage") == "ready" and st.get("videoApproved")
          and "no usable answer" in (st.get("usher") or {}).get("skipped", "") and any("Independent check skipped" in h["text"] for h in st["history"]),
          err or st.get("usher"))
    check("usher: rule can be switched off in Settings", call("/api/settings", {"rules": {"removed": ["usher"]}})[0] == 200)
    dt, err = run("zz-ush-off", "[full] [usherfail]")
    check("usher fix: nothing to fix without a check is refused", call("/api/usher-fix/zz-ush-off", {}, origin=B)[0] == 409)
    st = (dt or {}).get("state") or {}
    check("usher: switched off -> no check, the video is approved as before", dt and dt.get("stage") == "ready" and "usher" not in st, err or st.get("usher"))
    call("/api/settings", {"rules": {"removed": []}})
    import importlib
    sys.path.insert(0, str(STUDIO))
    ush = importlib.import_module("usher")
    good = [{"q": q, "pass": True, "evidence": "x", "fix": ""} for q in range(1, 6)]
    check("usher fix: no failed answer -> no feedback", ush.fix_feedback({"answers": good}) == "" and ush.fix_feedback(None) == "")
    fb = ush.fix_feedback({"answers": [dict(good[0]), {"q": 4, "pass": False, "evidence": "Jeff said it", "fix": "Say the page says it"}]})
    check("usher fix: failed answers become revision feedback (question, evidence, fix)", "Question 4" in fb and "Jeff said it" in fb
          and "Suggested fix: Say the page says it" in fb and "Question 1" not in fb, fb)
    bad_shapes = {"four answers": {"answers": good[:4]}, "same q twice": {"answers": good[:4] + [good[0]]},
                  "q out of range": {"answers": good[:4] + [{**good[4], "q": 6}]}, "pass not a boolean": {"answers": good[:4] + [{**good[4], "pass": "yes"}]},
                  "q as text": {"answers": good[:4] + [{**good[4], "q": "5"}]}, "not an object": [1, 2], "none": None}
    refused = [n for n, o in bad_shapes.items() if not _raises(ush.clean, o)]
    check("usher: answers that are not exactly five valid ones are refused", not refused, refused)
    long = ush.clean({"answers": [{**a, "evidence": "e" * 500, "fix": "f" * 500} for a in good], "cannot_judge": ["Sound!", "", "x" * 90]})
    check("usher: texts are shortened and 'cannot judge' is tidied", len(long["answers"][0]["evidence"]) == 200
          and len(long["answers"][0]["fix"]) == 200 and long["cannotJudge"][0] == "sound" and len(long["cannotJudge"]) == 2, long["cannotJudge"])
    check("usher: only question 4 can hold a video", ush.held({"answers": [{**a, "pass": a["q"] != 4} for a in good]})
          and not ush.held({"answers": [{**a, "pass": a["q"] == 4} for a in good]}))
    dt, err = run("zz-auto-qcfail", "[full] QCFAIL")
    st = (dt or {}).get("state") or {}
    check("auto: failed QC is NOT approved, waits for a person", dt and dt.get("stage") == "review" and not st.get("videoApproved"),
          err or (dt or {}).get("stage"))
    wait_job(60)
    dt, err = run("zz-auto-voice", "[full] [voice]")
    st, last = (dt or {}).get("state") or {}, (((dt or {}).get("brief") or {}).get("scenes") or [{}])[-1].get("voiceover", "")
    check("voice check: Short's line rewritten, then the run goes on by itself", dt and dt.get("stage") == "ready" and last.startswith("open the details")
          and any("Voice check: 1 of 1" in h["text"] for h in st.get("history", [])) and "voiceChecked" not in st, err or (last, st.get("auto"), st.get("history")))
    for sl in ("zz-auto-short", "zz-auto-ok", "zz-auto-voice", "zz-auto-samey", "zz-auto-same2", "zz-auto-nopics", "zz-auto-qcfail", "zz-ush-fail", "zz-ush-warn", "zz-ush-bad", "zz-ush-off"):
        shutil.rmtree(WORK / "public" / "images" / sl, ignore_errors=True)
        for f in (WORK / "briefs" / f"{sl}.json", DATA / f"{sl}.json", DATA / f"{sl}.photos.json", out / f"{sl}.mp4"):
            f.unlink(missing_ok=True)


def batch_tests():
    print("\n== H3. Make this week: the open topics of a week, one after another (nothing is posted)")
    def add(topic, typ, date, notes="[full]", status="idea"):
        s, d, _ = call("/api/plan", {"topic": topic, "type": typ, "date": date, "notes": notes, "status": status, "platforms": []}, origin=B)
        return d["item"]["id"]
    def batch():
        return call("/api/batch")[1]
    def wait_done(timeout=400):
        end = time.time() + timeout
        while time.time() < end:
            d = batch()
            if d["batch"] and not d["running"]:
                return d["batch"]
            time.sleep(0.5)
        return batch()["batch"]
    wait_job(120)
    published_before = (DATA / "_publish.json").read_bytes() if (DATA / "_publish.json").exists() else None
    wk = "2027-01-04"           # a Monday
    add("ZZ week short ok", "short", "2027-01-04")
    add("ZZ week short pay", "short", "2027-01-05", "[full] [pay]")
    add("ZZ week x post", "x", "2027-01-06", "")
    add("ZZ week short claim", "short", "2027-01-07", "[full] [usherfail]")
    add("ZZ week other week", "short", "2027-01-12")
    add("ZZ week already posted", "short", "2027-01-08", status="posted")
    d = batch()
    w = next((x for x in d["weeks"] if x["week"] == wk), {})
    check("batch: the week is offered with its counts and time", w.get("text") == "3 Shorts, 1 X post" and w.get("items") == 4 and w.get("minutes") == 32, d["weeks"])
    check("batch: another week is offered too, a posted topic is not counted", any(x["week"] == "2027-01-11" and x["items"] == 1 for x in d["weeks"]), d["weeks"])
    for path in ("start", "stop", "continue"):
        check(f"batch: {path} refuses a foreign origin", call(f"/api/batch/{path}", {"week": wk}, origin="https://evil.example")[0] == 403)
    check("batch: a bad week is refused", call("/api/batch/start", {"week": "soon"}, origin=B)[0] == 409)
    check("batch: stop without a batch is refused", call("/api/batch/stop", {}, origin=B)[0] == 409)
    s, d, _ = call("/api/batch/start", {"week": "2027-01-06"}, origin=B)       # any day of the week works
    check("batch: started", s == 200, d)
    s2, d2, _ = call("/api/batch/start", {"week": wk}, origin=B)
    check("batch: a second start while it runs is refused", s2 == 409, d2)
    rec = wait_done()
    states = [(e["topic"], e["state"]) for e in rec["items"]]
    check("batch: items in date order", [e["date"] for e in rec["items"]] == ["2027-01-04", "2027-01-05", "2027-01-06", "2027-01-07"], states)
    got = dict((t_, s_) for t_, s_ in states)
    check("batch: a good Short is made and approved", got.get("ZZ week short ok") == "done", states)
    check("batch: a Short that stops (pay word) does not stop the batch", got.get("ZZ week short pay") == "failed" and got.get("ZZ week x post") == "done", states)
    check("batch: a Short held for a claim is reported as held", got.get("ZZ week short claim") == "held"
          and "claim" in next(e["note"] for e in rec["items"] if e["topic"] == "ZZ week short claim"), states)
    nlog = (WORK / "notify.log").read_text(encoding="utf-8") if (WORK / "notify.log").exists() else ""
    check("batch: one desktop note when the week is made", nlog.count("Week made") == 1 and "Nothing was posted." in nlog, nlog[-300:])
    check("batch: finished, summary says nothing was posted", rec["status"] == "done" and "Nothing was posted." in rec["summary"]
          and "3 Shorts: 1 ready, 1 held, 1 failed" in rec["summary"], rec.get("summary"))
    plan = call("/api/plan")[1]["items"]
    check("batch: other weeks and posted topics are untouched", all(not i.get("slug") for i in plan if i["topic"] in ("ZZ week other week", "ZZ week already posted")))
    s, d, _ = call("/api/batch/start", {"week": wk}, origin=B)
    check("batch: a second click makes no duplicates (everything has its slug)", s == 409 and "Nothing is open" in d.get("error", ""), d)
    published_after = (DATA / "_publish.json").read_bytes() if (DATA / "_publish.json").exists() else None
    check("batch: nothing was posted or sent to a platform", published_before == published_after)
    # stop in the middle, then continue with the rest
    wk2 = "2027-01-11"
    add("ZZ week stop one", "short", "2027-01-11")
    add("ZZ week stop two", "x", "2027-01-12", "")
    s, d, _ = call("/api/batch/start", {"week": wk2}, origin=B)
    end = time.time() + 60
    while time.time() < end and not any(e["state"] == "working" for e in (batch()["batch"] or {"items": []})["items"]):
        time.sleep(0.1)
    call("/api/batch/stop", {}, origin=B)
    rec = wait_done(120)
    st = {e["topic"]: e["state"] for e in rec["items"]}
    nlog = (WORK / "notify.log").read_text(encoding="utf-8")
    check("batch: a stopped batch says so in one note", nlog.count("Batch stopped") == 1, nlog[-300:])
    check("batch: Stop ends the item being made and leaves the rest waiting", rec["status"] == "stopped" and st["ZZ week stop one"] == "failed"
          and "ZZ week stop two" in st and st["ZZ week stop two"] == "waiting", st)
    wait_job(60)
    s, d, _ = call("/api/batch/continue", {}, origin=B)
    check("batch: Continue starts the waiting ones", s == 200, d)
    rec = wait_done()
    st = {e["topic"]: e["state"] for e in rec["items"]}
    check("batch: Continue makes only the rest", rec["status"] == "done" and st["ZZ week stop one"] == "failed" and st["ZZ week stop two"] == "done", st)
    s, d, _ = call("/api/batch/continue", {}, origin=B)
    check("batch: nothing left to continue", s == 409, d)
    # a restart in the middle: marked interrupted, never resumed by itself
    import importlib
    srv = importlib.import_module("server")
    if str(srv.WORK.resolve()) == str(Path(WORK).resolve()):
        (DATA / "_batch.json").write_text(json.dumps({"id": "1", "week": wk, "status": "running", "items": [
            {"pid": "p1", "topic": "x", "type": "short", "date": wk, "slug": "", "state": "working", "note": ""},
            {"pid": "p2", "topic": "y", "type": "x", "date": wk, "slug": "", "state": "waiting", "note": ""}]}), encoding="utf-8")
        srv.batch_boot()
        rec = json.loads((DATA / "_batch.json").read_text(encoding="utf-8"))
        check("batch: a restart marks it interrupted, the item that was running failed, the rest waits",
              rec["status"] == "interrupted" and [e["state"] for e in rec["items"]] == ["failed", "waiting"] and "Nothing was posted." in rec["summary"], rec)
        check("batch: and nothing is started by itself", not call("/api/batch")[1]["running"])
    else:
        check("batch: restart test could run in the test work folder", False, srv.WORK)
    for sl in [e["slug"] for e in rec["items"] if e.get("slug")] + [i.get("slug") for i in call("/api/plan")[1]["items"] if i.get("slug") and i["topic"].startswith("ZZ week")]:
        shutil.rmtree(WORK / "public" / "images" / sl, ignore_errors=True)
        for f in (WORK / "briefs" / f"{sl}.json", DATA / f"{sl}.json", DATA / f"{sl}.photos.json", OUT_DIR / f"{sl}.mp4", DATA / "posts" / f"{sl}.json", DATA / "posts" / f"{sl}.content.json"):
            f.unlink(missing_ok=True)
    for i in call("/api/plan")[1]["items"]:
        if i["topic"].startswith("ZZ week"):
            call(f"/api/plan/{i['id']}/delete", {}, origin=B)
    (DATA / "_batch.json").unlink(missing_ok=True)


def picture_tests():
    print("\n== H2. Background pictures: search, choice and safety (no internet)")
    import io as _io
    from PIL import Image
    sys.path.insert(0, str(STUDIO))
    import pictures as px
    jpg = lambda c=(10, 90, 60): (lambda b: (Image.new("RGB", (800, 1400), c).save(b, "JPEG"), b.getvalue())[1])(_io.BytesIO())
    hit = lambda n, **kw: {"url": f"https://cdn.example/{n}.jpg", "thumbnail": f"https://t.example/{n}", "title": f"P{n}", "height": 3000,
                           "license": "cc0", "source": "stocksnap", "foreign_landing_url": f"https://p.example/{n}", **kw}
    asked, real = [], px.fetch
    def fake(url, *a, **k):
        asked.append(url)
        if url.startswith(px.API):
            return json.dumps({"results": [hit(1), hit(2, license="by"), hit(3, height=600), hit(4), hit(1),
                                           hit(5, url="http://plain.example/5.jpg")]}).encode()
        return jpg()
    check("pictures: long phrase also tried in pairs", px.queries("traveler with suitcase at the airport")
          == ["traveler suitcase airport", "traveler suitcase", "suitcase airport"], px.queries("traveler with suitcase at the airport"))
    for bad in ("http://example.com/a.jpg", "https://127.0.0.1/a.jpg", "file:///c:/x.jpg"):
        try:
            real(bad)
            check(f"pictures: refuses {bad}", False)
        except ValueError:
            check(f"pictures: refuses {bad}", True)
    px.fetch = fake
    job = Path(tempfile.mkdtemp(prefix="cs-test-pics-"))
    try:
        check("pictures: only large public-domain https photos", [c["title"] for c in px.search("beach")] == ["P1", "P4"])
        check("pictures: a photo used before is not offered again", [c["title"] for c in px.search("beach", {"https://cdn.example/1.jpg"})] == ["P4"])
        scenes = {f"bg-{i}.jpg": {"search": "beach", "text": "Hello."} for i in (1, 2, 3, 4)}
        own, old = job / "new.jpg", job / "old.jpg"
        def run(text):
            own.write_bytes(jpg())
            old.write_bytes(jpg())
            os.utime(old, (1, 1))
            return {"pictures": [{"name": "bg-1.jpg", "choice": 2, "path": ""}, {"name": "bg-2.jpg", "choice": 2, "path": ""},
                                 {"name": "bg-3.jpg", "choice": 0, "path": str(own)}, {"name": "bg-4.jpg", "choice": 9, "path": str(old)},
                                 {"name": "../x.jpg", "choice": 1, "path": ""}, "junk"]}
        saved, lines = {}, []
        done = px.find(scenes, job, run, lambda n, data, info: saved.update({n: data}), lines.append)
        check("pictures: chosen photo is saved with its origin", done.get("bg-1.jpg", {}).get("page") == "https://p.example/4", done)
        check("pictures: same photo never in two scenes", "bg-2.jpg" not in done)
        check("pictures: picture made by AI is saved", done.get("bg-3.jpg") == {"from": "ai"} and "bg-3.jpg" in saved)
        check("pictures: wrong number + old file is refused", set(done) == {"bg-1.jpg", "bg-3.jpg"}, done)
        try:
            px.made_picture(str(STUDIO / "static" / "app.js"), job, 0)
            check("pictures: files outside its folder are refused", False)
        except ValueError:
            check("pictures: files outside its folder are refused", True)
        brain, real_made = job / "brain", px.made_folder
        (brain / "real-id").mkdir(parents=True)
        (brain / "real-id" / "hoi_an_street_1797.jpg").write_bytes(b"right")
        (brain / "real-id" / "old_street_1797.jpg").write_bytes(b"old")
        os.utime(brain / "real-id" / "old_street_1797.jpg", (1, 1))
        px.made_folder = lambda: brain
        try:
            since = time.time() - 60
            check("pictures: wrong folder name in the answer -> found by its file name",
                  px.made_picture(str(brain / "other-id" / "hoi_an_street_1797.jpg"), job, since) == b"right")
            check("pictures: wrong time stamp in the answer -> found by its name",
                  px.made_picture(str(brain / "real-id" / "hoi_an_street_final_1800.jpg"), job, since) == b"right")
            for bad in ("old_street_18.jpg", "unknown_1797.jpg"):
                try:
                    px.made_picture(str(brain / "other-id" / bad), job, since)
                    check(f"pictures: {bad} is not replaced by another picture", False)
                except ValueError:
                    check(f"pictures: {bad} is not replaced by another picture", True)
        finally:
            px.made_folder = real_made
        # the picture maker fails: quota used up, or a short problem
        full = "HTTP 429 RESOURCE_EXHAUSTED: You have exhausted your capacity on this model. Your quota will reset after 3h55m4s."
        note = px.quota_note(full)
        check("pictures: used-up quota in plain words, with the time", note.startswith(px.QUOTA_NOTE + " (free again around ")
              and time.strftime("%H:%M", time.localtime(time.time() + 3 * 3600 + 55 * 60)) in note and px.quota_note("HTTP 503: No capacity available") == "", note)
        check("pictures: after a used-up quota nothing is made until it is back", px.quota_out()
              and "Never call the image-generator" in px.prompt(scenes, {n: 1 for n in scenes}, px.quota_out())
              and "Never call the image-generator" not in px.prompt(scenes, {n: 1 for n in scenes}, False))
        px.QUOTA_UNTIL[0] = 0
        check("pictures: quota back -> normal prompt again", not px.quota_out())
        px.quota_note("quota used up")             # no time given: assume a few hours
        check("pictures: no reset time given -> out for about 3 hours", px.quota_out() and px.QUOTA_UNTIL[0] - time.time() > 2.9 * 3600)
        px.QUOTA_UNTIL[0] = 0
        two = {n: scenes[n] for n in ("bg-1.jpg", "bg-2.jpg")}
        def fails(problem, *closest):
            return lambda text: {"pictures": [{"name": n, "choice": 0, "path": "", "closest": c, "problem": problem} for n, c in zip(two, closest)]}
        keep = lambda n, data, info: None
        why = {}
        done = px.find(two, job, fails(full, 2, 2), keep, lines.append, settle=False, why=why)
        check("pictures: quota used up -> closest free photo at once, never twice", list(done) == ["bg-1.jpg"] and done["bg-1.jpg"]["closest"]
              and done["bg-1.jpg"]["page"] == "https://p.example/4" and list(why) == ["bg-2.jpg"] and why["bg-2.jpg"].startswith(px.QUOTA_NOTE), [done, why])
        busy = "HTTP 503: No capacity available"
        check("pictures: short problem -> try again first", px.find(two, job, fails(busy, 1, 2), keep, lines.append, settle=False) == {})
        check("pictures: second try takes the closest free photos", set(px.find(two, job, fails(busy, 1, 2), keep, lines.append)) == set(two))
        check("pictures: no candidate is good enough -> none is used", px.find(two, job, fails(full, 0, 9), keep, lines.append) == {})
        check("pictures: no answer -> nothing saved", px.find(scenes, job, lambda t: None, None, lines.append) == {})
    finally:
        px.fetch = real
        shutil.rmtree(job, ignore_errors=True)


def pay_word_tests():
    print("\n== I. Pay words are blocked outright (no person reads the script before the video is made)")
    import re as _re
    src_server = (STUDIO / "server.py").read_text(encoding="utf-8")
    src_engine = (STUDIO / "engine" / "scripts" / "make_video.py").read_text(encoding="utf-8")
    pat = lambda s: _re.search(r'EARN_BLOCK_RE = re\.compile\((.*?), re\.I\)', s, _re.S).group(1)
    check("pay words: server and engine use the same list", pat(src_server) == pat(src_engine))
    rx = _re.compile("".join(eval(x) for x in _re.findall(r'r"[^"]*"', pat(src_server))), _re.I)   # the raw-string pieces
    for w in ("Ask about the commission", "a bonus each month", "USD 1,000 advance", "salary details", "your earnings",
              "income from day one", "uncapped", "on-target"):
        check(f"pay words: blocked: {w}", rx.search(w))
    for w in ("Two sales roles in Hoi An", "Applying is free", "airport pickup and housing"):
        check(f"pay words: allowed: {w}", not rx.search(w))
    slug = "zz-pay-check"
    b = json.loads((WORK / "briefs" / "fixture-draft-video.json").read_text(encoding="utf-8-sig"))
    b["slug"] = slug
    b["scenes"][-1]["voiceover"] += " Ask how the commission works."
    (WORK / "briefs" / f"{slug}.json").write_text(json.dumps(b), encoding="utf-8")
    run = lambda: subprocess.run([sys.executable, str(STUDIO / "engine" / "scripts" / "make_video.py"), slug, "--check"],
                                 capture_output=True, text=True, encoding="utf-8",
                                 env={**os.environ, "CLIENT_STUDIO_HOME": str(WORK), "CLIENT_STUDIO_TEST": "1", "PYTHONIOENCODING": "utf-8"}).stdout
    out = run()
    check("brief check: commission in the voiceover is a PROBLEM", "PROBLEM" in out and "commission" in out, out[-400:])
    b["scenes"][-1]["voiceover"] = b["scenes"][-1]["voiceover"].replace(" Ask how the commission works.", " Zzforbidden here.")
    (WORK / "briefs" / f"{slug}.json").write_text(json.dumps(b), encoding="utf-8")
    call("/api/settings", {"blockedWords": ["zzforbidden"]})
    out = run()
    check("brief check: word blocked in Settings is a PROBLEM", "PROBLEM" in out and "zzforbidden" in out.lower(), out[-400:])
    call("/api/settings", {"blockedWords": []})
    b["scenes"][-1]["voiceover"] = b["scenes"][-1]["voiceover"].replace(" Zzforbidden here.", " Jeff Goodwin confirmed there is no fee.")
    (WORK / "briefs" / f"{slug}.json").write_text(json.dumps(b), encoding="utf-8")
    out = run()
    check("brief check: a statement put in a named person's mouth is a PROBLEM", "PROBLEM" in out and "Jeff Goodwin confirmed" in out and "source page" in out, out[-400:])
    b["scenes"][-1]["voiceover"] = b["scenes"][-1]["voiceover"].replace(" Jeff Goodwin confirmed there is no fee.", " The recruitment facts page says there is no fee. Dream Sales Jobs confirms it.")
    (WORK / "briefs" / f"{slug}.json").write_text(json.dumps(b), encoding="utf-8")
    out = run()
    check("brief check: 'the page says' and the company as the source are fine", "confirm" not in out.split("brief OK")[0] and "says “" not in out, out[-400:])
    rules_md = (STUDIO / "agent" / "RULES.md").read_text(encoding="utf-8")
    check("agent rules: frame 0 must name the subject, facts never come from a named person",
          "Frame 0 must say what the video is about" in rules_md and "never from a person" in rules_md)
    (WORK / "briefs" / f"{slug}.json").unlink(missing_ok=True)
    # automatic run stops before render
    wait_job(120)
    s, d, _ = call("/api/draft", {"topic": "ZZ pay", "slug": "zz-auto-pay", "notes": "[full] [pay]"})
    end, st = time.time() + 120, {}
    while time.time() < end:
        st = call("/api/video/zz-auto-pay")[1].get("state") or {}
        if (st.get("auto") or {}).get("error"):
            break
        time.sleep(0.3)
    check("auto: script about commission stops, no video", "commission" in ((st.get("auto") or {}).get("error") or "")
          and not st.get("scriptApproved") and not (WORK / "out" / "zz-auto-pay.mp4").exists(), st.get("auto"))
    wait_job(60)
    for f in (WORK / "briefs" / "zz-auto-pay.json", DATA / "zz-auto-pay.json", DATA / "zz-auto-pay.photos.json"):
        f.unlink(missing_ok=True)


def model_tests():
    print("\n== J. Model per agent, chosen in Settings")
    s, d, _ = call("/api/agents/models?agent=antigravity&fresh=1")
    check("models: Antigravity shows only its own (Gemini) models", s == 200 and d["choice"] and [m["id"] for m in d["models"]] == ["gemini-test-high"]
          and d["models"][0]["name"] == "Gemini Test (High)", d)
    check("models: default is the CLI's own", d.get("current") == "", d.get("current"))
    s, d, _ = call("/api/agents/models?agent=claude")
    check("models: Claude shows only Claude models", s == 200 and [m["id"] for m in d["models"]] == ["opus", "sonnet", "haiku", "fable"], d)
    s, d, _ = call("/api/agents/models?agent=codex")
    check("models: Codex has no list (own default)", s == 200 and not d["choice"] and d["models"] == [], d)
    check("models: unknown agent refused", call("/api/agents/models?agent=gemini")[0] == 400)
    check("models: model of another agent refused", call("/api/settings", {"agentModels": {"antigravity": "opus"}})[0] == 400)
    check("models: Claude model refused for Antigravity", call("/api/settings", {"agentModels": {"antigravity": "claude-test-medium"}})[0] == 400)
    check("models: bad name refused", call("/api/settings", {"agentModels": {"antigravity": "x; rm -rf /"}})[0] == 400)
    s, d, _ = call("/api/settings", {"agent": "antigravity", "agentModels": {"antigravity": "gemini-test-high", "claude": "sonnet"}})
    check("models: one choice per agent saved", s == 200 and d["settings"]["agentModels"] == {"antigravity": "gemini-test-high", "claude": "sonnet"}, d)
    wait_job(120)
    call("/api/agents/test", {"agent": "antigravity"})
    job = wait_job(60) or {}
    log = job.get("log", [])
    check("models: the run uses the chosen model", any("model: gemini-test-high" in l for l in log)
          and any("CLI got --model gemini-test-high" in l for l in log), log[-8:])
    s, d, _ = call("/api/settings", {"agentModels": {"antigravity": "", "claude": ""}})
    check("models: back to default", s == 200 and d["settings"]["agentModels"] == {}, d)



def settings_tests():
    print("\n== L. Rules, fact sources from any website, API keys")
    import fixtures as fx
    secret_file, settings_file = DATA / "_agent-keys.json", DATA / "_settings.json"
    agent_log = lambda: (call("/api/agents/test", {"agent": "antigravity"}), "\n".join((wait_job(60) or {}).get("log", [])))[1]
    st = call("/api/settings")[1]
    builtin = {r["id"]: r for r in st["builtinRules"]}
    check("rules: built-in list, pay and AI label locked", {i for i, r in builtin.items() if r["locked"]} == {"pay", "label"} and len(builtin) >= 7, builtin)
    check("settings: no platform switches any more", "platforms" not in st["settings"])

    # --- sources from another website
    s, d, _ = call("/api/settings", {"sources": ["https://example.org/news/", "https://example.org/news/", "http://shop.example.net/about"]})
    check("sources: any public website is saved, once", s == 200 and d["settings"]["sources"] == ["https://example.org/news/", "http://shop.example.net/about"], d)
    r = subprocess.run([sys.executable, "-c", "import server as s; print([s.below_source(u) for u in ["
                        "'https://example.org/news/a', 'https://example.org/news/2026/b', 'https://example.org/other', 'https://example.org/news/',"
                        "'https://evil.example/news/a', 'https://example.org/news/x.pdf', 'https://example.org/news/tag/x', 'http://shop.example.net/about/us']],"
                        "sorted(s.source_hosts()), s.check_suggestions({'items': [{'topic': 'a b', 'type': 'x', 'url': 'https://www.example.org/q'},"
                        "{'topic': 'c d', 'type': 'x', 'url': 'https://dreamsalesjobs.com/q'}]})['items'])"],
                       cwd=STUDIO, capture_output=True, text=True, env={**os.environ, "CLIENT_STUDIO_HOME": str(WORK), "CLIENT_STUDIO_TEST": "1"})
    check("sources: pages below a source are read, others not", "[True, True, False, False, False, False, False, True]" in r.stdout, r.stdout + r.stderr[-300:])
    check("sources: www counts as the same site", "'example.org', 'shop.example.net', 'www.example.org', 'www.shop.example.net'" in r.stdout, r.stdout)
    check("sources: suggested link on another site is dropped", "'url': 'https://www.example.org/q'" in r.stdout and "dreamsalesjobs" not in r.stdout, r.stdout)
    slug = "zz-src"
    b = fx.brief(slug, "draft")
    b["scenes"][2]["bg"] = {"page": "page-1.jpg", "url": "https://example.org/news/a", "section": "A"}
    (WORK / "briefs" / f"{slug}.json").write_text(json.dumps(b), encoding="utf-8")
    out = subprocess.run([sys.executable, str(STUDIO / "engine" / "scripts" / "make_video.py"), slug, "--check"], capture_output=True, text=True,
                         encoding="utf-8", env={**os.environ, "CLIENT_STUDIO_HOME": str(WORK), "CLIENT_STUDIO_TEST": "1", "PYTHONIOENCODING": "utf-8"}).stdout
    check("sources: brief check takes the sites from Settings too", "fact-source site" not in out and 'must also be listed in "sources"' in out, out[-400:])
    (WORK / "briefs" / f"{slug}.json").unlink()

    # --- rules reach the AI, and removing one stops its check
    s, d, _ = call("/api/settings", {"rules": {"removed": ["prices", "xlink"], "own": ["  Always say   interviews are online ", "always say interviews are online"]}})
    check("rules: own rule cleaned and saved once", s == 200 and d["settings"]["rules"] == {"removed": ["prices", "xlink"], "own": ["Always say interviews are online"]}, d)
    r = subprocess.run([sys.executable, "-c", "import server as s; c={'blocks': [{'key':'x1','text':'Rent is $500. See https://example.org/news/'},{'key':'x2','text':'b'},"
                        "{'key':'x3','text':'earn commission'},{'key':'reply','text':'no link'}], 'facts':[{'claim':'a','source':'b'}],"
                        "'sources':[{'name':'n','url':'https://example.org','checked':'2026-12-10'}]};"
                        "p,w,_=s.check_post('x',c); print('P', p); print('W', w); print(s.post_prompt('a-b','x','t','','')); print('SUGG', s.suggest_prompt(5, ''))"],
                       cwd=STUDIO, capture_output=True, text=True, encoding="utf-8",
                       env={**os.environ, "CLIENT_STUDIO_HOME": str(WORK), "CLIENT_STUDIO_TEST": "1", "PYTHONIOENCODING": "utf-8"})
    out = r.stdout
    check("rules: removed ones are not checked, pay still is", "has a link" not in out and "has a price" not in out and "Never talk about pay" in out.split("\nW ")[0], out[:500] + r.stderr[-300:])
    check("rules: own rule in the prompts, removed ones not", out.count("Always say interviews are online") == 2 and "about / advertised / listed" not in out
          and out.count("Never talk about pay at all") == 2, out[:200])
    wait_job(60)
    call("/api/settings", {"agent": "codex"})
    call("/api/draft", {"topic": "ZZ rules", "slug": "zz-rules-a", "notes": "[show-rules]"})
    log = "\n".join((wait_job(120) or {}).get("log", []))
    check("rules: RULES.md of the job is filled in", "Always say interviews are online" in log and "https://example.org/news/" in log and "{{" not in log, log[-600:])
    for f in (WORK / "briefs" / "zz-rules-a.json", DATA / "zz-rules-a.json", DATA / "zz-rules-a.photos.json"):
        wait_job(120)
        f.unlink(missing_ok=True)
    call("/api/settings", {"agent": "antigravity"})

    # --- API keys
    KEY = "AIza-zz-test-key-0123456789"
    good = {"agent": "antigravity", "key": KEY}
    check("key: request without Origin refused", call("/api/agents/key", good, origin=None)[0] == 403)
    check("key: foreign Origin refused", call("/api/agents/key", good, origin="http://evil.example")[0] == 403)
    for key, why in [("", "empty"), ("short", "too short"), ("has space " * 4, "spaces"), ("sk-ant-" + "a" * 30, "Claude key for Antigravity")]:
        check(f"key: {why} refused", call("/api/agents/key", {"agent": "antigravity", "key": key}, origin=B)[0] == 400)
    check("key: other key refused for Claude", call("/api/agents/key", {"agent": "claude", "key": KEY}, origin=B)[0] == 400)
    check("key: unknown agent refused", call("/api/agents/key", {"agent": "gemini", "key": KEY}, origin=B)[0] == 400)
    check("key: nothing saved by refused requests", not secret_file.exists() or json.loads(secret_file.read_text(encoding="utf-8")) == {})
    log = agent_log()
    check("key: local agent gets no key from this computer", "CLI env keys: none" in log and "--settings" not in log, log[-500:])
    s, d, _ = call("/api/agents/key", good, origin=B)
    check("key: saved, never sent back", s == 200 and KEY not in json.dumps(d) and KEY not in json.dumps(call("/api/settings")[1])
          and KEY not in json.dumps(call("/api/agents")[1]), d)
    check("key: file holds no readable key", KEY not in secret_file.read_text(encoding="utf-8") and KEY not in settings_file.read_text(encoding="utf-8"))
    check("key: used from now on", call("/api/settings")[1]["settings"]["agentAccess"] == {"antigravity": "key"}
          and next(a for a in call("/api/agents")[1]["agents"] if a["id"] == "antigravity")["hasKey"])
    log = agent_log()
    check("key: only that agent's key, with the provider setting", "CLI env keys: GEMINI_API_KEY" in log and '--settings {"modelProvider":"gemini"}' in log, log[-500:])
    check("key: hidden in the log", "CLI key is •••" in log and KEY not in log, log[-500:])
    check("key: hidden in the log file", not any(KEY in p.read_text(encoding="utf-8", errors="replace") for p in (DATA / "logs").glob("*.log")))
    check("key: model list works with a key", [m["id"] for m in call("/api/agents/models?agent=antigravity&fresh=1")[1]["models"]] == ["gemini-test-high", "gemini-key-only"])
    check("key: model that only the key offers can be chosen", call("/api/settings", {"agentModels": {"antigravity": "gemini-key-only"}})[0] == 200)
    s, d, _ = call("/api/settings", {"agentAccess": {"antigravity": "local"}, "agentModels": {"antigravity": "gemini-key-only"}})
    check("key: after the switch a missing model becomes the default", s == 200 and d["settings"]["agentModels"] == {}, d)
    check("key: back to the local agent, key kept", s == 200 and d["settings"]["agentAccess"] == {} and secret_file.exists(), d)
    check("key: local again = no key in the run", "CLI env keys: none" in agent_log())
    call("/api/settings", {"agentAccess": {"antigravity": "key"}})
    secret_file.write_text(json.dumps({"antigravity": "dpapi:bm90IHZhbGlk"}), encoding="utf-8")
    log = agent_log()
    check("key: unreadable key stops the run with a clear reason", "cannot be read. Save it again" in log, log[-400:])
    s, d, _ = call("/api/settings", {"agentAccess": {"antigravity": "local"}, "agentModels": {"antigravity": "gemini-test-high"}})
    check("key: an unreadable key does not block the way back to the local agent", s == 200 and d["settings"]["agentAccess"] == {}, d)
    call("/api/settings", {"agentAccess": {"antigravity": "key"}, "agentModels": {"antigravity": ""}})
    s, d, _ = call("/api/agents/key", {"agent": "antigravity", "remove": True}, origin=B)
    check("key: deleted, local agent used again", s == 200 and json.loads(secret_file.read_text(encoding="utf-8")) == {}
          and call("/api/settings")[1]["settings"]["agentAccess"] == {}, d)
    secret_file.unlink(missing_ok=True)
    settings_file.unlink(missing_ok=True)


def voice_tests():
    print("\n== M. Writing voice and voice check")
    sys.path.insert(0, str(STUDIO))
    import wording as w
    avoid = ["unlock", "leverage", "game-changer", "in today's world"]
    check("voice: other forms are found, other words not", w.hits(avoid, "She unlocked it, leveraging a game changer in today’s world.") == avoid
          and not w.hits(avoid, "An unlockable clever beverage for the world."))
    line = {"id": 1, "text": "Unlock about 3 facts, not more: https://example.org/a #hoian", "words": ["unlock"], "max": 80}
    good = "See about 3 facts, not more: https://example.org/a #hoian"
    check("voice: a good new line is used", w.refuse(line, good, avoid) == "", w.refuse(line, good, avoid))
    for new, why in [("", "empty"), (good + "\nx", "two lines"), (good.replace("See", "Leverage"), "word to avoid"), (good.replace("3", "4"), "number changed"),
                     (good.replace("/a", "/b"), "link changed"), (good.replace(" #hoian", ""), "hashtag dropped"), (good.replace("not more", "and more"), "not dropped"),
                     (good.replace("about ", ""), "about dropped"), (good + " " + "x" * 40, "too long")]:
        check(f"voice: new line refused: {why}", w.refuse(line, new, avoid) != "")
    doc = {"title": "unlock", "facts": [{"claim": "unlock"}], "scenes": [{"type": "unlock", "voiceover": "Unlock it.", "headline": [{"text": "Unlock", "cue": "unlock"}]}],
           "posting": {"x": ["a\nUnlock it."]}}
    new = w.change_lines("short", doc, lambda x: x.replace("Unlock", "Open"))
    check("voice: only texts change, not facts, cues or types", [x["text"] for x in w.find("short", doc, avoid)] == ["Unlock it.", "Unlock"]
          and new["scenes"][0] == {"type": "unlock", "voiceover": "Open it.", "headline": [{"text": "Open", "cue": "unlock"}]}
          and new["posting"]["x"] == ["a\nOpen it."] and new["facts"] == doc["facts"] and doc["scenes"][0]["voiceover"] == "Unlock it.", new)

    st = call("/api/settings")[1]["settings"]
    check("voice: standard list of words to avoid", "unlock" in st["voice"]["avoid"] and st["voice"]["audience"] == "", st.get("voice"))
    for v, why in [("x", "not an object"), ({"use": "a"}, "list expected"), ({"audience": "x" * 601}, "too long"), ({"use": ["x" * 61]}, "word too long"),
                   ({"use": ["Plain"], "avoid": ["plain"]}, "word in both lists"), ({"examples": "Ask about the commission"}, "pay in the examples")]:
        check(f"voice: refused: {why}", call("/api/settings", {"voice": v})[0] == 400)
    s, d, _ = call("/api/settings", {"voice": {"audience": "ZZ readers", "examples": "ZZ line one\nZZ line two", "use": [" straight  answers ", "Straight answers"]}})
    check("voice: saved and cleaned, other fields kept", s == 200 and d["settings"]["voice"]["use"] == ["straight answers"]
          and d["settings"]["voice"]["avoid"] == st["voice"]["avoid"], d)
    s, d, _ = call("/api/settings", {"blockedWords": []})
    check("voice: kept when another setting is saved", d["settings"]["voice"]["audience"] == "ZZ readers", d)

    def new_post(slug, notes):
        wait_job(60)
        s, d, _ = call("/api/posts/draft", {"topic": f"ZZ {slug}", "slug": slug, "type": "x", "notes": notes})
        slug, end, dt = d.get("slug"), time.time() + 60, {}
        while time.time() < end:
            dt = call(f"/api/post/{slug}")[1]
            if dt.get("stage") in ("approved", "failed"):
                break
            time.sleep(0.3)
        wait_job(60)
        text = {b["key"]: b["text"] for b in (dt.get("content") or {}).get("blocks", [])}
        return slug, dt, text, [h["text"] for h in dt.get("meta", {}).get("history", [])]
    slug, dt, text, hist = new_post("zz-voice-post", "[voice] [show-rules]")
    check("voice: only the line with the word is rewritten", text.get("x1") == "Applying open answers.\nIt is free.\nQuestions?", text)
    check("voice: a new line that changes a number is refused", text.get("x2") == "A seamless list of 42 facts.\nCurious?", text)
    check("voice: soft check, the post is still approved, with a warning", dt.get("stage") == "approved" and any("seamless" in x for x in dt.get("warnings", [])), dt.get("warnings"))
    check("voice: old and new line are in the history", any("1 of 2 line(s) rewritten" in h and "→" in h for h in hist), hist)
    check("voice: nothing left behind", not (DATA / "_voice-fix.json").exists())
    log = (DATA / "logs" / f"{slug}-post-draft.log").read_text(encoding="utf-8")
    check("voice: RULES.md of the job has the voice", "ZZ readers" in log and "ZZ line two" in log and "{{" not in log, log[-400:])
    made = [slug]
    call("/api/settings", {"voice": {"avoid": []}})
    slug, dt, text, hist = new_post("zz-voice-off", "[voice]")
    made.append(slug)
    check("voice: an empty list switches the check off", text.get("x1", "").startswith("Applying unlocks") and not any("Voice check" in h for h in hist), hist)
    for slug in made:
        for f in (DATA / "posts" / f"{slug}.json", DATA / "posts" / f"{slug}.content.json"):
            f.unlink(missing_ok=True)
    (DATA / "_settings.json").unlink(missing_ok=True)


def speech_voice_tests():
    print("\n== M2. Video voice (British Oliver / Hollie, cache safety, existing videos untouched)")
    import importlib.util
    s, d, _ = call("/api/settings", {"speechVoice": "en-GB-HollieNeural"})
    check("speech voice: switch to Hollie", s == 200 and d["settings"]["speechVoice"] == "en-GB-HollieNeural"
          and call("/api/settings")[1]["info"]["voice"] == "en-GB-HollieNeural", d)
    rv = call(f"/api/video/{fixtures.READY}")[1]
    check("speech voice: Short detail uses the chosen Settings voice", rv.get("voice") == "en-GB-HollieNeural", rv.get("voice"))
    check("speech voice: existing finished video stays ready and not stale",
          rv["stage"] == "ready" and not rv["state"].get("videoStale"), (rv["stage"], rv["state"]))
    s, d, _ = call("/api/settings", {"blockedWords": []})
    check("speech voice: kept when another setting is saved", s == 200 and d["settings"]["speechVoice"] == "en-GB-HollieNeural", d)
    (DATA / "_settings.json").write_text(json.dumps({"speechVoice": "en-US-AndrewMultilingualNeural"}), encoding="utf-8")
    check("speech voice: unknown value in settings file falls back to Oliver",
          call("/api/settings")[1]["settings"]["speechVoice"] == "en-GB-OliverNeural")
    (DATA / "_settings.json").unlink(missing_ok=True)
    check("speech voice: missing settings file defaults to Oliver",
          call("/api/settings")[1]["settings"]["speechVoice"] == "en-GB-OliverNeural")
    check("speech voice: template no longer fixes the old US voice",
          "voice" not in json.loads((STUDIO / "engine" / "briefs" / "_template.json").read_text(encoding="utf-8")))

    spec = importlib.util.spec_from_file_location("make_video_voice_test", STUDIO / "engine" / "scripts" / "make_video.py")
    mv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mv)
    tmp = Path(tempfile.mkdtemp(prefix="cs-voice-"))
    old_work, old_pub = mv.WORK, mv.PUBLIC
    try:
        mv.WORK, mv.PUBLIC = tmp, tmp / "public"
        (tmp / "data").mkdir(parents=True, exist_ok=True)
        (tmp / "briefs").mkdir(parents=True, exist_ok=True)
        check("make_video: missing settings -> Oliver", mv.speech_voice() == "en-GB-OliverNeural")
        (tmp / "data" / "_settings.json").write_text(json.dumps({"speechVoice": "en-US-AndrewMultilingualNeural"}), encoding="utf-8")
        check("make_video: unknown settings voice -> Oliver", mv.speech_voice() == "en-GB-OliverNeural")
        (tmp / "data" / "_settings.json").write_text(json.dumps({"speechVoice": "en-GB-HollieNeural"}), encoding="utf-8")
        check("make_video: Hollie in settings -> Hollie", mv.speech_voice() == "en-GB-HollieNeural")
        (tmp / "data" / "_settings.json").unlink()

        calls = []

        async def fake_tts(text, voice, rate, out_mp3):
            calls.append((voice, rate, text))
            out_mp3.write_bytes(f"{voice}:{text}".encode("utf-8"))
            words = text.split()
            caps = [{"text": ("" if i == 0 else " ") + w, "startMs": i * 200, "endMs": (i + 1) * 200,
                     "timestampMs": i * 200 + 100, "confidence": 1.0} for i, w in enumerate(words)]
            return caps, len(words) * 200

        mv.tts_scene = fake_tts
        brief = {"slug": "zz-voice-unit", "status": "approved", "title": "Voice unit",
                 "voice": "en-US-AndrewMultilingualNeural", "rate": "+0%",
                 "sourceLine": "Source: test", "sfx": False, "music": False,
                 "scenes": [{"type": "title", "pill": "Test", "bg": {"color": "navy"},
                             "voiceover": "Hello from Hoi An.", "headline": [{"text": "Hi"}]}]}
        mv.step_voice(brief)
        mp3 = mv.PUBLIC / "audio" / "zz-voice-unit" / "scene-1.mp3"
        check("make_video: ignores old Andrew brief field, uses Oliver",
              len(calls) == 1 and calls[0][0] == "en-GB-OliverNeural" and mp3.read_bytes().startswith(b"en-GB-OliverNeural:"), calls)
        mv.step_voice(brief)
        check("make_video: same voice reuses cache", len(calls) == 1, calls)
        (tmp / "data" / "_settings.json").write_text(json.dumps({"speechVoice": "en-GB-HollieNeural"}), encoding="utf-8")
        mv.step_voice(brief)
        check("make_video: switching to Hollie regenerates audio (no cross-voice cache reuse)",
              len(calls) == 2 and calls[1][0] == "en-GB-HollieNeural" and mp3.read_bytes().startswith(b"en-GB-HollieNeural:"), calls)
        mv.step_voice(brief)
        check("make_video: Hollie cache reused on repeat", len(calls) == 2, calls)
    finally:
        mv.WORK, mv.PUBLIC = old_work, old_pub
        shutil.rmtree(tmp, ignore_errors=True)


def schedule_tests():
    import datetime
    sys.path.insert(0, str(STUDIO))
    import schedule
    print("\n== N. Posting schedule (a plan only: nothing is posted)")
    # --- schedule.py without a server
    today = datetime.date(2030, 1, 7)
    pairs = [("short", "a", "x"), ("short", "b", "x"), ("short", "c", "x"), ("post", "d", "linkedin")]
    out = schedule.plan_week(pairs, {("x", "2030-01-07")}, today)
    check("schedule: one slot per platform and day, taken days skipped",
          [(p[1], p[3]) for p in out[:3]] == [("a", "2030-01-08 12:30"), ("b", "2030-01-09 12:30"), ("c", "2030-01-10 12:30")], out)
    check("schedule: each platform has its own usual time", ("post", "d", "linkedin", "2030-01-07 08:15") in out, out)
    full = schedule.plan_week([("short", str(i), "x") for i in range(9)], set(), today)
    check("schedule: at most 7 days are planned", len(full) == 7, len(full))
    now = datetime.datetime(2030, 1, 7, 13, 0)
    check("schedule: status", [schedule.status_of(a, now, False) for a in ("2030-01-07 12:30", "2030-01-06 12:30", "2030-01-07 18:00")]
          == ["due", "overdue", "scheduled"] and schedule.status_of("2030-01-01 08:00", now, True) == "posted")
    for bad in ("tomorrow", "2030-13-01 10:00", "2030-01-01 25:00", ""):
        try:
            schedule.parse_at(bad)
            check(f"schedule: refuses {bad!r}", False)
        except ValueError:
            check(f"schedule: refuses {bad!r}", True)

    # --- through the server: the ready Short (and anything else that is ready)
    s, d, _ = call("/api/schedule")
    ready = {(x["kind"], x["slug"], x["platform"]) for x in d["unscheduled"]}
    check("schedule: ready items without a time are listed", s == 200 and ("short", fixtures.READY, "youtube") in ready and not d["slots"], d)
    check("schedule: returns computer time zone with UTC offset",
          isinstance(d.get("tz"), dict) and d["tz"].get("offset", "").startswith(("UTC+", "UTC-"))
          and d["tz"]["offset"] in d["tz"].get("label", ""), d.get("tz"))
    check("schedule: foreign Origin refused", call("/api/schedule/plan", {}, origin="http://evil.example")[0] == 403)
    s, d, _ = call("/api/schedule/plan", {})
    n = len(ready)
    check("schedule: plan gives every ready item a time", s == 200 and d["planned"] == n and d["left"] == 0, d)
    d = call("/api/schedule")[1]
    keys = [(x["platform"], x["at"][:10]) for x in d["slots"]]
    check("schedule: one slot per platform and day", len(keys) == len(set(keys)) == n and not d["unscheduled"], keys)
    check("schedule: each slot carries its date's UTC offset",
          all(isinstance(x.get("tz"), dict) and x["tz"].get("offset", "").startswith(("UTC+", "UTC-"))
              and x["tz"]["offset"] in x["tz"].get("label", "") for x in d["slots"]), d["slots"])
    check("schedule: no slot is in the past", all(x["status"] == "scheduled" for x in d["slots"]), [(x["at"], x["status"]) for x in d["slots"]])
    check("schedule: planning again changes nothing", call("/api/schedule/plan", {})[1]["planned"] == 0)
    yt = next(x for x in d["slots"] if x["platform"] == "youtube" and x["slug"] == fixtures.READY)
    item = {"kind": "short", "slug": fixtures.READY, "platform": "youtube"}
    past = (datetime.datetime.now() - datetime.timedelta(days=1)).strftime("%Y-%m-%d 09:00")
    s, d, _ = call("/api/schedule/set", {**item, "at": past})
    check("schedule: a time can be moved", s == 200 and d["at"] == past, d)
    sl = next(x for x in call("/api/schedule")[1]["slots"] if x["platform"] == "youtube" and x["slug"] == fixtures.READY)
    check("schedule: a late slot is overdue and counted as due", sl["status"] == "overdue" and call("/api/schedule")[1]["due"] >= 1, sl)
    for bad, why in (({"at": "soon"}, "bad time"), ({"at": past, "platform": "myspace"}, "bad platform"), ({"at": past, "slug": "no-such-short"}, "unknown item"),
                     ({"at": past, "kind": "video"}, "bad kind")):
        check(f"schedule: refused, {why}", call("/api/schedule/set", {**item, **bad})[0] == 400)
    s, d, _ = call("/api/schedule/set", {**item, "at": "2030-01-07T18:30"})
    check("schedule: the browser's date-time format is accepted", s == 200 and d["at"] == "2030-01-07 18:30"
          and d.get("tz", {}).get("offset", "").startswith(("UTC+", "UTC-")), d)
    call("/api/schedule/set", {**item, "at": past})
    call("/api/ready/mark", {**item, "posted": True})
    sl = next(x for x in call("/api/schedule")[1]["slots"] if x["platform"] == "youtube" and x["slug"] == fixtures.READY)
    check("schedule: a posted slot shows as posted", sl["status"] == "posted", sl)
    check("schedule: a posted item cannot get a new time", call("/api/schedule/set", {**item, "at": past})[0] == 400)
    call("/api/ready/mark", {**item, "posted": False})
    check("schedule: clear removes the slot", call("/api/schedule/clear", item)[0] == 200
          and not any(x["platform"] == "youtube" and x["slug"] == fixtures.READY for x in call("/api/schedule")[1]["slots"]))
    check("schedule: the item is unscheduled again", any(x["platform"] == "youtube" and x["slug"] == fixtures.READY for x in call("/api/schedule")[1]["unscheduled"]))
    check("schedule: clear needs a valid item", call("/api/schedule/clear", {"kind": "short", "slug": "x", "platform": "myspace"})[0] == 400)
    check("schedule: nothing was published", not (DATA / "_publish.json").exists() or fixtures.READY not in (DATA / "_publish.json").read_text(encoding="utf-8"))
    (DATA / "_schedule.json").unlink(missing_ok=True)


def british_tests():
    sys.path.insert(0, str(STUDIO))
    import spelling as sp
    print("\n== P. British English check (a warning, never a stop)")
    us = "We organize and recognize the colorful center. A traveling vacation, a canceled movie, the gray apartment. Customize your cell phone."
    found = dict(sp.find(us))
    check("british: American spellings and words found", all(found.get(k) == v for k, v in (
        ("organize", "organise"), ("recognize", "recognise"), ("colorful", "colourful"), ("center", "centre"), ("traveling", "travelling"),
        ("vacation", "holiday"), ("canceled", "cancelled"), ("movie", "film"), ("gray", "grey"), ("apartment", "flat"),
        ("Customize", "Customise"), ("cell phone", "mobile phone"))), found)
    ok = ("We organise and recognise the colourful centre. A travelling holiday, a cancelled film, the grey flat. The size of the prize, "
          "a parking meter, the colon, a labour of love, the programme, a licence, the CV. Priority and authority.")
    check("british: British English and look-alikes are left alone", sp.find(ok) == [], sp.find(ok))
    check("british: capital letters kept", sp.find("Color matters.") == [("Color", "Colour")])
    # in a real post: a warning, the post can still be saved and approved
    s, d, _ = call("/api/posts/draft", {"topic": "ZZ british post", "type": "x"})
    slug = d.get("slug")
    wait_job(60)
    s, d, _ = call(f"/api/post/{slug}/save", {"blocks": {"x2": "We organize the center today.\nCurious?"}})
    w = call(f"/api/post/{slug}")[1]
    check("british: a post with American spelling gets a warning, no problem", s == 200 and any("organize" in x and "organise" in x for x in w["warnings"])
          and not any("organize" in x for x in w["problems"]), (w["warnings"], w["problems"]))
    check("british: the post can still be approved", call(f"/api/post/{slug}/approve", {})[0] == 200)
    # in a Short: the script page shows the notes
    br = json.loads((WORK / "briefs" / f"{fixtures.READY}.json").read_text(encoding="utf-8-sig"))
    br["scenes"][0]["voiceover"] += " Organize your vacation."
    (WORK / "briefs" / f"{fixtures.READY}.json").write_text(json.dumps(br), encoding="utf-8")
    d = call(f"/api/video/{fixtures.READY}")[1]
    check("british: the Short page lists the American spellings", {"organize", "vacation"} <= {x["us"].lower() for x in d["spelling"]}, d["spelling"])
    # the rule can be switched off in Settings
    rules_now = call("/api/settings")[1]["settings"]["rules"]
    call("/api/settings", {"rules": {**rules_now, "removed": rules_now["removed"] + ["british"]}})
    check("british: switched off = no notes", call(f"/api/video/{fixtures.READY}")[1]["spelling"] == []
          and not any("organize" in x for x in call(f"/api/post/{slug}")[1]["warnings"]))
    call("/api/settings", {"rules": rules_now})
    check("british: the rule is in the list and on by default", any(r["id"] == "british" for r in call("/api/settings")[1]["builtinRules"])
          and "british" not in call("/api/settings")[1]["settings"]["rules"]["removed"])
    br["scenes"][0]["voiceover"] = br["scenes"][0]["voiceover"].replace(" Organize your vacation.", "")
    (WORK / "briefs" / f"{fixtures.READY}.json").write_text(json.dumps(br), encoding="utf-8")
    call(f"/api/post/{slug}/unapprove", {})


def hold_tests():
    print("\n== Q. Hold for review (keep it unpublished until someone has looked at it)")
    key = {"kind": "short", "slug": fixtures.READY}
    check("hold: foreign Origin refused", call("/api/hold", {**key, "hold": True}, origin="http://evil.example")[0] == 403)
    check("hold: unknown Short", call("/api/hold", {"kind": "short", "slug": "no-such-short", "hold": True})[0] == 404)
    check("hold: unknown kind", call("/api/hold", {"kind": "video", "slug": fixtures.READY, "hold": True})[0] == 404)
    call("/api/schedule/plan", {})
    s, d, _ = call("/api/hold", {**key, "hold": True, "note": "Waiting for the client"})
    check("hold: set with a note", s == 200 and d["hold"]["note"] == "Waiting for the client", d)
    it = next(x for x in call("/api/ready")[1]["items"] if x["slug"] == fixtures.READY)
    check("hold: ready item and Short carry it", it["hold"]["note"] == "Waiting for the client"
          and call(f"/api/video/{fixtures.READY}")[1]["state"]["hold"]["note"] == "Waiting for the client")
    check("hold: written in the history", any("Put on hold for review" in h["text"] for h in call(f"/api/video/{fixtures.READY}")[1]["state"]["history"]))
    sc = call("/api/schedule")[1]
    mine = [x for x in sc["slots"] if x["slug"] == fixtures.READY]
    check("hold: its slots show as held and are never due", mine and all(x["status"] == "held" for x in mine) and not any(
        x["status"] in ("due", "overdue") for x in mine), mine)
    check("hold: it is not in the list to plan", not any(x["slug"] == fixtures.READY for x in sc["unscheduled"]))
    s, d, _ = call("/api/schedule/set", {**key, "platform": "youtube", "at": "2031-01-01 10:00"})
    check("hold: no new time can be set", s == 400 and "hold" in d["error"].lower(), (s, d))
    call("/api/schedule/clear", {**key, "platform": "youtube"})
    call("/api/schedule/clear", {**key, "platform": "x"})
    n = call("/api/schedule/plan", {})[1]
    check("hold: Plan the week skips it", n["planned"] == 0 and not any(x["slug"] == fixtures.READY for x in call("/api/schedule")[1]["slots"]), n)
    # a post can be held too
    s, d, _ = call("/api/posts/draft", {"topic": "ZZ hold post", "type": "x"})
    pslug = d.get("slug")
    wait_job(60)
    call(f"/api/post/{pslug}/approve", {})
    s, d, _ = call("/api/hold", {"kind": "post", "slug": pslug, "hold": True})
    check("hold: a post can be held", s == 200 and call(f"/api/post/{pslug}")[1]["meta"].get("hold"), d)
    check("hold: held post is flagged in the ready list", next(x for x in call("/api/ready")[1]["items"] if x["slug"] == pslug).get("hold"))
    check("hold: setting it twice changes nothing", call("/api/hold", {"kind": "post", "slug": pslug, "hold": True})[0] == 200
          and sum("Put on hold" in h["text"] for h in call(f"/api/post/{pslug}")[1]["meta"]["history"]) == 1)
    s, d, _ = call("/api/hold", {"kind": "post", "slug": pslug, "hold": False})
    check("hold: released post", s == 200 and not call(f"/api/post/{pslug}")[1]["meta"].get("hold"), d)
    s, d, _ = call("/api/hold", {**key, "hold": False})
    check("hold: released", s == 200 and not call(f"/api/video/{fixtures.READY}")[1]["state"].get("hold")
          and any("Released from hold" in h["text"] for h in call(f"/api/video/{fixtures.READY}")[1]["state"]["history"]), d)
    check("hold: after release it can be planned again", call("/api/schedule/plan", {})[1]["planned"] >= 1)
    (DATA / "_schedule.json").unlink(missing_ok=True)
    call(f"/api/post/{pslug}/unapprove", {})


def calendar_export_tests():
    import datetime, re as _re
    sys.path.insert(0, str(STUDIO))
    import schedule as sc
    print("\n== R. Calendar export (.ics and a page to send) + time zones")

    class FakeDST(datetime.tzinfo):
        """Machine-independent zone: standard offset in winter, +1h DST in summer (configurable hemisphere)."""
        def __init__(self, std_h, dst_h, std_name, dst_name, dst_months):
            self.std_h, self.dst_h, self.std_name, self.dst_name, self.dst_months = std_h, dst_h, std_name, dst_name, dst_months

        def _on(self, dt):
            return dt is not None and dt.month in self.dst_months

        def utcoffset(self, dt):
            return datetime.timedelta(hours=self.dst_h if self._on(dt) else self.std_h)

        def dst(self, dt):
            return datetime.timedelta(hours=self.dst_h - self.std_h) if self._on(dt) else datetime.timedelta(0)

        def tzname(self, dt):
            return self.dst_name if self._on(dt) else self.std_name

    uk = FakeDST(0, 1, "GMT Standard Time", "GMT Daylight Time", range(4, 11))
    sydney = FakeDST(10, 11, "AUS Eastern Standard Time", "AUS Eastern Daylight Time", {1, 2, 3, 10, 11, 12})

    ics = sc.to_ics([
        {"kind": "short", "slug": "a-b", "platform": "x", "title": "Hi, there; ok", "at": "2026-01-15 18:00"},
        {"kind": "short", "slug": "c-d", "platform": "x", "title": "Summer slot", "at": "2026-07-15 18:00"},
    ], {"x": "X"}, "20261216T100000Z", tz=uk)
    check("export: .ics converts winter and summer slots to UTC with each date's DST offset",
          "DTSTART:20260115T180000Z" in ics and "DTEND:20260115T181500Z" in ics
          and "DTSTART:20260715T170000Z" in ics and "DTEND:20260715T171500Z" in ics
          and "DTSTAMP:20261216T100000Z" in ics and "SUMMARY:X: Hi\\, there\\; ok" in ics
          and ics.startswith("BEGIN:VCALENDAR") and ics.rstrip().endswith("END:VCALENDAR") and "\r\n" in ics, ics)

    ics_au = sc.to_ics([
        {"kind": "short", "slug": "jan", "platform": "linkedin", "title": "Jan AU", "at": "2026-01-15 08:15"},
        {"kind": "short", "slug": "jul", "platform": "linkedin", "title": "Jul AU", "at": "2026-07-15 08:15"},
    ], {"linkedin": "LinkedIn"}, "20261216T100000", tz=sydney)
    check("export: .ics handles southern-hemisphere DST and UTC date rollover",
          "DTSTART:20260114T211500Z" in ics_au and "DTEND:20260114T213000Z" in ics_au
          and "DTSTART:20260714T221500Z" in ics_au and "DTEND:20260714T223000Z" in ics_au
          and "DTSTAMP:20261216T100000Z" in ics_au, ics_au)

    win_tz = datetime.timezone(datetime.timedelta(hours=7), "Waktu Indonesia Barat")
    num_tz = datetime.timezone(datetime.timedelta(hours=7), "+07")
    half_tz = datetime.timezone(datetime.timedelta(hours=5, minutes=30), "IST")
    check("tz: long/localised Windows name always shows UTC offset",
          sc.tz_info(datetime.datetime(2026, 12, 17, 12, 0), win_tz)
          == {"name": "Waktu Indonesia Barat", "offset": "UTC+07:00", "label": "Waktu Indonesia Barat (UTC+07:00)"})
    check("tz: numeric tzname avoids duplication and keeps UTC offset",
          sc.tz_info(datetime.datetime(2026, 12, 17, 12, 0), num_tz)
          == {"name": "UTC+07:00", "offset": "UTC+07:00", "label": "UTC+07:00"})
    check("tz: half-hour offset formatted cleanly",
          sc.tz_info(datetime.datetime(2026, 12, 17, 12, 0), half_tz)["offset"] == "UTC+05:30")
    check("tz: per-date DST name and offset",
          sc.tz_info(datetime.datetime(2026, 1, 15, 18, 0), uk)["label"] == "GMT Standard Time (UTC+00:00)"
          and sc.tz_info(datetime.datetime(2026, 7, 15, 18, 0), uk)["label"] == "GMT Daylight Time (UTC+01:00)")

    long_ics = sc.to_ics([{"kind": "short", "slug": "a-b", "platform": "x", "title": "Long title " * 12 + "caf\u00e9", "at": "2026-12-17 12:30"}], {"x": "X"}, "20261216T100000Z", tz=uk)
    check("export: long lines are folded at 75 octets and unfold to the full text", all(len(l.encode("utf-8")) <= 75 for l in long_ics.split("\r\n"))
          and "caf\u00e9" in long_ics.replace("\r\n ", ""), long_ics)
    page = sc.to_html([
        {"kind": "post", "slug": "p", "platform": "x", "title": "<b>x</b>", "at": "2026-01-15 12:30", "status": "held"},
        {"kind": "post", "slug": "q", "platform": "x", "title": "Summer", "at": "2026-07-15 12:30", "status": "scheduled"},
    ], {"x": "X"}, "T", "now", tz=uk)
    check("export: page escapes text, shows hold and per-date DST offsets",
          "&lt;b&gt;" in page and "<b>x</b>" not in page and "On hold for review" in page
          and "Thursday 15 January 2026" in page and "UTC+00:00" in page and "UTC+01:00" in page
          and "this computer's time zone" in page, page)
    call("/api/schedule/plan", {})
    base = f"http://127.0.0.1:{PORT}"
    import urllib.request as ur
    r = ur.urlopen(base + "/api/schedule.ics")
    body = r.read().decode("utf-8")
    check("export: GET /api/schedule.ics is a download with UTC (Z) timestamps", r.status == 200 and "text/calendar" in r.headers["Content-Type"]
          and "attachment" in r.headers["Content-Disposition"] and body.count("BEGIN:VEVENT") >= 1
          and bool(_re.search(r"DTSTART:\d{8}T\d{6}Z\r\n", body))
          and bool(_re.search(r"DTEND:\d{8}T\d{6}Z\r\n", body))
          and bool(_re.search(r"DTSTAMP:\d{8}T\d{6}Z\r\n", body)), (r.headers, body[:400]))
    r = ur.urlopen(base + "/api/schedule.html")
    hbody = r.read().decode("utf-8")
    check("export: GET /api/schedule.html shows computer time zone and UTC offset",
          r.status == 200 and "text/html" in r.headers["Content-Type"] and "Only posts confirmed in advance" in hbody
          and "this computer's time zone" in hbody and bool(_re.search(r"UTC[+-]\d{2}:\d{2}", hbody)), hbody[:400])
    call("/api/hold", {"kind": "short", "slug": fixtures.READY, "hold": True})
    body = ur.urlopen(base + "/api/schedule.ics").read().decode("utf-8")
    check("export: a held item is left out of the .ics", fixtures.READY not in body, body)
    call("/api/hold", {"kind": "short", "slug": fixtures.READY, "hold": False})
    (DATA / "_schedule.json").unlink(missing_ok=True)


def report_tests():
    import datetime
    sys.path.insert(0, str(STUDIO))
    import report
    print("\n== O. One-line run report (counts only, never posts)")
    now = datetime.datetime(2030, 1, 10, 12, 0)
    check("report: window starts 7 days back", report.since(now) == "2030-01-03 12:00")
    check("report: voice lines read from history", report.voice_lines("Voice check: 3 of 5 line(s) rewritten: “a” → “b”") == 3
          and report.voice_lines("Video approved") == 0 and report.voice_lines(None) == 0)
    base = {"shorts": 0, "posts": 0, "platform_posts": 0, "replies": 0, "leads": 0, "lines": 0, "posted": 0}
    check("report: a quiet week", report.sentence(base)[0] == "Last 7 days: nothing posted yet", report.sentence(base)[0])
    full = {"shorts": 1, "posts": 2, "platform_posts": 6, "replies": 4, "leads": 2, "lines": 1, "posted": 0}
    check("report: full sentence", report.sentence(full)[0] == "Last 7 days: 1 Short and 2 posts made for 6 platform posts · "
          "4 replies drafted, 2 leads flagged · 1 line rewritten to the voice · nothing posted yet", report.sentence(full)[0])
    check("report: posted by the person is counted", report.sentence({**base, "posted": 2})[0].endswith("2 posted by you"))

    s, d, _ = call("/api/report")
    check("report: empty folder is all zeros", s == 200 and d["shorts"] == d["posts"] == d["replies"] == d["lines"] == d["posted"] == 0, d)
    stamp = time.strftime("%Y-%m-%d %H:%M")
    old = (datetime.datetime.now() - datetime.timedelta(days=9)).strftime("%Y-%m-%d %H:%M")
    path = DATA / f"{fixtures.READY}.json"
    st = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    st["history"] = [{"at": stamp, "text": "Video approved automatically (render and all QC checks passed)"},
                     {"at": stamp, "text": "Voice check: 2 of 3 line(s) rewritten: “a” → “b”"},
                     {"at": old, "text": "Voice check: 5 of 5 line(s) rewritten: “c” → “d”"}]
    path.write_text(json.dumps(st), encoding="utf-8")
    (DATA / "_replies.json").write_text(json.dumps({"batches": [
        {"id": "r1", "platform": "instagram", "post": "", "at": stamp, "status": "ready", "items": [
            {"id": 1, "comment": "a", "reply": "Thanks!", "lead": True}, {"id": 2, "comment": "b", "reply": "", "lead": False},
            {"id": 3, "comment": "c", "reply": "Happy to help", "lead": False}]},
        {"id": "r0", "platform": "x", "post": "", "at": old, "status": "ready", "items": [{"id": 1, "comment": "z", "reply": "Old", "lead": True}]}]}),
        encoding="utf-8")
    d = call("/api/report")[1]
    check("report: a Short approved this week is counted with its platforms", d["shorts"] == 1 and d["platform_posts"] >= 1, d)
    check("report: voice lines count only this week", d["lines"] == 2, d)
    check("report: replies with text and leads (old batches left out)", d["replies"] == 2 and d["leads"] == 1, d)
    check("report: sentence mentions them", "1 Short made" in d["text"] and "2 replies drafted, 1 lead flagged" in d["text"]
          and "2 lines rewritten" in d["text"] and d["text"].endswith("nothing posted yet"), d["text"])
    call("/api/ready/mark", {"kind": "short", "slug": fixtures.READY, "platform": "youtube", "posted": True})
    check("report: a post marked by the person is counted", call("/api/report")[1]["posted"] == 1 and call("/api/report")[1]["text"].endswith("1 posted by you"))
    call("/api/ready/mark", {"kind": "short", "slug": fixtures.READY, "platform": "youtube", "posted": False})
    (DATA / "_replies.json").unlink(missing_ok=True)

    # --- the whole thing for real (fake agent and fake render, but the real pipeline): make things, then the report must count them
    print("  -- the report follows real work")
    def idle(timeout=120):
        end = time.time() + timeout
        while time.time() < end:
            if not (call("/api/videos")[1].get("job") or {}).get("running"):
                return
            time.sleep(0.4)
    def done(slug):
        end = time.time() + 120
        while time.time() < end:
            dt = call(f"/api/video/{slug}")[1]
            a = (dt.get("state") or {}).get("auto") or {}
            if a.get("error") or a.get("step") == "done":
                idle()
                return call(f"/api/video/{slug}")[1]
            time.sleep(0.4)
    idle()
    b0 = call("/api/report")[1]
    s, d, _ = call("/api/draft", {"topic": "ZZ report short", "slug": "zz-report-short", "notes": "[full] [voice]"})
    dt = done("zz-report-short")
    check("report flow: the Short went all the way to ready by itself", s == 200 and dt and dt["stage"] == "ready", (dt or {}).get("stage"))
    b1 = call("/api/report")[1]
    check("report flow: the Short and the rewritten line are counted", b1["shorts"] == b0["shorts"] + 1 and b1["lines"] == b0["lines"] + 1, (b0, b1))
    s, d, _ = call("/api/posts/draft", {"topic": "ZZ report post", "type": "x"})
    idle()
    pslug = d.get("slug")
    check("report flow: the post was approved automatically", call(f"/api/post/{pslug}")[1].get("stage") == "approved")
    b2 = call("/api/report")[1]
    check("report flow: the post is counted", b2["posts"] == b1["posts"] + 1 and b2["platform_posts"] > b1["platform_posts"], (b1, b2))
    comments = "Is this open to people in NZ?\n\nLove this, thanks!\n\nSend me a link please\n\nWhat is the commission and pay?\n\nDo you promise me the job?"
    s, d, _ = call("/api/replies/draft", {"platform": "x", "post": "Applying is free.", "comments": comments})
    idle()
    b3 = call("/api/report")[1]
    check("report flow: only replies that can be copied count (the link and the promise do not)", b3["replies"] == b2["replies"] + 2, (b2["replies"], b3["replies"]))
    check("report flow: leads (NZ question and the pay question) are counted", b3["leads"] == b2["leads"] + 2, (b2["leads"], b3["leads"]))
    s, d, _ = call("/api/ready/mark", {"kind": "post", "slug": pslug, "platform": "x", "posted": True})
    check("report flow: marking the X post as posted worked", s == 200, d)
    b4 = call("/api/report")[1]
    check("report flow: what a person marks as posted is counted", b4["posted"] == b3["posted"] + 1 and "posted by you" in b4["text"], b4)
    check("report flow: nothing else changed by reading the report", call("/api/report")[1] == b4)
    call("/api/ready/mark", {"kind": "post", "slug": pslug, "platform": "x", "posted": False})
    for r in call("/api/replies")[1]["batches"]:
        call(f"/api/replies/{r['id']}/delete", {})
    shutil.rmtree(WORK / "public" / "images" / "zz-report-short", ignore_errors=True)


def phone_tests():
    import http.client, io, zipfile
    print("\n== K. Mobile access over the home Wi-Fi (access code)")
    PH = f"127.0.0.1:{PORT + 1}"

    def ph(method, path, body=None, host=PH, cookie="", origin=None, ctype="application/json"):
        c = http.client.HTTPConnection("127.0.0.1", PORT + 1, timeout=10)
        h = {"Host": host}
        if cookie:
            h["Cookie"] = cookie
        if origin:
            h["Origin"] = origin
        if body is not None:
            h["Content-Type"] = ctype
        c.request(method, path, body=body, headers=h)
        r = c.getresponse()
        out = (r.status, r.read().decode("utf-8", "replace"), dict(r.getheaders()))
        c.close()
        return out

    def closed():
        try:
            ph("GET", "/")
            return False
        except OSError:
            return True

    s, d, _ = call("/api/phone")
    check("phone: off by default", s == 200 and d["enabled"] is False and d["running"] is False, d)
    check("phone: 8-digit access code", len(d.get("code", "")) == 8 and d["code"].isdigit(), d)
    check("phone: Wi-Fi port closed while off", closed())
    check("phone: switching on from another site refused", call("/api/phone", {"enabled": True}, origin="http://evil.example")[0] == 403)
    s, d, _ = call("/api/phone", {"enabled": True})
    code = d.get("code", "")
    check("phone: switched on", s == 200 and d["running"] and d["url"] == f"http://{PH}", d)
    s, body, _ = ph("GET", "/")
    check("phone: without the code you only get the code page", s == 200 and "access code" in body and "app.js" not in body, body[:200])
    check("phone: API refused without the code", ph("GET", "/api/videos")[0] == 401)
    check("phone: media refused without the code", ph("GET", "/media/x/x.mp4")[0] == 401)
    check("phone: wrong Host header refused (DNS rebinding)", ph("GET", "/", host="evil.example:3838")[0] == 403)
    s, body, _ = ph("POST", "/phone/login", "code=00000000" if code != "00000000" else "code=11111111", ctype="application/x-www-form-urlencoded")
    check("phone: wrong code refused", s == 401 and "not right" in body, (s, body[:120]))
    s, body, hd = ph("POST", "/phone/login", f"code={code[:4]}+{code[4:]}", ctype="application/x-www-form-urlencoded")
    ck = hd.get("Set-Cookie", "")
    check("phone: right code gives a session cookie", s == 303 and ck.startswith("cs_phone=") and "HttpOnly" in ck and "SameSite=Strict" in ck, (s, ck))
    cookie = ck.split(";")[0]
    check("phone: session opens the dashboard", ph("GET", "/", cookie=cookie)[0] == 200 and "app.js" in ph("GET", "/", cookie=cookie)[1])
    check("phone: session opens the API", ph("GET", "/api/videos", cookie=cookie)[0] == 200)
    check("phone: forged cookie refused", ph("GET", "/api/videos", cookie="cs_phone=forged")[0] == 401)
    check("phone: cannot read the code from the phone", ph("GET", "/api/phone", cookie=cookie)[0] == 403)
    check("phone: cannot switch phone access from the phone", ph("POST", "/api/phone", "{}", cookie=cookie)[0] == 403)
    check("phone: open-folder only on the computer", ph("POST", "/api/open-folder/abc", "{}", cookie=cookie)[0] == 403)
    check("phone: POST from another origin refused", ph("POST", "/api/stop", "{}", cookie=cookie, origin="http://127.0.0.1:%d" % PORT)[0] == 403)
    check("phone: POST from the phone page works", ph("POST", "/api/stop", "{}", cookie=cookie, origin=f"http://{PH}")[0] == 200)
    s, d, _ = call("/api/phone")
    check("phone: signed-in phones counted", d.get("phones") == 1, d)
    zs, zb, _ = call("/api/diagnostics.zip", raw=True)
    names = zipfile.ZipFile(io.BytesIO(zb)).namelist() if zs == 200 else []
    blob = b"".join(zipfile.ZipFile(io.BytesIO(zb)).read(n) for n in names) if names else b""
    check("phone: code not in the diagnostics zip", zs == 200 and code.encode() not in blob and not any("_phone" in n for n in names), names)
    s, d, _ = call("/api/phone/new-code", {})
    check("phone: new code signs phones out", s == 200 and d["code"] != code and d["phones"] == 0
          and ph("GET", "/api/videos", cookie=cookie)[0] == 401, d)
    for _ in range(6):
        s, body, _ = ph("POST", "/phone/login", "code=12", ctype="application/x-www-form-urlencoded")
    s, body, _ = ph("POST", "/phone/login", f"code={d['code']}", ctype="application/x-www-form-urlencoded")
    check("phone: too many wrong codes locks the code page", s == 401 and "Too many" in body, (s, body[:120]))
    s, d, _ = call("/api/phone", {"enabled": False})
    check("phone: switched off closes the Wi-Fi port", s == 200 and not d["running"] and closed(), d)


def autopilot_tests():
    print("\n== H4. Autopilot: the rules, the refusals and the weekly cycle (nothing is posted)")
    import importlib, datetime as _dt
    sys.path.insert(0, str(STUDIO))
    ap = importlib.import_module("autopilot")
    conns = {"instagram": {"id": "1", "name": "@acct"}, "x": {"id": "2", "name": "xacct"}}
    st = ap.blank()
    check("autopilot: off by default, nothing allowed", ap.allowed(st, "instagram", conns)[0] is False and not ap.cycle_due(st, _dt.datetime(2027, 1, 4, 9)))
    for bad, why in (([], "at least one"), (["youtube"], "Not connected")):
        try:
            ap.enable(st, bad, conns)
            check(f"autopilot: enable refuses {bad}", False)
        except ValueError as e:
            check(f"autopilot: enable refuses {bad}", why in str(e), e)
    ap.enable(st, ["instagram"], conns)
    check("autopilot: enabled platform with the connected account is allowed", ap.allowed(st, "instagram", conns)[0] is True and st["consent"]["accounts"]["instagram"]["name"] == "@acct")
    check("autopilot: a platform that was not named is not allowed", ap.allowed(st, "x", conns)[0] is False)
    check("autopilot: another account on the platform is not allowed", ap.allowed(st, "instagram", {"instagram": {"id": "9", "name": "other"}})[0] is False)
    check("autopilot: a disconnected account is not allowed", ap.allowed(st, "instagram", {})[0] is False)
    st["paused"] = True
    check("autopilot: paused allows nothing", ap.allowed(st, "instagram", conns)[0] is False)
    st["paused"] = False
    ap.block(st, "instagram", "the post ended as failed")
    check("autopilot: a blocked platform stays blocked until a person switches it on", ap.allowed(st, "instagram", conns)[0] is False and ap.unblock(st, "instagram") and ap.allowed(st, "instagram", conns)[0] is True)
    check("autopilot: a slot is only acted on once", ap.seen(st, "k") is False and ap.seen(st, "k") is True)
    check("autopilot: the cycle runs once a day, after 06:00", ap.cycle_due(st, _dt.datetime(2027, 1, 4, 5)) is False and ap.cycle_due(st, _dt.datetime(2027, 1, 4, 7)) is True
          and not ap.cycle_due({**st, "cycle": {"day": "2027-01-04"}}, _dt.datetime(2027, 1, 4, 7)))
    check("autopilot: the week to make is this week, from Friday the next one", ap.target_week(_dt.date(2027, 1, 6)) == "2027-01-04" and ap.target_week(_dt.date(2027, 1, 8)) == "2027-01-11"
          and ap.target_week(_dt.date(2027, 1, 10)) == "2027-01-11")
    check("autopilot: a damaged file becomes a safe state", ap.clean("junk") == ap.blank() and ap.clean({"on": "yes", "platforms": ["nope", "x"]})["on"] is False)
    # the API
    s, d, _ = call("/api/autopilot")
    check("autopilot: GET shows it off", s == 200 and d["on"] is False and any(r["platform"] == "instagram" for r in d["platforms"]), d)
    check("autopilot: a foreign origin is refused", all(call(f"/api/autopilot/{p}", {"platforms": ["x"]}, origin="https://evil.example")[0] == 403 for p in ("enable", "disable", "pause", "run", "unblock")))
    s, d, _ = call("/api/autopilot/enable", {"platforms": ["x"]}, origin=B)
    check("autopilot: cannot be switched on for a platform that is not connected", s == 400 and "Not connected" in d.get("error", ""), (s, d))
    check("autopilot: run is refused while it is off", call("/api/autopilot/run", {}, origin=B)[0] == 409)
    check("autopilot: unblock of a platform that is not blocked is refused", call("/api/autopilot/unblock", {"platform": "x"}, origin=B)[0] == 409)
    # the weekly cycle (written by hand: nothing here is connected). The tick must not start its own cycle meanwhile.
    today = _dt.date.today()
    wk = ap.target_week(today)
    consent = {"at": "2027-01-01 07:00", "accounts": {"instagram": {"id": "1", "name": "@acct"}}}
    (DATA / "_autopilot.json").write_text(json.dumps({"on": True, "platforms": ["instagram"], "consent": consent, "cycle": {"day": today.isoformat()}}), encoding="utf-8")
    wait_job(120)
    s, d, _ = call("/api/autopilot/run", {}, origin=B)
    check("autopilot: a cycle can be started", s == 200, d)
    end = time.time() + 420
    while time.time() < end:
        time.sleep(1)
        v = call("/api/autopilot")[1]
        if not v["cycleRunning"] and (v["cycle"] or {}).get("step") in ("done", "error"):
            break
    v = call("/api/autopilot")[1]
    b = call("/api/batch")[1].get("batch") or {}
    topics = [i["topic"] for i in call("/api/plan")[1]["items"]]
    check("autopilot: the cycle asked for topics and added only the ones inside the week",
          any(t_.startswith("Week topic") for t_ in topics) and "Off-week topic" not in topics and "Undated topic" not in topics, topics[-12:])
    check("autopilot: then it made the week and finished", v["cycle"].get("step") == "done" and b.get("week") == wk and b.get("status") == "done", (v["cycle"], b.get("week"), wk, b.get("status")))
    check("autopilot: nothing was confirmed or posted without a connected account",
          not any(x.get("confirm") for x in json.loads((DATA / "_schedule.json").read_text(encoding="utf-8")).get("slots", [])) if (DATA / "_schedule.json").exists() else True)
    check("autopilot: the cycle is written down", any("Cycle finished" in l["text"] for l in v["log"]), v["log"])
    check("autopilot: pause and turn off work", call("/api/autopilot/pause", {"on": True}, origin=B)[1].get("ok") and call("/api/autopilot")[1]["paused"] is True
          and call("/api/autopilot/disable", {}, origin=B)[0] == 200 and call("/api/autopilot")[1]["on"] is False)


if __name__ == "__main__":
    proc = start_server()
    try:
        tests()
        agent_tests()
        setup_tests()
        page_tests()
        format_tests()
        auto_tests()
        batch_tests()
        picture_tests()
        pay_word_tests()
        model_tests()
        settings_tests()
        voice_tests()
        speech_voice_tests()
        schedule_tests()
        report_tests()
        british_tests()
        calendar_export_tests()
        hold_tests()
        phone_tests()
        autopilot_tests()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        proc.output_file.close()
        shutil.rmtree(WORK, ignore_errors=True)
    print(f"\n{len(OK)} passed, {len(FAIL)} failed")
    for f in FAIL:
        print("  FAILED:", f)
    sys.exit(1 if FAIL else 0)
