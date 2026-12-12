"""Meta (Instagram + Facebook) API calls. The only file that talks to Meta. Design: docs/publish-meta.md.

Not connected yet: the login (step 2 of the design) is not built, so connection() returns None for a normal run and
nothing can be published. Tests and demos point it at tests/fake_meta.py on this computer instead.
"""
import http.client
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

VERSION = "v27.0"
GRAPH, UPLOAD = "https://graph.facebook.com", "https://rupload.facebook.com"
BUSY_CODES = {4, 17, 32, 613}             # rate limits: Meta answered and did nothing
TEMP_CODES = {1, 2, 341}                  # "try again later": Meta may or may not have done it
LOGIN_CODES = {102, 190}


class MetaError(Exception):
    """kind: temporary (try again) | reconnect (login expired or revoked) | refused (Meta said no).
    lost = no clear answer, so the request may have gone through."""

    def __init__(self, kind, message, lost=False):
        super().__init__(message)
        self.kind, self.lost = kind, lost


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
    def __init__(self):
        self.fake = fake_url()
        self.graph = self.fake or GRAPH
        self.upload = self.fake or UPLOAD
        self.opener = urllib.request.build_opener(NoRedirect)

    def connection(self):
        """{"token", "instagram": {"id", "name"}, "facebook": {"id", "name"}} or None when not connected."""
        if self.fake:
            return {"token": "fake-token-123", "instagram": {"id": "1784", "name": "@test_account"},
                    "facebook": {"id": "1001", "name": "Test Page"}}
        return None

    def token(self):
        c = self.connection()
        if not c:
            raise MetaError("reconnect", "Instagram and Facebook are not connected.")
        return c["token"]

    # --- transport
    def _send(self, req, token, timeout):
        try:
            with self.opener.open(req, timeout=timeout) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            raise self._error(e, token) from None
        except (OSError, http.client.HTTPException):
            raise MetaError("temporary", "No answer from Meta. Check the internet connection.", lost=True) from None
        try:
            data = json.loads(raw)
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise MetaError("temporary", "Meta's answer could not be read.", lost=True)
        return data

    @staticmethod
    def _error(e, token):
        try:
            err = json.loads(e.read()).get("error") or {}
        except (OSError, ValueError, AttributeError, http.client.HTTPException):
            err = {}
        if not isinstance(err, dict):
            err = {"message": str(err)}
        code = err.get("code")
        text = str(err.get("error_user_msg") or err.get("message") or f"Meta answered with error {e.code}.")
        text = text.replace(token, "(hidden)")[:400]
        if code in LOGIN_CODES or (e.code == 401 and code is None):
            return MetaError("reconnect", "The connection to Meta has expired or was removed.")
        if code in BUSY_CODES or e.code == 429:
            return MetaError("temporary", "Meta asks to wait: too many requests or posts in a short time.")
        if e.code >= 500 or code in TEMP_CODES or err.get("is_transient"):
            return MetaError("temporary", "Meta has a temporary problem.", lost=True)
        return MetaError("refused", text)

    def _graph(self, path, params, post):
        token = self.token()
        url = f"{self.graph}/{VERSION}/{path}"
        body = urllib.parse.urlencode({**params, "access_token": token})
        req = (urllib.request.Request(url, data=body.encode(), method="POST") if post
               else urllib.request.Request(f"{url}?{body}"))
        return self._send(req, token, 60)

    def _upload(self, path, file):
        token = self.token()
        size = file.stat().st_size
        with file.open("rb") as f:
            req = urllib.request.Request(f"{self.upload}/{path}", data=f, method="POST", headers={
                "Authorization": f"OAuth {token}", "offset": "0", "file_size": str(size),
                "Content-Length": str(size), "Content-Type": "application/octet-stream"})
            data = self._send(req, token, 300)
        if not data.get("success"):
            raise MetaError("temporary", "Meta did not accept the upload.")

    @staticmethod
    def _id(data, key):
        if not data.get(key):
            raise MetaError("temporary", "Meta's answer had no id.", lost=True)
        return str(data[key])


class Instagram:
    """Container -> upload -> wait until ready -> publish."""
    waits_before_publish = True

    def __init__(self, client):
        self.c = client

    def create(self, account, caption):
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
    waits_before_publish = False

    def __init__(self, client):
        self.c = client

    def create(self, account, caption):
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
