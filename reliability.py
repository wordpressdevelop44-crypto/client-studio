"""Windows reliability for Client Studio (safe no-ops on macOS/Linux):
  - Start with Windows: one small hidden .vbs script in the user's Startup folder (written only on click).
  - Already-running check: a second start of server.py exits quietly instead of competing for the port.
  - Desktop notifications: built-in PowerShell NotifyIcon (text passed only through environment variables,
    never interpolated into the command). CLIENT_STUDIO_NOTIFY_LOG appends JSON lines to a file instead (tests).
  - Deduplication + boot recovery: every failure notifies once and never repeats after a restart.
"""
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

WINDOWS = os.name == "nt"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
STARTUP_NAME = "Client Studio.vbs"
TITLE_LIMIT = 60
BODY_LIMIT = 240
MAX_NOTIFIED = 500

SECRET_RE = re.compile(
    r"(?i)(api[_-]?key|access[_-]?token|refresh[_-]?token|client[_-]?secret|app[_-]?secret|token|secret|password|authorization)\s*[:=]\s*\S+"
)
BEARER_RE = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{6,}")
QUERY_SECRET_RE = re.compile(
    r"(?i)([?&](?:access_token|refresh_token|api_key|key|secret|token|password)=)[^&\s]+"
)

# Constant PowerShell script: brief/error text is read only from environment variables, never interpolated.
PS_NOTIFY = (
    "Add-Type -AssemblyName System.Windows.Forms; "
    "Add-Type -AssemblyName System.Drawing; "
    "$n = New-Object System.Windows.Forms.NotifyIcon; "
    "try { "
    "$n.Icon = [System.Drawing.SystemIcons]::Information; "
    "$i = [System.Windows.Forms.ToolTipIcon]::Warning; "
    "if ($env:CS_NOTIFY_ICON -eq 'Info') { $i = [System.Windows.Forms.ToolTipIcon]::Info }; "
    "$n.BalloonTipIcon = $i; "
    "$n.BalloonTipTitle = $env:CS_NOTIFY_TITLE; "
    "$n.BalloonTipText = $env:CS_NOTIFY_BODY; "
    "$n.Visible = $true; "
    "$n.ShowBalloonTip(8000); "
    "Start-Sleep -Seconds 5 "
    "} finally { $n.Visible = $false; $n.Dispose() }"
)


# ------------------------------------------------------- start with Windows ----
def startup_dir():
    """The user's Windows Startup folder, or CLIENT_STUDIO_STARTUP_DIR in tests. None on macOS/Linux without override."""
    override = os.environ.get("CLIENT_STUDIO_STARTUP_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    if not WINDOWS:
        return None
    appdata = os.environ.get("APPDATA")
    base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
    return base / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def startup_file():
    d = startup_dir()
    return (d / STARTUP_NAME) if d is not None else None


def startup_status():
    """Read-only: never writes or creates directories."""
    f = startup_file()
    if f is None:
        return {"supported": False, "enabled": False}
    return {"supported": True, "enabled": f.is_file(), "file": str(f)}


def _vbs_str(text):
    s = str(text)
    if any(ch in s for ch in ("\r", "\n", "\x00")):
        raise ValueError("Invalid path for Windows startup script.")
    return s.replace('"', '""')


def startup_script(studio, python_exe=None):
    """Small VBScript (UTF-16LE with BOM so non-ASCII paths work in wscript.exe) that starts server.py hidden."""
    folder = Path(studio).resolve()
    server = folder / "server.py"
    py = Path(python_exe or sys.executable).resolve()
    cmd = f'"{py}" "{server}"'
    lines = [
        "' Client Studio: start hidden when signing in to Windows (Settings > Setup & help)",
        "Option Explicit",
        "Dim sh",
        'Set sh = CreateObject("WScript.Shell")',
        f'sh.CurrentDirectory = "{_vbs_str(folder)}"',
        f'sh.Run "{_vbs_str(cmd)}", 0, False',
    ]
    return b"\xff\xfe" + ("\r\n".join(lines) + "\r\n").encode("utf-16-le")


def set_startup(enabled, studio, python_exe=None):
    """Write or remove the one startup script file. Nothing else in the Startup folder is touched."""
    f = startup_file()
    if f is None:
        raise ValueError("Start with Windows is available only on Windows.")
    if enabled:
        f.parent.mkdir(parents=True, exist_ok=True)
        data = startup_script(studio, python_exe)
        tmp = f.parent / f".{STARTUP_NAME}.{os.getpid()}.tmp"
        try:
            tmp.write_bytes(data)
            os.replace(tmp, f)
        finally:
            tmp.unlink(missing_ok=True)
    else:
        f.unlink(missing_ok=True)
    return startup_status()


# --------------------------------------------------------- already running ----
def ensure_stdio():
    """pythonw.exe starts with stdout/stderr as None; redirect so prints and HTTP logs never fail."""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")


def already_running(host, port, timeout=1.0):
    """True when Client Studio is already answering on host:port."""
    conn = None
    try:
        conn = http.client.HTTPConnection(host, port, timeout=timeout)
        conn.request("GET", "/api/videos")
        r = conn.getresponse()
        r.read()
        return r.status == 200 and (r.getheader("Server") or "").startswith("ClientStudio")
    except (OSError, http.client.HTTPException):
        return False
    finally:
        if conn is not None:
            try:
                conn.close()
            except OSError:
                pass


# ----------------------------------------------------------- notifications ----
def clean_text(text, limit):
    """Single-line, secret-scrubbed notification text within Windows balloon limits."""
    s = re.sub(r"[\x00-\x1f\x7f]+", " ", str(text or ""))
    s = QUERY_SECRET_RE.sub(r"\1[removed]", s)
    s = SECRET_RE.sub(r"\1=[removed]", s)
    s = BEARER_RE.sub("Bearer [removed]", s)
    s = " ".join(s.split())
    if len(s) > limit:
        s = s[: max(1, limit - 1)].rstrip() + "…"
    return s


def notify_command(title, body, icon="warning", ps=None):
    """(cmd, env_extra) for PowerShell. Text is passed strictly through env vars, never inside cmd."""
    t = clean_text(title, TITLE_LIMIT) or "Client Studio"
    b = clean_text(body, BODY_LIMIT) or "Check Client Studio."
    ic = "Info" if str(icon).lower() == "info" else "Warning"
    cmd = [ps or "powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", PS_NOTIFY]
    return cmd, {"CS_NOTIFY_TITLE": t, "CS_NOTIFY_BODY": b, "CS_NOTIFY_ICON": ic}


def slot_key(sl, confirm_token=""):
    tok = (confirm_token
           or (sl.get("confirm") or {}).get("id")
           or (sl.get("confirm") or {}).get("at")
           or (sl.get("auto") or {}).get("at")
           or "")
    return f"slot:{sl['kind']}:{sl['slug']}:{sl['platform']}:{sl['at']}:{tok}"


def pub_key(key, pf, rec):
    if rec.get("slotAt"):
        return f"slot:{key}:{pf}:{rec['slotAt']}:{rec.get('slotConfirm') or ''}"
    events = rec.get("events") or []
    tok = rec.get("runId") or (events[-1].get("at") if events and isinstance(events[-1], dict) else "") or ""
    return f"pub:{key}:{pf}:{tok}"


class Notifier:
    """Shows Windows desktop notifications (or appends to CLIENT_STUDIO_NOTIFY_LOG in tests) with persistent dedup."""

    def __init__(self, data_dir, read_json, write_json):
        self.file = Path(data_dir) / "_reliability.json"
        self.read_json = read_json
        self.write_json = write_json
        self.lock = threading.Lock()

    def supported(self):
        return WINDOWS or bool(os.environ.get("CLIENT_STUDIO_NOTIFY_LOG", "").strip())

    def _claim(self, key):
        """Record `key` once on disk. Returns False if it was already notified (even before a restart)."""
        with self.lock:
            d = self.read_json(self.file, {})
            if not isinstance(d, dict):
                d = {}
            seen = [x for x in (d.get("notified") or []) if isinstance(x, str)]
            if key in seen:
                return False
            seen.append(key)
            d["notified"] = seen[-MAX_NOTIFIED:]
            self.write_json(self.file, d)
            return True

    def send(self, title, body, icon="warning", dedup_key=None):
        t = clean_text(title, TITLE_LIMIT) or "Client Studio"
        b = clean_text(body, BODY_LIMIT) or "Check Client Studio."
        ic = "Info" if str(icon).lower() == "info" else "Warning"
        if dedup_key and not self._claim(str(dedup_key)):
            return False
        log_path = os.environ.get("CLIENT_STUDIO_NOTIFY_LOG", "").strip()
        if log_path:
            entry = {"at": time.strftime("%Y-%m-%d %H:%M"), "title": t, "body": b, "icon": ic.lower()}
            if dedup_key:
                entry["key"] = str(dedup_key)
            p = Path(log_path)
            with self.lock:
                p.parent.mkdir(parents=True, exist_ok=True)
                with p.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(entry, ensure_ascii=False) + "\n")
            return True
        if not WINDOWS:
            return False
        ps = shutil.which("powershell.exe") or shutil.which("powershell")
        if not ps:
            return False
        cmd, extra = notify_command(t, b, ic, ps=ps)
        try:
            subprocess.Popen(
                cmd, env={**os.environ, **extra},
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=NO_WINDOW,
            )
            return True
        except OSError:
            return False

    def send_test(self):
        if not self.supported():
            raise ValueError("Desktop notifications are available only on Windows.")
        if not os.environ.get("CLIENT_STUDIO_NOTIFY_LOG", "").strip():
            if not (shutil.which("powershell.exe") or shutil.which("powershell")):
                raise ValueError("PowerShell was not found on this computer.")
        self.send(
            "Client Studio",
            "Notifications work. You will see a note like this if an automatic post stops or needs you.",
            icon="info",
        )
        return True

    def notify_slot(self, sl, state, reason, title, platform_name, confirm_token=""):
        verb = {"missed": "missed", "changed": "changed", "stopped": "stopped"}.get(state, "stopped")
        heading = f"Client Studio · {platform_name} post {verb}"
        body = f"{title}: {reason}" if title else reason
        return self.send(heading, body, icon="warning", dedup_key=slot_key(sl, confirm_token))

    def notify_publish(self, key, pf, rec, status, error, title, platform_name, dedup_key=None):
        if status == "unknown":
            heading = f"Client Studio · Check {platform_name}"
        elif status == "needs_reconnect":
            heading = f"Client Studio · Reconnect {platform_name}"
        else:
            heading = f"Client Studio · {platform_name} post failed"
        body = f"{title}: {error}" if title else error
        return self.send(heading, body, icon="warning", dedup_key=dedup_key or pub_key(key, pf, rec))


# ---------------------------------------------------- recovery after restart ----
def recover_slots(schedule_slots, slot_change, pub_rec, active_states, stamp, notify_slot, title_of, platform_name):
    """After a restart: any slot left in state 'starting' is never retried.
    If the publish call was already sent and is being looked up, move the slot to 'started';
    otherwise mark it 'stopped' (needs a person) and notify once."""
    for sl in schedule_slots():
        if (sl.get("auto") or {}).get("state") != "starting":
            continue
        key = f"{sl['kind']}:{sl['slug']}"
        pf = sl["platform"]
        try:
            rec = pub_rec(key, pf)
        except ValueError:
            rec = {}
        if rec.get("status") in active_states and rec.get("sent"):
            slot_change(sl, only_auto="starting", auto={"state": "started", "at": stamp})
            continue
        confirm_tok = (sl.get("confirm") or {}).get("id") or (sl.get("confirm") or {}).get("at") or (sl.get("auto") or {}).get("at") or ""
        pf_name = platform_name(pf)
        reason = f"Client Studio was closed while starting this post. Check {pf_name} and confirm again if it was not posted."
        slot_change(sl, only_auto="starting", confirm=None, auto={"state": "stopped", "at": stamp, "reason": reason})
        notify_slot(sl, "stopped", reason, title_of(sl["kind"], sl["slug"]), pf_name, confirm_token=confirm_tok)
