"""Mobile access over the home Wi-Fi (user decision 2026-12-11). Off by default.

When switched on (Settings > Mobile access, only from this computer) a second listener opens on this computer's
home-network address (for example http://192.168.1.7:3838). Every request through it must:
  - come from a private (home-network) address,
  - name that address in its Host header (blocks DNS-rebinding tricks),
  - carry a phone session cookie, given after the 8-digit access code is typed on the phone.
Wrong codes are rate-limited. A new code signs every phone out. The normal 127.0.0.1 listener is unchanged.
The code and session hashes live in WORK/data/_phone.json (never in the repo, never in the diagnostics zip).
"""
import hashlib
import hmac
import ipaddress
import json
import os
import secrets
import socket
import threading
import time
from http.server import ThreadingHTTPServer

COOKIE = "cs_phone"
SESSION_DAYS = 30
MAX_SESSIONS = 10
FAIL_WINDOW = 15 * 60
FAIL_PER_IP = 5
FAIL_ALL = 30

_lock = threading.Lock()
_srv = {"server": None, "thread": None, "host": "", "error": ""}
_fails = {}                     # ip -> [timestamps]


class Phone:
    def __init__(self, data_dir, port, handler):
        self.file = data_dir / "_phone.json"
        self.port = int(os.environ.get("CLIENT_STUDIO_PHONE_PORT") or port)   # tests use another port
        self.handler = handler

    # --- stored state
    def load(self):
        try:
            d = json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            d = {}
        d.setdefault("enabled", False)
        d.setdefault("sessions", {})
        if not d.get("code"):
            d["code"] = new_code()
        return d

    def save(self, d):
        self.file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
        os.replace(tmp, self.file)

    # --- listener
    def host(self):
        return _srv["host"]

    def running(self):
        return _srv["server"] is not None

    def start(self):
        with _lock:
            if _srv["server"]:
                return True
            ip = os.environ.get("CLIENT_STUDIO_PHONE_HOST") or lan_ip()
            if not ip:
                _srv["error"] = "No home-network (Wi-Fi) address found. Is this computer connected to Wi-Fi?"
                return False
            try:
                srv = ThreadingHTTPServer((ip, self.port), self.handler)
            except OSError as e:
                _srv["error"] = f"Could not open {ip}:{self.port} ({e.strerror or e})."
                return False
            srv.phone = True
            srv.phone_host = f"{ip}:{self.port}"
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            _srv.update(server=srv, thread=t, host=ip, error="")
            return True

    def stop(self):
        with _lock:
            srv = _srv["server"]
            _srv.update(server=None, thread=None, host="")
        if srv:
            srv.shutdown()
            srv.server_close()

    def set_enabled(self, on):
        d = self.load()
        d["enabled"] = bool(on)
        self.save(d)
        if on:
            self.start()
        else:
            self.stop()

    def boot(self):
        if self.load().get("enabled"):
            self.start()

    def new_code(self):
        d = self.load()
        d["code"], d["sessions"] = new_code(), {}
        self.save(d)

    def status(self):
        d = self.load()
        url = f"http://{_srv['host']}:{self.port}" if _srv["server"] else ""
        return {"enabled": d["enabled"], "running": self.running(), "url": url, "code": d["code"],
                "phones": len(d["sessions"]), "error": "" if self.running() else _srv["error"]}

    # --- requests through the phone listener
    def session_ok(self, cookie_header):
        tok = read_cookie(cookie_header, COOKIE)
        if not tok:
            return False
        d = self.load()
        s = d["sessions"].get(_hash(tok))
        return bool(s) and s.get("until", 0) > time.time()

    def login(self, ip, code, agent=""):
        """Returns (cookie value or None, error text)."""
        now = time.time()
        with _lock:
            for k in list(_fails):
                _fails[k] = [t for t in _fails[k] if now - t < FAIL_WINDOW]
                if not _fails[k]:
                    del _fails[k]
            if len(_fails.get(ip, [])) >= FAIL_PER_IP or sum(map(len, _fails.values())) >= FAIL_ALL:
                return None, "Too many wrong codes. Wait 15 minutes, then try again."
            d = self.load()
            code = "".join(ch for ch in str(code) if ch.isdigit())
            if not (d["enabled"] and hmac.compare_digest(code.encode(), d["code"].encode())):
                _fails.setdefault(ip, []).append(now)
                return None, "That code is not right. The code is shown on the computer: Settings > Mobile access."
            tok = secrets.token_urlsafe(32)
            ss = d["sessions"]
            ss[_hash(tok)] = {"until": now + SESSION_DAYS * 86400, "since": int(now), "device": agent[:80]}
            for k in sorted(ss, key=lambda k: ss[k].get("since", 0))[:-MAX_SESSIONS]:
                del ss[k]
            self.save(d)
            return tok, ""


def new_code():
    return "".join(secrets.choice("0123456789") for _ in range(8))


def _hash(tok):
    return hashlib.sha256(tok.encode()).hexdigest()


def read_cookie(header, name):
    for part in (header or "").split(";"):
        k, _, v = part.strip().partition("=")
        if k == name:
            return v
    return ""


def private_ip(ip):
    try:
        a = ipaddress.ip_address(ip.split("%")[0])
    except ValueError:
        return False
    if getattr(a, "ipv4_mapped", None):
        a = a.ipv4_mapped
    return a.is_private and not a.is_link_local and not a.is_unspecified


def lan_ip():
    """This computer's home-network address. A UDP 'connect' only picks the route; no packet is sent."""
    for probe in ("10.255.255.255", "192.168.255.255"):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect((probe, 1))
                ip = s.getsockname()[0]
            if private_ip(ip) and not ip.startswith("127."):
                return ip
        except OSError:
            pass
    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            if private_ip(ip) and not ip.startswith("127."):
                return ip
    except OSError:
        pass
    return ""


def login_page(error=""):
    err = f'<p class="err">{error}</p>' if error else ""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Client Studio · Mobile access</title>
<style>
 body{{margin:0;min-height:100vh;display:grid;place-items:center;font:16px/1.5 system-ui,sans-serif;background:#F2F4F7;color:#16242F}}
 @media (prefers-color-scheme:dark){{body{{background:#0F1318;color:#E6EBF0}} .box{{background:#161B22!important;border-color:#2A323C!important}} input{{background:#0F1318;color:#E6EBF0;border-color:#2A323C!important}}}}
 .box{{width:min(360px,90vw);background:#fff;border:1px solid #E2E5EA;border-radius:16px;padding:26px 22px;box-sizing:border-box}}
 .mark{{width:42px;height:42px;border-radius:11px;background:#C94F26;color:#fff;display:grid;place-items:center;font-weight:700}}
 h1{{font-size:20px;margin:14px 0 4px}} p{{margin:4px 0 14px;color:#5B6779}} .err{{color:#B42318;font-weight:600}}
 input{{width:100%;box-sizing:border-box;font:600 24px/1 ui-monospace,monospace;letter-spacing:4px;text-align:center;padding:12px;border:1px solid #D0D5DD;border-radius:10px}}
 button{{width:100%;margin-top:12px;font:600 16px system-ui,sans-serif;padding:13px;border:0;border-radius:10px;background:#C94F26;color:#fff}}
</style></head><body><form class="box" method="post" action="/phone/login">
<div class="mark">CS</div><h1>Client Studio</h1>
<p>Type the 8-digit access code shown on the computer (Settings &gt; Mobile access).</p>{err}
<input name="code" inputmode="numeric" autocomplete="one-time-code" maxlength="12" required autofocus aria-label="Access code">
<button type="submit">Open the dashboard</button></form></body></html>"""
