"""A pretend Buffer on this computer, for tests and demos. Nothing reaches the internet.

    python tests/fake_buffer.py [port]     (default 3952)

Tests steer it with POST /_test:
    {"reset": true}
    {"fail": {"<step>": ["<how>", ...]}}    next answers for a step, used up one by one
        steps: upload part create send read
        how:   500 | login | scope | busy | refuse | lost (done, but no answer) | ok
    {"end": "sent" | "error" | "stay"}      what happens to a post that is sent ("stay" = still "sending")
    {"channels": [...]}, {"novideo": true} (drafts lose their video), {"revoked": true}
KEY is the only key that works. GET /_test returns {"posts": [...], "calls": {step: n}, "bad": [...]}.
"""
import base64
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KEY = "fake-buffer-key-0001"
LOCK = threading.Lock()
S = {}


def channel(service, cid, name, **more):
    return {"id": cid, "name": name, "displayName": name, "service": service, "type": "profile", "isDisconnected": False, "isLocked": False, **more}


def reset():
    S.clear()
    S.update(posts={}, uploads={}, calls={}, bad=[], fail={}, end="sent", novideo=False, revoked=False, channels=[
        channel("twitter", "ch-x", "Test X"), channel("linkedin", "ch-linkedin", "Test LinkedIn"),
        channel("tiktok", "ch-tiktok", "Test TikTok"), channel("instagram", "ch-ig", "Not used")])


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def answer(self, data, code=200, **headers):
        body = b"" if data is None else json.dumps(data).encode()
        self.send_response(code)
        for k, v in {"Content-Type": "application/json", **headers}.items():
            self.send_header(k.replace("_", "-"), v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def how(self, step):
        S["calls"][step] = S["calls"].get(step, 0) + 1
        return (S["fail"].get(step) or ["ok"]).pop(0)

    def failed(self, how, graph=True):
        """True = this answer was a failure the test asked for. The key is echoed on purpose."""
        if how == "lost":
            self.close_connection = True
            self.connection.close()
        elif how == "busy":
            self.answer({"errors": [{"message": "Too many", "extensions": {"code": "RATE_LIMIT_EXCEEDED"}}]}, 429)
        elif how != "ok" and graph:
            code = {"500": "UNEXPECTED", "login": "UNAUTHORIZED", "scope": "FORBIDDEN"}[how]
            self.answer({"data": None, "errors": [{"message": f"No {KEY}", "extensions": {"code": code}}]})
        elif how != "ok":
            self.answer({"error": f"No {KEY}"}, {"500": 500, "login": 401, "scope": 403, "refuse": 422}[how])
        return how != "ok"

    def do_GET(self):
        with LOCK:
            self.answer({"posts": list(S["posts"].values()), "calls": S["calls"], "bad": S["bad"]})

    def allowed(self):
        if self.headers.get("Authorization") == f"Bearer {KEY}" and not S["revoked"]:
            return True
        self.answer({"errors": [{"message": "Not authorized", "extensions": {"code": "UNAUTHORIZED"}}]}, 401)
        return False

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if self.path == "/_test":
            b = json.loads(raw or b"{}")
            with LOCK:
                if b.get("reset"):
                    reset()
                S.update({k: b[k] for k in ("fail", "end", "channels", "novideo", "revoked") if k in b})
            return self.answer({"ok": True})
        if not self.allowed():
            return
        if self.path == "/uploads":
            with LOCK:
                how = self.how("upload")
                if how == "ok":
                    meta = dict(x.split(" ") for x in self.headers["Upload-Metadata"].split(","))
                    if base64.b64decode(meta["organizationId"]) != b"org1" or not base64.b64decode(meta["filename"]).endswith(b".mp4"):
                        S["bad"].append("upload without the right details")
                    uid = f"as{len(S['uploads']) + 1}"
                    S["uploads"][uid] = {"size": int(self.headers["Upload-Length"]), "got": 0}
            if not self.failed(how, graph=False):
                self.answer(None, 201, Location=f"http://127.0.0.1:{self.server.server_port}/uploads/{uid}")
            return
        b = json.loads(raw)
        with LOCK:
            self.graph(b["query"], b["variables"])

    def do_PATCH(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if not self.allowed():
            return
        uid = self.path.rsplit("/", 1)[1]
        with LOCK:
            how, u = self.how("part"), S["uploads"][uid]
            if int(self.headers["Upload-Offset"]) != u["got"]:
                S["bad"].append("part at the wrong place")
            u["got"] += len(raw)
        if not self.failed(how, graph=False):
            self.answer({"id": uid, "type": "video", "status": "ready"} if u["got"] == u["size"] else None, 200 if u["got"] == u["size"] else 204)

    def no(self, name, text):
        self.answer({"data": {name: {"__typename": "InvalidInputError", "message": text}}})

    def graph(self, q, v):
        if "organizations" in q:
            return self.answer({"data": {"account": {"organizations": [{"id": "org1"}]}}})
        if "channels(" in q:
            return self.answer({"data": {"channels": S["channels"]}})
        if "post(" in q:
            how, p = self.how("read"), S["posts"].get(v["id"])
            if self.failed(how):
                return
            if not p:
                return self.answer({"data": None, "errors": [{"message": "Not found", "extensions": {"code": "NOT_FOUND"}}]})
            if p["status"] == "sending" and S["end"] != "stay":
                p["status"] = S["end"]
            ok = p["status"] == "sent"
            return self.answer({"data": {"post": {
                "id": p["id"], "status": p["status"], "text": p["text"], "assets": [] if p["thread"] else p["assets"],
                "externalLink": f"https://example.com/{p['channel']}/{p['id']}" if ok else None,
                "error": {"message": "The platform said no"} if p["status"] == "error" else None,
                "metadata": {"thread": p["thread"]} if p["channel"] == "ch-x" else {}}}})
        name, i = ("createPost" if "createPost" in q else "editPost"), v["input"]
        how = self.how("create" if name == "createPost" else "send")
        if how == "refuse":
            return self.no(name, f"Not allowed {KEY}")
        if how not in ("ok", "lost"):
            return self.failed(how)
        if name == "createPost":
            p = {"id": f"p{len(S['posts']) + 1}", "channel": i["channelId"], "status": "draft"}
            if not i.get("saveToDraft"):
                S["bad"].append("not saved as a draft first")
        else:
            p = S["posts"][i["id"]]
            if p["status"] != "draft":
                self.no(name, "This post cannot be edited.")
                return
            p["status"] = "sending"
            if i.get("mode") != "shareNow" or i.get("saveToDraft") is not False:
                S["bad"].append("not sent now")
        m = i.get("metadata") or {}
        files = lambda a: [{"id": x["video"]["id"]} for x in a or []]
        thread = [{"text": t["text"], "assets": files(t.get("assets"))} for t in (m.get("twitter") or {}).get("thread") or []]
        p.update(text=i["text"], assets=files(i.get("assets")), thread=thread, ai=any(x.get("isAiGenerated") for x in m.values()))
        if thread and (thread[0]["text"] != p["text"] or thread[0]["assets"] != p["assets"]):
            S["bad"].append("thread does not start with the post")
        if i.get("schedulingType") != "automatic" or any(a["id"] not in S["uploads"] for a in p["assets"]):
            S["bad"].append("wrong type or unknown video")
        if S["novideo"]:
            p["assets"] = []
            for t in p["thread"]:
                t["assets"] = []
        S["posts"][p["id"]] = p
        if not self.failed(how):
            self.answer({"data": {name: {"__typename": "PostActionSuccess", "post": {"id": p["id"], "status": p["status"]}}}})


def serve(port):
    reset()
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 3952
    print(f"Fake Buffer at http://127.0.0.1:{port}", flush=True)
    serve(port).serve_forever()
