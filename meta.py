"""Meta (Instagram + Facebook) API calls. The only file that talks to Meta. Design: docs/publish-meta.md.

Login: the person types the app's ids and secret in Settings > Connections, logs in on facebook.com and comes back to
/auth/meta/callback with a one-time code. WORK/data/_meta.json keeps names and ids; the app secret and the tokens in it
are sealed by the operating system (secretbox.py). Nothing here returns or prints a token.
Tests and demos point this file at tests/fake_meta.py on this computer instead.
"""
import hashlib
import http.client
import json
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import secretbox

VERSION = "v27.0"
GRAPH, UPLOAD = "https://graph.facebook.com", "https://rupload.facebook.com"
LOGIN = "https://www.facebook.com"        # only opened in the person's browser
PERMISSIONS = ("instagram_basic", "instagram_content_publish", "pages_show_list", "pages_read_engagement", "pages_manage_posts")
LOGIN_SECONDS = 10 * 60                   # how long a started login (and a choice between Pages) stays valid
BUSY_CODES = {4, 17, 32, 613}             # rate limits: Meta answered and did nothing
TEMP_CODES = {1, 2, 341}                  # "try again later": Meta may or may not have done it
LOGIN_CODES = {102, 190}
CONNECT_TRIES, CONNECT_SECONDS, CONNECT_PAUSE = 5, 4, 0.5


class MetaError(Exception):
    """kind: temporary (try again) | reconnect (login expired or revoked) | refused (Meta said no).
    lost = no clear answer, so the request may have gone through."""

    def __init__(self, kind, message, lost=False):
        super().__init__(message)
        self.kind, self.lost = kind, lost


class NotSent(OSError):
    """No connection could be opened, so Meta has certainly not received this request."""


class Patient:
    """Opens the connection again when that fails (seen 2026-12-12: about 1 in 6 hung until Windows gave up after 21 s).
    Safe for every request, also the publish call: nothing is sent before the connection is open."""

    def connect(self):
        wait = self.timeout
        self.timeout = CONNECT_SECONDS
        try:
            for i in range(CONNECT_TRIES):
                try:
                    super().connect()
                    self.sock.settimeout(wait)
                    return
                except OSError as e:
                    if self.sock:             # not self.close(): that also forgets the request being prepared
                        self.sock.close()
                        self.sock = None
                    if i == CONNECT_TRIES - 1:
                        raise NotSent(str(e)) from None
                    time.sleep(CONNECT_PAUSE)
        finally:
            self.timeout = wait


class PatientHTTP(Patient, http.client.HTTPConnection):
    pass


class PatientHTTPS(Patient, http.client.HTTPSConnection):
    pass


class OpenHTTP(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(PatientHTTP, req)


class OpenHTTPS(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(PatientHTTPS, req)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):      # tokens never follow a redirect to another address
        return None


def fake_url():
    """Address of the fake Meta: only in test mode and only on this computer."""
    url = os.environ.get("CLIENT_STUDIO_META_URL") or ""
    if os.environ.get("CLIENT_STUDIO_TEST") == "1" and re.fullmatch(r"http://127\.0\.0\.1:\d+", url):
        return url
    return ""


class Client:
    """The connection and the calls. file = WORK/data/_meta.json (None = never connected)."""

    def __init__(self, file=None, read_json=None, write_json=None, port=3838):
        self.fake = fake_url()
        self.graph = self.fake or GRAPH
        self.upload = self.fake or UPLOAD
        self.login = self.fake or LOGIN
        self.opener = urllib.request.build_opener(NoRedirect, OpenHTTP, OpenHTTPS)
        self.file, self.read_json, self.write_json = file, read_json, write_json
        # Meta accepts "localhost" (not 127.0.0.1) by itself while the app is in Development mode
        self.return_url = f"http://localhost:{port}/auth/meta/callback"
        self.lock = threading.RLock()
        self.states, self.pending, self.note = {}, None, None
        self.opened = {}                      # sealed text -> secret, so the Keychain is not asked every time
        # tests and the demo start connected, unless they want to try the login itself
        self.always = bool(self.fake) and os.environ.get("CLIENT_STUDIO_META_LOGIN") != "1"

    # --- stored connection
    def load(self):
        d = self.read_json(self.file, None) if self.file else None
        return d if isinstance(d, dict) else {}

    def _save(self, d):
        self.write_json(self.file, d)

    def _seal(self, what, text):
        name = f"meta-{hashlib.sha256(str(self.file).encode()).hexdigest()[:10]}-{what}"
        sealed = secretbox.seal(name, text)
        self.opened = {}
        return sealed

    def _unseal(self, sealed):
        if sealed not in self.opened:
            self.opened[sealed] = secretbox.unseal(sealed)
        return self.opened[sealed]

    def connection(self):
        """{"instagram": {"id", "name"}, "facebook": {"id", "name"}} or None when not connected."""
        if self.always:
            return {"instagram": {"id": "1784", "name": "@test_account"}, "facebook": {"id": "1001", "name": "Test Page"}}
        d = self.load()
        if not d.get("tokens") or not d.get("instagram") or not d.get("facebook"):
            return None
        return {"instagram": d["instagram"], "facebook": d["facebook"]}

    def token(self):
        if self.always:
            return "fake-token-123"
        d = self.load()
        if not d.get("tokens"):
            raise MetaError("reconnect", "Instagram and Facebook are not connected.")
        try:
            return json.loads(self._unseal(d["tokens"]))["page"]
        except (secretbox.SecretError, ValueError, KeyError, TypeError):
            self._problem("The saved connection cannot be read on this computer.")
            raise MetaError("reconnect", "The saved connection cannot be read on this computer.") from None

    def _problem(self, text):
        """Remember (or clear, with None) why the connection does not work any more."""
        with self.lock:
            d = self.load()
            if d.get("tokens") and d.get("problem") != text:
                self._save({**d, "problem": text})

    def status(self):
        """For Settings. Names and ids only."""
        d, c = self.load(), self.connection()
        pages = self.pending["pages"] if self.pending and self.pending["until"] > time.time() else []
        return {"test": bool(self.fake), "connected": bool(c), "problem": d.get("problem") if c else None,
                "app": {"id": d["appId"], "configId": d["configId"], "name": d.get("appName")} if d.get("secret") else None,
                "page": c and c["facebook"]["name"], "instagram": c and c["instagram"]["name"],
                "since": d.get("since") if c else None, "choose": [{"id": p["id"], "name": p["name"],
                "instagram": p["instagram"]["name"]} for p in pages], "note": self.note}

    # --- login. Problems the person can solve are ValueErrors with a plain text
    def save_app(self, app_id, config_id, secret):
        app_id, config_id, secret = (str(x or "").strip() for x in (app_id, config_id, secret))
        if not re.fullmatch(r"\d{5,25}", app_id) or not re.fullmatch(r"\d{5,25}", config_id):
            raise ValueError("The App ID and the Configuration ID are numbers. Copy them from the Meta app.")
        if not re.fullmatch(r"[0-9a-fA-F]{32}", secret):
            raise ValueError("The App Secret has 32 letters and digits. Copy it again from the Meta app (App settings > Basic).")
        if self.connection():
            raise ValueError("Disconnect first, then change the app details.")
        try:
            app = self._graph(app_id, {"fields": "name"}, token=f"{app_id}|{secret}", hide=(secret,))
        except MetaError as e:
            raise ValueError(str(e) if e.kind == "temporary" else "Meta does not accept this App ID and App Secret together.") from None
        with self.lock:
            self.states, self.pending, self.note = {}, None, None
            self._save({"appId": app_id, "configId": config_id, "appName": str(app.get("name") or "")[:80],
                        "secret": self._sealed("secret", secret)})

    def _sealed(self, what, text):
        try:
            return self._seal(what, text)
        except (secretbox.SecretError, OSError) as e:
            raise ValueError(str(e) if isinstance(e, secretbox.SecretError) else "The secret could not be saved safely.") from None

    def login_url(self):
        d = self.load()
        if not d.get("secret"):
            raise ValueError("Fill in the Meta app details first.")
        with self.lock:
            now = time.time()
            self.states = {k: v for k, v in self.states.items() if v > now}
            state = secrets.token_urlsafe(32)
            self.states[state] = now + LOGIN_SECONDS
            self.note = None
        return f"{self.login}/{VERSION}/dialog/oauth?" + urllib.parse.urlencode({
            "client_id": d["appId"], "redirect_uri": self.return_url, "config_id": d["configId"],
            "response_type": "code", "state": state})

    def finish_login(self, query):
        """The browser came back from Facebook. The result is kept in self.note for Settings."""
        with self.lock:
            until = self.states.pop(str(query.get("state") or ""), 0)
        if until < time.time():               # an old or foreign link must not change anything, not even the note
            return False
        try:
            if not query.get("code"):
                raise ValueError("The login was cancelled. Nothing was connected.")
            self.note = {"ok": True, "text": self._finish(str(query["code"]))}
        except (ValueError, MetaError) as e:
            self.note = {"ok": False, "text": str(e)}
        return True

    def _finish(self, code):
        d = self.load()
        try:
            secret = self._unseal(d.get("secret"))
        except secretbox.SecretError:
            raise ValueError("The saved App Secret cannot be read. Fill in the Meta app details again.") from None
        app = {"client_id": d["appId"], "client_secret": secret}
        short = self._graph("oauth/access_token", {**app, "redirect_uri": self.return_url, "code": code},
                            token="", hide=(secret, code)).get("access_token")
        if not short:
            raise ValueError("Meta did not finish the login. Click Connect again.")
        user = self._graph("oauth/access_token", {**app, "grant_type": "fb_exchange_token", "fb_exchange_token": short},
                           token="", hide=(secret, short)).get("access_token")
        if not user:
            raise ValueError("Meta did not finish the login. Click Connect again.")
        given = {p.get("permission") for p in self._graph("me/permissions", {}, token=user).get("data") or []
                 if p.get("status") == "granted"}
        missing = [p for p in PERMISSIONS if p not in given]
        if missing:
            raise ValueError("These permissions were not given: " + ", ".join(missing) + ". Click Connect and allow all of them.")
        found = self._graph("me/accounts", {"limit": "100", "fields":
                            "id,name,access_token,instagram_business_account{id,username}"}, token=user).get("data") or []
        if not found:
            raise ValueError("Facebook did not share any Page. Click Connect again and select the Page.")
        pages = []
        for p in found:
            ig = p.get("instagram_business_account") or {}
            if p.get("access_token") and ig.get("id"):
                pages.append({"id": str(p["id"]), "name": str(p.get("name") or "Page"), "token": p["access_token"],
                              "instagram": {"id": str(ig["id"]), "name": "@" + str(ig.get("username") or ig["id"])}})
        if not pages:
            raise ValueError("No Instagram account came with the Page \u201c" + str(found[0].get("name")) + "\u201d. Click Connect again and "
                             "select the Instagram account too. It must be a professional account linked to that Page.")
        if len(pages) > 1:
            with self.lock:
                self.pending = {"until": time.time() + LOGIN_SECONDS, "user": user, "pages": pages}
            return "Logged in. Choose the Page to publish to."
        return self._keep(user, pages[0])

    def _keep(self, user, page):
        with self.lock:
            d = self.load()
            self._save({**{k: d[k] for k in ("appId", "configId", "appName", "secret") if k in d},
                        "tokens": self._sealed("tokens", json.dumps({"user": user, "page": page["token"]})),
                        "facebook": {"id": page["id"], "name": page["name"]}, "instagram": page["instagram"],
                        "since": time.strftime("%Y-%m-%d")})
            self.pending = None
        return f"Connected to {page['name']} and {page['instagram']['name']}."

    def choose(self, page_id):
        with self.lock:
            p = self.pending
            page = next((x for x in p["pages"] if x["id"] == str(page_id)), None) if p and p["until"] > time.time() else None
            if not page:
                raise ValueError("This choice has expired. Click Connect again.")
            self.note = {"ok": True, "text": self._keep(p["user"], page)}

    def test(self):
        """Reads both names from Meta. Publishes nothing."""
        c = self.connection()
        if not c:
            raise ValueError("Instagram and Facebook are not connected.")
        try:
            self._graph(c["facebook"]["id"], {"fields": "name"})
            self._graph(c["instagram"]["id"], {"fields": "username"})
        except MetaError as e:
            self.note = {"ok": False, "text": str(e)}
            return
        self._problem(None)
        self.note = {"ok": True, "text": f"The connection works: {c['facebook']['name']} and {c['instagram']['name']}."}

    def disconnect(self, forget_app=False):
        """Takes the permission back at Meta, then deletes the tokens here (also when Meta does not answer)."""
        d, told = self.load(), True
        if d.get("tokens"):
            try:
                self._graph("me/permissions", {}, method="DELETE", token=json.loads(self._unseal(d["tokens"]))["user"])
            except (MetaError, secretbox.SecretError, ValueError, KeyError, TypeError):
                told = False
        with self.lock:
            secretbox.forget(d.get("tokens"))
            keep = {} if forget_app else {k: d[k] for k in ("appId", "configId", "appName", "secret") if k in d}
            if forget_app:
                secretbox.forget(d.get("secret"))
            self._save(keep)
            self.states, self.pending, self.opened = {}, None, {}
            self.note = {"ok": True, "text": "Disconnected. The saved access was deleted from this computer."} if told else {
                "ok": False, "text": "The saved access was deleted from this computer, but Meta could not be told. Also remove the "
                "app on Facebook: Settings > Business integrations."}

    # --- transport
    def _send(self, req, hide, timeout):
        try:
            with self.opener.open(req, timeout=timeout) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            raise self._error(e, hide) from None
        except (OSError, http.client.HTTPException) as e:
            sent = not isinstance(getattr(e, "reason", e), NotSent)
            raise MetaError("temporary", "No answer from Meta. Check the internet connection." if sent else
                            "Meta could not be reached. Check the internet connection and try again.", lost=sent) from None
        try:
            data = json.loads(raw)
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise MetaError("temporary", "Meta's answer could not be read.", lost=True)
        return data

    @staticmethod
    def _error(e, hide):
        try:
            answer = json.loads(e.read())
            err = answer.get("error") or {}
            upload = answer.get("debug_info")       # the upload server answers in its own form
            if not err and isinstance(upload, dict):
                # Seen 2026-12-12: about 1 in 3 uploads of a good file got this, and the same file then worked. Nothing is
                # visible after an upload, so it is simply sent again (Meta's own "retriable": false is only about this id).
                if upload.get("type") == "ProcessingFailedError":
                    return MetaError("temporary", "Meta could not process the upload.")
                err = {"message": upload.get("message")}
        except (OSError, ValueError, AttributeError, http.client.HTTPException):
            err = {}
        if not isinstance(err, dict):
            err = {"message": str(err)}
        code = err.get("code")
        text = str(err.get("error_user_msg") or err.get("message") or f"Meta answered with error {e.code}.")
        for secret in filter(None, hide):
            text = text.replace(secret, "(hidden)")
        text = text[:400]
        if code in LOGIN_CODES or (e.code == 401 and code is None):
            return MetaError("reconnect", "The connection to Meta has expired or was removed.")
        if code in BUSY_CODES or e.code == 429:
            return MetaError("temporary", "Meta asks to wait: too many requests or posts in a short time.")
        if e.code >= 500 or code in TEMP_CODES or err.get("is_transient"):
            return MetaError("temporary", "Meta has a temporary problem.", lost=True)
        return MetaError("refused", text)

    def _graph(self, path, params, post=False, token=None, hide=(), method=None):
        """token=None: the saved connection. Another token (or "") belongs to a login that is still going on."""
        saved, token = token is None, self.token() if token is None else token
        url = f"{self.graph}/{VERSION}/{path}"
        body = urllib.parse.urlencode({**params, **({"access_token": token} if token else {})})
        req = (urllib.request.Request(url, data=body.encode(), method="POST") if post
               else urllib.request.Request(f"{url}?{body}", method=method or "GET"))
        try:
            return self._send(req, (token, *hide), 60)
        except MetaError as e:
            if saved and e.kind == "reconnect":
                self._problem(str(e))
            raise

    def _upload(self, path, file):
        token = self.token()
        size = file.stat().st_size
        with file.open("rb") as f:
            req = urllib.request.Request(f"{self.upload}/{path}", data=f, method="POST", headers={
                "Authorization": f"OAuth {token}", "offset": "0", "file_size": str(size),
                "Content-Length": str(size), "Content-Type": "application/octet-stream"})
            data = self._send(req, (token,), 300)
        if not data.get("success"):
            raise MetaError("temporary", "Meta did not accept the upload.")

    @staticmethod
    def _id(data, key):
        if not data.get(key):
            raise MetaError("temporary", "The answer had no id.", lost=True)
        return str(data[key])


class Instagram:
    """Container -> upload -> wait until ready -> publish."""
    waits_before_publish = live_at_once = True

    def __init__(self, client):
        self.c = client

    def create(self, account, caption, extra=""):
        return self.c._id(self.c._graph(f"{account}/media", {
            "upload_type": "resumable", "media_type": "REELS", "caption": caption,
            "share_to_feed": "true", "is_ai_generated": "true"}, True), "id")

    def upload(self, rid, file):
        self.c._upload(f"ig-api-upload/{VERSION}/{rid}", file)

    def publish(self, account, rid, caption):
        return self.c._id(self.c._graph(f"{account}/media_publish", {"creation_id": rid}, True), "id")

    def state(self, rid):
        """published | ready (Meta has it, not published) | working | dead"""
        code = self.c._graph(rid, {"fields": "status_code"}, False).get("status_code")
        return {"PUBLISHED": "published", "FINISHED": "ready", "ERROR": "dead", "EXPIRED": "dead"}.get(code, "working")

    def link(self, rid, post_id):
        return self.c._graph(post_id, {"fields": "permalink"}, False).get("permalink") if post_id else None


class Facebook:
    """Start -> upload -> finish (= publish) -> wait until it is live."""
    waits_before_publish = live_at_once = False

    def __init__(self, client):
        self.c = client

    def create(self, account, caption, extra=""):
        return self.c._id(self.c._graph(f"{account}/video_reels", {"upload_phase": "start"}, True), "video_id")

    def upload(self, rid, file):
        self.c._upload(f"video-upload/{VERSION}/{rid}", file)

    def publish(self, account, rid, caption):
        data = self.c._graph(f"{account}/video_reels", {
            "upload_phase": "finish", "video_id": rid, "video_state": "PUBLISHED",
            "description": caption, "is_ai_generated": "true"}, True)
        if data.get("success") is False:
            raise MetaError("refused", "Facebook did not accept the Reel.")
        return rid

    def state(self, rid):
        st = self.c._graph(rid, {"fields": "status"}, False).get("status") or {}
        phases = [st.get(k) or {} for k in ("uploading_phase", "processing_phase", "publishing_phase")]
        if phases[2].get("publish_status") == "published":
            return "published"
        if st.get("video_status") in ("error", "expired", "upload_failed") or any(p.get("status") == "error" for p in phases):
            return "dead"
        return "working" if phases[2].get("status") in ("in_progress", "complete") else "ready"

    def link(self, rid, post_id):
        url = self.c._graph(rid, {"fields": "permalink_url"}, False).get("permalink_url")
        return "https://www.facebook.com" + url if url and url.startswith("/") else url
