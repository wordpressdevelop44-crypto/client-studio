"""Tests for Windows reliability (reliability.py):
  - Start with Windows (Startup folder script, spaces & non-ASCII paths, Origin/phone security, macOS hiding)
  - Second start of server.py ending quietly when already running
  - Desktop notifications via CLIENT_STUDIO_NOTIFY_LOG (test button, injection safety, secret scrubbing, slot/publish failures, dedup across restarts)
  - Recovery after restart (slot left in 'starting', unfinished publish records, no retry, notify once)

Nothing touches the real Startup folder, sends real desktop popups, or reaches the internet.
    python tests/test_reliability.py
Exit code 0 = all passed.
"""
import datetime, io, json, os, shutil, subprocess, sys, tempfile, threading, time, urllib.error, urllib.parse, urllib.request, zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fake_meta
import fixtures

STUDIO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(STUDIO))
import reliability

PORT = int(os.environ.get("CLIENT_STUDIO_TEST_PORT") or 3965)
PHONE_PORT = PORT + 1
META = PORT + 2
B, P, M = f"http://127.0.0.1:{PORT}", f"http://127.0.0.1:{PHONE_PORT}", f"http://127.0.0.1:{META}"
WORK = Path(tempfile.mkdtemp(prefix="cs-reliability-"))
DATA, SLUG, KEY = WORK / "data", fixtures.READY, f"short:{fixtures.READY}"
VIDEO = WORK / "out" / f"{SLUG}.mp4"
STARTUP_DIR = WORK / "startup"
NOTIFY_LOG = WORK / "notify.log"
ENV = {**os.environ, "CLIENT_STUDIO_HOME": str(WORK), "CLIENT_STUDIO_PORT": str(PORT), "CLIENT_STUDIO_TEST": "1",
       "PYTHONIOENCODING": "utf-8", "CLIENT_STUDIO_OFFLINE": "1", "CLIENT_STUDIO_META_URL": M,
       "CLIENT_STUDIO_FAKE_RENDER": str(Path(__file__).resolve().parent / "fake_render.py"),
       "CLIENT_STUDIO_STARTUP_DIR": str(STARTUP_DIR), "CLIENT_STUDIO_NOTIFY_LOG": str(NOTIFY_LOG),
       "CLIENT_STUDIO_TICK": "1", "CLIENT_STUDIO_PHONE_HOST": "127.0.0.1", "CLIENT_STUDIO_PHONE_PORT": str(PHONE_PORT)}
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


def steady(do):
    for i in range(50):
        try:
            return do()
        except PermissionError:
            time.sleep(0.05)
    return do()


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
        raise SystemExit("server.py did not start:\n" + (WORK / "server-output.txt").read_text(encoding="utf-8", errors="replace"))

    def stop(self):
        self.proc.kill()
        self.proc.wait()
        self.out.close()


def steer(**b):
    call("/_test", b, base=M)


def meta():
    return call("/_test", base=M)[1]


def posts(pf=None):
    return [p for p in meta()["posts"] if pf in (None, p["platform"])]


def item():
    return next(x for x in call("/api/ready")[1]["items"] if x["slug"] == SLUG)


def view(pf):
    return item()["platforms"][pf].get("publish") or {}


def records():
    p = DATA / "_publish.json"
    return json.loads(steady(lambda: p.read_text(encoding="utf-8"))).get(KEY, {}) if p.exists() else {}


def wait_pub(pf, limit=25):
    end = time.time() + limit
    v = {}
    while time.time() < end:
        v = view(pf)
        if v.get("status") not in ("preparing", "uploading", "processing", "publishing"):
            return v
        time.sleep(0.05)
    return v


def notify_entries():
    if not NOTIFY_LOG.exists():
        return []
    text = steady(lambda: NOTIFY_LOG.read_text(encoding="utf-8"))
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def wait_notify(expected_count, limit=15):
    end = time.time() + limit
    while time.time() < end:
        entries = notify_entries()
        if len(entries) >= expected_count:
            return entries
        time.sleep(0.1)
    return notify_entries()


def clear_notify():
    steady(lambda: NOTIFY_LOG.unlink(missing_ok=True))
    steady(lambda: (DATA / "_reliability.json").unlink(missing_ok=True))


def at(minutes=0):
    return (datetime.datetime.now() + datetime.timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M")


def slot_of(pf="instagram"):
    return next((x for x in call("/api/schedule")[1]["slots"] if x["slug"] == SLUG and x["platform"] == pf), None)


def edit_slot(pf, **values):
    f = DATA / "_schedule.json"
    doc = json.loads(steady(lambda: f.read_text(encoding="utf-8")))
    for x in doc["slots"]:
        if x["slug"] == SLUG and x["platform"] == pf:
            x.update(values)
    steady(lambda: f.write_text(json.dumps(doc), encoding="utf-8"))


def new_slot(minutes, pf="instagram"):
    steady(lambda: (DATA / "_schedule.json").unlink(missing_ok=True))
    return call("/api/schedule/set", {"kind": "short", "slug": SLUG, "platform": pf, "at": at(minutes)})


def fresh(**how):
    steer(reset=True, **how)
    steady(lambda: (DATA / "_publish.json").unlink(missing_ok=True))
    steady(lambda: (DATA / "_schedule.json").unlink(missing_ok=True))
    steady(lambda: fixtures.write(DATA / "_posted.json", {}))
    steady(lambda: VIDEO.write_bytes(b"video one" * 500))


def phone_cookie():
    code = call("/api/phone", {"enabled": True})[1]["code"]

    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a):
            return None
    try:
        urllib.request.build_opener(Stay).open(urllib.request.Request(P + "/phone/login", data=f"code={code}".encode(), headers={"Origin": P}))
        return ""
    except urllib.error.HTTPError as e:
        return (e.headers.get("Set-Cookie") or "").split(";")[0]


def startup_tests():
    print("\n== A. Start with Windows & second start")
    check("nothing written before clicking", not STARTUP_DIR.exists())
    s, d = call("/api/setup")
    check("setup reports startup supported and off by default",
          s == 200 and d.get("startup", {}).get("supported") is True and d.get("startup", {}).get("enabled") is False, d.get("startup"))
    check("GET /api/setup writes nothing", not STARTUP_DIR.exists())

    # macOS / non-Windows hiding (unit check without env override)
    old_win = reliability.WINDOWS
    old_env = os.environ.pop("CLIENT_STUDIO_STARTUP_DIR", None)
    try:
        reliability.WINDOWS = False
        st_mac = reliability.startup_status()
        check("hidden on macOS (without test override)", reliability.startup_dir() is None and st_mac == {"supported": False, "enabled": False}, st_mac)
        try:
            reliability.set_startup(True, STUDIO)
            refused = False
        except ValueError:
            refused = True
        check("set_startup refused on macOS", refused)
    finally:
        reliability.WINDOWS = old_win
        if old_env is not None:
            os.environ["CLIENT_STUDIO_STARTUP_DIR"] = old_env

    # spaces and non-ASCII paths in generated VBScript
    fancy_dir = WORK / "José Café — Client Studio"
    fancy_py = WORK / "My Python 3.12" / "python.exe"
    raw = reliability.startup_script(fancy_dir, fancy_py)
    check("startup script uses UTF-16LE with BOM", raw.startswith(b"\xff\xfe"))
    text = raw.decode("utf-16")
    check("startup script handles spaces and non-ASCII, hidden, no browser",
          "José Café — Client Studio" in text and "My Python 3.12" in text
          and ", 0, False" in text and "server.py" in text and "http://" not in text, text)

    # security: Origin, Host, phone
    check("startup: no Origin -> 403", call("/api/startup", {"enabled": True}, origin=None)[0] == 403 and not STARTUP_DIR.exists())
    check("startup: foreign Origin -> 403", call("/api/startup", {"enabled": True}, origin="http://evil.example")[0] == 403 and not STARTUP_DIR.exists())
    check("startup: foreign Host -> 403", call("/api/startup", {"enabled": True}, headers={"Host": "evil.example"})[0] == 403 and not STARTUP_DIR.exists())
    check("notify test: no Origin -> 403", call("/api/notify/test", {}, origin=None)[0] == 403)
    check("notify test: foreign Origin -> 403", call("/api/notify/test", {}, origin="http://evil.example")[0] == 403)
    cookie = phone_cookie()
    check("phone: cannot change startup or send test notification",
          call("/api/startup", {"enabled": True}, origin=P, base=P, headers={"Cookie": cookie})[0] == 403
          and call("/api/notify/test", {}, origin=P, base=P, headers={"Cookie": cookie})[0] == 403
          and not STARTUP_DIR.exists())
    call("/api/phone", {"enabled": False})

    # switch on -> creates one file; switch off -> removes only that file
    s, d = call("/api/startup", {"enabled": True})
    files = list(STARTUP_DIR.iterdir()) if STARTUP_DIR.is_dir() else []
    check("switch on writes exactly one script", s == 200 and d["enabled"] is True and [f.name for f in files] == [reliability.STARTUP_NAME], (s, d, files))
    vbs = (STARTUP_DIR / reliability.STARTUP_NAME).read_bytes().decode("utf-16")
    check("written script runs this folder's server.py hidden", str(STUDIO.resolve()) in vbs and ", 0, False" in vbs and "http://" not in vbs, vbs)
    bystander = STARTUP_DIR / "keep-other-app.lnk"
    bystander.write_text("do not touch", encoding="utf-8")
    s, d = call("/api/startup", {"enabled": False})
    check("switch off removes only Client Studio script",
          s == 200 and d["enabled"] is False and not (STARTUP_DIR / reliability.STARTUP_NAME).exists() and bystander.exists(), (s, d))
    check("setup reflects off state", call("/api/setup")[1]["startup"]["enabled"] is False)

    # second start ends quietly
    proc2 = subprocess.Popen([sys.executable, str(STUDIO / "server.py")], env=ENV, cwd=str(STUDIO),
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out2, err2 = proc2.communicate(timeout=15)
    check("second start exits quietly with code 0", proc2.returncode == 0 and b"Traceback" not in err2, (proc2.returncode, out2, err2))
    check("first server still running", call("/api/videos")[0] == 200)


def notification_tests(srv):
    print("\n== B. Desktop notifications, injection safety & slot failures")
    clear_notify()

    # unit check: PowerShell command never interpolates user/brief text; secrets are scrubbed
    evil_title = 'Brief $(calc.exe); & dir'
    evil_body = 'Caption "quote" `echo pwn` access_token=SUPERSECRET999 Bearer tok_secret_abcdef123456'
    cmd, extra = reliability.notify_command(evil_title, evil_body)
    joined = " ".join(cmd)
    check("PowerShell command contains no brief text or secrets (env vars only)",
          "$env:CS_NOTIFY_TITLE" in joined and "$env:CS_NOTIFY_BODY" in joined
          and "calc.exe" not in joined and "echo pwn" not in joined and "SUPERSECRET999" not in joined, cmd)
    check("secrets scrubbed from notification env values",
          "SUPERSECRET999" not in extra["CS_NOTIFY_BODY"] and "tok_secret_abcdef123456" not in extra["CS_NOTIFY_BODY"]
          and "[removed]" in extra["CS_NOTIFY_BODY"], extra)

    # test button
    s, d = call("/api/notify/test", {})
    entries = notify_entries()
    check("test notification button logs one info notification",
          s == 200 and len(entries) == 1 and entries[0]["title"] == "Client Studio" and entries[0]["icon"] == "info", (s, d, entries))

    # missed slot (>3 hours late) + brief title with PowerShell metacharacters -> notify once, not repeated on restart
    clear_notify()
    fresh()
    brief_path = WORK / "briefs" / f"{SLUG}.json"
    orig_brief = brief_path.read_text(encoding="utf-8")
    bdoc = json.loads(orig_brief)
    bdoc["title"] = 'Hoi An $(calc.exe) "test" | echo hi'
    steady(lambda: brief_path.write_text(json.dumps(bdoc, indent=2), encoding="utf-8"))
    ask = lambda what, **b: call(f"/api/publish/{what}", {"kind": "short", "slug": SLUG, "platform": "instagram", **b})
    new_slot(60)
    d = ask("slot-preview")[1]
    ask("slot-confirm", fp=d["fp"])
    edit_slot("instagram", at=at(-4 * 60))
    entries = wait_notify(1)
    check("missed slot notifies once with safe title and is not posted",
          len(entries) == 1 and "missed" in entries[0]["title"].lower() and "$(calc.exe)" in entries[0]["body"]
          and not posts() and (slot_of().get("auto") or {}).get("state") == "missed", (entries, slot_of()))
    srv.stop()
    srv.start()
    time.sleep(2)
    check("missed notification is never repeated after restart", len(notify_entries()) == 1, notify_entries())
    steady(lambda: brief_path.write_text(orig_brief, encoding="utf-8"))

    # changed slot -> notify once, not repeated on restart
    clear_notify()
    fresh()
    pack = WORK / "out" / f"{SLUG}-posting.md"
    orig_pack = pack.read_text(encoding="utf-8")
    new_slot(60)
    d = ask("slot-preview")[1]
    ask("slot-confirm", fp=d["fp"])
    steady(lambda: pack.write_text(orig_pack.replace(IG, "Changed after confirm. #sales"), encoding="utf-8"))
    edit_slot("instagram", at=at(0))
    entries = wait_notify(1)
    check("changed slot notifies once and is not posted",
          len(entries) == 1 and "changed" in entries[0]["title"].lower() and not posts()
          and (slot_of().get("auto") or {}).get("state") == "changed", (entries, slot_of()))
    srv.stop()
    srv.start()
    time.sleep(2)
    check("changed notification is never repeated after restart", len(notify_entries()) == 1, notify_entries())
    steady(lambda: pack.write_text(orig_pack, encoding="utf-8"))

    # stopped slot (held in file after confirming) -> notify once
    clear_notify()
    fresh()
    new_slot(60)
    d = ask("slot-preview")[1]
    ask("slot-confirm", fp=d["fp"])
    st_path = DATA / f"{SLUG}.json"
    st_before = steady(lambda: st_path.read_text(encoding="utf-8")) if st_path.exists() else None
    st_doc = json.loads(st_before) if st_before else {"scriptApproved": True, "videoApproved": True, "history": []}
    st_doc["hold"] = {"at": at(0), "note": "check first"}
    steady(lambda: st_path.write_text(json.dumps(st_doc), encoding="utf-8"))
    edit_slot("instagram", at=at(0))
    entries = wait_notify(1)
    check("stopped slot notifies once and is not posted",
          len(entries) == 1 and "stopped" in entries[0]["title"].lower() and not posts()
          and (slot_of().get("auto") or {}).get("state") == "stopped", (entries, slot_of()))
    if st_before is None:
        steady(lambda: st_path.unlink(missing_ok=True))
    else:
        steady(lambda: st_path.write_text(st_before, encoding="utf-8"))

    # publish started by a slot fails later -> notify once, slot marked stopped, no token in text, not repeated on restart
    clear_notify()
    fresh(fail={"ig_create": ["refuse"]})
    new_slot(0)
    d = ask("slot-preview")[1]
    ask("slot-confirm", fp=d["fp"])
    entries = wait_notify(1, limit=20)
    v = wait_pub("instagram")
    sl = slot_of()
    check("slot publish that fails later notifies once and marks slot stopped",
          len(entries) == 1 and v.get("status") == "failed" and (sl.get("auto") or {}).get("state") == "stopped"
          and fake_meta.TOKEN not in json.dumps(entries), (entries, v, sl))
    srv.stop()
    srv.start()
    time.sleep(2)
    check("late publish failure is never repeated after restart", len(notify_entries()) == 1, notify_entries())

    # manual publish failure (not a slot, no crash) -> no desktop notification
    clear_notify()
    fresh(fail={"ig_create": ["refuse"]})
    cid = call("/api/publish/prepare", {"slug": SLUG})[1]["confirmId"]
    call("/api/publish/start", {"confirmId": cid, "platforms": ["instagram"], "captions": {"instagram": IG}})
    v = wait_pub("instagram")
    time.sleep(0.5)
    check("manual publish failure while running sends no desktop notification", v.get("status") == "failed" and notify_entries() == [], (v, notify_entries()))


def recovery_tests(srv):
    print("\n== C. Recovery after restart")
    ask = lambda what, **b: call(f"/api/publish/{what}", {"kind": "short", "slug": SLUG, "platform": "instagram", **b})

    # 1. Slot left in state "starting" (computer died before publish record existed)
    clear_notify()
    fresh()
    new_slot(0)
    edit_slot("instagram", confirm={"at": at(-5), "fp": "fp-crash-1", "id": "cid1"}, auto={"state": "starting", "at": at(-2)})
    srv.stop()
    srv.start()
    entries = wait_notify(1)
    sl = slot_of()
    check("slot left in 'starting': marked stopped, not retried, notified once",
          not posts() and (sl.get("auto") or {}).get("state") == "stopped" and not sl["confirmed"] and len(entries) == 1, (sl, entries))
    srv.stop()
    srv.start()
    time.sleep(2)
    check("recovered 'starting' slot never retries or notifies again on second restart", not posts() and len(notify_entries()) == 1, notify_entries())

    # 2. Unfinished publish record started by a slot (power off during processing, before sent)
    clear_notify()
    fresh(stuck=True)
    new_slot(0)
    d = ask("slot-preview")[1]
    ask("slot-confirm", fp=d["fp"])
    end = time.time() + 15
    while time.time() < end and records().get("instagram", {}).get("status") not in ("uploading", "processing"):
        time.sleep(0.05)
    check("slot publish reached active state before crash", records().get("instagram", {}).get("status") in ("uploading", "processing") and not records()["instagram"].get("sent"), records())
    srv.stop()
    steer(stuck=False)
    srv.start()
    entries = wait_notify(1)
    v, sl = view("instagram"), slot_of()
    check("interrupted slot publish: marked failed + slot stopped, not retried, notified once",
          v.get("status") == "failed" and v.get("retry") and not posts()
          and (sl.get("auto") or {}).get("state") == "stopped" and not sl["confirmed"] and len(entries) == 1, (v, sl, entries))
    srv.stop()
    srv.start()
    time.sleep(2)
    check("interrupted slot publish never repeats notification on second restart", not posts() and len(notify_entries()) == 1, notify_entries())

    # 3. Both slot in 'starting' AND unfinished publish record on restart -> deduplicated to ONE notification
    clear_notify()
    fresh()
    new_slot(0)
    edit_slot("instagram", confirm={"at": at(-5), "fp": "fp-both", "id": "cid-both"}, auto={"state": "starting", "at": at(-2)})
    steady(lambda: fixtures.write(DATA / "_publish.json", {
        KEY: {"instagram": {"status": "uploading", "sent": False, "account": "1784", "accountName": "@test_account",
                            "events": [{"at": at(-2), "text": "Uploading"}]}}
    }))
    srv.stop()
    srv.start()
    entries = wait_notify(1)
    time.sleep(0.5)
    check("both 'starting' slot and active publish record produce exactly one notification",
          len(entries) == 1 and not posts() and view("instagram").get("status") == "failed"
          and (slot_of().get("auto") or {}).get("state") == "stopped", (entries, view("instagram"), slot_of()))

    # 4. Unfinished manual publish record (before sent) -> marked failed, notified once
    clear_notify()
    fresh(stuck=True)
    cid = call("/api/publish/prepare", {"slug": SLUG})[1]["confirmId"]
    call("/api/publish/start", {"confirmId": cid, "platforms": ["instagram"], "captions": {"instagram": IG}})
    end = time.time() + 15
    while time.time() < end and records().get("instagram", {}).get("status") not in ("uploading", "processing"):
        time.sleep(0.05)
    srv.stop()
    steer(stuck=False)
    srv.start()
    entries = wait_notify(1)
    check("interrupted manual publish notifies once and does not retry",
          view("instagram").get("status") == "failed" and not posts() and len(entries) == 1, (view("instagram"), entries))
    srv.stop()
    srv.start()
    time.sleep(2)
    check("interrupted manual publish never repeats notification", len(notify_entries()) == 1, notify_entries())

    # 5a. Interrupted AFTER sent=True -> found as published on restart, no failure notification
    clear_notify()
    fresh(stuck=True)
    cid = call("/api/publish/prepare", {"slug": SLUG})[1]["confirmId"]
    call("/api/publish/start", {"confirmId": cid, "platforms": ["facebook"], "captions": {"facebook": FB}})
    end = time.time() + 15
    while time.time() < end and not records().get("facebook", {}).get("taken"):
        time.sleep(0.02)
    srv.stop()
    steer(stuck=False)
    srv.start()
    v = wait_pub("facebook")
    time.sleep(0.5)
    check("interrupted after sent -> found published, no failure notification",
          v.get("status") == "published" and len(posts("facebook")) == 1 and notify_entries() == [], (v, notify_entries()))

    # 5b. Interrupted AFTER sent=True -> stays stuck -> marked unknown, notified once, never repeated
    clear_notify()
    fresh(stuck=True)
    cid = call("/api/publish/prepare", {"slug": SLUG})[1]["confirmId"]
    call("/api/publish/start", {"confirmId": cid, "platforms": ["facebook"], "captions": {"facebook": FB}})
    end = time.time() + 15
    while time.time() < end and not records().get("facebook", {}).get("taken"):
        time.sleep(0.02)
    srv.stop()
    srv.start()
    v = wait_pub("facebook")
    entries = wait_notify(1)
    check("interrupted after sent and uncertain -> marked unknown, not retried, notified once",
          v.get("status") == "unknown" and meta()["calls"]["fb_publish"] == 1 and len(entries) == 1, (v, meta(), entries))
    srv.stop()
    srv.start()
    time.sleep(2)
    check("uncertain recovery never repeats notification on second restart", len(notify_entries()) == 1, notify_entries())

    # 6. No token leaked into notify log, _reliability.json or diagnostics zip
    token = fake_meta.TOKEN.encode()
    z = zipfile.ZipFile(io.BytesIO(call("/api/diagnostics.zip", raw=True)[1]))
    check("no token in notify log, reliability state or diagnostics zip",
          all(token not in z.read(n) for n in z.namelist())
          and all(token not in p.read_bytes() for p in WORK.rglob("*") if p.is_file()))


if __name__ == "__main__":
    fixtures.make_work(WORK)
    (WORK / "out" / f"{SLUG}-posting.md").write_text(
        f"# Posting pack\n\n## Instagram Reels caption\n```\n{IG}\n```\n\n## Facebook Reels caption\n```\n{FB}\n```\n", encoding="utf-8")
    fake = fake_meta.serve(META)
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    srv = Server()
    srv.start()
    try:
        startup_tests()
        notification_tests(srv)
        recovery_tests(srv)
    finally:
        if os.environ.get("CS_KEEP_LOG"):
            shutil.copy2(WORK / "server-output.txt", os.environ["CS_KEEP_LOG"])
        srv.stop()
        shutil.rmtree(WORK, ignore_errors=True)
    print(f"\n{len(OK)} passed, {len(FAIL)} failed")
    for f in FAIL:
        print("  FAILED:", f)
    sys.exit(1 if FAIL else 0)
