"""One-line run report for the Dashboard (idea 6 of HANDOFF/video-social-autopilot-context.md).

Pure helpers: server.run_report() collects the counts from the data folder, this file turns them into one sentence.
The report only counts what already happened; it never starts anything and never posts.
"""
import datetime
import re

DAYS = 7
VOICE_RE = re.compile(r"^Voice check: (\d+) of \d+ line\(s\) rewritten")


def since(now, days=DAYS):
    """First moment of the window, as "YYYY-MM-DD HH:MM" (the format of every history entry)."""
    return (now - datetime.timedelta(days=days)).strftime("%Y-%m-%d %H:%M")


def voice_lines(text):
    """Lines rewritten by the voice check, from a history entry (0 for any other entry)."""
    m = VOICE_RE.match(text or "")
    return int(m.group(1)) if m else 0


def plural(n, one, many=None):
    return f"{n} {one if n == 1 else many or one + 's'}"


def sentence(c):
    """c: shorts, posts, platform_posts, replies, leads, lines, posted. -> (text, parts). Nothing made = a short quiet line."""
    made = []
    if c["shorts"]:
        made.append(plural(c["shorts"], "Short"))
    if c["posts"]:
        made.append(plural(c["posts"], "post"))
    parts = []
    if made:
        parts.append(" and ".join(made) + " made" + (f" for {plural(c['platform_posts'], 'platform post')}" if c["platform_posts"] else ""))
    if c["replies"]:
        parts.append(plural(c["replies"], "reply", "replies") + " drafted" + (f", {plural(c['leads'], 'lead')} flagged" if c["leads"] else ""))
    elif c["leads"]:
        parts.append(f"{plural(c['leads'], 'lead')} flagged")
    if c["lines"]:
        parts.append(plural(c["lines"], "line") + " rewritten to the voice")
    parts.append(f"{c['posted']} posted by you" if c["posted"] else "nothing posted yet")
    return "Last 7 days: " + " · ".join(parts), parts
