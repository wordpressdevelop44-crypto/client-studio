"""Buffer API calls (X, LinkedIn and TikTok). The only file that talks to Buffer. Design: docs/publish-buffer.md.

The person connects the accounts at buffer.com, makes an API key there and pastes it in Settings > Connections.
WORK/data/_buffer.json keeps the names and ids of the accounts; the key in it is sealed by the operating system (secretbox.py).
Publishing: the video is uploaded, the post is saved at Buffer as a DRAFT (nobody sees it), and only then that same draft
is sent. One draft can become only one post.
Tests and demos point this file at tests/fake_buffer.py on this computer instead.
"""
import base64
import http.client
import json
import os
import re
import secrets
import time
import urllib.error
import urllib.request

import meta
import secretbox
from meta import MetaError, NotSent

API, UPLOADS = "https://api.buffer.com", "https://uploads.buffer.com"
SERVICES = {"x": "twitter", "linkedin": "linkedin", "tiktok": "tiktok"}       # our name -> Buffer's name
NAMES = {"x": "X", "linkedin": "LinkedIn", "tiktok": "TikTok"}
PART = 48 * 1024 * 1024                   # Buffer takes at most 100 MB in one request
ASSET_POLLS, ASSET_SECONDS = 12, 5

CHANNELS = """query Channels($org: OrganizationId!) { channels(input: {organizationId: $org}) {
  id name displayName service type isDisconnected isLocked } }"""
CREATE = """mutation Create($input: CreatePostInput!) { createPost(input: $input) { __typename
  ... on PostActionSuccess { post { id status } } ... on MutationError { message } } }"""
EDIT = """mutation Send($input: EditPostInput!) { editPost(input: $input) { __typename
  ... on PostActionSuccess { post { id status } } ... on MutationError { message } } }"""
READ = """query Read($id: PostId!) { post(input: {id: $id}) { id status text externalLink error { message } assets { id }
  metadata { ... on TwitterPostMetadata { thread { text assets { id } } } } } }"""
ASSET = """query Asset($org: OrganizationId!, $ids: [AssetId!]!) { assets(input: {organizationId: $org, ids: $ids}) {
  edges { node { id status } } } }"""


def fake_url():
    """Address of the fake Buffer: only in test mode and only on this computer."""
    url = os.environ.get("CLIENT_STUDIO_BUFFER_URL") or ""
    return url if os.environ.get("CLIENT_STUDIO_TEST") == "1" and re.fullmatch(r"http://127\.0\.0\.1:\d+", url) else ""


class Client(meta.Client):
    """The connection and the calls. The sealed file works the same way as the one for Meta."""

    def __init__(self, file=None, read_json=None, write_json=None, port=3838):
        super().__init__(file, read_json, write_json, port)
        self.fake = fake_url()
        self.api, self.uploads = (self.fake, self.fake) if self.fake else (API, UPLOADS)
        self.always = bool(self.fake) and os.environ.get("CLIENT_STUDIO_BUFFER_LOGIN") != "1"

    def accounts(self):
        """{"x": {"id", "name", "org"}, ...}: the chosen account per platform."""
        if self.always:
            return {p: {"id": f"ch-{p}", "name": f"Test {NAMES[p]}", "org": "org1"} for p in SERVICES}
        d = self.load()
        return d.get("accounts") or {} if d.get("key") else {}

    def connection(self):
        return {p: {"id": a["id"], "name": a["name"]} for p, a in self.accounts().items()} or None

    def token(self):
        if self.always:
            return "fake-buffer-key-0001"
        d = self.load()
        if not d.get("key"):
            raise MetaError("reconnect", "Buffer is not connected.")
        try:
            return self._unseal(d["key"])
        except secretbox.SecretError:
            self._problem("The saved key cannot be read on this computer.")
            raise MetaError("reconnect", "The saved key cannot be read on this computer.") from None

    def _problem(self, text):
        with self.lock:
            d = self.load()
            if d.get("key") and d.get("problem") != text:
                self._save({**d, "problem": text})

    def status(self):
        """For Settings. Names and ids only."""
        d, acc = self.load(), self.accounts()
        found = d.get("found") or {}
        return {"test": bool(self.fake), "connected": self.always or bool(d.get("key")), "problem": d.get("problem"), "note": self.note,
                "since": d.get("since"), "accounts": [{"platform": p, "id": (acc.get(p) or {}).get("id"), "name": (acc.get(p) or {}).get("name"),
                "found": [{"id": a["id"], "name": a["name"]} for a in found.get(p) or []]} for p in SERVICES]}

    # --- connecting. Problems the person can solve are ValueErrors with a plain text
    def save_key(self, key):
        key = str(key or "").strip()
        if not re.fullmatch(r"[\x21-\x7e]{16,400}", key):
            raise ValueError("This does not look like a Buffer API key. Copy it again from Buffer (Settings > API).")
        try:
            found, broken = self._find(key)
        except MetaError as e:
            raise ValueError("Buffer does not accept this key. Copy it again, or make a new one." if e.kind == "reconnect" else str(e)) from None
        with self.lock:
            secretbox.forget(self.load().get("key"))
            self._save({"key": self._sealed("buffer", key), "since": time.strftime("%Y-%m-%d"), "found": found,
                        "accounts": self._pick(found, self.load().get("accounts") or {})})
            self._tell(broken)

    def _find(self, key=None):
        """-> ({platform: [accounts that can be used]}, [names of accounts that lost their login at Buffer])"""
        found, broken = {}, []
        orgs = ((self.query("query Account { account { organizations { id } } }", {}, key).get("account") or {}).get("organizations")) or []
        for org in orgs:
            for c in self.query(CHANNELS, {"org": org["id"]}, key).get("channels") or []:
                p = next((k for k, v in SERVICES.items() if v == c.get("service")), None)
                if not p:
                    continue
                name = str(c.get("displayName") or c.get("name") or NAMES[p])[:80]
                if c.get("isDisconnected") or c.get("isLocked"):
                    broken.append(f"{NAMES[p]} ({name})")
                else:
                    found.setdefault(p, []).append({"id": str(c["id"]), "name": name, "org": str(org["id"])})
        return found, broken

    @staticmethod
    def _pick(found, old):
        """Keep the chosen account while it still exists. With several accounts the person chooses."""
        out = {}
        for p, options in found.items():
            same = [a for a in options if a["id"] == (old.get(p) or {}).get("id")]
            if same or len(options) == 1:
                out[p] = (same or options)[0]
        return out

    def _tell(self, broken):
        d = self.load()
        ready = [NAMES[p] for p in SERVICES if p in d["accounts"]]
        choose = [NAMES[p] for p in SERVICES if d["found"].get(p) and p not in d["accounts"]]
        text = [f"The connection works: {', '.join(ready)}." if ready else "The key works."]
        if choose:
            text.append(f"Choose the account for {', '.join(choose)} below.")
        if broken:
            text.append(f"Reconnect at buffer.com: {', '.join(broken)}.")
        if not ready and not choose and not broken:
            text.append("But Buffer has no X, LinkedIn or TikTok account yet. Connect them at buffer.com, then click Check again.")
        self.note = {"ok": bool(ready) and not broken, "text": " ".join(text)}

    def choose(self, platform, account):
        with self.lock:
            d = self.load()
            a = next((x for x in (d.get("found") or {}).get(str(platform)) or [] if x["id"] == str(account)), None)
            if not a:
                raise ValueError("This account is not in the list any more. Click Check again.")
            self._save({**d, "accounts": {**(d.get("accounts") or {}), platform: a}})
            self._tell([])

    def test(self):
        """Reads the list of accounts again. Publishes nothing."""
        if self.always:
            self.note = {"ok": True, "text": "The connection works (test mode)."}
            return
        if not self.load().get("key"):
            raise ValueError("Buffer is not connected.")
        try:
            found, broken = self._find()
        except MetaError as e:
            self.note = {"ok": False, "text": str(e)}
            return
        with self.lock:
            d = self.load()
            self._save({**{k: v for k, v in d.items() if k != "problem"}, "found": found, "accounts": self._pick(found, d.get("accounts") or {})})
            self._tell(broken)

    def disconnect(self, forget_app=False):
        """Deletes the key here. Buffer has no call to cancel a key: the person does that on their site."""
        with self.lock:
            secretbox.forget(self.load().get("key"))
            self._save({})
            self.opened = {}
            self.note = {"ok": True, "text": "Disconnected. The key was deleted from this computer. Also delete it at buffer.com (Settings > API)."}

    # --- transport
    def request(self, method, url, body, headers, key=None, timeout=60):
        """-> (headers, answer as dict). Raises MetaError."""
        token = key or self.token()
        req = urllib.request.Request(url, data=body, method=method, headers={
            "User-Agent": "ClientStudio/1.0", **headers, "Authorization": f"Bearer {token}"})
        try:
            try:
                with self.opener.open(req, timeout=timeout) as r:
                    raw, head = r.read(), r.headers
            except urllib.error.HTTPError as e:
                try:
                    raw = e.read()
                except (OSError, http.client.HTTPException):
                    raw = b""
                raise self._refused(e.code, None, raw.decode("utf-8", "replace"), token) from None
            except (OSError, http.client.HTTPException) as e:
                sent = not isinstance(getattr(e, "reason", e), NotSent)
                raise MetaError("temporary", "No answer from Buffer. Check the internet connection." if sent else
                                "Buffer could not be reached. Check the internet connection and try again.", lost=sent) from None
            try:
                data = json.loads(raw) if raw.strip() else {}
            except ValueError:
                data = None
            if not isinstance(data, dict):
                raise MetaError("temporary", "Buffer's answer could not be read.", lost=True)
            if data.get("errors"):
                err = data["errors"][0] if isinstance(data["errors"], list) else {}
                raise self._refused(200, (err.get("extensions") or {}).get("code"), str(err.get("message") or ""), token)
            return head, data
        except MetaError as e:
            if e.kind == "reconnect" and not key:
                self._problem(str(e))
            raise

    @staticmethod
    def _refused(status, code, text, token):
        if text.lstrip().startswith("{"):          # {"error": "..."} or {"errors": [{"message": "..."}]}
            try:
                a = json.loads(text)
                first = (a.get("errors") or [{}])[0]
                code = code or (first.get("extensions") or {}).get("code")
                text = str(first.get("message") or a.get("error") or a.get("message") or "")
            except (ValueError, AttributeError, IndexError, TypeError):
                text = ""
        text = re.sub(r"<[^>]+>", " ", text).replace(token, "(hidden)").strip()[:400]
        if status == 401 or code == "UNAUTHORIZED":
            out = MetaError("reconnect", "Buffer does not accept the key any more. Paste a new one in Settings > Connections.")
        elif status == 403 or code == "FORBIDDEN":
            out = MetaError("refused", "The Buffer key may not do this. Make a new key with all permissions for posts and assets.")
        elif status == 429 or code == "RATE_LIMIT_EXCEEDED":
            out = MetaError("temporary", "Buffer asks to wait: too many requests in a short time.")
        elif status >= 500 or code == "UNEXPECTED":
            out = MetaError("temporary", "Buffer has a temporary problem.", lost=True)
        else:
            out = MetaError("refused", text or f"Buffer answered with error {status}.")
        out.code = code or status
        return out

    def query(self, text, variables, key=None):
        return self.request("POST", self.api, json.dumps({"query": text, "variables": variables}).encode(),
                            {"Content-Type": "application/json"}, key)[1].get("data") or {}

    def change(self, text, values):
        """createPost / editPost -> the post. Buffer's own "no" comes as a message in a normal answer."""
        a = next(iter(self.query(text, {"input": values}).values()), None) or {}
        if (a.get("post") or {}).get("id"):
            return a["post"]
        if a.get("__typename") in ("UnexpectedError", "RestProxyError") or not a.get("message"):
            raise MetaError("temporary", "Buffer has a temporary problem.", lost=True)
        raise MetaError("refused", str(a["message"]).replace(self.token(), "(hidden)")[:400])

    def store(self, org, file):
        """The video to Buffer's storage (the open "tus" way) -> asset id. Nothing is visible yet, so it may be repeated."""
        size, tus = file.stat().st_size, {"Tus-Resumable": "1.0.0"}
        b64 = lambda s: base64.b64encode(s.encode()).decode()
        head, _ = self.request("POST", f"{self.uploads}/uploads", b"", {**tus, "Upload-Length": str(size),
                               "Upload-Metadata": f"filename {b64('short.mp4')},organizationId {b64(org)}"})
        url = head.get("Location") or ""
        url = self.uploads + url if url.startswith("/") else url
        if not url.startswith(self.uploads + "/"):
            raise MetaError("temporary", "Buffer gave no upload address.")
        done, asset = 0, {}
        with file.open("rb") as f:
            while done < size:
                part = f.read(PART)
                asset = self.request("PATCH", url, part, {**tus, "Upload-Offset": str(done),
                                                          "Content-Type": "application/offset+octet-stream"}, timeout=300)[1]
                done += len(part)
        rid, status = self._id(asset, "id"), asset.get("status")
        for _ in range(ASSET_POLLS):
            if status != "processing":
                break
            time.sleep(0.01 if self.fake else ASSET_SECONDS)
            edges = (self.query(ASSET, {"org": org, "ids": [rid]}).get("assets") or {}).get("edges") or []
            status = edges[0]["node"].get("status") if edges else "failed"
        if status != "ready":
            raise MetaError("temporary", "Buffer could not process the video.")
        return rid


class Channel:
    """One platform through Buffer. Draft (nobody sees it) -> send that draft -> wait until Buffer says it is online."""
    waits_before_publish = True
    live_at_once = False                  # Buffer sends it a moment later

    def __init__(self, client, platform):
        self.c, self.pf = client, platform
        self.open = {}                    # our own temporary id -> what to save as a draft

    def create(self, account, caption, extra=""):
        rid = f"draft:{secrets.token_hex(8)}"
        self.open = {rid: (account, caption, extra)}
        return rid

    def content(self, text, reply, asset):
        """The post itself. X: the link goes in a first reply, so it is a small thread and the video belongs to its first part."""
        video = [{"video": {"id": asset}}] if asset else []
        out = {"text": text, "assets": video, "schedulingType": "automatic", "aiAssisted": True}
        if self.pf == "x":
            m = {"isAiGenerated": True}
            if reply:
                m["thread"] = [{"text": text, "assets": video}, {"text": reply, "assets": []}]
            out["metadata"] = {"twitter": m}
        elif self.pf == "tiktok":
            out["metadata"] = {"tiktok": {"isAiGenerated": True}}
        return out

    def upload(self, rid, file):
        """-> the id of the draft. file = None for a post without a video."""
        account, text, reply = self.open.pop(rid)
        org = next((a["org"] for a in self.c.accounts().values() if a["id"] == account), None)
        if not org:
            raise MetaError("refused", "The connected account has changed. Click Publish again.")
        asset = self.c.store(org, file) if file else None
        rid = str(self.c.change(CREATE, {**self.content(text, reply, asset), "channelId": account, "mode": "addToQueue",
                                         "saveToDraft": True})["id"])
        if asset and not self.parts(self.read(rid))[0]:
            raise MetaError("refused", "Buffer saved the post without the video.")
        return rid

    @staticmethod
    def parts(d):
        """A draft from Buffer -> (its video entries, the text of the first reply)."""
        thread = (d.get("metadata") or {}).get("thread") or []
        return (thread[0].get("assets") if thread else None) or d.get("assets") or [], thread[1]["text"] if len(thread) > 1 else ""

    def read(self, rid):
        return self.c.query(READ, {"id": rid}).get("post") or {}

    def publish(self, account, rid, caption):
        """Sends the draft. Everything in it is given again, so that the AI label cannot get lost in the change."""
        video, reply = self.parts(self.read(rid))
        if video and not video[0].get("id"):
            raise MetaError("refused", "Buffer could not process the video.")
        self.c.change(EDIT, {**self.content(caption, reply, video[0]["id"] if video else None),
                             "id": rid, "mode": "shareNow", "saveToDraft": False})
        return rid

    def state(self, rid):
        """published | ready (a draft) | working | gone | dead"""
        if rid.startswith("draft:"):
            return "dead"                     # it never became a draft
        try:
            status = self.read(rid).get("status")
        except MetaError as e:
            if getattr(e, "code", None) == "NOT_FOUND":
                return "gone"
            raise
        return {"draft": "ready", "needs_approval": "ready", "sent": "published", "error": "dead", None: "gone"}.get(status, "working")

    def why(self, rid):
        """Buffer could not post it -> (reason, part of it may be online)."""
        d = self.read(rid)
        text = str((d.get("error") or {}).get("message") or "").strip()[:300]
        thread = bool(self.parts(d)[1])       # the post can be online while only its reply failed
        return f"{NAMES[self.pf]} did not take the post." + (f" Buffer says: {text}" if text else ""), bool(d.get("externalLink")) or thread

    def link(self, rid, post_id):
        return self.read(rid).get("externalLink")
