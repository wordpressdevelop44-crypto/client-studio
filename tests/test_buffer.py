"""Tests for publishing to X, LinkedIn and TikTok (publish.py, buffer.py), against a pretend Buffer on this computer.

Nothing reaches the internet, no real account or client data is used.
    python tests/test_buffer.py
Exit code 0 = all passed.
"""
import io, json, os, shutil, sys, threading, time, zipfile

os.environ.setdefault("CLIENT_STUDIO_TEST_PORT", "3960")
import test_publish as t          # its server, helpers and sample Short (the tests in it do not run on import)
import fake_buffer as fake
import fake_meta
import fixtures
from test_publish import B, DATA, PORT, SLUG, VIDEO, WORK, call, check, steady

BUF = PORT + 4
U = f"http://127.0.0.1:{BUF}"
t.ENV["CLIENT_STUDIO_BUFFER_URL"] = U
X1, X2, REPLY = "Moving to Hoi An?\n\nCheck these first.", "Two sales roles.\n\nCurious?", "All facts: https://dreamsalesjobs.com/recruitment-facts"
LI, TT, AI = "Check these points before you move.", "Check these first. Link in bio.", "Video made with AI tools."
POST, TEXT = fixtures.POST, "fixture-text-post"


def steer(**b):
    call("/_test", b, base=U)


def buf():
    return call("/_test", base=U)[1]


def sent(channel=None):
    return [p for p in buf()["posts"] if p["status"] in ("sending", "sent") and channel in (None, p["channel"])]


def item(slug=SLUG):
    return next(x for x in call("/api/ready")[1]["items"] if x["slug"] == slug)


def view(pf, slug=SLUG):
    return item(slug)["platforms"][pf].get("publish") or {}


def wait(pf, slug=SLUG, until=("published", "failed", "unknown", "needs_reconnect")):
    end = time.time() + 20
    while time.time() < end:
        v = view(pf, slug)
        if v.get("status") in until:
            return v
        time.sleep(0.05)
    return v


def fresh(**how):
    time.sleep(0.2)
    steer(reset=True, **how)
    steady(lambda: (DATA / "_publish.json").unlink(missing_ok=True))
    steady(lambda: fixtures.write(DATA / "_posted.json", {}))


def prepare(slug=SLUG, kind="short"):
    return call("/api/publish/prepare", {"kind": kind, "slug": slug})


def start(platforms=("x",), cid=None, slug=SLUG, kind="short", reply=REPLY, **texts):
    cid = cid or prepare(slug, kind)[1].get("confirmId")
    return call("/api/publish/start", {"confirmId": cid, "platforms": list(platforms), "reply": reply,
                                       "captions": {"x": X1, "linkedin": f"{LI}\n\n{AI}", "tiktok": TT, **texts}})


def act(what, pf="x", slug=SLUG, kind="short"):
    return call(f"/api/publish/{what}", {"kind": kind, "slug": slug, "platform": pf})


def happy_tests():
    print("\n== A. A Short")
    fresh()
    s, d = prepare()
    p = d["platforms"]
    check("window: X with its options and the reply", s == 200 and [o["text"] for o in p["x"]["options"]] == [X1, X2]
          and p["x"]["caption"] == X1 and p["x"]["reply"] == REPLY, d)
    check("window: LinkedIn text says the video is made with AI", p["linkedin"]["caption"] == f"{LI}\n\n{AI}", p)
    check("window: TikTok, and no problems anywhere", p["tiktok"]["caption"] == TT and not any(x["problems"] for x in p.values()), p)
    check("prepare sends nothing", buf()["calls"] == {} and buf()["posts"] == [])
    s, r = start(("x", "linkedin", "tiktok"), cid=d["confirmId"], x=X2)
    check("start accepted", s == 200, r)
    check("all three published", [wait(x)["status"] for x in ("tiktok", "x", "linkedin")] == ["published"] * 3, [view(x) for x in p])
    out = {x["channel"]: x for x in sent()}
    check("three posts, all drafts first, nothing strange", len(sent()) == len(out) == 3 and buf()["bad"] == [], buf())
    x = out["ch-x"]
    check("X: chosen text with the video, link only in the reply", [i["text"] for i in x["thread"]] == [X2, REPLY]
          and len(x["thread"][0]["assets"]) == 1 and not x["thread"][1]["assets"] and x["text"] == X2, x)
    check("AI label on X and TikTok", x["ai"] and out["ch-tiktok"]["ai"], out)
    check("TikTok and LinkedIn with the video", out["ch-tiktok"]["assets"] and out["ch-linkedin"]["assets"] and out["ch-linkedin"]["text"].endswith(AI), out)
    time.sleep(0.3)
    check("links and marked as posted", view("x")["link"].startswith("https://") and all(item()["platforms"][k]["posted"] for k in p), view("x"))
    check("cannot be published again", prepare()[0] == 409)

    print("\n== B. Text posts")
    fresh()
    s, d = prepare(POST, "post")
    check("X set: no video, three options", s == 200 and not d["video"] and len(d["platforms"]["x"]["options"]) == 3
          and list(d["platforms"]) == ["x"], d)
    check("no video to look at", call(f"/api/publish/preview/{d['confirmId']}.mp4", raw=True)[0] == 404)
    start(cid=d["confirmId"], slug=POST, kind="post")
    check("published with its reply, without an upload", wait("x", POST)["status"] == "published" and len(sent("ch-x")[0]["thread"]) == 2
          and "upload" not in buf()["calls"] and not sent("ch-x")[0]["assets"], buf())
    time.sleep(0.3)
    check("marked as posted, the Short is not touched", item(POST)["platforms"]["x"]["posted"] and not item()["platforms"]["x"]["posted"])
    s, d = prepare(TEXT, "post")
    check("text post: LinkedIn only, no AI-video line", s == 200 and list(d["platforms"]) == ["linkedin"] and d["platforms"]["linkedin"]["caption"] == LI, d)
    check("LinkedIn published", start(("linkedin",), cid=d["confirmId"], linkedin=LI)[0] == 200 and wait("linkedin", TEXT)["status"] == "published", view("linkedin", TEXT))
    check("text posts stay by hand on Facebook", act("retry", "facebook", TEXT, "post")[0] == 400)
    check("a text post cannot go out twice", prepare(POST, "post")[0] == 409)


def rule_tests():
    print("\n== C. What is refused")
    fresh()
    cid = prepare()[1]["confirmId"]
    for name, kw, word in (
            ("X too long", {"x": "a" * 281}, "281/280"), ("link in the X post", {"x": "See dreamsalesjobs.com"}, "has a link"),
            ("empty X post", {"x": " "}, "is empty"), ("reply without a link", {"reply": "More here"}, "source link"),
            ("no reply", {"reply": ""}, "reply is empty"), ("reply too long", {"reply": "a " * 150 + "https://a.com"}, "/280"),
            ("pay word in the reply", {"reply": "Bonus: https://a.com"}, "pay"), ("pay word on X", {"x": "Great commission"}, "pay")):
        s, d = start(cid=cid, **kw)
        check(f"refused: {name}", s == 409 and word in d["error"], d)
    for name, pf, text, word in (("LinkedIn video without “AI”", "linkedin", LI, "made with AI"), ("LinkedIn too long", "linkedin", "AI " * 1001, "3000"),
                                 ("TikTok too long (emoji count 2)", "tiktok", "😀" * 1101, "2202/2200"), ("pay word on TikTok", "tiktok", "Good salary", "pay")):
        s, d = start((pf,), cid=cid, **{pf: text})
        check(f"refused: {name}", s == 409 and word in d["error"], d)
    check("no Origin refused", call("/api/publish/prepare", {"slug": SLUG}, origin=None)[0] == 403)
    check("nothing was sent", buf()["calls"] == {}, buf())


def failure_tests():
    print("\n== D. Problems on the way")
    fresh(fail={"upload": ["500"], "part": ["lost"], "create": ["busy"]})
    start()
    check("upload problems: tried again, one post", wait("x")["status"] == "published" and len(sent()) == 1 and buf()["bad"] == [], buf())
    fresh(fail={"create": ["lost"]})
    start()
    check("draft saved, answer lost: one post, the other stays a draft", wait("x")["status"] == "published" and len(sent()) == 1
          and len(buf()["posts"]) == 2, buf())
    for step, how, word in (("create", "refuse", "Not allowed (hidden)"), ("create", "scope", "may not do this"), ("send", "refuse", "Not allowed (hidden)")):
        fresh(fail={step: [how]})
        start()
        v = wait("x")
        check(f"{step} {how}: stops with the reason", v["status"] == "failed" and word in v["error"] and v["retry"] and not sent(), v)
    act("retry")
    check("try again sends the same draft", wait("x")["status"] == "published" and len(buf()["posts"]) == 1, buf())
    fresh(novideo=True)
    start()
    v = wait("x")
    check("draft without the video: not sent", v["status"] == "failed" and "without the video" in v["error"] and not sent(), v)
    fresh(fail={"create": ["login"]})
    start()
    check("key refused: needs a new key", wait("x")["status"] == "needs_reconnect", view("x"))

    print("\n== E. Never twice")
    for how in ("lost", "500"):
        fresh(fail={"send": [how]})
        start()
        v = wait("x")
        check(f"send {how}: asked Buffer what happened", v["status"] == ("published" if how == "lost" else "failed") and len(sent()) == (how == "lost"), (v, buf()))
    act("retry")
    check("  then the same draft goes out", wait("x")["status"] == "published" and len(buf()["posts"]) == 1, buf())
    fresh(end="stay")
    start()
    v = wait("x")
    check("Buffer never finishes -> not certain, no retry", v["status"] == "unknown" and not v["retry"] and act("retry")[0] == 409, v)
    steer(end="sent")
    act("check")
    check("  check again finds it", wait("x")["status"] == "published" and buf()["calls"]["send"] == 1, buf())
    fresh(end="error")
    start(("linkedin",))
    v = wait("linkedin")
    check("platform refuses: failed with its words", v["status"] == "failed" and "The platform said no" in v["error"] and v["retry"], v)
    start(("x",))
    v = wait("x")
    check("X with a reply refuses: a person must look first", v["status"] == "unknown" and "The platform said no" in v["error"], v)
    steer(end="sent")
    act("not-there")
    act("retry")
    check("  not there -> a new draft is sent", wait("x")["status"] == "published" and len(sent("ch-x")) == 1, buf())


def restart_tests(srv):
    print("\n== F. Client Studio closed halfway")
    fresh(end="stay")
    start(slug=POST, kind="post")
    for _ in range(200):
        if sent():
            break
        time.sleep(0.01)
    srv.stop()
    steer(end="sent")
    srv.start()
    check("after a restart a sent post is only looked up", wait("x", POST)["status"] == "published" and buf()["calls"]["send"] == 1, buf())


def connect_tests(srv):
    print("\n== G. Connect with a key")
    srv.stop()
    srv.start(CLIENT_STUDIO_BUFFER_LOGIN="1")
    fresh()
    file = DATA / "_buffer.json"
    status = lambda: call("/api/buffer")[1]
    go = lambda what, b=None, **k: call(f"/api/buffer/{what}", b or {}, **k)
    names = lambda: {a["platform"]: a["name"] for a in status()["accounts"]}
    online = lambda: call("/api/ready")[1]["publish"]["platforms"]
    check("starts not connected", not status()["connected"] and "x" not in online())
    check("no or foreign Origin refused", go("app", {"key": fake.KEY}, origin=None)[0] == go("app", {"key": fake.KEY}, origin="http://evil.example")[0] == 403)
    check("foreign Host refused", call("/api/buffer", headers={"Host": "evil.example"})[0] == 403)
    check("nonsense refused", go("app", {"key": "abc"})[0] == 409 and go("test")[0] == 409)
    wrong = go("app", {"key": "wrong-buffer-key-9999"})
    check("wrong key refused, not echoed, not saved", wrong[0] == 409 and "9999" not in json.dumps(wrong[1]) and not file.exists(), wrong)
    s, r = go("app", {"key": fake.KEY})
    check("connected, with the names", s == 200 and r["note"]["ok"] and names() == {"x": "Test X", "linkedin": "Test LinkedIn", "tiktok": "Test TikTok"}, r)
    check("ready to publish", {"x", "linkedin", "tiktok"} <= set(online()) and "ch-ig" not in json.dumps(r), online())
    start()
    check("publishes with the saved key", wait("x")["status"] == "published", view("x"))
    cid = prepare()[1]["confirmId"]
    steer(channels=[fake.channel("twitter", "ch-x", "Test X", isDisconnected=True), fake.channel("linkedin", "a", "Person"), fake.channel("linkedin", "b", "Company")])
    r = go("test")[1]
    check("lost login at Buffer is named, two accounts must be chosen", not r["note"]["ok"] and "X (Test X)" in r["note"]["text"]
          and "Choose the account for LinkedIn" in r["note"]["text"] and not {"x", "linkedin", "tiktok"} & set(online()), r)
    check("an old confirmation is refused", start(("linkedin",), cid=cid)[0] == 409)
    check("choose", go("choose", {"platform": "linkedin", "account": "b"})[0] == 200 and names()["linkedin"] == "Company"
          and go("choose", {"platform": "linkedin", "account": "zzz"})[0] == 409, names())
    go("test")
    srv.stop()
    srv.start(CLIENT_STUDIO_BUFFER_LOGIN="1")
    check("choice kept after Check again and a restart", names()["linkedin"] == "Company", names())
    steer(revoked=True)
    r = go("test")[1]
    check("key deleted at Buffer: needs a new key", r["problem"] and not r["note"]["ok"], r)
    steer(reset=True)
    r = go("app", {"key": fake.KEY})[1]
    check("a new key solves it", not r["problem"] and names()["x"] == "Test X", r)
    zipped = zipfile.ZipFile(io.BytesIO(call("/api/diagnostics.zip", raw=True)[1]))
    key = fake.KEY.encode()
    check("no key in answers, files, server output or diagnostics", key not in call("/api/buffer", raw=True)[1]
          and not any(key in zipped.read(n) for n in zipped.namelist()) and not [p for p in WORK.rglob("*") if p.is_file() and key in p.read_bytes()])
    code = call("/api/phone", {"enabled": True})[1]["code"]
    check("refused from a phone", code and call("/api/buffer", base=f"http://127.0.0.1:{PORT + 1}")[0] in (401, 403))
    call("/api/phone", {"enabled": False})
    go("disconnect")
    check("disconnect deletes the key", not status()["connected"] and json.loads(file.read_text(encoding="utf-8")) == {} and "x" not in online(), status())


if __name__ == "__main__":
    fixtures.make_work(WORK)
    (WORK / "out" / f"{SLUG}-posting.md").write_text("# Posting pack\n\n" + "\n\n".join(f"## {h}\n```\n{x}\n```" for h, x in (
        ("TikTok caption", TT), ("LinkedIn post", LI), ("X post 1", X1), ("X post 2", X2), ("X first reply (link)", REPLY))) + "\n", encoding="utf-8")
    VIDEO.write_bytes(b"video one" * 500)
    posts = DATA / "posts"
    m = json.loads((posts / f"{POST}.json").read_text(encoding="utf-8"))
    fixtures.write(posts / f"{POST}.json", {**m, "status": "approved"})
    fixtures.write(posts / f"{TEXT}.json", {**m, "title": "Text post", "type": "text", "status": "approved"})
    fixtures.write(posts / f"{TEXT}.content.json", {"title": "Text post", "blocks": [
        {"key": "linkedin", "text": LI}, {"key": "facebook", "text": LI}], "facts": [], "sources": []})
    for server in (fake_meta.serve(t.META), fake.serve(BUF)):
        threading.Thread(target=server.serve_forever, daemon=True).start()
    srv = t.Server()
    t.ENV["CLIENT_STUDIO_META_LOGIN"] = "1"           # only Buffer is connected here
    srv.start()
    try:
        happy_tests()
        rule_tests()
        failure_tests()
        restart_tests(srv)
        connect_tests(srv)
    finally:
        if os.environ.get("CS_KEEP_LOG"):
            shutil.copy2(WORK / "server-output.txt", os.environ["CS_KEEP_LOG"])
        srv.stop()
        shutil.rmtree(WORK, ignore_errors=True)
    print(f"\n{len(t.OK)} passed, {len(t.FAIL)} failed")
    for f in t.FAIL:
        print("  FAILED:", f)
    sys.exit(1 if t.FAIL else 0)
