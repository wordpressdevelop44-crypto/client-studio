"""Tests for publishing Shorts to YouTube (publish.py, youtube.py), against a pretend YouTube on this computer.

Nothing reaches the internet, no real account or client data is used.
    python tests/test_youtube.py
Exit code 0 = all passed.
"""
import io, json, os, shutil, sys, threading, time, urllib.error, urllib.parse, urllib.request, zipfile

os.environ.setdefault("CLIENT_STUDIO_TEST_PORT", "3955")
import test_publish as t          # its server, helpers and sample Short (the tests in it do not run on import)
import fake_meta
import fake_youtube as fake
import fixtures
from test_publish import B, DATA, FB, IG, PORT, SLUG, VIDEO, WORK, act, call, check, item, prepare, records, steady, view, wait

TUBE = PORT + 3
Y = f"http://127.0.0.1:{TUBE}"
TITLE = "What to check first #sales"
t.ENV["CLIENT_STUDIO_YOUTUBE_URL"] = Y


def steer(**b):
    call("/_test", b, base=Y)


def tube():
    return call("/_test", base=Y)[1]


def fresh(**how):
    steer(reset=True, **how)
    t.fresh()


def start(platforms=("youtube",), cid=None, title=TITLE, text=FB):
    cid = cid or prepare()[1].get("confirmId")
    return call("/api/publish/start", {"confirmId": cid, "platforms": list(platforms), "title": title,
                                       "captions": {"instagram": IG, "facebook": FB, "youtube": text}})


def public():
    return [v for v in tube()["videos"] if v["public"]]


def happy_tests():
    print("\n== A. Publish")
    fresh()
    s, d = prepare()
    y = d["platforms"]["youtube"]
    check("prepare: title and description separately", s == 200 and y["title"] == TITLE and y["caption"] == FB
          and y["account"] == "Test Channel" and not y["problems"], d)
    check("prepare sends nothing", tube()["calls"] == {} and not records())
    texts = item()["platforms"]["youtube"]["texts"]
    check("page shows a title and a description to copy", [x["text"] for x in texts] == [TITLE, FB], texts)
    s, r = start(("instagram", "facebook", "youtube"), cid=d["confirmId"], title="  My own\ntitle ", text="Mine.\nSecond line")
    check("start accepted", s == 200, r)
    states = [wait(p).get("status") for p in ("instagram", "facebook", "youtube")]
    check("all three published", states == ["published"] * 3, states)
    v = public()
    check("one public video with the edited words", len(v) == 1 and v[0]["title"] == "My own title"
          and v[0]["description"] == "Mine.\nSecond line", tube())
    check("whole video uploaded", v[0]["size"] == VIDEO.stat().st_size, v)
    check("private first, AI label on, not for kids, public only after processing", tube()["bad"] == [], tube())
    time.sleep(0.3)
    check("link and marked as posted", view("youtube")["link"] == "https://www.youtube.com/shorts/vid1"
          and item()["platforms"]["youtube"]["posted"], view("youtube"))
    check("cannot be published again", prepare()[0] == 409)


def rule_tests():
    print("\n== B. What is refused")
    fresh()
    cid = prepare()[1]["confirmId"]
    for name, kw, word in (("empty title", {"title": " "}, "title is empty"), ("title too long", {"title": "x" * 101}, "101/100"),
                           ("pay word in the title", {"title": "Great commission"}, "YouTube title"), ("< in the title", {"title": "a < b"}, "<"),
                           ("pay word in the description", {"text": "Your salary"}, "YouTube description"),
                           ("description too long", {"text": "x" * 5001}, "5001/5000")):
        s, d = start(cid=cid, **kw)
        check(f"refused: {name}", s == 409 and word in d["error"], d)
    check("nothing was sent", tube()["calls"] == {}, tube())
    check("an empty description is fine", start(cid=cid, text="")[0] == 200 and wait("youtube")["status"] == "published", view("youtube"))


def failure_tests():
    print("\n== C. Problems on the way")
    fresh(fail={"upload": ["half", "500"]})
    start()
    check("broken upload continues where it stopped", wait("youtube")["status"] == "published" and tube()["calls"]["start"] == 1
          and len(tube()["videos"]) == 1 and tube()["bad"] == [], (view("youtube"), tube()))
    fresh(fail={"upload": ["lost"]})
    start()
    check("upload arrived, answer lost: not sent again", wait("youtube")["status"] == "published" and tube()["calls"]["upload"] == 1
          and len(tube()["videos"]) == 1, tube())
    for how, word in (("limit", "limit for today"), ("off", "not switched on"), ("refuse", "Title not allowed (hidden)")):
        fresh(fail={"start": [how]})
        start()
        v = wait("youtube")
        check(f"{how}: stops with the reason", v["status"] == "failed" and word in v["error"] and v["retry"]
              and tube()["calls"]["start"] == 1, v)
    act("retry", "youtube")
    check("try again works", wait("youtube")["status"] == "published" and len(public()) == 1, tube())
    fresh(stuck=True)
    start()
    v = wait("youtube")
    check("never processed: failed, not public", v["status"] == "failed" and "still processing" in v["error"] and not public(), v)
    steer(stuck=False)
    act("retry", "youtube")
    check("try again uses the same upload", wait("youtube")["status"] == "published" and len(tube()["videos"]) == 1, tube())
    fresh(fail={"publish": ["private"]})
    start()
    v = wait("youtube")
    check("YouTube keeps it private: says so", v["status"] == "failed" and "private" in v["error"], v)

    print("\n== D. Never twice")
    fresh(fail={"publish": ["lost"]})
    start()
    check("answer lost: found as public", wait("youtube")["status"] == "published" and tube()["calls"]["publish"] == 1, tube())
    fresh(fail={"publish": ["500"]})
    start()
    check("server error: asked YouTube, not posted", wait("youtube")["status"] == "failed" and not public(), view("youtube"))
    act("retry", "youtube")
    check("  then the same video goes public", wait("youtube")["status"] == "published" and len(tube()["videos"]) == 1, tube())
    fresh(fail={"publish": ["500"], "state": ["ok"] + ["500"] * 40})
    start()
    v = wait("youtube")
    check("no clear answer -> not certain", v["status"] == "unknown" and not v["retry"], v)
    steer(fail={})
    act("check", "youtube")
    check("  check again never publishes", wait("youtube")["status"] == "failed" and tube()["calls"]["publish"] == 1, tube())
    steer(gone=True)
    act("retry", "youtube")
    check("video deleted on YouTube: says so instead of waiting", wait("youtube")["status"] == "failed", view("youtube"))
    steer(gone=False)
    act("retry", "youtube")
    check("  next try makes a new upload", wait("youtube")["status"] == "published" and len(tube()["videos"]) == 2 and len(public()) == 1, tube())


def restart_tests(srv):
    print("\n== E. Client Studio closed halfway")
    fresh(stuck=True)
    start()
    for _ in range(100):
        if records().get("youtube", {}).get("status") == "processing":
            break
        time.sleep(0.02)
    srv.stop()
    steer(stuck=False)
    srv.start()
    time.sleep(0.5)
    check("restart does not publish by itself", view("youtube")["status"] == "failed" and not public(), view("youtube"))
    act("retry", "youtube")
    check("a click does, with the same upload", wait("youtube")["status"] == "published" and len(tube()["videos"]) == 1, tube())


def login_tests(srv):
    print("\n== F. Connect (login at a pretend Google)")
    srv.stop()
    srv.start(CLIENT_STUDIO_YOUTUBE_LOGIN="1")
    fresh()
    file = DATA / "_youtube.json"
    app = {"clientId": fake.CLIENT, "clientSecret": fake.SECRET}
    status = lambda: call("/api/youtube")[1]
    go = lambda what, b=None, **k: call(f"/api/youtube/{what}", b or {}, **k)

    def back(query):
        class Stay(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        try:
            urllib.request.build_opener(Stay).open(f"{B}/auth/youtube/callback?{urllib.parse.urlencode(query)}", timeout=30)
        except urllib.error.HTTPError as e:
            return e.headers.get("Location")

    def login(**query):
        url = go("connect")[1]["url"]
        urllib.request.urlopen(url).read()
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
        back({"state": q["state"], **(query or {"code": fake.CODE})})
        return url, q

    check("starts not connected; Instagram and Facebook stay connected", not status()["connected"]
          and call("/api/ready")[1]["publish"]["platforms"] == ["instagram", "facebook"])
    d = prepare()[1]
    check("not connected: not in the window, not accepted", list(d["platforms"]) == ["instagram", "facebook"]
          and start(cid=d["confirmId"])[0] == 409, d)
    check("connect needs the app details", go("connect")[0] == 409)
    check("no or foreign Origin refused", go("app", app, origin=None)[0] == go("app", app, origin="http://evil.example")[0] == 403)
    check("foreign Host refused", call("/api/youtube", headers={"Host": "evil.example"})[0] == 403)
    check("client id must look like one", go("app", {**app, "clientId": "abc"})[0] == 409)
    wrong = go("app", {**app, "clientSecret": "GOCSPX-wrong-secret"})
    check("wrong secret refused, not echoed", wrong[0] == 409 and "wrong-secret" not in json.dumps(wrong[1]) and not file.exists(), wrong)
    saved = go("app", app)
    check("app details saved", saved[0] == 200 and saved[1]["app"]["id"] == fake.CLIENT and not saved[1]["connected"], saved)
    url, q = login()
    check("login address: this computer, proof, no secret", q["redirect_uri"] == f"{B}/auth/youtube/callback" and q["scope"] == fake.SCOPE
          and q["code_challenge_method"] == "S256" and fake.SECRET not in url and len(q["state"]) > 30, url)
    st = status()
    check("connected to the channel", st["connected"] and st["channel"] == "Test Channel" and st["note"]["ok"], st)
    check("ready to publish", "youtube" in call("/api/ready")[1]["publish"]["platforms"])
    start()
    check("publishes with the saved login", wait("youtube")["status"] == "published" and len(public()) == 1, view("youtube"))
    srv.stop()
    srv.start(CLIENT_STUDIO_YOUTUBE_LOGIN="1")
    check("still connected after a restart", status()["connected"] and go("test")[1]["note"]["ok"], status())
    steer(channel={"id": "UCother", "name": "Other"})
    check("another channel is noticed", not go("test")[1]["note"]["ok"], status())
    steer(channel={"id": "UCtest", "name": "Test Channel"}, revoked=True)
    r = go("test")[1]
    check("removed at Google: needs reconnecting", r["problem"] and not r["note"]["ok"], r)
    steer(revoked=False)
    zipped = zipfile.ZipFile(io.BytesIO(call("/api/diagnostics.zip", raw=True)[1]))
    hidden = [x.encode() for x in (fake.SECRET, fake.CODE, fake.ACCESS, fake.REFRESH)]
    check("no secret in answers, files, server output or diagnostics", not [x for x in hidden if
          x in call("/api/youtube", raw=True)[1] or any(x in zipped.read(n) for n in zipped.namelist())
          or any(x in p.read_bytes() for p in WORK.rglob("*") if p.is_file())])
    check("change of app refused while connected", go("app", app)[0] == 409)
    go("disconnect")
    check("disconnect: told Google, access gone, app kept", tube()["revoked"] and not status()["connected"] and status()["app"]
          and "tokens" not in json.loads(steady(lambda: file.read_text(encoding="utf-8"))), status())
    steer(reset=True)
    back({"state": q["state"], "code": fake.CODE})
    back({"state": "made-up", "code": fake.CODE})
    check("used or made-up state: nothing happens", not status()["connected"])
    check("goes back to Settings", back({"state": "x"}) == f"{B}/#/settings/connections")
    login(error="access_denied")
    check("cancelled login", "cancelled" in status()["note"]["text"], status())
    login(code="wrong")
    check("wrong code", not status()["connected"] and not status()["note"]["ok"], status())
    steer(scope="openid")
    login()
    check("permission not given", "permission" in status()["note"]["text"], status())
    steer(scope=fake.SCOPE, channel=None)
    login()
    check("account without a channel", "no YouTube channel" in status()["note"]["text"], status())
    code = call("/api/phone", {"enabled": True})[1]["code"]
    P = f"http://127.0.0.1:{PORT + 1}"

    class Keep(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    cookie = {}
    try:
        urllib.request.build_opener(Keep).open(urllib.request.Request(P + "/phone/login", data=f"code={code}".encode(), headers={"Origin": P}))
    except urllib.error.HTTPError as e:
        cookie = {"Cookie": (e.headers.get("Set-Cookie") or "").split(";")[0]}
    check("refused from a phone", call("/api/videos", base=P, headers=cookie)[0] == 200 and call("/api/youtube", base=P, headers=cookie)[0] == 403
          and call("/auth/youtube/callback?state=x", base=P, headers=cookie)[0] == 403)
    call("/api/phone", {"enabled": False})
    go("disconnect", {"forgetApp": True})
    check("app details removed", status()["app"] is None and "secret" not in json.loads(file.read_text(encoding="utf-8")))


if __name__ == "__main__":
    fixtures.make_work(WORK)
    (WORK / "out" / f"{SLUG}-posting.md").write_text(
        f"# Posting pack\n\n## YouTube Shorts title\n```\n{TITLE}\n```\n\n## Instagram Reels caption\n```\n{IG}\n```\n\n"
        f"## Facebook Reels caption\n```\n{FB}\n```\n", encoding="utf-8")
    for server in (fake_meta.serve(t.META), fake.serve(TUBE)):
        threading.Thread(target=server.serve_forever, daemon=True).start()
    srv = t.Server()
    srv.start()
    try:
        happy_tests()
        rule_tests()
        failure_tests()
        restart_tests(srv)
        login_tests(srv)
    finally:
        if os.environ.get("CS_KEEP_LOG"):
            shutil.copy2(WORK / "server-output.txt", os.environ["CS_KEEP_LOG"])
        srv.stop()
        shutil.rmtree(WORK, ignore_errors=True)
    print(f"\n{len(t.OK)} passed, {len(t.FAIL)} failed")
    for f in t.FAIL:
        print("  FAILED:", f)
    sys.exit(1 if t.FAIL else 0)
