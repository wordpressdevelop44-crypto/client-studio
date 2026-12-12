"""A pretend YouTube + Google login on this computer, for tests and demos. Nothing reaches the internet.

    python tests/fake_youtube.py [port]     (default 3951)

Tests steer it with POST /_test:
    {"reset": true}
    {"fail": {"<step>": ["<how>", ...]}}    next answers for a step, used up one by one
        steps: start upload publish state
        how:   500 | login | refuse | limit | off | lost (done, but no answer) | half (half the file arrived, then cut) | private | ok
    {"stuck": true}                         videos stay "uploaded" (not processed)
    {"gone": true}                          videos are missing from the list
    {"channel": null | {"id", "name"}}, {"scope": "..."}, {"revoked": true}
The login (o/oauth2/v2/auth) is a page with two links. CLIENT with SECRET is the only app.
GET /_test returns {"videos": [...], "calls": {step: n}, "bad": [...], "revoked": bool}.
"""
import base64
import hashlib
import json
import re
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CLIENT, SECRET = "123456-demo.apps.googleusercontent.com", "GOCSPX-fake-secret-000"
CODE, ACCESS, REFRESH = "fake-yt-code-321", "fake-yt-access", "fake-yt-refresh-654"
SCOPE = "https://www.googleapis.com/auth/youtube"
RIGHTS = {"containsSyntheticMedia": True, "selfDeclaredMadeForKids": False}
LOCK = threading.Lock()
S = {}


def reset():
    S.clear()
    S.update(videos={}, sessions={}, calls={}, bad=[], fail={}, stuck=False, gone=False, n=0, revoked=False, scope=SCOPE,
             channel={"id": "UCtest", "name": "Test Channel"}, challenge="")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def answer(self, data, code=200, **headers):
        body = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(code)
        for k, v in {"Content-Type": "application/json", **headers}.items():
            self.send_header(k.replace("_", "-"), v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def no(self, code, reason, text):
        self.answer({"error": {"code": code, "message": text, "errors": [{"reason": reason, "message": text}]}}, code)

    def cut(self):
        self.close_connection = True
        self.connection.close()

    def how(self, name):
        S["calls"][name] = S["calls"].get(name, 0) + 1
        return (S["fail"].get(name) or ["ok"]).pop(0)

    def failed(self, how):
        """True = this answer was a failure the test asked for. The token is echoed on purpose."""
        bad = {"500": (500, "backendError", "Server error"), "login": (401, "authError", "Invalid Credentials"),
               "refuse": (400, "invalidTitle", f"Title not allowed {ACCESS}"), "limit": (403, "quotaExceeded", "Quota"),
               "off": (403, "accessNotConfigured", "YouTube Data API v3 has not been used")}.get(how)
        if bad:
            self.no(*bad)
        return bool(bad)

    def body(self):
        return self.rfile.read(int(self.headers.get("Content-Length") or 0))

    def allowed(self):
        if self.headers.get("Authorization") == f"Bearer {ACCESS}" and not S["revoked"]:
            return True
        self.no(401, "authError", "Invalid Credentials")
        return False

    def do_POST(self):
        u, raw = urllib.parse.urlparse(self.path), self.body()
        if u.path == "/_test":
            b = json.loads(raw or b"{}")
            with LOCK:
                if b.get("reset"):
                    reset()
                S.update({k: b[k] for k in ("fail", "stuck", "gone", "channel", "scope", "revoked") if k in b})
            return self.answer({"ok": True})
        if u.path in ("/token", "/revoke"):
            return self.login_call(u.path, dict(urllib.parse.parse_qsl(raw.decode())))
        if u.path == "/upload/youtube/v3/videos" and self.allowed():
            with LOCK:
                how = self.how("start")
                if how == "ok":
                    S["n"] += 1
                    b, sid = json.loads(raw), f"s{S['n']}"
                    if {**RIGHTS, "privacyStatus": "private"} != b.get("status"):
                        S["bad"].append(f"upload with {b.get('status')}")
                    S["sessions"][sid] = {"size": int(self.headers["X-Upload-Content-Length"]), "data": b"", "video": None, **b["snippet"]}
            if not self.failed(how):
                self.answer(b"", Location=f"http://127.0.0.1:{self.server.server_port}/upload/session/{sid}")

    def do_PUT(self):
        u, raw = urllib.parse.urlparse(self.path), self.body()
        if not self.allowed():
            return
        if u.path.startswith("/upload/session/"):
            return self.session(S["sessions"][u.path.rsplit("/", 1)[1]], raw)
        b = json.loads(raw)
        with LOCK:
            how, v = self.how("publish"), S["videos"].get(b["id"])
            if how in ("ok", "lost"):
                if {**RIGHTS, "privacyStatus": "public"} != b.get("status") or not v["processed"]:
                    S["bad"].append(f"published with {b.get('status')}")
                v["public"] = True
        if how == "lost":
            return self.cut()
        if not self.failed(how):
            self.answer({"id": b["id"], "status": {"privacyStatus": "private" if how == "private" else "public"}})

    def session(self, s, raw):
        asked = re.fullmatch(r"bytes \*/(\d+)", self.headers.get("Content-Range") or "")
        with LOCK:
            how = "ok"
            if not asked:
                how = self.how("upload")
                part = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", self.headers.get("Content-Range") or "")
                if (int(part.group(1)) if part else 0) != len(s["data"]):
                    S["bad"].append("upload continued at the wrong place")
                s["data"] += raw[:len(raw) // 2] if how == "half" else raw if how in ("ok", "lost") else b""
            if len(s["data"]) == s["size"] and not s["video"]:
                s["video"] = f"vid{len(S['videos']) + 1}"
                S["videos"][s["video"]] = {"id": s["video"], "title": s["title"], "description": s["description"], "size": s["size"],
                                           "public": False, "processed": False}
        if how in ("lost", "half"):
            return self.cut()
        if self.failed(how):
            return
        if s["video"]:
            return self.answer({"id": s["video"]}, 200 if asked else 201)
        self.answer(b"", 308, **({"Range": f"bytes=0-{len(s['data']) - 1}"} if s["data"] else {}))

    def login_call(self, path, q):
        def no(code, error, text=""):
            self.answer({"error": error, "error_description": f"{text} {q.get('client_secret')} {q.get('code')}"}, code)
        if path == "/revoke":
            S["revoked"] = q.get("token") == REFRESH
            return self.answer({}) if S["revoked"] else no(400, "invalid_token")
        if (q.get("client_id"), q.get("client_secret")) != (CLIENT, SECRET):
            return no(401, "invalid_client", "The OAuth client was not found.")
        if q.get("grant_type") == "refresh_token":
            if q.get("refresh_token") != REFRESH or S["revoked"]:
                return no(400, "invalid_grant", "Token has been expired or revoked.")
            return self.answer({"access_token": ACCESS, "expires_in": 3599, "scope": SCOPE})
        proof = base64.urlsafe_b64encode(hashlib.sha256(q.get("code_verifier", "").encode()).digest()).rstrip(b"=").decode()
        if q.get("code") != CODE or proof != S["challenge"] or not q.get("redirect_uri", "").startswith("http://127.0.0.1:"):
            return no(400, "invalid_grant", "Malformed auth code.")
        self.answer({"access_token": ACCESS, "refresh_token": REFRESH, "expires_in": 3599, "scope": S["scope"]})

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = dict(urllib.parse.parse_qsl(u.query))
        if u.path == "/_test":
            with LOCK:
                return self.answer({"videos": list(S["videos"].values()), **{k: S[k] for k in ("calls", "bad", "revoked")}})
        if u.path == "/o/oauth2/v2/auth":
            S["challenge"] = q["code_challenge"]
            back = q["redirect_uri"] + "?" + urllib.parse.urlencode({"state": q["state"]})
            return self.answer(f"<!doctype html><title>Pretend Google login</title><body style='font:18px sans-serif;margin:60px'>"
                               f"<h1>Pretend Google login</h1><p><a href='{back}&code={CODE}'>Allow</a></p>"
                               f"<p><a href='{back}&error=access_denied'>Cancel</a></p>".encode(), Content_Type="text/html; charset=utf-8")
        if not self.allowed():
            return
        if u.path == "/youtube/v3/channels":
            c = S["channel"]
            return self.answer({"items": [{"id": c["id"], "snippet": {"title": c["name"]}}]} if c else {})
        with LOCK:
            how, v = self.how("state"), S["videos"].get(q.get("id"))
            if v and not S["stuck"]:
                v["processed"] = True
        if not self.failed(how):
            self.answer({"items": [{"id": v["id"], "status": {"uploadStatus": "processed" if v["processed"] else "uploaded",
                                                              "privacyStatus": "public" if v["public"] else "private"}}]}
                        if v and not S["gone"] else {"items": []})


def serve(port):
    reset()
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 3951
    print(f"Fake YouTube at http://127.0.0.1:{port}", flush=True)
    serve(port).serve_forever()
