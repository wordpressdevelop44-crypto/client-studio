"""British English check (rule "british"). A soft check: it only gives a warning, it never stops a run or rewrites a line.

find(text) -> [(american, british)] for the American spellings and words in a text. The lists are short on purpose: the common
families (-ize, -our, -re, doubled l) and a few everyday words. A word that is fine in both (program, judgment) is not listed.
"""
import re

IZE = ("organ|recogn|real|apolog|special|summar|priorit|custom|emphas|minim|maxim|util|final|familiar|personal|author|standard|"
       "visual|optim|categor|memor|critic|legitim|normal|central|global|digit|character|mobil|sympath|capital|civil|social|"
       "fertil|general|modern|stabil|sanit|hospital").split("|")
OUR = "colo|favo|behavio|neighbo|hono|labo|flavo|humo|rumo|harbo|endeavo|savio|vigo|odo|tumo|parlo|rigo|valo".split("|")
RE_WORDS = "cent|theat|fib|lit|calib|somb".split("|")      # "meter" is left out: it is also the British word for a device
LL = "travel|cancel|label|model|level|fuel|signal|channel|counsel|total|tunnel".split("|")

ONE = {
    "defense": "defence", "offense": "offence", "pretense": "pretence", "license plate": "number plate", "gray": "grey",
    "catalog": "catalogue", "dialog": "dialogue", "analog": "analogue", "fulfill": "fulfil", "fulfillment": "fulfilment",
    "enrollment": "enrolment", "skillful": "skilful", "jewelry": "jewellery", "aluminum": "aluminium", "mold": "mould",
    "skeptic": "sceptic", "skeptical": "sceptical", "airplane": "aeroplane", "mom": "mum", "gotten": "got",
    "vacation": "holiday", "vacations": "holidays", "cell phone": "mobile phone", "apartment": "flat", "apartments": "flats",
    "elevator": "lift", "movie": "film", "movies": "films", "sidewalk": "pavement", "zip code": "postcode", "math": "maths",
    "soccer": "football", "cozy": "cosy", "tire": "tyre", "tires": "tyres", "plow": "plough", "check-in": "check-in",
}
# words that must never be flagged (none yet)
SKIP = set()


def _cap(us, uk):
    return uk.capitalize() if us[:1].isupper() else uk


def _rules():
    z = re.compile(r"\b(" + "|".join(IZE) + r")iz(e|es|ed|ing|ation|ations)\b", re.I)
    a = re.compile(r"\b(analy|paraly|catalyz?)z(e|es|ed|ing)\b", re.I)
    o = re.compile(r"\b(" + "|".join(OUR) + r")r(s|ed|ing|ful|ite|ites|able|ably)?\b", re.I)
    e = re.compile(r"\b(" + "|".join(RE_WORDS) + r")er(s|ed|ing)?\b", re.I)
    d = re.compile(r"\b(" + "|".join(LL) + r")(ed|er|ers|ing|ings)\b", re.I)
    one = re.compile(r"(?<![\w-])(" + "|".join(re.escape(k) for k in sorted(ONE, key=len, reverse=True)) + r")(?![\w-])", re.I)
    return z, a, o, e, d, one


_Z, _A, _O, _E, _D, _ONE = _rules()
_DOUBLE_OK = {"traveled", "traveling", "traveler", "travelers", "canceled", "canceling", "labeled", "labeling", "modeled", "modeling",
              "leveled", "leveling", "fueled", "fueling", "signaled", "signaling", "channeled", "channeling", "counseling",
              "counselor", "counselors", "totaled", "tunneled", "tunneling", "enrolled"}


def find(text):
    """[(american, british)] without repeats, in the order they appear."""
    text = (text or "").replace("’", "'")
    found = []

    def add(us, uk):
        if us.lower() not in SKIP and us.lower() != uk.lower() and (us, uk) not in found:
            found.append((us, uk))
    for m in _Z.finditer(text):
        add(m.group(0), _cap(m.group(0), m.group(1).lower() + "is" + m.group(2).lower()))
    for m in _A.finditer(text):
        add(m.group(0), _cap(m.group(0), m.group(1).lower() + "s" + m.group(2).lower()))
    for m in _O.finditer(text):
        add(m.group(0), _cap(m.group(0), m.group(1).lower() + "ur" + (m.group(2) or "").lower()))
    for m in _E.finditer(text):
        suf = (m.group(2) or "").lower()
        add(m.group(0), _cap(m.group(0), m.group(1).lower() + "re" + {"ed": "d"}.get(suf, suf)))
    for m in _D.finditer(text):
        if m.group(0).lower() in _DOUBLE_OK:
            add(m.group(0), _cap(m.group(0), m.group(1).lower() + m.group(1).lower()[-1] + m.group(2).lower()))
    for m in _ONE.finditer(text):
        add(m.group(0), _cap(m.group(0), ONE[m.group(0).lower()]))
    return found


def warnings(label, text):
    return [f"{label} uses “{us}”. British English is “{uk}” (rule: British English)." for us, uk in find(text)]
