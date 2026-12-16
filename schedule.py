"""The posting schedule: a slot (day + time) for every ready Short / post on every platform.

A slot is only a plan. Posting stays with a person: the Dashboard and the platform pages show what is due, and the person
clicks Publish (or posts by hand and marks it). `status_of()` is the one place that says what a slot is right now, so a later
step (a scheduler that publishes confirmed slots by itself) can start from the same data.
"""
import datetime
import re

# local time of this computer, one slot per platform and day
DEFAULT_TIMES = {"linkedin": "08:15", "facebook": "12:00", "x": "12:30", "youtube": "17:00", "instagram": "18:00", "tiktok": "19:00"}
AT_RE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")
KEEP_DAYS = 30          # older slots are dropped when the file is written


def parse_at(text):
    """'YYYY-MM-DD HH:MM' (a 'T' between is fine too) -> datetime. Raises ValueError."""
    text = str(text or "").strip().replace("T", " ")
    if not AT_RE.match(text):
        raise ValueError("The time must look like 2026-12-21 18:00.")
    try:
        return datetime.datetime.strptime(text, "%Y-%m-%d %H:%M")
    except ValueError:
        raise ValueError("That is not a real date and time.") from None


def fmt(dt):
    return dt.strftime("%Y-%m-%d %H:%M")


def status_of(at, now, posted):
    """posted | overdue (a day or more late) | due (time has come, today) | scheduled."""
    if posted:
        return "posted"
    when = parse_at(at)
    if when.date() < now.date():
        return "overdue"
    return "due" if when <= now else "scheduled"


def plan_week(pairs, taken, today, days=7):
    """Give each (kind, slug, platform) the first free day, starting today, at its platform's usual time.
    pairs: in order of priority. taken: set of (platform, 'YYYY-MM-DD') that already have a slot.
    A slot earlier today than now is moved to the next day. Pairs that do not fit in `days` days are left out.
    Returns [(kind, slug, platform, 'YYYY-MM-DD HH:MM')]."""
    used, out = set(taken), []
    now = datetime.datetime.now()
    for kind, slug, pf in pairs:
        for n in range(days):
            day = today + datetime.timedelta(days=n)
            at = datetime.datetime.combine(day, datetime.time.fromisoformat(DEFAULT_TIMES[pf]))
            if (pf, day.isoformat()) in used or (at <= now and day == now.date()):
                continue
            used.add((pf, day.isoformat()))
            out.append((kind, slug, pf, fmt(at)))
            break
    return out
