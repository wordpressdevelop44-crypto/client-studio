"""A pretend Meta (Instagram + Facebook API) on this computer, for tests and demos. Nothing reaches the internet.

    python tests/fake_meta.py [port]        (default 3950)

It remembers what was "posted" and checks every request like the real one should (token, AI label, upload size).
Tests steer it with POST /_test:
    {"reset": true}                               forget everything
    {"fail": {"<step>": ["<how>", ...]}}          next answers for a step, used up one by one
        steps: ig_create ig_upload ig_publish ig_state fb_create fb_upload fb_publish fb_state
        how:   500 | login | refuse | busy | lost (done, but no answer) | drop (not done, no answer) | ok
    {"stuck": true}                               videos stay "processing"
GET /_test returns {"posts": [...], "calls": {step: n}, "bad": [...]}.
"""
import json
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOKEN = "fake-token-123"
LOCK = threading.Lock()
S = {}


def reset():
    S.clear()
    S.update(posts=[], calls={}, bad=[], fail={}, stuck=False, items={}, n=0)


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
                S.update({k: b[k] for k in ("fail", "stuck") if k in b})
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

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        rid, fields = u.path.strip("/").split("/")[-1], dict(urllib.parse.parse_qsl(u.query)).get("fields")
        if rid == "_test":
            with LOCK:
                return self.answer({k: S[k] for k in ("posts", "calls", "bad")})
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
