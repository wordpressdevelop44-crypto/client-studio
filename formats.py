"""Story formats of a Short, and the rules that keep two Shorts from looking the same.

The house style (colours, fonts, source line, caption place) never changes; the story does. Each format is one file in
engine/briefs/formats/. A new Short may not use the format of the last 2 Shorts, nor the background order of the last one.
The choice is fixed when the draft is requested (state["variety"]), so a later Short cannot make an older script wrong,
and a person's own revision is never refused for variety.
"""
import json
from pathlib import Path

FORMATS = {}
for _p in sorted((Path(__file__).resolve().parent / "engine" / "briefs" / "formats").glob("*.json")):
    FORMATS[_p.stem] = json.loads(_p.read_text(encoding="utf-8")) | {"path": _p}

RECENT = 2          # formats of this many last Shorts are not used again
MAX_CARDS = 1       # scenes without a picture (plain navy or cream card)
OPENINGS = {"question": "a question", "number": "a number", "situation": "an everyday situation", "myth": "a common wrong idea"}
ENDINGS = {"question": "a question", "tip": "one practical tip", "guide": "an invitation to read the guide"}


def scenes_of(brief):
    s = (brief or {}).get("scenes")
    return [x for x in s if isinstance(x, dict)] if isinstance(s, list) else []


def format_of(brief):
    """Shorts from before the formats existed all follow the "check first" story."""
    f = str((brief or {}).get("format"))
    if f in FORMATS:
        return f
    return "check-first" if any(s.get("type") == "checklist" for s in scenes_of(brief)) else None


def order_of(brief):
    """The order of the backgrounds, e.g. ["photo", "photo", "navy", "cream"]."""
    out = []
    for s in scenes_of(brief):
        bg = s.get("bg") if isinstance(s.get("bg"), dict) else {}
        out.append("split" if s.get("type") == "versus" else "photo" if "photo" in bg else "page" if "page" in bg else str(bg.get("color")))
    return out


def rules_for(previous):
    """previous: briefs of the earlier Shorts, newest first. Returns what the next Short may do."""
    used = {format_of(b) for b in previous[:RECENT]}
    last = previous[0] if previous else {}
    return {"formats": [f for f in FORMATS if f not in used], "order": order_of(last),
            "opening": next((k for k in OPENINGS if k == last.get("opening")), None),
            "ending": next((k for k in ENDINGS if k == last.get("ending")), None)}


def problems(brief, rules):
    """Plain sentences the agent can act on; [] = fine."""
    out, f, scenes = [], str((brief or {}).get("format")), scenes_of(brief)
    allowed = [x for x in rules.get("formats") or [] if x in FORMATS] or list(FORMATS)
    count = lambda t: sum(s.get("type") == t for s in scenes)
    if f not in allowed:
        out.append(f'"format" must be one of: {", ".join(allowed)} (the last Shorts used the others)')
    elif f == "price-tour" and count("number") < 2:
        out.append('a price-tour needs at least 2 "number" scenes')
    elif f == "one-question":
        asked = {str(s.get("question")) for s in scenes if s.get("type") == "answer"}
        if count("answer") < 2 or len(asked) != 1:
            out.append('one-question needs at least 2 "answer" scenes with exactly the same "question"')
    elif f == "step-by-step":
        stops = [(s.get("n"), s.get("of")) for s in scenes if s.get("type") == "step"]
        if len(stops) not in (3, 4) or stops != [(i + 1, len(stops)) for i in range(len(stops))]:
            out.append('step-by-step needs 3 or 4 "step" scenes with n = 1, 2, 3 ... and "of" = how many there are')
    elif f == "myth-or-fact" and count("myth") < 2:
        out.append('myth-or-fact needs at least 2 "myth" scenes')
    elif f == "a-or-b":
        sides = [s for s in scenes if s.get("type") == "versus"]
        name = lambda s, k: str(s[k].get("label")) if isinstance(s.get(k), dict) else ""
        pic = lambda s, k: str(s["bg"].get(k) or "") if isinstance(s.get("bg"), dict) else ""
        if not {None, "a", "b"} <= {s.get("focus") if s.get("focus") in ("a", "b") else None for s in sides}:
            out.append('a-or-b needs "versus" scenes for both sides together (no "focus"), for "focus": "a" and for "focus": "b"')
        if len({(name(s, "a"), name(s, "b")) for s in sides}) > 1:
            out.append("all versus scenes need exactly the same two labels")
        if len({(pic(s, "photo"), pic(s, "photoB")) for s in sides}) > 1 or any(
                not pic(s, "photo") or not pic(s, "photoB") or pic(s, "photo") == pic(s, "photoB") for s in sides):
            out.append('all versus scenes need the same two different pictures: "bg": {"photo": left, "photoB": right}')
    if f == "check-first" and count("checklist") != 1:
        out.append('check-first needs exactly 1 "checklist" scene')
    if f in FORMATS and f != "check-first" and count("checklist"):
        out.append('only the check-first format has a "checklist" scene')
    order = order_of(brief)
    cards = sum(x not in ("photo", "page", "split") for x in order)
    if cards > MAX_CARDS:
        out.append(f"{cards} scenes use a plain navy or cream card; at most {MAX_CARDS}. Give the others a photo")
    if order and any(x in ("navy", "cream", "None") for x in (order[0], order[-1])):
        out.append("the first and the last scene need a photo, not a plain card")
    if order and order == rules.get("order"):
        out.append(f'the backgrounds have the same order as the last Short ({" > ".join(order)}): change the order or the number of scenes')
    return out


def prompt(rules):
    """The part of the writing request about the format."""
    lines = [f'  - {f} ("{FORMATS[f]["name"]}"), for {FORMATS[f]["useFor"]}. See reference/format-{f}.json' for f in rules["formats"]]
    text = ("Story format: pick the ONE that fits the topic best, set it as \"format\" and build the scenes like its file:\n"
            + "\n".join(lines))
    if rules.get("order"):
        text += f'\nThe last Short had these backgrounds: {" > ".join(rules["order"])}. Use another order or number of scenes.'
    if rules.get("opening"):
        text += f'\nIt opened with {OPENINGS[rules["opening"]]}: open another way.'
    if rules.get("ending"):
        text += f'\nIt ended with {ENDINGS[rules["ending"]]}: end another way.'
    return text
