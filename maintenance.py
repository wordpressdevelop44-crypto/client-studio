"""Setup checks, diagnostics export and code updates for Client Studio.

Nothing here installs, downloads or deletes on its own: checks only read, the diagnostics file is built in memory
for the person to save, and an update runs only when the person clicks "Install update".
"""
import hashlib, importlib.metadata, importlib.util, io, json, os, platform, re, shutil, subprocess, sys, time, zipfile
from pathlib import Path

WINDOWS = os.name == "nt"
MAC = sys.platform == "darwin"
NODE_MIN = (20, 19)
TOOLS = Path.home() / ".client-studio"          # where the Mac installer puts Node.js and uv
LOCK_MARK = ".cs-lock-hash"                      # written after `npm ci`: which package-lock.json was installed
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def run(cmd, cwd=None, timeout=30):
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, creationflags=NO_WINDOW)
        return r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return -1, "", str(e)


def lock_hash(engine):
    p = engine / "package-lock.json"
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else ""


def installer_hint():
    if MAC:
        return "Double-click “Install Client Studio.command” in the Client Studio folder (it asks before each download)."
    return "See README.md (Windows setup)."


# --------------------------------------------------------------- checks ----
def setup_checks(engine, work, agent_info):
    """List of {id, label, ok, level ('ok'|'warn'|'bad'), value, fix}."""
    out = []

    def add(cid, label, ok, value, fix="", warn=False):
        out.append({"id": cid, "label": label, "ok": bool(ok), "level": "ok" if ok else ("warn" if warn else "bad"),
                    "value": value, "fix": "" if ok else fix})

    v = sys.version_info
    add("python", "Python 3.10 or newer", v >= (3, 10), platform.python_version(), installer_hint())
    pip_fix = (installer_hint() if MAC else f'"{sys.executable}" -m pip install -r requirements.txt')
    for mod, dist, label in (("PIL", "pillow", "Pillow (photos and QC sheets)"), ("edge_tts", "edge-tts", "edge-tts (voice-over)")):
        found = importlib.util.find_spec(mod) is not None
        try:
            ver = importlib.metadata.version(dist)
        except importlib.metadata.PackageNotFoundError:
            ver = None
        add(mod.lower(), label, found, ver or "not installed", pip_fix)

    node = shutil.which("node") or (str(TOOLS / "node" / "bin" / "node") if (TOOLS / "node" / "bin" / "node").exists() else None)
    nver = None
    if node:
        code, o, _ = run([node, "--version"], timeout=15)
        nver = o if code == 0 else None
    nums = tuple(int(x) for x in re.findall(r"\d+", nver or "")[:2]) if nver else ()
    add("node", f"Node.js {NODE_MIN[0]}.{NODE_MIN[1]} or newer", nums >= NODE_MIN, nver or "not found", installer_hint())

    pkg = engine / "node_modules" / "remotion" / "package.json"
    want = (json.loads((engine / "package.json").read_text(encoding="utf-8")).get("dependencies") or {}).get("remotion")
    have = json.loads(pkg.read_text(encoding="utf-8")).get("version") if pkg.exists() else None
    npm_fix = installer_hint() if MAC else f'cd "{engine}"; npm.cmd ci'
    add("engine", "Video engine packages", have and have == want, f"Remotion {have}" if have else "not installed", npm_fix)
    mark = engine / "node_modules" / LOCK_MARK
    if have and mark.exists():
        add("engine-current", "Video engine packages match this version", mark.read_text().strip() == lock_hash(engine),
            "up to date" if mark.read_text().strip() == lock_hash(engine) else "out of date (after an update)", npm_fix)
    browser = (engine / "node_modules" / ".remotion").is_dir()
    add("browser", "Render browser (downloaded on first render)", browser, "ready" if browser else "not downloaded yet",
        "It downloads by itself on the first render (about 90 MB), or run the installer.", warn=True)

    try:
        test = work / "data" / ".write-test"
        test.write_text("ok", encoding="utf-8")
        test.unlink()
        writable = True
    except OSError:
        writable = False
    add("work", "Work folder can be written", writable, short_path(work), "Check the folder permissions.")
    free = shutil.disk_usage(work).free / 1e9
    add("disk", "Free disk space (5 GB or more)", free >= 5, f"{free:.0f} GB free", "Free up disk space: each video and its files take about 50 MB.", warn=True)

    a = agent_info
    add("agent", f"AI agent: {a['name']}", a["installed"], a.get("version") or "not installed",
        f"Install {a['name']} ({a['install']}) and sign in once in Terminal, or choose another agent in Settings.")
    return out


def short_path(p):
    s = str(p)
    home = str(Path.home())
    return "~" + s[len(home):] if s.startswith(home) else s


# --------------------------------------------------------------- updates ----
def git(studio, *args, timeout=60):
    exe = shutil.which("git")
    if not exe:
        return -1, "", "git is not installed"
    return run([exe, "-C", str(studio), *args], timeout=timeout)


def update_status(studio, fetch=False):
    code, top, _ = git(studio, "rev-parse", "--show-toplevel")
    if code != 0 or Path(top).resolve() != studio.resolve():
        return {"git": False, "note": "This copy was not installed with git, so it cannot update itself. "
                                      "Download the new version and replace the code folder (your work folder is separate and stays)."}
    info = {"git": True}
    info["branch"] = git(studio, "rev-parse", "--abbrev-ref", "HEAD")[1]
    info["commit"] = git(studio, "rev-parse", "--short", "HEAD")[1]
    info["date"] = git(studio, "log", "-1", "--format=%cd", "--date=format:%Y-%m-%d %H:%M")[1]
    info["dirty"] = bool(git(studio, "status", "--porcelain", "--untracked-files=no")[1])
    if fetch:
        code, _, err = git(studio, "fetch", "--quiet", "origin", timeout=120)
        if code != 0:
            info["error"] = "Could not reach GitHub: " + (err.splitlines()[-1] if err else "unknown error")
    up = f"origin/{info['branch']}"
    code, n, _ = git(studio, "rev-list", "--count", f"HEAD..{up}")
    info["behind"] = int(n) if code == 0 and n.isdigit() else None
    if info["behind"]:
        info["changes"] = git(studio, "log", "--format=%s", f"HEAD..{up}")[1].splitlines()[:20]
    info["checked"] = time.strftime("%Y-%m-%d %H:%M") if fetch else None
    return info


def install_update(studio, engine):
    """Fast-forward to origin/<branch>. Refuses when the code was changed by hand."""
    st = update_status(studio)
    if not st["git"]:
        raise ValueError(st["note"])
    if st["dirty"]:
        raise ValueError("The code folder has changes made by hand, so the update was not installed (nothing was changed).")
    if not st.get("behind"):
        raise ValueError("Already up to date.")
    before_lock, before_req = lock_hash(engine), (studio / "requirements.txt").read_bytes() if (studio / "requirements.txt").exists() else b""
    code, out, err = git(studio, "merge", "--ff-only", f"origin/{st['branch']}")
    if code != 0:
        raise ValueError("The update could not be applied: " + (err or out)[:300])
    after_req = (studio / "requirements.txt").read_bytes() if (studio / "requirements.txt").exists() else b""
    return {"commit": git(studio, "rev-parse", "--short", "HEAD")[1],
            "packagesChanged": before_lock != lock_hash(engine), "pythonChanged": before_req != after_req}


# ----------------------------------------------------------- diagnostics ----
SECRETISH = re.compile(r"(?i)(api[_-]?key|token|secret|password|authorization)\s*[:=]\s*\S+")


def scrub(text):
    home = str(Path.home())
    text = text.replace(home, "~").replace(home.replace("\\", "/"), "~")
    return SECRETISH.sub(r"\1=[removed]", text)


def diagnostics_zip(studio, engine, work, logs, checks, agents_info, settings, job):
    """In-memory zip: report.txt + the last 5 job logs. No photos, videos, briefs, posts or account handles."""
    upd = update_status(studio)
    lines = [f"Client Studio diagnostics · {time.strftime('%Y-%m-%d %H:%M')}",
             f"System: {platform.platform()} ({platform.machine()})",
             f"Python: {sys.version.split()[0]} ({short_path(sys.executable)})",
             f"Code: {short_path(studio)} · " + (f"git {upd.get('branch')} {upd.get('commit')} ({upd.get('date')})" if upd["git"] else "not a git copy"),
             f"Engine: {short_path(engine)}", f"Work folder: {short_path(work)}",
             f"AI agent in use: {settings.get('agent')}", "", "== Setup checks"]
    lines += [f"[{c['level'].upper():4}] {c['label']}: {c['value']}" for c in checks]
    lines += ["", "== AI agents"]
    lines += [f"- {a['name']}: {'installed ' + (a.get('version') or '') if a['installed'] else 'not installed'}" for a in agents_info]
    access = settings.get("agentAccess", {})
    removed = settings.get("rules", {}).get("removed", [])
    lines += ["", "== Settings (no keys, no accounts)", f"AI agents used with an API key: {', '.join(access) or 'none'}",
              f"Built-in rules removed: {', '.join(removed) or 'none'}",
              f"Fact sources: {len(settings.get('sources', []))} · extra blocked words: {len(settings.get('blockedWords', []))}"]
    if job:
        lines += ["", f"== Current/last job: {job.get('label')} ({job.get('slug')}) running={job.get('running')} ok={job.get('ok')}"]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("report.txt", scrub("\n".join(lines)) + "\n")
        recent = sorted(logs.glob("*.log"), key=lambda p: p.stat().st_mtime, reverse=True)[:5]
        for p in recent:
            z.writestr(f"logs/{p.name}", scrub(p.read_text(encoding="utf-8", errors="replace")[-60_000:]))
    return buf.getvalue()
