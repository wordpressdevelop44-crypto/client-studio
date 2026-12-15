"""YouTube API calls. The only file that talks to Google. Design: docs/publish-youtube.md.

Login: the person types the client id and secret of their own Google Cloud project in Settings > Connections, logs in on
google.com and comes back to /auth/youtube/callback with a one-time code (PKCE). WORK/data/_youtube.json keeps names and
ids; the client secret and the refresh token in it are sealed by the operating system (secretbox.py).
Publishing: the video is uploaded as PRIVATE, YouTube processes it, and only then it is switched to public.
Tests and demos point this file at tests/fake_youtube.py on this computer instead.
"""
import base64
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

import meta
import secretbox
from meta import MetaError, NotSent

API, TOKENS, LOGIN = "https://www.googleapis.com", "https://oauth2.googleapis.com", "https://accounts.google.com"
UPLOAD_HOSTS = ("https://www.googleapis.com/", "https://youtube.googleapis.com/")
SCOPE = "https://www.googleapis.com/auth/youtube"      # youtube.upload alone may not switch a video to public
TITLE_LIMIT, DESCRIPTION_LIMIT = 100, 5000
RESUME_TRIES, RESUME_PAUSE = 5, 5
LIMITS = {"quotaExceeded", "uploadLimitExceeded", "dailyLimitExceeded"}          # waiting a minute does not help
BUSY = {"rateLimitExceeded", "userRateLimitExceeded", "userRequestsExceedRateLimit", "uploadRateLimitExceeded"}
SWITCHED_OFF = {"accessNotConfigured", "SERVICE_DISABLED"}
APP_KEYS = ("clientId", "secret")


def fake_url():
    """Address of the fake YouTube: only in test mode and only on this computer."""
    url = os.environ.get("CLIENT_STUDIO_YOUTUBE_URL") or ""
    return url if os.environ.get("CLIENT_STUDIO_TEST") == "1" and re.fullmatch(r"http://127\.0\.0\.1:\d+", url) else ""


class Client(meta.Client):
    """The connection and the calls. The sealed file works the same way as the one for Meta."""

    def __init__(self, file=None, read_json=None, write_json=None, port=3838):
        super().__init__(file, read_json, write_json, port)
        self.fake = fake_url()
        self.api, self.tokens, self.login = (self.fake,) * 3 if self.fake else (API, TOKENS, LOGIN)
        self.return_url = f"http://127.0.0.1:{port}/auth/youtube/callback"
        self.always = bool(self.fake) and os.environ.get("CLIENT_STUDIO_YOUTUBE_LOGIN") != "1"
        self.access, self.access_until = None, 0          # lasts about an hour, kept in memory only
        self.access_lock = threading.Lock()

    def connection(self):
        """{"youtube": {"id", "name"}} or None when not connected."""
        if self.always:
            return {"youtube": {"id": "UCtest", "name": "Test Channel"}}
        d = self.load()
        return {"youtube": d["channel"]} if d.get("tokens") and d.get("channel") else None

    def token(self):
        if self.always:
            return "fake-yt-access"
        with self.access_lock:
            if self.access and time.time() < self.access_until:
                return self.access
            d = self.load()
            if not d.get("tokens"):
                raise MetaError("reconnect", "YouTube is not connected.")
            try:
                refresh, secret = self._unseal(d["tokens"]), self._unseal(d["secret"])
            except (secretbox.SecretError, KeyError):
                self._problem("The saved connection cannot be read on this computer.")
                raise MetaError("reconnect", "The saved connection cannot be read on this computer.") from None
            try:
                a = self._token_call({"grant_type": "refresh_token", "refresh_token": refresh, "client_id": d["clientId"],
                                      "client_secret": secret})
            except MetaError as e:
                if e.kind == "reconnect":
                    self._problem(str(e))
                raise
            return self._remember(a)

    def _remember(self, answer):
        if not answer.get("access_token"):
            raise MetaError("temporary", "Google's answer had no access in it.")
        self.access = str(answer["access_token"])
        self.access_until = time.time() + max(0, int(answer.get("expires_in") or 0) - 120)
        return self.access

    def status(self):
        """For Settings. Names and ids only."""
        d, c = self.load(), self.connection()
        return {"test": bool(self.fake), "connected": bool(c), "problem": d.get("problem") if c else None,
                "app": {"id": d["clientId"]} if d.get("secret") else None, "channel": c and c["youtube"]["name"],
                "since": d.get("since") if c else None, "note": self.note}

    # --- login. Problems the person can solve are ValueErrors with a plain text
    def save_app(self, client_id, secret):
        client_id, secret = str(client_id or "").strip(), str(secret or "").strip()
        if not re.fullmatch(r"[\w-]{5,120}\.apps\.googleusercontent\.com", client_id):
            raise ValueError("The Client ID ends with .apps.googleusercontent.com. Copy it again from Google Cloud.")
        if not re.fullmatch(r"[\w-]{10,120}", secret):
            raise ValueError("This does not look like a Client secret. Copy it again from Google Cloud.")
        if self.connection():
            raise ValueError("Disconnect first, then change the app details.")
        try:          # a made-up code: Google first checks id and secret, then says the code is wrong
            self._token_call({"grant_type": "authorization_code", "code": "check", "client_id": client_id, "client_secret": secret,
                              "redirect_uri": self.return_url})
        except MetaError as e:
            if e.kind == "temporary":
                raise ValueError(str(e)) from None
            if getattr(e, "reason", "") in ("invalid_client", "unauthorized_client"):
                raise ValueError("Google does not accept this Client ID and Client secret together.") from None
        with self.lock:
            self.states, self.note = {}, None
            self._save({"clientId": client_id, "secret": self._sealed("secret", secret)})

    def login_url(self):
        d = self.load()
        if not d.get("secret"):
            raise ValueError("Fill in the Google app details first.")
        with self.lock:
            now = time.time()
            self.states = {k: v for k, v in self.states.items() if v[0] > now}
            state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
            self.states[state] = (now + meta.LOGIN_SECONDS, verifier)
            self.note = None
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        return f"{self.login}/o/oauth2/v2/auth?" + urllib.parse.urlencode({
            "client_id": d["clientId"], "redirect_uri": self.return_url, "response_type": "code", "scope": SCOPE, "state": state,
            "code_challenge": challenge, "code_challenge_method": "S256", "access_type": "offline", "prompt": "consent select_account"})

    def finish_login(self, query):
        """The browser came back from Google. The result is kept in self.note for Settings."""
        with self.lock:
            until, verifier = self.states.pop(str(query.get("state") or ""), (0, ""))
        if until < time.time():               # an old or foreign link must not change anything, not even the note
            return False
        try:
            if not query.get("code"):
                raise ValueError("The login was cancelled. Nothing was connected.")
            self.note = {"ok": True, "text": self._finish(str(query["code"]), verifier)}
        except (ValueError, MetaError) as e:
            self.note = {"ok": False, "text": str(e)}
        return True

    def _finish(self, code, verifier):
        d = self.load()
        try:
            secret = self._unseal(d.get("secret"))
        except secretbox.SecretError:
            raise ValueError("The saved Client secret cannot be read. Fill in the Google app details again.") from None
        try:
            a = self._token_call({"grant_type": "authorization_code", "code": code, "code_verifier": verifier,
                                  "client_id": d["clientId"], "client_secret": secret, "redirect_uri": self.return_url})
        except MetaError as e:
            raise ValueError(str(e) if e.kind == "temporary" else "Google did not finish the login. Click Connect again.") from None
        if SCOPE not in str(a.get("scope") or "").split():
            raise ValueError("The permission to manage YouTube was not given. Click Connect again and allow it.")
        if not a.get("refresh_token") or not a.get("access_token"):
            raise ValueError("Google did not finish the login. Click Connect again.")
        channel = self._channel(str(a["access_token"]))
        with self.lock:
            d = self.load()
            self._save({**{k: d[k] for k in APP_KEYS if k in d}, "tokens": self._sealed("tokens", str(a["refresh_token"])),
                        "channel": channel, "since": time.strftime("%Y-%m-%d")})
        with self.access_lock:
            self._remember(a)
        return f"Connected to {channel['name']}."

    def _channel(self, token=None):
        items = self.call("GET", "channels", {"part": "snippet", "mine": "true"}, token=token).get("items") or []
        if not items:
            raise ValueError("This Google account has no YouTube channel. Create the channel first, or log in with the right account.")
        return {"id": str(items[0]["id"]), "name": str((items[0].get("snippet") or {}).get("title") or "Channel")}

    def test(self):
        """Reads the channel name. Publishes nothing."""
        c = self.connection()
        if not c:
            raise ValueError("YouTube is not connected.")
        try:
            now = self._channel()
            if now["id"] != c["youtube"]["id"]:
                raise ValueError("Google now answers with another channel. Disconnect and connect again.")
        except (MetaError, ValueError) as e:
            self.note = {"ok": False, "text": str(e)}
            return
        self._problem(None)
        self.note = {"ok": True, "text": f"The connection works: {now['name']}."}

    def disconnect(self, forget_app=False):
        """Takes the permission back at Google, then deletes the access here (also when Google does not answer)."""
        d, told = self.load(), True
        if d.get("tokens"):
            try:
                self._token_call({"token": self._unseal(d["tokens"])}, "revoke")
            except (MetaError, secretbox.SecretError):
                told = False
        with self.lock, self.access_lock:
            secretbox.forget(d.get("tokens"))
            if forget_app:
                secretbox.forget(d.get("secret"))
            self._save({} if forget_app else {k: d[k] for k in APP_KEYS if k in d})
            self.states, self.opened, self.access, self.access_until = {}, {}, None, 0
            self.note = {"ok": True, "text": "Disconnected. The saved access was deleted from this computer."} if told else {
                "ok": False, "text": "The saved access was deleted from this computer, but Google could not be told. Also remove "
                "the app on myaccount.google.com/connections."}

    # --- transport
    def _open(self, req, hide, timeout=60):
        """-> (headers, answer). Raises MetaError with .code and .reason."""
        try:
            with self.opener.open(req, timeout=timeout) as r:
                raw, headers = r.read(), r.headers
        except urllib.error.HTTPError as e:
            raise self._refused(e, hide) from None
        except (OSError, http.client.HTTPException) as e:
            sent = not isinstance(getattr(e, "reason", e), NotSent)
            raise MetaError("temporary", "No answer from YouTube. Check the internet connection." if sent else
                            "YouTube could not be reached. Check the internet connection and try again.", lost=sent) from None
        try:
            data = json.loads(raw) if raw.strip() else {}
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise MetaError("temporary", "YouTube's answer could not be read.", lost=True)
        return headers, data

    @staticmethod
    def _refused(e, hide):
        try:
            answer = json.loads(e.read())
            err = answer.get("error") or {}
        except (OSError, ValueError, AttributeError, http.client.HTTPException):
            answer, err = {}, {}
        if isinstance(err, dict):             # YouTube
            first = (err.get("errors") or [{}])[0]
            reason, text = str(first.get("reason") or ""), err.get("message")
            reasons = {reason, *(x.get("reason") for x in err.get("details") or [] if isinstance(x, dict))}
        else:                                 # the login server: {"error": "invalid_grant", "error_description": ...}
            reason, text = str(err), answer.get("error_description") or err
            reasons = {reason}
        text = re.sub(r"<[^>]+>", "", str(text or f"YouTube answered with error {e.code}."))
        for secret in filter(None, hide):
            text = text.replace(secret, "(hidden)")
        if reasons & SWITCHED_OFF:
            out = MetaError("refused", "“YouTube Data API v3” is not switched on for the Google project of this Client ID. "
                            f"Switch it on there, wait a few minutes and try again. Google says: {text[:300]}")
        elif "youtubeSignupRequired" in reasons:
            out = MetaError("refused", "This Google account has no YouTube channel.")
        elif reasons & LIMITS:
            out = MetaError("refused", "YouTube's limit for today is reached. Try again tomorrow.")
        elif reasons & BUSY or e.code == 429:
            out = MetaError("temporary", "YouTube asks to wait: too many requests in a short time.")
        elif e.code == 401 or reasons & {"invalid_grant", "insufficientPermissions", "ACCESS_TOKEN_SCOPE_INSUFFICIENT"}:
            out = MetaError("reconnect", "The connection to YouTube has expired or was removed.")
        elif e.code >= 500:
            out = MetaError("temporary", "YouTube has a temporary problem.", lost=True)
        else:
            out = MetaError("refused", text[:400])
        out.code, out.reason, out.headers = e.code, reason, e.headers
        return out

    def _token_call(self, values, what="token"):
        hide = [v for k, v in values.items() if k in ("client_secret", "refresh_token", "code", "code_verifier", "token")]
        return self._open(urllib.request.Request(f"{self.tokens}/{what}", data=urllib.parse.urlencode(values).encode(),
                                                 method="POST"), hide)[1]

    def request(self, method, url, body=None, headers=None, token=None, timeout=60):
        """One API request. Login refused: once more with new access (YouTube did nothing the first time)."""
        for again in (False, True):
            t = token or self.token()
            data = json.dumps(body).encode() if isinstance(body, dict) else body
            req = urllib.request.Request(url, data=data, method=method, headers={
                **({"Content-Type": "application/json; charset=UTF-8"} if isinstance(body, dict) else {}),
                **(headers or {}), "Authorization": f"Bearer {t}"})
            try:
                return self._open(req, (t,), timeout)
            except MetaError as e:
                if getattr(e, "code", 0) == 401 and not token and not again and not self.always and not hasattr(body, "read"):
                    with self.access_lock:
                        if self.access == t:
                            self.access = None
                    continue
                if e.kind == "reconnect" and not token:
                    self._problem(str(e))
                raise

    def call(self, method, path, params, body=None, token=None):
        return self.request(method, f"{self.api}/youtube/v3/{path}?{urllib.parse.urlencode(params)}", body, token=token)[1]


class YouTube:
    """Private upload -> wait until processed -> switch to public. The same steps as Instagram."""
    waits_before_publish = live_at_once = True

    def __init__(self, client):
        self.c = client
        self.sessions = {}                    # our own temporary id -> upload address (works like a key: never saved)

    @staticmethod
    def rights(privacy):
        """Always the whole set: an update replaces everything in "status"."""
        return {"privacyStatus": privacy, "containsSyntheticMedia": True, "selfDeclaredMadeForKids": False}

    def create(self, account, caption, extra=""):
        rid = f"upload:{secrets.token_hex(8)}"
        self.sessions = {rid: {"title": extra, "description": caption}}
        return rid

    def upload(self, rid, file):
        """-> the YouTube video id. A broken upload continues where it stopped; the same session never makes two videos."""
        size, snippet = file.stat().st_size, self.sessions.pop(rid)
        headers, _ = self.c.request("POST", f"{self.c.api}/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
                                    {"snippet": snippet, "status": self.rights("private")},
                                    {"X-Upload-Content-Length": str(size), "X-Upload-Content-Type": "video/mp4"})
        url = headers.get("Location") or ""
        if not url.startswith((self.c.fake + "/",) if self.c.fake else UPLOAD_HOSTS):
            raise MetaError("temporary", "YouTube gave no upload address.")
        start, pause = 0, 0.01 if self.c.fake else RESUME_PAUSE
        for n in range(RESUME_TRIES):
            try:
                if n:
                    time.sleep(pause * n)
                    try:
                        data = self.c.request("PUT", url, b"", {"Content-Range": f"bytes */{size}"})[1]
                        return self.c._id(data, "id")                     # it had arrived after all
                    except MetaError as e:
                        if getattr(e, "code", 0) != 308:
                            raise
                        got = re.fullmatch(r"bytes=0-(\d+)", e.headers.get("Range") or "")
                        start = int(got.group(1)) + 1 if got else 0
                with file.open("rb") as f:
                    f.seek(start)
                    data = self.c.request("PUT", url, f, {
                        "Content-Type": "video/mp4", "Content-Length": str(size - start),
                        **({"Content-Range": f"bytes {start}-{size - 1}/{size}"} if start else {})}, timeout=300)[1]
                return self.c._id(data, "id")
            except MetaError as e:
                if n == RESUME_TRIES - 1 or not (e.kind == "temporary" or getattr(e, "code", 0) == 308):
                    raise
        raise MetaError("temporary", "The upload to YouTube did not finish.")

    def publish(self, account, rid, caption):
        st = self.c.call("PUT", "videos", {"part": "status"}, {"id": rid, "status": self.rights("public")}).get("status") or {}
        if st.get("privacyStatus") != "public":
            raise MetaError("refused", "YouTube kept the video private. Look at it in YouTube Studio.")
        return rid

    def state(self, rid):
        """published | ready (processed, still private) | working | gone (not in the list) | dead"""
        if rid.startswith("upload:"):
            return "dead"                     # the upload never finished
        items = self.c.call("GET", "videos", {"part": "status", "id": rid}).get("items") or []
        if not items:
            return "gone"
        st = items[0].get("status") or {}
        if st.get("uploadStatus") in ("failed", "rejected", "deleted"):
            return "dead"
        return "published" if st.get("privacyStatus") == "public" else "ready" if st.get("uploadStatus") == "processed" else "working"

    def link(self, rid, post_id):
        return f"https://www.youtube.com/shorts/{rid}"
