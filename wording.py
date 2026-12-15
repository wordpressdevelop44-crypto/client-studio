"""The writing voice (Settings > User & rules) and the voice check.

The voice goes into every AI prompt. "Words to avoid" are also looked for in finished scripts and posts: only the lines that
use one go back to the AI, once, and a new line is taken only if it keeps the facts (numbers, links, "not", "about").
This check is soft: it never stops a run. Words that must never appear belong in "Extra blocked words".
"""
import re

TEXTS = {"audience": 600, "beliefs": 1000, "examples": 3000}      # field -> most characters
LISTS = {"use": 40, "avoid": 100}                                 # field -> most entries
DEFAULT = {
    "audience": "", "beliefs": "", "examples": "", "use": [],
    "avoid": ["delve", "dive into", "leverage", "unlock", "unleash", "elevate", "supercharge", "skyrocket", "revolutionize",
              "game-changer", "cutting-edge", "seamless", "robust", "holistic", "tapestry", "testament to", "embark", "nestled",
              "bustling", "hidden gem", "look no further", "in today's world", "fast-paced", "to the next level"],
}


def saved(st):
    """The voice from the settings file, whatever is in there. An emptied "avoid" list stays empty (= check off)."""
    v = st.get("voice") if isinstance(st.get("voice"), dict) else {}
    out = {k: v[k] if isinstance(v.get(k), str) else DEFAULT[k] for k in TEXTS}
    for k in LISTS:
        out[k] = [x for x in v[k] if isinstance(x, str) and x.strip()] if isinstance(v.get(k), list) else list(DEFAULT[k])
    return out


def clean(b, cur):
    """Check what Settings sends (only the fields it sends change). Raises ValueError."""
    if not isinstance(b, dict):
        raise ValueError("Unknown writing voice.")
    out = dict(cur)
    for k, limit in TEXTS.items():
        if k in b:
            text = str(b[k] or "").replace("\r\n", "\n").strip()
            if len(text) > limit:
                raise ValueError(f"Writing voice: “{k}” can have at most {limit} characters (now {len(text)}).")
            out[k] = text
    for k, limit in LISTS.items():
        if k in b:
            if not isinstance(b[k], list):
                raise ValueError("Unknown writing voice.")
            words = []
            for w in b[k]:
                w = " ".join(str(w).split())
                if len(w) > 60:
                    raise ValueError(f"A word or phrase can have at most 60 characters: “{w[:40]}…”")
                if w and w.lower() not in (x.lower() for x in words):
                    words.append(w)
            if len(words) > limit:
                raise ValueError(f"Writing voice: at most {limit} words in one list.")
            out[k] = words
    both = {w.lower() for w in out["use"]} & {w.lower() for w in out["avoid"]}
    if both:
        raise ValueError(f"“{sorted(both)[0]}” is in both word lists. Keep it in one.")
    return out


def prompt(v):
    """The voice as the AI gets it."""
    out = []
    if v["audience"]:
        out.append(f"- Who reads it: {v['audience']}")
    if v["beliefs"]:
        out.append("- What the user stands for (guides the tone; never state these as facts about the jobs):\n"
                   + "\n".join("  " + x for x in v["beliefs"].splitlines() if x.strip()))
    if v["use"]:
        out.append("- Words the user likes, where they fit: " + ", ".join(v["use"]) + ".")
    if v["avoid"]:
        out.append("- Words to avoid, also in other forms; say it in plain words: " + ", ".join(v["avoid"]) + ".")
    if v["examples"]:
        out.append("- Examples of the user's own writing. Copy the rhythm and the tone only, never the facts or whole sentences:\n"
                   + "\n".join("  > " + x for x in v["examples"].splitlines() if x.strip()))
    out.append("- Write like a person talking to one reader. The content rules always win over the voice.")
    return "\n".join(out)


def _pattern(word):
    parts = [re.escape(p) for p in re.split(r"[\s-]+", word.lower().replace("’", "'")) if p]
    if len(parts) == 1 and re.fullmatch(r"[a-z]{4,}", parts[0]):       # one plain word: also its other forms
        stem = parts[0][:-1] if parts[0].endswith("e") else parts[0]
        tail = r"(?:e|es|ed|er|ing)" if parts[0].endswith("e") else r"(?:s|es|ed|ing|ly)?"
        return re.compile(rf"(?<!\w){stem}{tail}(?!\w)", re.I)
    return re.compile(r"(?<!\w)" + r"[\s-]+".join(parts) + r"s?(?!\w)", re.I)


def hits(avoid, text):
    """The words to avoid that a text uses."""
    text = (text or "").replace("’", "'")
    return [w for w in avoid if w.strip(" -") and _pattern(w).search(text)]


# ------------------------------------------------------------- the lines of a script or post ----
NOT_TEXT = {"type", "bg", "cue", "valueCue", "verdictCue", "focus", "place", "highlight", "size", "n", "of", "value", "unit"}


def _walk(obj, change):
    """A copy of obj in which every line of every text went through change(line)."""
    if isinstance(obj, str):
        return "\n".join(change(x) for x in obj.split("\n"))
    if isinstance(obj, list):
        return [_walk(x, change) for x in obj]
    if isinstance(obj, dict):
        return {k: v if k in NOT_TEXT else _walk(v, change) for k, v in obj.items()}
    return obj


def change_lines(kind, doc, change):
    """kind "short": scenes and captions of a brief; "post": the blocks. Facts and sources are never touched."""
    doc = dict(doc)
    if kind == "short":
        for part in ("scenes", "posting"):
            if part in doc:
                doc[part] = _walk(doc[part], change)
    else:
        doc["blocks"] = [{**b, "text": _walk(b.get("text") or "", change)} for b in doc.get("blocks") or []]
    return doc


def find(kind, doc, avoid):
    """[{id, text, words, max}] for every different line that uses a word to avoid."""
    found = {}

    def look(line):
        words = hits(avoid, line)
        if words and line not in found:
            size = len(line)        # short lines are on-screen text with little room
            found[line] = {"id": len(found) + 1, "text": line, "words": words, "max": size + 3 if size <= 60 else round(size * 1.2)}
        return line
    if avoid:
        change_lines(kind, doc, look)
    return list(found.values())


NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)*")
TAG_RE = re.compile(r"(?:https?://|www\.)\S+|[\w-]+(?:\.[\w-]+)+(?:/\S*)?|[#@]\w+")
NOT_RE = re.compile(r"\b(?:not|no|never|without|cannot)\b|n['’]t\b", re.I)
HEDGE_RE = re.compile(r"\b(?:about|around|roughly|approx\w*|advertised|listed|from|up to|may|might|can|usually|often)\b", re.I)


def refuse(line, new, avoid):
    """Why a rewritten line is not used, or "" when it is fine."""
    old = line["text"]
    if not new or "\n" in new:
        return "it is empty or has more than one line"
    if len(new) > line["max"]:
        return "it is too long"
    if hits(avoid, new):
        return "it still uses " + ", ".join(hits(avoid, new))
    for rx, what in ((NUMBER_RE, "a number"), (TAG_RE, "a link or hashtag")):
        if sorted(rx.findall(old)) != sorted(rx.findall(new)):
            return f"it changes {what}"
    if len(NOT_RE.findall(old)) != len(NOT_RE.findall(new)):
        return "it adds or drops a “not”"
    if sorted(x.lower() for x in HEDGE_RE.findall(old)) != sorted(x.lower() for x in HEDGE_RE.findall(new)):
        return "it changes how sure the line is"
    return ""


def fix_prompt(lines, rel):
    import json
    return f"""You are working for the Client Studio dashboard (non-interactive). This is a small wording task: no video brief, no new post, no research.
Read "Voice" and "Content rules" in RULES.md in your working folder. Each line below uses a word the user does not want.
Rewrite only these lines in plain words, without the words listed for them (in any form).
- Keep the meaning exactly. Add no fact, promise or opinion. Keep every number, link, hashtag, name, and words like "not", "about", "listed".
- Change as little as possible. One line stays one line, at most "max" characters.
{json.dumps(lines, ensure_ascii=False, indent=1)}

Write {rel} as UTF-8 JSON (no BOM), exactly this shape, with the same ids:
{{"lines": [{{"id": 1, "text": "<the new line>"}}]}}"""
