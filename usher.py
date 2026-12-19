"""The independent check ("usher") of a finished Short.

After the video is rendered and the mechanical QC has passed, a fresh agent run looks at a few frames of the finished
video next to the script and the facts table and answers five questions. It is read-only and its answer is only an
opinion: the server validates the shape (`clean`) and only a FAIL on question 4 (a claim that is not in the facts table)
holds a video back. Everything else is a warning shown on the Review page. A run that cannot happen (agent missing,
quota used up, broken answer) is skipped and never blocks.
"""
import re

QUESTIONS = {
    1: "Can a stranger tell what this video is about in one second? Judge from the first frame (frame 0).",
    2: "Is any text cut off, covered or unreadable? Remember the lowest 470 pixels of the 1920 are covered by the "
       "platform's own name and caption, so no text may sit there.",
    3: "Do the pictures match the words spoken at that moment (\"Words heard around it\")? Say so if a picture shows "
       "letters, logos, flags or recognisable faces that do not belong.",
    4: "Does the video claim anything that is NOT in the facts table, or promise a job? Compare every number, date, "
       "price and statement on screen or in the voice-over with the facts table.",
    5: "Would the viewer described below stop scrolling, and does it still make sense with the sound off?",
}
NOT_JUDGED = ("sound", "pace", "jokes")
EVIDENCE_MAX, FIX_MAX = 200, 200

SCHEMA = {"type": "object", "required": ["answers"], "properties": {
    "answers": {"type": "array", "items": {"type": "object", "required": ["q", "pass", "evidence"], "properties": {
        "q": {"type": "integer"}, "pass": {"type": "boolean"},
        "evidence": {"type": "string"}, "fix": {"type": "string"}}}},
    "cannot_judge": {"type": "array", "items": {"type": "string"}}}}


def prompt(frames, facts, script, viewer):
    """frames: [{file, time, scene, now, first}], facts: [{claim, source}], script: [{scene, voiceover, onScreen}]."""
    lines = []
    for f in frames:
        what = "the very first frame" if f.get("first") else f"scene {f['scene']}, after its text has landed"
        lines.append(f"- frames/{f['file']}: {what}, at {f['time']} s. Words heard around it: “{f.get('now') or '(none)'}”")
    qs = "\n".join(f"{n}. {t}" for n, t in QUESTIONS.items())
    return f"""This is a review task, not a coding task. Do not make a plan and do not change anything.
You are an independent checker ("usher") for a finished vertical video (1080x1920) for English-speaking salespeople who
think about working in Hoi An, Vietnam. Look at each picture file below, read facts.md and script.json in your folder,
and answer the five questions. You can only read files: never run a command or a script (it is refused and your whole
answer is lost), and do not read anything outside your folder. Judge every picture by eye; the lowest 470 pixels of the
1920 are the bottom quarter of each frame (about the lowest 24% of its height). You see only a few frames, so you cannot judge sound, pace or whether a joke lands:
list those under cannot_judge instead of guessing.

The viewer for question 5: {viewer}

Frames (open each picture):
{chr(10).join(lines)}

Questions:
{qs}

Answer with "answers": exactly five entries, one per question: "q" (1 to 5), "pass" (true or false), "evidence" (one
sentence, at most {EVIDENCE_MAX} characters, naming the frame or time you looked at) and "fix" (the smallest change that
would fix it, or an empty string when it passes). "cannot_judge": a list such as {list(NOT_JUDGED)}.
Be strict about question 4 only when a claim is really missing from the facts table: wording that merely repeats a fact
is fine. Never talk about pay."""


def facts_md(facts):
    rows = [f"- {f.get('claim')}  (source: {f.get('source')})" for f in facts or [] if isinstance(f, dict)]
    return "# Facts table (the only claims the video may make)\n\n" + ("\n".join(rows) or "(no facts listed)") + "\n"


def script_json(brief):
    keep = ("bg", "audioFile", "durationInFrames", "captions", "voiceover")
    return [{"scene": i + 1, "voiceover": sc.get("voiceover", ""),
             "onScreen": {k: v for k, v in sc.items() if k not in keep}} for i, sc in enumerate(brief.get("scenes", []))]


def clean(obj):
    """The agent's answer as {answers: [{q, pass, evidence, fix}], cannotJudge: [str]}, or ValueError. Never trusted:
    exactly five answers, q 1..5 once each, pass a real boolean, texts shortened."""
    if not isinstance(obj, dict) or not isinstance(obj.get("answers"), list) or len(obj["answers"]) != 5:
        raise ValueError("the answer does not have five answers")
    out, seen = [], set()
    for a in obj["answers"]:
        if not isinstance(a, dict) or type(a.get("q")) is not int or a["q"] not in QUESTIONS or a["q"] in seen \
                or not isinstance(a.get("pass"), bool):
            raise ValueError("an answer is not in the expected shape")
        seen.add(a["q"])
        out.append({"q": a["q"], "pass": a["pass"],
                    "evidence": " ".join(str(a.get("evidence") or "").split())[:EVIDENCE_MAX],
                    "fix": " ".join(str(a.get("fix") or "").split())[:FIX_MAX]})
    judged = [re.sub(r"[^a-z ]", "", str(x).lower())[:40] for x in (obj.get("cannot_judge") or [])[:6] if str(x).strip()]
    return {"answers": sorted(out, key=lambda a: a["q"]), "cannotJudge": judged}


def held(result):
    """Only a FAIL on question 4 (a claim that is not in the facts table) holds a video."""
    return any(a["q"] == 4 and not a["pass"] for a in result.get("answers", []))


def summary(result):
    n = sum(1 for a in result["answers"] if a["pass"])
    return f"Independent check: {n} of 5 passed"


def fix_feedback(u):
    """Feedback text for a script revision made from the failed answers of an independent check, or "" when nothing failed."""
    bad = [a for a in (u or {}).get("answers") or [] if not a.get("pass")]
    if not bad:
        return ""
    lines = []
    for a in bad:
        lines.append(f"- Question {a['q']} ({QUESTIONS[a['q']]}): {a.get('evidence', '')}"
                     + (f" Suggested fix: {a['fix']}" if a.get("fix") else ""))
    return ("An independent checker looked at frames of the finished video and found these problems. Fix each one in the script "
            "(voice-over, pill, headline, subtext). Change only what is needed, keep the facts and the rules in RULES.md:\n" + "\n".join(lines))
