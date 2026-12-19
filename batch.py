"""Make this week: the pure parts (server.py runs the thread and the routes).

A batch takes the open topics of one week in the Content plan and runs them through the existing automatic run, one after
another. This module only decides which items are in it, in what order, how long it takes and what the summary says.
The record lives in data/_batch.json:
  {id, week "YYYY-MM-DD" (a Monday), startedAt, finishedAt, status running|done|stopped|interrupted,
   items [{pid, topic, type, date, slug, state, note}]}
state: waiting | working | done | held | failed | skipped
"""
import datetime
import time

KINDS = ("short", "x", "text")
MINUTES = {"short": 10, "x": 2, "text": 2}        # about: draft 1-2, pictures 1-2, render ~4, independent check ~2
KIND_NAME = {"short": "Short", "x": "X post", "text": "text post"}
OPEN = ("idea", "progress")                        # plan statuses that can still be made
FINAL = ("done", "held", "failed", "skipped")


def monday(day):
    """The Monday (YYYY-MM-DD) of the week that contains `day`; ValueError for a bad date."""
    d = datetime.date.fromisoformat(day)
    return (d - datetime.timedelta(days=d.weekday())).isoformat()


def days(week):
    d0 = datetime.date.fromisoformat(week)
    return [(d0 + datetime.timedelta(days=i)).isoformat() for i in range(7)]


def select(plan_items, week, made):
    """The batch list for the week starting on Monday `week`. made(item) -> True when its Short / post exists already
    (that one is kept in the list as `skipped`, so a second click never makes a duplicate)."""
    inside = set(days(week))
    out = []
    for it in sorted(plan_items, key=lambda x: (x.get("date") or "", x.get("created") or "")):
        if it.get("date") not in inside or it.get("type") not in KINDS or it.get("status") not in OPEN:
            continue
        e = {"pid": it["id"], "topic": it["topic"], "type": it["type"], "date": it["date"], "slug": it.get("slug") or "",
             "state": "waiting", "note": ""}
        if made(it):
            e["state"], e["note"] = "skipped", "already made"
        out.append(e)
    return out


def todo(items):
    return [e for e in items if e["state"] == "waiting"]


def minutes(items):
    return sum(MINUTES[e["type"]] for e in todo(items))


def count_text(items):
    n = {k: sum(1 for e in items if e["type"] == k) for k in KINDS}
    parts = [f"{n['short']} Short{'s' if n['short'] != 1 else ''}", f"{n['x']} X post{'s' if n['x'] != 1 else ''}",
             f"{n['text']} text post{'s' if n['text'] != 1 else ''}"]
    return ", ".join(p for p, k in zip(parts, KINDS) if n[k])


def weeks(plan_items, made, today, limit=4):
    """Weeks (from this one on) with something still to make: [{week, end, items, minutes, text}]."""
    out = []
    for w in sorted({monday(it["date"]) for it in plan_items if it.get("date")}):
        if w < monday(today):
            continue
        todo_items = todo(select(plan_items, w, made))
        if todo_items:
            out.append({"week": w, "end": days(w)[-1], "items": len(todo_items), "minutes": minutes(todo_items),
                        "text": count_text(todo_items)})
    return out[:limit]


def new_record(week, items):
    return {"id": str(int(time.time() * 1000)), "week": week, "startedAt": time.strftime("%Y-%m-%d %H:%M"), "finishedAt": None,
            "status": "running", "items": items}


def summary(rec):
    """One plain line for the Dashboard when the batch is over. Nothing is ever posted by a batch."""
    its = rec["items"]
    shorts = [e for e in its if e["type"] == "short" and e["state"] != "skipped"]
    posts = [e for e in its if e["type"] != "short" and e["state"] != "skipped"]
    bits = []
    if shorts:
        ok = sum(1 for e in shorts if e["state"] == "done")
        rest = [f"{sum(1 for e in shorts if e['state'] == s)} {s}" for s in ("held", "failed", "waiting") if any(e["state"] == s for e in shorts)]
        bits.append(f"{len(shorts)} Short{'s' if len(shorts) != 1 else ''}: {ok} ready" + (", " + ", ".join(rest) if rest else ""))
    if posts:
        ok = sum(1 for e in posts if e["state"] == "done")
        rest = [f"{sum(1 for e in posts if e['state'] == s)} {s}" for s in ("held", "failed", "waiting") if any(e["state"] == s for e in posts)]
        bits.append(f"{len(posts)} post{'s' if len(posts) != 1 else ''}: {ok} approved" + (", " + ", ".join(rest) if rest else ""))
    skipped = sum(1 for e in its if e["state"] == "skipped")
    if skipped:
        bits.append(f"{skipped} already made")
    return ("This week: " + "; ".join(bits) if bits else "This week: nothing to make") + ". Nothing was posted."
