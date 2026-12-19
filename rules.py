"""The rules shown in Settings > User & rules.

A built-in rule has an id, the text shown in Settings and the text the AI gets. Removing one takes it out of every AI
prompt and switches its automatic check off. Two are locked: no talk about pay (client decision) and the AI label.
Own rules are told to the AI; words that must never appear go in "Extra blocked words", which are checked.
"""
BUILTIN = [
    {"id": "pay", "locked": True, "auto": True,
     "text": "Never talk about pay: OTE, commission, bonuses, the USD 1,000 advance, salary, earnings, income",
     "ai": "Never talk about pay at all: no OTE (USD 36k / 42k), commission, bonuses, the USD 1,000 advance, salary, earnings, income, "
           "incentives, \"uncapped\" or \"on-target\", with or without figures, and no income promises. These words anywhere in the brief or "
           "post stop the automatic run. Also avoid \"advance\" in other senses (say \"beforehand\")."},
    {"id": "label", "locked": True, "auto": False,
     "text": "Turn on the AI / synthetic-content label on every platform", "ai": ""},
    {"id": "facts", "auto": True, "text": "Facts only from the source pages, each with a source and date",
     "ai": "Facts only from the source pages, stated as they are, with their dates. Every on-screen fact has a source line. "
           "Keep the source's own strength: \"check X separately\" is not \"X costs extra\", \"listed\" is not \"guaranteed\"."},
    {"id": "invented", "auto": False, "text": "No invented stats, quotes, testimonials or stories",
     "ai": "Never invent stats, quotes, testimonials or stories. Never say that a named person (including the client) confirmed, said, told or promised something: "
           "the source is the page (\"the recruitment facts page says…\")."},
    {"id": "prices", "auto": True, "text": "Prices only as “about / advertised / listed”",
     "ai": "Prices only as \"about / advertised / listed\", and say they vary."},
    {"id": "xlink", "auto": True, "text": "X: the link goes only in the first reply",
     "ai": "X: no link in the posts themselves, only in the first reply (`reply` / `xReply`)."},
    {"id": "hashtags", "auto": True, "text": "Instagram: max 5 hashtags", "ai": "Instagram: max 5 hashtags."},
    {"id": "british", "auto": True, "text": "British English: British spelling and everyday words (organise, colour, holiday, CV)",
     "ai": "British English throughout, in the script, on-screen text and every caption: British spelling (organise, recognise, colour, "
           "behaviour, centre, programme, travelling, cancelled) and everyday words (holiday not vacation, flat not apartment, "
           "mobile not cell phone, CV not resume, film not movie). Dates as 24 November 2026."},
    {"id": "usher", "auto": True, "text": "Independent check of every finished video (a claim that is not in the facts table holds it back)",
     "ai": ""},
    {"id": "tone", "auto": False, "text": "English, plain and honest: no hype, no clickbait",
     "ai": "English. Plain and honest, no hype, no clickbait."},
]
REMOVABLE = {r["id"] for r in BUILTIN if not r.get("locked")}
MAX_OWN, MAX_LENGTH = 30, 300


def saved(st):
    """{removed: [built-in ids], own: [texts]} from the settings file, whatever is in there."""
    r = st.get("rules") if isinstance(st.get("rules"), dict) else {}
    return {"removed": [x for x in r.get("removed") or [] if x in REMOVABLE],
            "own": [x for x in r.get("own") or [] if isinstance(x, str) and x.strip()][:MAX_OWN]}


def clean(b):
    """Check what Settings sends. Raises ValueError."""
    if not isinstance(b, dict):
        raise ValueError("Unknown rules.")
    removed = list(dict.fromkeys(str(x) for x in b.get("removed") or []))
    if set(removed) - REMOVABLE:
        raise ValueError("That rule is always on and cannot be removed.")
    own = []
    for x in b.get("own") or []:
        x = " ".join(str(x).split())
        if len(x) > MAX_LENGTH:
            raise ValueError(f"A rule can have at most {MAX_LENGTH} characters: “{x[:60]}…”")
        if x and x.lower() not in (y.lower() for y in own):
            own.append(x)
    if len(own) > MAX_OWN:
        raise ValueError(f"At most {MAX_OWN} own rules.")
    return {"removed": removed, "own": own}


def lines(r, blocked=()):
    """The active rules as a bullet list for the AI."""
    out = [x["ai"] for x in BUILTIN if x["ai"] and x["id"] not in r["removed"]] + r["own"]
    if blocked:
        out.append("Never use these words or phrases: " + ", ".join(blocked) + ".")
    return "\n".join("- " + x for x in out)
