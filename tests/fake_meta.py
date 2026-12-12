"""A pretend Meta (Instagram + Facebook API) on this computer, for tests and demos. Nothing reaches the internet.

    python tests/fake_meta.py [port]        (default 3950)

It remembers what was "posted" and checks every request like the real one should (token, AI label, upload size).
Tests steer it with POST /_test:
    {"reset": true}                               forget everything
    {"fail": {"<step>": ["<how>", ...]}}          next answers for a step, used up one by one
        steps: ig_create ig_upload ig_publish ig_state fb_create fb_upload fb_publish fb_state
        how:   500 | login | refuse | busy | process, badfile (how the upload server says no) | lost (done, but no answer) | drop (not done, no answer) | ok
    {"stuck": true}                               videos stay "processing"
    {"pages": [...], "denied": [...]}             the Pages and refused permissions of the next login
The login (dialog/oauth) is a page with two links. App 123456789 with secret "ab" * 16 is the only app.
GET /_test returns {"posts": [...], "calls": {step: n}, "bad": [...]}.
"""
import json
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOKEN = "fake-token-123"                  # of the Page
USER, SHORT, CODE = "fake-user-token-456", "fake-short-token-789", "fake-login-code-321"
APP, SECRET, CONFIG = "123456789", "ab" * 16, "987654321"
PAGES = [{"id": "1001", "name": "Test Page", "instagram_business_account": {"id": "1784", "username": "test_account"}}]
PERMISSIONS = ["instagram_basic", "instagram_content_publish", "pages_show_list", "pages_read_engagement", "pages_manage_posts"]
LOCK = threading.Lock()
S = {}


def reset():
    S.clear()
    S.update(posts=[], calls={}, bad=[], fail={}, stuck=False, items={}, n=0, pages=PAGES, denied=[], revoked=False)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def answer(self, data, code=200):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def step(self, name, do):
        """Run one API step, or the failure a test asked for. The token is echoed in errors on purpose."""
        with LOCK:
            S["calls"][name] = S["calls"].get(name, 0) + 1
            how = (S["fail"].get(name) or ["ok"]).pop(0)
            result = do() if how in ("ok", "lost") else None
        if how in ("lost", "drop"):
            self.close_connection = True
            return self.connection.close()
        if how == "ok":
            return self.answer(result)
        if how in ("process", "badfile"):
            return self.answer({"debug_info": {"retriable": False, "type": "ProcessingFailedError" if how == "process" else "BadFile",
                                               "message": "Request processing failed" if how == "process" else f"Wrong file {TOKEN}"}}, 400)
        code, err = {"500": (500, {"code": 2, "message": "Server error"}), "login": (400, {"code": 190, "message": f"Expired {TOKEN}"}),
                     "busy": (400, {"code": 4, "message": "Request limit"}),
                     "refuse": (400, {"code": 100, "message": f"Caption not allowed {TOKEN}"})}[how]
        self.answer({"error": err}, code)

    def new(self, kind, **values):
        S["n"] += 1
        rid = f"{kind}{S['n']}"
        S["items"][rid] = {"kind": kind, "uploaded": False, "posted": False, **values}
        return rid

    def post_it(self, rid, platform, caption, ai):
        it = S["items"][rid]
        if not it["uploaded"]:
            S["bad"].append(f"{rid} published before the upload")
        if it["posted"]:
            S["bad"].append(f"{rid} published twice")
        else:
            S["posts"].append({"platform": platform, "caption": caption, "ai": ai, "size": it["uploaded"]})
        it["posted"] = True

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        parts = urllib.parse.urlparse(self.path).path.strip("/").split("/")
        if parts == ["_test"]:
            b = json.loads(raw or b"{}")
            with LOCK:
                if b.get("reset"):
                    reset()
                S.update({k: b[k] for k in ("fail", "stuck", "pages", "denied", "revoked") if k in b})
            return self.answer({"ok": True})
        if parts[0] in ("ig-api-upload", "video-upload"):
            rid, name = parts[-1], "ig_upload" if parts[0] == "ig-api-upload" else "fb_upload"

            def upload():
                if self.headers.get("Authorization") != f"OAuth {TOKEN}" or self.headers.get("file_size") != str(len(raw)):
                    S["bad"].append(f"{name}: wrong headers")
                S["items"][rid]["uploaded"] = len(raw)
                return {"success": True}
            return self.step(name, upload)
        q = dict(urllib.parse.parse_qsl(raw.decode()))
        if q.get("access_token") != TOKEN:
            S["bad"].append("wrong token")
        what = parts[-1]
        if what == "media":
            return self.step("ig_create", lambda: {"id": self.new("ig", caption=q.get("caption"), ai=q.get("is_ai_generated"))})
        if what == "media_publish":
            def publish():
                it = S["items"][q["creation_id"]]
                self.post_it(q["creation_id"], "instagram", it["caption"], it["ai"])
                return {"id": "m" + q["creation_id"]}
            return self.step("ig_publish", publish)
        if what == "video_reels" and q.get("upload_phase") == "start":
            return self.step("fb_create", lambda: {"video_id": self.new("fb")})
        if what == "video_reels":
            def finish():
                self.post_it(q["video_id"], "facebook", q.get("description"), q.get("is_ai_generated"))
                return {"success": True}
            return self.step("fb_publish", finish)
        self.answer({"error": {"code": 100, "message": "Unknown path"}}, 404)

    def login_call(self, path, what, q):
        """The calls around the login. True = answered."""
        def no(code, text):
            self.answer({"error": {"code": code, "message": f"{text} {q.get('client_secret')} {q.get('access_token')}"}}, 400)
            return True
        token = q.get("access_token")
        if path.endswith("/dialog/oauth"):
            back = q["redirect_uri"] + "?" + urllib.parse.urlencode({"state": q["state"]})
            body = (f"<!doctype html><title>Pretend Facebook login</title><body style='font:18px sans-serif;margin:60px'>"
                    f"<h1>Pretend Facebook login</h1><p><a href='{back}&code={CODE}'>Allow</a></p>"
                    f"<p><a href='{back}&error=access_denied'>Cancel</a></p>").encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return True
        if path.endswith("/oauth/access_token"):
            if (q.get("client_id"), q.get("client_secret")) != (APP, SECRET):
                return no(101, "Wrong app")
            if q.get("grant_type") == "fb_exchange_token":
                return self.answer({"access_token": USER}) or True if q.get("fb_exchange_token") == SHORT else no(100, "Wrong token")
            if q.get("code") != CODE or not q.get("redirect_uri", "").startswith("http://localhost:"):
                return no(100, "Wrong code")
            return self.answer({"access_token": SHORT}) or True
        if what == APP:
            return self.answer({"id": APP, "name": "Test App"}) or True if token == f"{APP}|{SECRET}" else no(190, "Invalid app token")
        if what == "permissions":
            if token != USER:
                return no(190, "Wrong user token")
            return self.answer({"data": [{"permission": p, "status": "declined" if p in S["denied"] else "granted"}
                                         for p in PERMISSIONS]}) or True
        if what == "accounts":
            return self.answer({"data": [{**p, "access_token": TOKEN} for p in S["pages"]]}) or True if token == USER else no(190, "Wrong user token")
        if q.get("fields") in ("name", "username"):
            return no(190, "Session expired") if S["revoked"] or token != TOKEN else self.answer({"id": what, q["fields"]: "x"}) or True
        return False

    def do_DELETE(self):
        u = urllib.parse.urlparse(self.path)
        if not u.path.endswith("/me/permissions") or dict(urllib.parse.parse_qsl(u.query)).get("access_token") != USER:
            return self.answer({"error": {"code": 190, "message": "Wrong user token"}}, 400)
        S["revoked"] = True
        self.answer({"success": True})

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        rid, fields = u.path.strip("/").split("/")[-1], dict(urllib.parse.parse_qsl(u.query)).get("fields")
        if rid == "_test":
            with LOCK:
                return self.answer({k: S[k] for k in ("posts", "calls", "bad", "revoked")})
        if self.login_call(u.path, rid, dict(urllib.parse.parse_qsl(u.query))):
            return
        it = S["items"].get(rid) or {}
        if fields == "status_code":
            return self.step("ig_state", lambda: {"status_code": "PUBLISHED" if it["posted"] else
                                                  "IN_PROGRESS" if S["stuck"] or not it["uploaded"] else "FINISHED"})
        if fields == "status":
            return self.step("fb_state", lambda: {"status": {
                "video_status": "ready" if it["posted"] and not S["stuck"] else "processing", "publishing_phase":
                {"status": "complete", "publish_status": "published"} if it["posted"] and not S["stuck"] else {"status": "not_started"}}})
        if fields == "permalink":
            return self.answer({"permalink": f"https://www.instagram.com/reel/{rid}/"})
        if fields == "permalink_url":
            return self.answer({"permalink_url": f"/reel/{rid}/"})
        self.answer({"error": {"code": 100, "message": "Unknown path"}}, 404)


def serve(port):
    reset()
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 3950
    print(f"Fake Meta at http://127.0.0.1:{port}", flush=True)
    serve(port).serve_forever()
