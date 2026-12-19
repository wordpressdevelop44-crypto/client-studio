"""Autopilot: the rules of the "no person in between" mode. Pure functions; server.py reads and writes the file
(data/_autopilot.json) and does the work.

A person turns it on once, naming the platforms; the accounts that are connected at that moment are written down as the
consent. From then on the server fills the plan, makes the Shorts, plans the week, and confirms each slot itself (the same
confirmation a person gives with "Post automatically..."), only for platforms and accounts named in the consent and only
when every normal check passes. A platform that fails is blocked until a person switches it on again. "Pause all" takes
back every confirmation that has not started.
"""
import time

PLATFORMS = ["youtube", "tiktok", "instagram", "facebook", "x", "linkedin"]
CYCLE_HOUR = 6          # the daily cycle (fill the plan, make the week) starts after this hour of the computer's clock
MAX_LOG = 40


def blank():
    return {"on": False, "paused": False, "platforms": [], "consent": None, "blocked": {}, "cycle": {}, "log": [], "seen": []}


def clean(raw):
    """Whatever was read from the file, as a safe state."""
    st = blank()
    if not isinstance(raw, dict):
        return st
    st["on"], st["paused"] = raw.get("on") is True, raw.get("paused") is True
    st["platforms"] = [p for p in PLATFORMS if p in (raw.get("platforms") or [])]
    c = raw.get("consent")
    if isinstance(c, dict) and isinstance(c.get("accounts"), dict):
        acc = {p: {"id": str(a.get("id", "")), "name": str(a.get("name", ""))[:100]}
               for p, a in c["accounts"].items() if p in PLATFORMS and isinstance(a, dict)}
        st["consent"] = {"at": str(c.get("at", ""))[:16], "accounts": acc}
    st["blocked"] = {p: {"reason": str(b.get("reason", ""))[:300], "at": str(b.get("at", ""))[:16]}
                     for p, b in (raw.get("blocked") or {}).items() if p in PLATFORMS and isinstance(b, dict)}
    cy = raw.get("cycle")
    if isinstance(cy, dict):
        st["cycle"] = {k: str(cy.get(k, ""))[:300] for k in ("day", "at", "step", "note") if cy.get(k)}
    st["seen"] = [str(x)[:200] for x in (raw.get("seen") or [])][-200:]
    st["log"] = [{"at": str(x.get("at", ""))[:16], "text": str(x.get("text", ""))[:300]}
                 for x in (raw.get("log") or []) if isinstance(x, dict)][-MAX_LOG:]
    return st


def stamp(now=None):
    return time.strftime("%Y-%m-%d %H:%M", now.timetuple() if now else time.localtime())


def note(st, text, now=None):
    st["log"] = (st.get("log") or [])[-(MAX_LOG - 1):] + [{"at": stamp(now), "text": str(text)[:300]}]


def seen(st, key):
    """True if this slot was already acted on; otherwise remember it and return False."""
    if key in st.get("seen", []):
        return True
    st["seen"] = st.get("seen", [])[-199:] + [key]
    return False


def enable(st, platforms, connections, now=None):
    """Turn on for the named platforms that are connected right now. Returns the platforms switched on.
    The connected accounts become the consent: later a different account on a platform is not posted to."""
    want = [p for p in PLATFORMS if p in (platforms or [])]
    if not want:
        raise ValueError("Choose at least one platform.")
    missing = [p for p in want if p not in connections]
    if missing:
        raise ValueError("Not connected: " + ", ".join(missing) + ". Connect it in Settings > Connections first.")
    acc = {p: {"id": str(connections[p].get("id", "")), "name": str(connections[p].get("name", ""))} for p in want}
    st.update(on=True, paused=False, platforms=want, consent={"at": stamp(now), "accounts": acc})
    st["blocked"] = {}
    note(st, "Autopilot turned on for " + ", ".join(f"{p} ({acc[p]['name']})" for p in want), now)
    return want


def disable(st, now=None):
    st.update(on=False, paused=False)
    note(st, "Autopilot turned off", now)


def allowed(st, platform, connections):
    """(True, "") or (False, reason): may Autopilot confirm a post on this platform now?"""
    if not st.get("on"):
        return False, "Autopilot is off."
    if st.get("paused"):
        return False, "Autopilot is paused."
    if platform not in (st.get("platforms") or []):
        return False, "This platform is not switched on for Autopilot."
    b = (st.get("blocked") or {}).get(platform)
    if b:
        return False, "Blocked after a problem: " + b.get("reason", "")
    want = ((st.get("consent") or {}).get("accounts") or {}).get(platform)
    have = (connections or {}).get(platform)
    if not want or not have:
        return False, "The account is not connected."
    if str(have.get("id", "")) != want["id"]:
        return False, "The connected account is not the one you switched Autopilot on for."
    return True, ""


def block(st, platform, reason, now=None):
    if platform in PLATFORMS and platform not in (st.get("blocked") or {}):
        st.setdefault("blocked", {})[platform] = {"reason": " ".join(str(reason).split())[:300], "at": stamp(now)}
        note(st, f"{platform} blocked: {reason}", now)
        return True
    return False


def unblock(st, platform, now=None):
    if (st.get("blocked") or {}).pop(platform, None) is not None:
        note(st, f"{platform} switched on again by a person", now)
        return True
    return False


def cycle_due(st, now):
    """Once a day, after CYCLE_HOUR: time to fill the plan and make the week."""
    return bool(st.get("on") and not st.get("paused") and (st.get("cycle") or {}).get("day") != now.strftime("%Y-%m-%d")
                and now.hour >= CYCLE_HOUR)


def target_week(today):
    """Monday of the week to make: the current week, from Friday on the next one."""
    import datetime
    monday = today - datetime.timedelta(days=today.weekday())
    return (monday + datetime.timedelta(days=7) if today.weekday() >= 4 else monday).isoformat()


def view(st, connections):
    """For the dashboard card."""
    acc = (st.get("consent") or {}).get("accounts") or {}
    rows = []
    for p in PLATFORMS:
        have = (connections or {}).get(p)
        rows.append({"platform": p, "connected": bool(have), "account": (have or {}).get("name", ""),
                     "on": p in (st.get("platforms") or []), "consent": (acc.get(p) or {}).get("name", ""),
                     "blocked": (st.get("blocked") or {}).get(p), "allowed": allowed(st, p, connections)[0]})
    return {"on": st["on"], "paused": st["paused"], "consentAt": (st.get("consent") or {}).get("at", ""), "platforms": rows,
            "cycle": st.get("cycle") or {}, "log": (st.get("log") or [])[-8:]}
