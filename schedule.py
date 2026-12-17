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
OFFSET_NAME_RE = re.compile(r"^(?:UTC|GMT)?[+-]\d{2}(?::?\d{2})?$")
KEEP_DAYS = 30          # older slots are dropped when the file is written


def local_dt(dt, tz=None):
    """Attach the computer's local time zone valid on `dt`'s date (with DST), or `tz` when given (tests)."""
    if tz is not None:
        return dt.replace(tzinfo=tz)
    try:
        return dt.astimezone()
    except (OSError, OverflowError, ValueError):
        return dt.replace(tzinfo=datetime.datetime.now().astimezone().tzinfo)


def format_offset(td):
    """timedelta -> 'UTC+07:00', 'UTC+00:00', 'UTC-05:00', 'UTC+05:30'."""
    if td is None:
        return "UTC+00:00"
    total = round(td.total_seconds())
    sign = "+" if total >= 0 else "-"
    h, m = divmod(abs(total) // 60, 60)
    return f"UTC{sign}{h:02d}:{m:02d}"


def tz_info(dt=None, tz=None):
    """The computer's time zone on `dt`'s date (default: now): {name, offset, label}.
    `offset` is always 'UTC±HH:MM' (valid on that date, with DST). `label` always includes `offset`."""
    aware = local_dt(dt or datetime.datetime.now(), tz)
    offset = format_offset(aware.utcoffset())
    raw = (aware.tzname() or "").strip()
    name = "" if (not raw or OFFSET_NAME_RE.match(raw)) else raw
    label = f"{name} ({offset})" if name and name != offset else offset
    return {"name": name or offset, "offset": offset, "label": label}


def to_utc(at, tz=None):
    """Stored local 'YYYY-MM-DD HH:MM' (or naive datetime) -> UTC datetime using the offset valid on that date."""
    dt = parse_at(at) if isinstance(at, str) else at
    return local_dt(dt, tz).astimezone(datetime.timezone.utc)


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


# --------------------------------------------------------------- export ----
# A file the client can open without the dashboard: .ics (any calendar app) and a plain HTML page.
# Only reads the slots; it never posts anything.
def _ics_text(text):
    return str(text).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")


def _fold(line):
    """RFC 5545: lines are at most 75 octets; the rest continues on the next line after one space."""
    raw, parts, cur = line, [], ""
    for ch in raw:
        limit = 75 if not parts else 74
        if len((cur + ch).encode("utf-8")) > limit:
            parts.append(cur)
            cur = ch
        else:
            cur += ch
    parts.append(cur)
    return "\r\n ".join(parts)


ICS_PLAN = "Planned post. A person publishes it."
ICS_AUTO = "Confirmed in advance: Client Studio posts it at this time if nothing has changed."


def to_ics(slots, names, stamp, tz=None):
    """slots: [{platform, title, at, status, slug, kind}] (not posted, not held).
    Events last 15 minutes in UTC (Z), converted from this computer's time zone with the offset valid on each date."""
    stamp = stamp if str(stamp).endswith("Z") else f"{stamp}Z"
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Client Studio//Posting plan//EN", "CALSCALE:GREGORIAN",
           "X-WR-CALNAME:Dream Sales Jobs posting plan"]
    for x in slots:
        start = to_utc(x["at"], tz)
        end = start + datetime.timedelta(minutes=15)
        out += ["BEGIN:VEVENT", f"UID:{x['kind']}-{x['slug']}-{x['platform']}@client-studio", f"DTSTAMP:{stamp}",
                f"DTSTART:{start:%Y%m%dT%H%M%SZ}", f"DTEND:{end:%Y%m%dT%H%M%SZ}",
                f"SUMMARY:{_ics_text(names.get(x['platform'], x['platform']) + ': ' + x['title'])}",
                f"DESCRIPTION:{_ics_text(ICS_AUTO if x.get('confirmed') else ICS_PLAN)}", "END:VEVENT"]
    out.append("END:VCALENDAR")
    return "\r\n".join(_fold(l) for l in out) + "\r\n"


def to_html(slots, names, title, generated, tz=None):
    """One self-contained page, grouped per day. slots: as above, any status."""
    import html
    now_tz = tz_info(None, tz)
    days = {}
    for x in sorted(slots, key=lambda s: s["at"]):
        days.setdefault(x["at"][:10], []).append(x)
    label = {"scheduled": "Scheduled", "due": "Due now", "overdue": "Overdue", "posted": "Posted", "held": "On hold for review", "notready": "Not ready"}
    rows = ""
    for d, items in days.items():
        nice = datetime.datetime.strptime(d, "%Y-%m-%d").strftime("%A %d %B %Y")
        lis = []
        for x in items:
            slot_tz = x.get("tz") if (tz is None and isinstance(x.get("tz"), dict) and x["tz"].get("offset")) else tz_info(parse_at(x["at"]), tz)
            lis.append(
                f'<li class="{html.escape(x["status"])}"><b>{html.escape(x["at"][11:])} '
                f'<small title="{html.escape(slot_tz["label"])}">{html.escape(slot_tz["offset"])}</small></b> '
                f'{html.escape(names.get(x["platform"], x["platform"]))}: {html.escape(x["title"])} '
                f'<span>{html.escape(label.get(x["status"], x["status"]))}</span></li>'
            )
        rows += f"<h2>{html.escape(nice)}</h2><ul>" + "".join(lis) + "</ul>"
    if not rows:
        rows = "<p>Nothing is planned yet.</p>"
    return ('<!DOCTYPE html><html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>{html.escape(title)}</title><style>body{{font:16px/1.5 system-ui,sans-serif;max-width:720px;margin:2rem auto;padding:0 1rem;color:#16242F}}"
            "h1{font-size:1.4rem}h2{font-size:1rem;margin:1.6rem 0 .3rem;color:#C94F26}ul{list-style:none;padding:0;margin:0}"
            "li{padding:.5rem 0;border-bottom:1px solid #e4dccf}li b{display:inline-block;min-width:8.6rem}"
            "li b small{font-weight:400;color:#555;font-size:.82rem}"
            "li span{float:right;font-size:.8rem;border:1px solid #c9bfae;border-radius:999px;padding:0 .6rem}"
            "li.posted{opacity:.55}li.held span{border-color:#C94F26;color:#C94F26}p.n{color:#555;font-size:.9rem}</style></head><body>"
            f"<h1>{html.escape(title)}</h1><p class=\"n\">Planned times in this computer's time zone: <b>{html.escape(now_tz['label'])}</b>. "
            f"Only posts confirmed in advance are published by themselves. Made {html.escape(generated)}.</p>{rows}</body></html>")
