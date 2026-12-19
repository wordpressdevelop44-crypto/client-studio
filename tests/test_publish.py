"""Tests for publishing Shorts to Instagram and Facebook (publish.py, meta.py), against a pretend Meta on this computer.

Nothing reaches the internet, no real account or client data is used.
    python tests/test_publish.py
Exit code 0 = all passed.
"""
import io, json, os, shutil, subprocess, sys, tempfile, threading, time, urllib.error, urllib.parse, urllib.request, zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fake_meta
import fixtures

STUDIO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(STUDIO))
PORT = int(os.environ.get("CLIENT_STUDIO_TEST_PORT") or 3945)
META = PORT + 2
B, M = f"http://127.0.0.1:{PORT}", f"http://127.0.0.1:{META}"
WORK = Path(tempfile.mkdtemp(prefix="cs-publish-"))
DATA, SLUG, KEY = WORK / "data", fixtures.READY, f"short:{fixtures.READY}"
VIDEO = WORK / "out" / f"{SLUG}.mp4"
ENV = {**os.environ, "CLIENT_STUDIO_HOME": str(WORK), "CLIENT_STUDIO_PORT": str(PORT), "CLIENT_STUDIO_TEST": "1",
       "PYTHONIOENCODING": "utf-8", "CLIENT_STUDIO_OFFLINE": "1", "CLIENT_STUDIO_META_URL": M,
       "CLIENT_STUDIO_FAKE_RENDER": str(Path(__file__).resolve().parent / "fake_render.py"),
       "CLIENT_STUDIO_STARTUP_DIR": str(WORK / "startup"), "CLIENT_STUDIO_NOTIFY_LOG": str(WORK / "notify.log"),
       "CLIENT_STUDIO_TICK": "1", "CLIENT_STUDIO_AP_CYCLE": "0", "CLIENT_STUDIO_AP_RETRY": "2", "CLIENT_STUDIO_PHONE_HOST": "127.0.0.1", "CLIENT_STUDIO_PHONE_PORT": str(PORT + 1)}
IG, FB = "Check these first. #sales #hoian", "Check these first. Applying is free."
OK, FAIL = [], []


def check(name, cond, info=""):
    (OK if cond else FAIL).append(name)
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"   -> {str(info)[:500]}"))


def call(path, body=None, origin=B, base=B, raw=False, headers=None):
    h = {"Content-Type": "application/json", **(headers or {})}
    if origin and body is not None:
        h["Origin"] = origin
    req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(), headers=h)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            content, code = r.read(), r.status
    except urllib.error.HTTPError as e:
        content, code = e.read(), e.code
    return code, content if raw else json.loads(content or b"{}")


class Server:
    def start(self, **extra):
        self.out = open(WORK / "server-output.txt", "a", encoding="utf-8")
        self.proc = subprocess.Popen([sys.executable, str(STUDIO / "server.py")], env={**ENV, **extra}, cwd=str(STUDIO),
                                     stdout=self.out, stderr=subprocess.STDOUT)
        for _ in range(100):
            try:
                return urllib.request.urlopen(B + "/api/ready", timeout=2).read()
            except OSError:
                if self.proc.poll() is not None:
                    break
                time.sleep(0.2)
        raise SystemExit("server.py did not start:\n" + (WORK / "server-output.txt").read_text(encoding="utf-8"))

    def stop(self):
        self.proc.kill()
        self.proc.wait()
        self.out.close()


def steer(**b):
    call("/_test", b, base=M)


def meta():
    return call("/_test", base=M)[1]


def item():
    return next(x for x in call("/api/ready")[1]["items"] if x["slug"] == SLUG)


def view(pf):
    return item()["platforms"][pf].get("publish") or {}


def steady(do):
    """Windows: a file the server is using right now can refuse us for a moment."""
    for i in range(50):
        try:
            return do()
        except PermissionError:
            time.sleep(0.05)
    return do()


def records():
    p = DATA / "_publish.json"
    return json.loads(steady(lambda: p.read_text(encoding="utf-8"))).get(KEY, {}) if p.exists() else {}


def fresh(video=b"video one" * 500, **how):
    """Nothing published yet, a clean fake Meta."""
    for pf in ("instagram", "facebook"):
        if wait(pf).get("status") == "published":       # "posted" is noted just after "published": let the last test finish
            end = time.time() + 2
            while time.time() < end and not item()["platforms"][pf]["posted"]:
                time.sleep(0.05)
    steer(reset=True, **how)
    steady(lambda: (DATA / "_publish.json").unlink(missing_ok=True))
    steady(lambda: fixtures.write(DATA / "_posted.json", {}))
    steady(lambda: VIDEO.write_bytes(video))


def wait(pf, limit=25):
    """Wait until a platform is finished (any end state)."""
    end = time.time() + limit
    while time.time() < end:
        v = view(pf)
        if v.get("status") not in ("preparing", "uploading", "processing", "publishing"):
            return v
        time.sleep(0.05)
    return v


def prepare():
    return call("/api/publish/prepare", {"slug": SLUG})


def start(platforms=("instagram", "facebook"), cid=None, **captions):
    cid = cid or prepare()[1].get("confirmId")
    return call("/api/publish/start", {"confirmId": cid, "platforms": list(platforms),
                                       "captions": {"instagram": IG, "facebook": FB, **captions}})


def act(what, pf):
    return call(f"/api/publish/{what}", {"slug": SLUG, "platform": pf})


def posts(pf=None):
    return [p for p in meta()["posts"] if pf in (None, p["platform"])]


def happy_tests():
    print("\n== A. Publish to both platforms")
    fresh()
    s, d = prepare()
    check("prepare: both platforms with account and caption", s == 200 and d["platforms"]["instagram"]["caption"] == IG
          and d["platforms"]["facebook"]["account"] == "Test Page" and not d["problems"], d)
    check("prepare publishes nothing", not posts() and not records())
    check("preview shows the frozen copy", call(f"/api/publish/preview/{d['confirmId']}.mp4", raw=True) == (200, VIDEO.read_bytes()))
    check("preview: unknown id -> 404", call("/api/publish/preview/nope.mp4")[0] == 404)
    s, r = start(cid=d["confirmId"], instagram="My own words. #sales")
    check("start accepted", s == 200, r)
    a, b = wait("instagram"), wait("facebook")
    check("both published", a.get("status") == b.get("status") == "published", (a, b))
    p = {x["platform"]: x for x in posts()}
    check("exactly one post per platform", len(posts()) == 2 and len(p) == 2, p)
    check("edited Instagram caption was used", p["instagram"]["caption"] == "My own words. #sales", p)
    check("AI label on for both", all(x["ai"] == "true" for x in p.values()), p)
    check("whole video uploaded", all(x["size"] == VIDEO.stat().st_size for x in p.values()), p)
    check("fake Meta saw no wrong request", meta()["bad"] == [], meta()["bad"])
    time.sleep(0.3)
    it = item()
    check("links to the posts", view("instagram")["link"].startswith("https://www.instagram.com/reel/")
          and view("facebook")["link"].startswith("https://www.facebook.com/reel/"), (view("instagram"), view("facebook")))
    check("marked as posted", it["platforms"]["instagram"]["posted"] and it["platforms"]["facebook"]["posted"], it)
    check("upload copy removed", not list((DATA / "publish").glob("*.mp4")), list((DATA / "publish").glob("*")))
    check("confirmation works only once", start(cid=d["confirmId"])[0] == 409)
    check("published Short cannot be prepared again", prepare()[0] == 409)
    for pf in ("instagram", "facebook"):
        call("/api/ready/mark", {"kind": "short", "slug": SLUG, "platform": pf, "posted": False})
    check("still refused after Undo: same video", prepare()[0] == 409, prepare())
    check("no extra posts", len(posts()) == 2)


def hold_tests():
    print("\n== A2. Hold for review: nothing is published while it is held")
    fresh()
    s, d = call("/api/hold", {"kind": "short", "slug": SLUG, "hold": True, "note": "Jeff reviews it"})
    check("hold: set", s == 200 and d["hold"]["note"] == "Jeff reviews it", d)
    check("hold: shows on the ready item", item().get("hold", {}).get("note") == "Jeff reviews it", item().get("hold"))
    s, d = prepare()
    check("hold: Publish is refused before anything is prepared", s == 409 and "hold" in d["error"].lower(), (s, d))
    check("hold: nothing was posted or recorded", not posts() and not records())
    s, d = call("/api/hold", {"kind": "short", "slug": SLUG, "hold": False})
    check("hold: released", s == 200 and not item().get("hold"), d)
    s, d = prepare()
    check("hold: after release the same Short can be prepared", s == 200 and d.get("confirmId"), (s, d))
    cid = d["confirmId"]
    call("/api/hold", {"kind": "short", "slug": SLUG, "hold": True})
    s, r = start(cid=cid)
    check("hold: a confirmation made before the hold cannot be used", s == 409 and not posts(), (s, r))
    call("/api/hold", {"kind": "short", "slug": SLUG, "hold": False})
    check("hold: nothing was published in the whole test", not posts() and not records())


def at(minutes=0):
    import datetime
    return (datetime.datetime.now() + datetime.timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M")


def slot_of(pf="instagram"):
    return next((x for x in call("/api/schedule")[1]["slots"] if x["slug"] == SLUG and x["platform"] == pf), None)


def edit_slot(pf, **values):
    """Change a slot in the file, like the clock moving on."""
    f = DATA / "_schedule.json"
    doc = json.loads(steady(lambda: f.read_text(encoding="utf-8")))
    for x in doc["slots"]:
        if x["slug"] == SLUG and x["platform"] == pf:
            x.update(values)
    steady(lambda: f.write_text(json.dumps(doc), encoding="utf-8"))


def new_slot(minutes, pf="instagram"):
    steady(lambda: (DATA / "_schedule.json").unlink(missing_ok=True))
    return call("/api/schedule/set", {"kind": "short", "slug": SLUG, "platform": pf, "at": at(minutes)})


def auto_tests():
    print("\n== A3. Automatic posting: one confirmation per slot, posted at its time only if nothing changed")
    pack = WORK / "out" / f"{SLUG}-posting.md"
    original = pack.read_text(encoding="utf-8")
    ask = lambda what, **b: call(f"/api/publish/{what}", {"kind": "short", "slug": SLUG, "platform": "instagram", **b})
    fresh()
    steady(lambda: (DATA / "_schedule.json").unlink(missing_ok=True))
    s, d = ask("slot-preview")
    check("auto: a slot without a time cannot be confirmed", s == 409 and "time" in d["error"].lower(), (s, d))
    new_slot(60)
    s, d = ask("slot-preview")
    check("auto: preview shows account, caption and time, saves nothing", s == 200 and d["caption"] == IG and d["account"] and d["at"] and d["fp"]
          and not slot_of()["confirmed"] and not posts(), (s, d))
    import hashlib
    expected_fp = hashlib.sha256(json.dumps([KEY, "instagram", d["at"], hashlib.sha256(VIDEO.read_bytes()).hexdigest(), "1784", IG, "", ""],
                                            ensure_ascii=False).encode("utf-8")).hexdigest()
    check("auto: preview carries server time zone and keeps the confirmation fingerprint unchanged",
          isinstance(d.get("tz"), dict) and d["tz"].get("offset", "").startswith(("UTC+", "UTC-"))
          and d["tz"]["offset"] in d["tz"].get("label", "") and d["fp"] == expected_fp, (d.get("tz"), d["fp"], expected_fp))
    check("auto: foreign request without Origin refused", call("/api/publish/slot-confirm", {"kind": "short", "slug": SLUG, "platform": "instagram", "fp": d["fp"]}, origin=None)[0] == 403)
    check("auto: wrong fingerprint refused", ask("slot-confirm", fp="nope")[0] == 409 and not slot_of()["confirmed"])
    s, r = ask("slot-confirm", fp=d["fp"])
    check("auto: confirmed", s == 200 and slot_of()["confirmed"] and not slot_of().get("auto"), (s, r))
    check("auto: the fingerprint is not shown", "fp" not in json.dumps(call("/api/schedule")[1]["slots"]))
    time.sleep(3)
    check("auto: nothing is posted before its time", not posts() and not records())
    s, r = call("/api/schedule/set", {"kind": "short", "slug": SLUG, "platform": "instagram", "at": at(90)})
    check("auto: moving the time takes the confirmation back", s == 200 and not slot_of()["confirmed"], slot_of())
    ask("slot-cancel")

    # its time comes: posted once, by itself
    fresh()
    new_slot(0)
    s, d = ask("slot-preview")
    check("auto: a slot whose time has come is still previewed", s == 200, (s, d))
    check("auto: confirm", ask("slot-confirm", fp=d["fp"])[0] == 200)
    a = wait("instagram", 30)
    end = time.time() + 20
    while time.time() < end and not posts("instagram"):
        time.sleep(0.2)
    a = wait("instagram", 30)
    check("auto: posted by itself at its time", a.get("status") == "published" and len(posts("instagram")) == 1, (a, posts()))
    check("auto: the caption is the one that was confirmed", posts("instagram")[0]["caption"] == IG, posts())
    check("auto: nothing went to the other platform", not posts("facebook"))
    time.sleep(0.4)
    check("auto: slot shows posted and started", slot_of()["status"] == "posted" and (slot_of().get("auto") or {}).get("state") == "started", slot_of())
    time.sleep(3.5)
    check("auto: never posted twice", len(posts()) == 1, posts())

    # the text changed after confirming
    fresh()
    new_slot(60)
    d = ask("slot-preview")[1]
    ask("slot-confirm", fp=d["fp"])
    steady(lambda: pack.write_text(original.replace(IG, "Changed after I confirmed. #sales"), encoding="utf-8"))
    edit_slot("instagram", at=at(0))
    end = time.time() + 15
    while time.time() < end and not (slot_of().get("auto") or {}).get("state"):
        time.sleep(0.3)
    sl = slot_of()
    check("auto: a changed text is NOT posted", not posts() and (sl.get("auto") or {}).get("state") == "changed" and not sl["confirmed"], sl)
    steady(lambda: pack.write_text(original, encoding="utf-8"))

    # a hold takes the confirmation back
    fresh()
    new_slot(60)
    d = ask("slot-preview")[1]
    ask("slot-confirm", fp=d["fp"])
    call("/api/hold", {"kind": "short", "slug": SLUG, "hold": True})
    check("auto: a hold takes the confirmation back", slot_of()["status"] == "held" and not slot_of()["confirmed"], slot_of())
    edit_slot("instagram", at=at(0))
    time.sleep(3)
    check("auto: a held Short is not posted", not posts())
    call("/api/hold", {"kind": "short", "slug": SLUG, "hold": False})
    check("auto: after release it still needs a new confirmation", ask("slot-preview")[0] == 200 and not slot_of()["confirmed"] and not posts())

    # held between confirming and the time (hold set by hand in the file, so the confirmation stays): stopped, not posted
    fresh()
    new_slot(60)
    d = ask("slot-preview")[1]
    ask("slot-confirm", fp=d["fp"])
    st = DATA / f"{SLUG}.json"
    doc = json.loads(steady(lambda: st.read_text(encoding="utf-8")))
    doc["hold"] = {"at": "2026-12-16 10:00", "note": ""}
    steady(lambda: st.write_text(json.dumps(doc), encoding="utf-8"))
    edit_slot("instagram", at=at(0))
    end = time.time() + 15
    while time.time() < end and not (slot_of().get("auto") or {}).get("state"):
        time.sleep(0.3)
    check("auto: a hold set after confirming also stops it", not posts() and (slot_of().get("auto") or {}).get("state") == "stopped", slot_of())
    doc.pop("hold")
    steady(lambda: st.write_text(json.dumps(doc), encoding="utf-8"))

    # the dashboard was off for too long
    fresh()
    new_slot(60)
    d = ask("slot-preview")[1]
    ask("slot-confirm", fp=d["fp"])
    edit_slot("instagram", at=at(-4 * 60))
    end = time.time() + 15
    while time.time() < end and not (slot_of().get("auto") or {}).get("state"):
        time.sleep(0.3)
    check("auto: more than 3 hours late is NOT posted", not posts() and (slot_of().get("auto") or {}).get("state") == "missed", slot_of())
    check("auto: a time that late cannot be confirmed", ask("slot-preview")[0] == 409)

    # cancel
    fresh()
    new_slot(60)
    d = ask("slot-preview")[1]
    ask("slot-confirm", fp=d["fp"])
    check("auto: cancel", ask("slot-cancel")[0] == 200 and not slot_of()["confirmed"])
    edit_slot("instagram", at=at(0))
    time.sleep(3)
    check("auto: a cancelled slot is not posted", not posts())

    # a confirmed time whose item is not ready any more stays visible; a changed picture needs a new render
    fresh()
    new_slot(60)
    d = ask("slot-preview")[1]
    ask("slot-confirm", fp=d["fp"])
    st = DATA / f"{SLUG}.json"
    before = steady(lambda: st.read_text(encoding="utf-8")) if st.exists() else None
    picture = WORK / "public" / "images" / SLUG / "bg-1.jpg"
    old_picture = picture.read_bytes()
    req = urllib.request.Request(B + f"/api/photo/{SLUG}?file=bg-1.jpg&mode=upload", data=old_picture,
                                 headers={"Origin": B, "Content-Type": "image/jpeg"})
    urllib.request.urlopen(req, timeout=30).read()
    short = call(f"/api/video/{SLUG}")[1]
    check("stale: a new picture takes the Short out of 'ready'", short["stage"] == "render" and short["state"].get("videoStale"), short["stage"])
    s, r = call(f"/api/approve-video/{SLUG}", {})
    check("stale: the old video cannot be approved", s == 409 and "picture" in r["error"].lower(), (s, r))
    sl = slot_of()
    check("notready: the confirmed time stays visible with the reason", sl and sl["status"] == "notready" and "picture" in sl["why"], sl)
    check("notready: left out of the calendar file", b"BEGIN:VEVENT" not in call("/api/schedule.ics", raw=True)[1])
    check("stale: cannot be published or confirmed", ask("slot-preview")[0] == 409 and prepare()[0] == 409)
    edit_slot("instagram", at=at(0))
    end = time.time() + 15
    while time.time() < end and not (slot_of().get("auto") or {}).get("state"):
        time.sleep(0.3)
    sl = slot_of()
    check("notready: not posted, and it says so", not posts() and sl["status"] == "notready"
          and (sl.get("auto") or {}).get("state") == "stopped", sl)
    s, r = call(f"/api/render/{SLUG}", {})
    end = time.time() + 20
    while time.time() < end and call(f"/api/video/{SLUG}")[1]["state"].get("videoStale"):
        time.sleep(0.3)
    short = call(f"/api/video/{SLUG}")[1]
    check("stale: rendering again clears it", s == 200 and not short["state"].get("videoStale") and short["stage"] == "review", (r, short["stage"]))
    check("stale: the new video can be approved", call(f"/api/approve-video/{SLUG}", {})[0] == 200
          and call(f"/api/video/{SLUG}")[1]["stage"] == "ready")
    if before is None:
        steady(lambda: st.unlink(missing_ok=True))
    else:
        steady(lambda: st.write_text(before, encoding="utf-8"))
    steady(lambda: (DATA / "_schedule.json").unlink(missing_ok=True))


def autopilot_tests():
    print("\n== A4. Autopilot: confirms and posts by itself, only where it was switched on")
    ap = lambda what, **b: call(f"/api/autopilot/{what}", b)
    sched_file, ap_file = DATA / "_schedule.json", DATA / "_autopilot.json"
    def wait_confirmed(want=True, limit=15, pf="instagram"):
        end = time.time() + limit
        while time.time() < end:
            sl = slot_of(pf)
            if sl and sl["confirmed"] == want:
                return True
            time.sleep(0.3)
        return False
    def by():
        doc = json.loads(steady(lambda: sched_file.read_text(encoding="utf-8")))
        return next((x["confirm"].get("by") for x in doc["slots"] if x["slug"] == SLUG and x["platform"] == "instagram" and x.get("confirm")), None)
    fresh()
    steady(lambda: sched_file.unlink(missing_ok=True))
    steady(lambda: ap_file.unlink(missing_ok=True))
    # off: nothing is confirmed
    new_slot(30)
    time.sleep(3)
    check("autopilot: while it is off nothing is confirmed", not slot_of()["confirmed"])
    s, d = ap("enable", platforms=["instagram"])
    v = call("/api/autopilot")[1]
    ig = next(r for r in v["platforms"] if r["platform"] == "instagram")
    check("autopilot: switched on for Instagram, the connected account is written down", s == 200 and v["on"] and ig["on"] and ig["allowed"] and ig["consent"] == ig["account"] != "", (s, d, v))
    check("autopilot: it confirms the slot itself, marked as Autopilot", wait_confirmed() and by() == "autopilot", (slot_of(), by()))
    check("autopilot: a platform it was not switched on for is not confirmed", wait_confirmed(False, 4, "facebook") if slot_of("facebook") else True)
    check("autopilot: a ready item without a slot is planned by itself", slot_of("facebook") is not None, call("/api/schedule")[1]["slots"])
    time.sleep(2)
    check("autopilot: nothing is posted before the time", not posts())
    # pause all takes it back, resume confirms again
    s, d = ap("pause", on=True)
    check("autopilot: Pause all takes back the confirmation", s == 200 and d["taken"] >= 1 and wait_confirmed(False, 6), (s, d, slot_of()))
    time.sleep(4)
    check("autopilot: while paused nothing is confirmed again", not slot_of()["confirmed"])
    ap("pause", on=False)
    check("autopilot: resumed, it confirms again", wait_confirmed(True, 15), slot_of())
    # a hold wins
    call("/api/hold", {"kind": "short", "slug": SLUG, "hold": True})
    check("autopilot: a hold takes the confirmation back", wait_confirmed(False, 6), slot_of())
    time.sleep(4)
    check("autopilot: a held Short is not confirmed", not slot_of()["confirmed"])
    call("/api/hold", {"kind": "short", "slug": SLUG, "hold": False})
    check("autopilot: after the release it confirms again", wait_confirmed(True, 15), slot_of())
    # a failed slot blocks that platform, a person switches it on again
    edit_slot("instagram", auto={"state": "stopped", "at": at(0), "reason": "Boom"})
    end, row = time.time() + 15, {}
    while time.time() < end and not row.get("blocked"):
        time.sleep(0.3)
        row = next(r for r in call("/api/autopilot")[1]["platforms"] if r["platform"] == "instagram")
    check("autopilot: a stopped slot blocks the platform, with the reason", row.get("blocked") and "Boom" in row["blocked"]["reason"], row)
    notes = (WORK / "notify.log").read_text(encoding="utf-8") if (WORK / "notify.log").exists() else ""
    check("autopilot: the person gets one desktop note", notes.count("Autopilot stopped on Instagram") == 1, notes[-300:])
    new_slot(30)
    time.sleep(4)
    check("autopilot: a blocked platform is not confirmed", not slot_of()["confirmed"])
    check("autopilot: switched on again by a person", ap("unblock", platform="instagram")[0] == 200 and wait_confirmed(True, 15), slot_of())
    # another account than the one consented to
    doc = json.loads(steady(lambda: ap_file.read_text(encoding="utf-8")))
    good = json.loads(json.dumps(doc))
    doc["consent"]["accounts"]["instagram"]["id"] = "someone-else"
    steady(lambda: ap_file.write_text(json.dumps(doc), encoding="utf-8"))
    new_slot(30)
    time.sleep(4)
    check("autopilot: a different connected account is not posted to", not slot_of()["confirmed"] and
          not next(r for r in call("/api/autopilot")[1]["platforms"] if r["platform"] == "instagram")["allowed"])
    steady(lambda: ap_file.write_text(json.dumps(good), encoding="utf-8"))
    check("autopilot: back to the consented account it confirms again", wait_confirmed(True, 15), slot_of())
    # the whole way: posted by itself at the time, once, nowhere else
    fresh()
    new_slot(2)
    check("autopilot: a slot 2 minutes ahead is confirmed", wait_confirmed(True, 15), slot_of())
    end = time.time() + 200
    while time.time() < end and not posts("instagram"):
        time.sleep(1)
    a = wait("instagram", 30)
    check("autopilot: posted by itself at its time, no person involved", a.get("status") == "published" and len(posts("instagram")) == 1, (a, posts()))
    check("autopilot: nothing went to Facebook", not posts("facebook"))
    time.sleep(3)
    check("autopilot: never twice", len(posts()) == 1, posts())
    # off again: nothing more happens
    ap("disable")
    fresh()
    new_slot(30)
    time.sleep(4)
    check("autopilot: turned off, nothing is confirmed", not slot_of()["confirmed"] and call("/api/autopilot")[1]["on"] is False)
    steady(lambda: sched_file.unlink(missing_ok=True))


def rule_tests():
    print("\n== B. What is refused")
    fresh()
    cid = prepare()[1]["confirmId"]
    for name, text in (("pay word", "Great commission here."), ("6 hashtags", "Hi #a #b #c #d #e #f"), ("empty caption", "  "),
                       ("caption too long", "x" * 2201)):
        s, d = start(["instagram"], cid=cid, instagram=text)
        check(f"refused: {name}", s == 409 and "Instagram caption" in d["error"], d)
    check("one bad caption stops both platforms", start(cid=cid, instagram="Your salary is great")[0] == 409)
    check("no platform chosen", start([], cid=cid)[0] == 409)
    check("unknown platform", start(["tiktok"], cid=cid)[0] == 409)
    check("broken input", call("/api/publish/start", {"confirmId": cid, "platforms": [["x"]], "captions": []})[0] == 409)
    check("made-up confirmation", start(cid="abc")[0] == 409)
    VIDEO.write_bytes(b"another video")
    s, d = start(cid=cid)
    check("video changed after the preview", s == 409 and "changed" in d["error"], d)
    check("draft Short cannot be published", call("/api/publish/prepare", {"slug": fixtures.DRAFT})[0] == 409)
    check("nothing to try again", act("retry", "instagram")[0] == 409)
    fresh()
    cid = prepare()[1]["confirmId"]
    call("/api/ready/mark", {"kind": "short", "slug": SLUG, "platform": "instagram", "posted": True})
    check("marked by hand meanwhile", start(["instagram"], cid=cid)[0] == 409)
    check("nothing was posted", meta()["posts"] == [] and meta()["calls"] == {}, meta())

    fresh()
    (DATA / "_publish.json").write_text("{broken", encoding="utf-8")
    check("damaged list of published posts: refused, page still works", prepare()[0] == 409 and not view("instagram")["retry"], prepare())
    (DATA / "_publish.json").unlink()

    print("\n== C. Who may ask")
    cid = prepare()[1]["confirmId"]
    body = {"confirmId": cid, "platforms": ["facebook"], "captions": {"facebook": FB}}
    check("no Origin -> 403", call("/api/publish/start", body, origin=None)[0] == 403)
    check("foreign Origin -> 403", call("/api/publish/start", body, origin="http://evil.example")[0] == 403)
    code = call("/api/phone", {"enabled": True})[1]["code"]
    P = f"http://127.0.0.1:{PORT + 1}"

    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a):
            return None
    try:
        urllib.request.build_opener(Stay).open(urllib.request.Request(P + "/phone/login", data=f"code={code}".encode(), headers={"Origin": P}))
        cookie = ""
    except urllib.error.HTTPError as e:
        cookie = (e.headers.get("Set-Cookie") or "").split(";")[0]
    check("phone: cannot publish", call("/api/publish/start", body, origin=P, base=P, headers={"Cookie": cookie})[0] == 403)
    s, d = call("/api/ready", base=P, headers={"Cookie": cookie})
    check("phone: no publish buttons", s == 200 and d["publish"]["platforms"] == [], d)
    call("/api/phone", {"enabled": False})
    check("still nothing posted", posts() == [])


def failure_tests():
    print("\n== D. One platform fails, the other goes on")
    fresh(fail={"ig_create": ["refuse"]})
    start()
    a, b = wait("instagram"), wait("facebook")
    check("Instagram failed with the reason", a["status"] == "failed" and "Caption not allowed" in a["error"] and a["retry"], a)
    check("token hidden in the reason", fake_meta.TOKEN not in a["error"], a)
    check("no automatic retry after a refusal", meta()["calls"]["ig_create"] == 1, meta()["calls"])
    check("Facebook published", b["status"] == "published", b)
    check("only Facebook marked as posted", not item()["platforms"]["instagram"]["posted"] and item()["platforms"]["facebook"]["posted"])
    check("try again accepted", act("retry", "instagram")[0] == 200)
    check("now published, once each", wait("instagram")["status"] == "published" and len(posts()) == 2, meta())

    print("\n== E. Temporary problems")
    fresh(fail={"ig_upload": ["500", "drop"], "fb_create": ["busy"], "ig_state": ["500"]})
    start()
    check("upload repeated by itself", wait("instagram")["status"] == wait("facebook")["status"] == "published" and len(posts()) == 2, meta())
    fresh(fail={"ig_create": ["500"] * 5})
    start(["instagram"])
    check("gives up after 5 tries", wait("instagram")["status"] == "failed" and meta()["calls"] == {"ig_create": 5}, meta())
    fresh(stuck=True)
    start(["instagram"])
    v = wait("instagram")
    check("video stuck at Meta -> failed, not posted", v["status"] == "failed" and "still processing" in v["error"] and posts() == [], v)
    steer(stuck=False)
    act("retry", "instagram")
    check("try again uses the same upload", wait("instagram")["status"] == "published" and meta()["calls"]["ig_create"] == 1, meta())
    fresh(fail={"ig_upload": ["process"] * 2, "fb_upload": ["badfile"]})
    start()
    a, b = wait("instagram"), wait("facebook")
    check("upload server fails at random: sent again, posted once", a["status"] == "published" and len(posts("instagram")) == 1
          and meta()["calls"]["ig_upload"] == 3, a)
    check("upload refused for another reason: stops and shows Meta's words", b["status"] == "failed"
          and "Wrong file" in (b["error"] or "") and meta()["calls"]["fb_upload"] == 1 and not posts("facebook"), b)
    fresh(fail={"ig_create": ["login"]})
    start(["instagram"])
    check("login expired -> needs reconnecting", wait("instagram")["status"] == "needs_reconnect", view("instagram"))

    print("\n== F. Never twice")
    for how, n in (("lost", 1), ("500", 2), ("drop", 2)):
        fresh(fail={"ig_publish": [how]})
        start(["instagram"])
        v = wait("instagram")
        check(f"Instagram, answer {how}: " + ("found as published" if n == 1 else "asked Meta, not posted"),
              v["status"] == ("published" if n == 1 else "failed") and meta()["calls"]["ig_publish"] == 1, (v, meta()))
        if n == 2:
            act("retry", "instagram")
            check("  try again publishes the same upload", wait("instagram")["status"] == "published"
                  and meta()["calls"]["ig_create"] == 1, meta())
        check("  one post, no second publish", len(posts()) == 1 and not meta()["bad"], meta())
    fresh(fail={"fb_publish": ["lost"]})
    start(["facebook"])
    check("Facebook, answer lost: found as published", wait("facebook")["status"] == "published" and len(posts()) == 1, meta())
    fresh(fail={"fb_publish": ["drop"]})
    start(["facebook"])
    v = wait("facebook")
    check("Facebook, no clear answer -> not certain", v["status"] == "unknown" and not v["retry"], v)
    check("  cannot publish again while not certain", prepare()[1].get("platforms", {}).get("facebook", {}).get("blocked") and act("retry", "facebook")[0] == 409)
    act("check", "facebook")
    check("  check again never publishes", wait("facebook")["status"] == "unknown" and meta()["calls"]["fb_publish"] == 1, meta())
    check("  person says it is not there", act("not-there", "facebook")[0] == 200 and view("facebook")["retry"], view("facebook"))
    act("retry", "facebook")
    check("  then published with the same upload", wait("facebook")["status"] == "published" and len(posts()) == 1
          and meta()["calls"]["fb_create"] == 1, meta())
    fresh(stuck=True)
    start(["facebook"])
    check("Facebook slow: not certain", wait("facebook")["status"] == "unknown", view("facebook"))
    steer(stuck=False)
    act("check", "facebook")
    check("  later found as published", wait("facebook")["status"] == "published" and len(posts()) == 1, meta())
    fresh(stuck=True)
    start(["facebook"])
    wait("facebook")
    call("/api/ready/mark", {"kind": "short", "slug": SLUG, "platform": "facebook", "posted": True})
    check("“Mark as posted” settles it", view("facebook")["status"] == "published", view("facebook"))
    fresh(fail={"ig_publish": ["drop"]})
    start(["instagram"])
    wait("instagram")
    with_id = records()["instagram"]["id"]
    steer(fail={"ig_state": ["500"]})
    start(["instagram"], instagram="New words")
    check("new confirmation looks at the earlier try first", wait("instagram")["status"] == "failed" and posts() == []
          and records()["instagram"]["earlier"] == with_id, records())
    act("retry", "instagram")
    check("  then publishes the new caption once", wait("instagram")["status"] == "published"
          and [p["caption"] for p in posts()] == ["New words"], meta())
    fresh()
    cid, codes = prepare()[1]["confirmId"], []
    ts = [threading.Thread(target=lambda: codes.append(start(cid=cid)[0])) for _ in range(6)]
    [t.start() for t in ts], [t.join() for t in ts]
    wait("instagram"), wait("facebook")
    check("six clicks at once -> one accepted, one post each", sorted(codes) == [200] + [409] * 5 and len(posts()) == 2, (codes, meta()))


def restart_tests(srv):
    print("\n== G. Client Studio closed halfway")
    fresh(stuck=True)
    start(["instagram"])
    time.sleep(0.5)
    srv.stop()
    check("closed before publishing", records()["instagram"]["status"] == "processing" and not records()["instagram"]["sent"], records())
    steer(stuck=False)
    srv.start()
    time.sleep(1)
    v = view("instagram")
    check("restart does not publish by itself", v["status"] == "failed" and v["retry"] and posts() == [], (v, meta()))
    act("retry", "instagram")
    check("a click does", wait("instagram")["status"] == "published" and len(posts()) == 1, meta())
    fresh(stuck=True)
    start(["facebook"])
    for _ in range(100):
        if records().get("facebook", {}).get("taken"):
            break
        time.sleep(0.02)
    srv.stop()
    steer(stuck=False)
    srv.start()
    check("closed after publishing: found, not repeated", wait("facebook")["status"] == "published" and len(posts()) == 1
          and meta()["calls"]["fb_publish"] == 1, meta())


def secret_tests(srv):
    print("\n== H. Secrets and normal mode")
    token = fake_meta.TOKEN.encode()
    z = zipfile.ZipFile(io.BytesIO(call("/api/diagnostics.zip", raw=True)[1]))
    check("token not in the diagnostics zip", all(token not in z.read(n) for n in z.namelist()))
    check("token not in any file of the work folder", not [p for p in WORK.rglob("*") if p.is_file() and token in p.read_bytes()])
    check("token not in answers", token not in call("/api/ready", raw=True)[1])
    srv.stop()
    srv.start(CLIENT_STUDIO_TEST="0")
    check("without test mode the fake address is ignored: not connected", call("/api/ready")[1]["publish"] == {"platforms": [], "test": False})
    check("not connected: refused", prepare()[0] == 409)
    import meta as m
    os.environ.update(CLIENT_STUDIO_TEST="1", CLIENT_STUDIO_META_URL="http://evil.example:80")
    check("test address only on this computer", m.Client().graph == "https://graph.facebook.com")
    import socket
    real, tries, m.CONNECT_PAUSE = socket.create_connection, [], 0
    os.environ["CLIENT_STUDIO_META_URL"] = M

    def flaky(*a, **k):
        tries.append(1)
        if len(tries) % 10 <= bad:
            raise TimeoutError("hung")
        return real(*a, **k)

    def ask():
        tries.clear()
        try:
            return m.Client()._graph("_test", {})
        except m.MetaError as e:
            return e
    socket.create_connection = flaky
    try:
        bad = 2
        answer = ask()
        check("connection that hangs is opened again", isinstance(answer, dict) and len(tries) == 3, (answer, tries))
        bad = 9
        answer = ask()
        check("no connection at all: certain that nothing was sent", isinstance(answer, m.MetaError) and not answer.lost
              and answer.kind == "temporary" and len(tries) == m.CONNECT_TRIES, (answer, tries))
    finally:
        socket.create_connection = real


def login_tests(srv):
    print("\n== I. Connect (login at a pretend Facebook)")
    srv.stop()
    srv.start(CLIENT_STUDIO_META_LOGIN="1")
    steer(reset=True)
    file = DATA / "_meta.json"
    app = {"appId": fake_meta.APP, "configId": fake_meta.CONFIG, "appSecret": fake_meta.SECRET}
    secret_texts = [x.encode() for x in (fake_meta.TOKEN, fake_meta.USER, fake_meta.SHORT, fake_meta.CODE, fake_meta.SECRET)]
    status = lambda: call("/api/meta")[1]
    go = lambda what, b=None, **k: call(f"/api/meta/{what}", b or {}, **k)
    LOCAL = B.replace("127.0.0.1", "localhost")

    def back(query):
        """Open the return address like the browser does; -> where it sends us."""
        class Stay(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        try:
            urllib.request.build_opener(Stay).open(f"{LOCAL}/auth/meta/callback?{urllib.parse.urlencode(query)}", timeout=30)
        except urllib.error.HTTPError as e:
            return e.headers.get("Location")

    def login(**query):
        url = go("connect")[1]["url"]
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
        back({"state": q["state"], **(query or {"code": fake_meta.CODE})})
        return url, q

    check("starts not connected", not status()["connected"] and status()["app"] is None and not call("/api/ready")[1]["publish"]["platforms"])
    check("connect needs the app details", go("connect")[0] == 409)
    check("no Origin refused", go("app", app, origin=None)[0] == 403 and go("disconnect", origin=None)[0] == 403)
    check("foreign Origin refused", go("app", app, origin="http://evil.example")[0] == 403)
    check("foreign Host refused", call("/api/meta", headers={"Host": "evil.example"})[0] == 403)
    check("app id must be a number", go("app", {**app, "appId": "abc"})[0] == 409)
    wrong = go("app", {**app, "appSecret": "cd" * 16})
    check("wrong secret refused, not echoed", wrong[0] == 409 and "cd" * 16 not in json.dumps(wrong[1]) and not file.exists(), wrong)
    saved = go("app", app)
    check("app details saved", saved[0] == 200 and saved[1]["app"]["name"] == "Test App" and not saved[1]["connected"], saved)
    url, q = login()
    check("login address: app, configuration, localhost, no secret", q["client_id"] == fake_meta.APP and q["config_id"] == fake_meta.CONFIG
          and q["redirect_uri"] == f"{LOCAL}/auth/meta/callback" and fake_meta.SECRET not in url and len(q["state"]) > 30, url)
    st = status()
    check("connected, right accounts", st["connected"] and st["page"] == "Test Page" and st["instagram"] == "@test_account" and st["note"]["ok"], st)
    check("ready to publish", call("/api/ready")[1]["publish"]["platforms"])
    go("disconnect")
    check("disconnect: told Meta, tokens gone, app kept", meta()["revoked"] and not status()["connected"] and status()["app"]
          and "tokens" not in json.loads(steady(lambda: file.read_text(encoding="utf-8"))), status())
    steer(reset=True)
    back({"state": q["state"], "code": fake_meta.CODE})
    back({"state": "made-up", "code": fake_meta.CODE})
    back({"code": fake_meta.CODE})
    check("used, made-up or missing state: nothing happens", not status()["connected"])
    check("goes back to Settings", back({"state": "x"}) == f"{B}/#/settings/connections")
    login(error="access_denied")
    check("cancelled login", not status()["connected"] and "cancelled" in status()["note"]["text"], status())
    login(code="wrong")
    note = status()["note"]["text"]
    check("wrong code: error without the secret", not status()["connected"] and fake_meta.SECRET not in note and "(hidden)" in note, note)
    steer(denied=["pages_manage_posts"])
    login()
    check("missing permission is named", not status()["connected"] and "pages_manage_posts" in status()["note"]["text"], status())
    steer(denied=[], pages=[])
    login()
    check("no Page shared", "any Page" in status()["note"]["text"], status())
    steer(pages=[{"id": "5", "name": "Lonely"}])
    login()
    check("Page without Instagram", not status()["connected"] and "Lonely" in status()["note"]["text"], status())
    second = {"id": "2002", "name": "Second", "instagram_business_account": {"id": "2784", "username": "second"}}
    steer(pages=[*fake_meta.PAGES, second])
    login()
    check("several Pages: the person chooses", not status()["connected"] and [p["name"] for p in status()["choose"]] == ["Test Page", "Second"], status())
    check("unknown Page refused", go("choose", {"pageId": "999"})[0] == 409)
    go("choose", {"pageId": "2002"})
    check("chosen Page connected", status()["page"] == "Second" and status()["instagram"] == "@second" and not status()["choose"], status())
    check("change of app refused while connected", go("app", app)[0] == 409)
    check("test connection", go("test")[1]["note"]["ok"])
    steer(revoked=True)
    r = go("test")[1]
    check("removed at Facebook: needs reconnecting", not r["note"]["ok"] and r["problem"], r)
    steer(revoked=False)
    srv.stop()
    srv.start(CLIENT_STUDIO_META_LOGIN="1")
    check("still connected after a restart", status()["connected"] and go("test")[1]["problem"] is None, status())
    cookie = {"Cookie": "cs_phone=x"}
    call("/api/phone", {"enabled": True})
    code = call("/api/phone")[1]["code"]
    P = f"http://127.0.0.1:{PORT + 1}"

    class Keep(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    try:
        urllib.request.build_opener(Keep).open(urllib.request.Request(P + "/phone/login", data=f"code={code}".encode(), headers={"Origin": P}))
    except urllib.error.HTTPError as e:
        cookie = {"Cookie": (e.headers.get("Set-Cookie") or "").split(";")[0]}
    check("refused from a phone", call("/api/videos", base=P, headers=cookie)[0] == 200 and call("/api/meta", base=P, headers=cookie)[0] == 403
          and call("/api/meta/disconnect", {}, base=P, origin=P, headers=cookie)[0] == 403
          and call("/auth/meta/callback?state=x", base=P, headers=cookie)[0] == 403)
    call("/api/phone", {"enabled": False})
    zipped = zipfile.ZipFile(io.BytesIO(call("/api/diagnostics.zip", raw=True)[1]))
    check("no secret in answers, files, server output or diagnostics", not [x for x in secret_texts if
          x in call("/api/meta", raw=True)[1] or any(x in zipped.read(n) for n in zipped.namelist())
          or any(x in p.read_bytes() for p in WORK.rglob("*") if p.is_file())])
    d = json.loads(file.read_text(encoding="utf-8"))
    fixtures.write(file, {**d, "tokens": "dpapi:AAAA"})
    r = go("test")[1]
    check("unreadable secret: reconnect, no crash", r["problem"] and not r["note"]["ok"], r)
    fixtures.write(file, d)
    go("disconnect", {"forgetApp": True})
    check("app details removed", status()["app"] is None and "secret" not in json.loads(file.read_text(encoding="utf-8")))


if __name__ == "__main__":
    fixtures.make_work(WORK)
    (WORK / "out" / f"{SLUG}-posting.md").write_text(
        f"# Posting pack\n\n## Instagram Reels caption\n```\n{IG}\n```\n\n## Facebook Reels caption\n```\n{FB}\n```\n", encoding="utf-8")
    fake = fake_meta.serve(META)
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    srv = Server()
    srv.start()
    try:
        happy_tests()
        hold_tests()
        auto_tests()
        autopilot_tests()
        rule_tests()
        failure_tests()
        restart_tests(srv)
        secret_tests(srv)
        login_tests(srv)
    finally:
        if os.environ.get("CS_KEEP_LOG"):
            shutil.copy2(WORK / "server-output.txt", os.environ["CS_KEEP_LOG"])
        srv.stop()
        shutil.rmtree(WORK, ignore_errors=True)
    print(f"\n{len(OK)} passed, {len(FAIL)} failed")
    for f in FAIL:
        print("  FAILED:", f)
    sys.exit(1 if FAIL else 0)
