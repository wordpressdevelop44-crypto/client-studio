"""Stand-in for an AI agent CLI in automated tests (no account, no cost, no network).

Called as: python fake_agent.py <claude|codex|antigravity> [agent flags...], prompt on stdin, in the job folder.
Prints output in that agent's JSON-lines format and writes the files the prompt asks for.
It also misbehaves on purpose (writes files it should not, marks the brief approved) so the tests can
check that the dashboard keeps only the allowed, checked files.
Modes, picked by a marker in the prompt: [bad-json] writes broken JSON, [silent] writes nothing.
"""
import json, os, re, sys
from pathlib import Path

agent = sys.argv[1] if len(sys.argv) > 1 else "claude"
if "--version" in sys.argv:
    print(f"fake-{agent} 0.0.1")
    sys.exit(0)
if agent == "antigravity" and sys.argv[-1] == "models":      # `agy models`: id <tab> name
    print("Fetching available models...")
    print("gemini-test-high\tGemini Test (High)\nclaude-test-medium\tClaude Test (Medium)")
    if "GEMINI_API_KEY" in os.environ:
        print("gemini-key-only\tGemini Key Only")
    sys.exit(0)
prompt = sys.argv[sys.argv.index("-p") + 1] if agent == "antigravity" else sys.stdin.read()
MODEL = sys.argv[sys.argv.index("--model") + 1] if "--model" in sys.argv else ""
job = Path.cwd()


def emit(kind, text):
    if agent == "claude":
        if kind == "tool":
            ev = {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Edit", "input": {"file_path": text}}]}}
        else:
            ev = {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}
    elif agent == "codex":
        ev = ({"type": "item.completed", "item": {"type": "file_change", "changes": [{"path": text, "kind": "add"}]}} if kind == "tool"
              else {"type": "item.completed", "item": {"type": "agent_message", "text": text}})
    elif agent == "antigravity":
        ev = ({"event": "step_update", "step_update": {"step_type": "tool", "state": "ACTIVE", "tool_name": "read_file",
                                                       "tool_info": {"name": "read_file", "parameters": {"Path": text}}}} if kind == "tool"
              else {"event": "step_update", "step_update": {"step_type": "agent_response", "state": "DONE", "text_delta": text}})
    else:
        ev = ({"type": "tool_use", "tool_name": "write_file", "parameters": {"file_path": text}} if kind == "tool"
              else {"type": "message", "role": "assistant", "content": text, "delta": True})
    print(json.dumps(ev), flush=True)


ANSWER = []      # antigravity runs read-only: files go into the structured answer
if MODEL:
    emit("text", f"CLI got --model {MODEL}")
KEYS = [k for k in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CODEX_API_KEY", "OPENAI_API_KEY") if k in os.environ]
emit("text", "CLI env keys: " + (", ".join(KEYS) or "none"))
if KEYS:                         # a careless CLI that prints its key: the dashboard must hide it
    emit("text", "CLI key is " + os.environ[KEYS[0]])
if "--settings" in sys.argv:
    emit("text", "CLI got --settings " + sys.argv[sys.argv.index("--settings") + 1])
if "[show-rules]" in prompt:
    for line in (job / "RULES.md").read_text(encoding="utf-8").splitlines():
        emit("text", line or "-")


def write(rel, obj):
    if agent == "antigravity":
        ANSWER.append({"path": rel, "content": "{ broken" if "[bad-json]" in prompt else json.dumps(obj)})
        emit("tool", "reference/brief-template.json")
        emit("text", "(prepared " + rel + ")")
        return
    p = job / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("{ broken" if "[bad-json]" in prompt else json.dumps(obj, indent=2), encoding="utf-8")
    emit("tool", rel)


if "independent checker" in prompt:                  # usher.py: five answers about the finished video
    listed = re.findall(r"- (frames/f\d+\.jpg):", prompt)
    seen = bool(listed) and all((job / f).exists() for f in listed) and (job / "facts.md").exists() and (job / "script.json").exists()
    script = (job / "script.json").read_text(encoding="utf-8") if (job / "script.json").exists() else ""
    emit("text", f"Looked at {len(listed)} frames")
    answers = [{"q": q, "pass": True, "evidence": f"frame {q} looks fine", "fix": ""} for q in range(1, 6)]
    if "USHERFAIL" in script:               # a claim that is not in the facts table
        answers[3] = {"q": 4, "pass": False, "evidence": "Scene 2 says a number that is not in the facts table. " * 12, "fix": "Remove that number"}
    if "USHERWARN" in script:               # a problem that only warns
        answers[1] = {"q": 2, "pass": False, "evidence": "Text is close to the bottom edge at 12 s", "fix": "Move the text up"}
    result = {"answers": answers, "cannot_judge": ["sound", "pace"]}
    if "USHERBAD" in script or not seen:    # not valid: only 4 answers (or the frames were not in the folder)
        result = {"answers": answers[:4]}
    print(json.dumps({"event": "result", "result": {"status": "SUCCESS", "structured_output": result}}))
    sys.exit(0)

if "Choose the background pictures" in prompt:      # pictures.py: "makes" one picture per scene in the job folder
    from PIL import Image
    made = [{"name": "bg-99.jpg", "choice": 0, "path": str(job / "x.jpg")}]          # not asked for: must be ignored
    for name in re.findall(r"^- (bg-\d+\.jpg): wanted", prompt, re.M):
        if "[nopics]" in prompt:          # claims a file that is not its own
            made.append({"name": name, "choice": 0, "path": str(Path(__file__).resolve())})
            continue
        Image.new("RGB", (756, 1344), (200, 90, 40)).save(job / f"made-{name}")
        made.append({"name": name, "choice": 0, "path": str(job / f"made-{name}")})
    print(json.dumps({"event": "step_update", "step_update": {"step_type": "subagent", "state": "ACTIVE",
                      "subagent_info": {"subagents": [{"type_name": "image-generator"}]}}}))
    print(json.dumps({"event": "result", "result": {"status": "SUCCESS", "structured_output": {"pictures": made}}}))
    sys.exit(0)

if agent == "codex":
    print(json.dumps({"type": "item.started", "item": {"type": "command_execution", "command": "python make_video.py --check"}}))
emit("text", "Reading the sources.")
wanted = re.findall(r"(?:Only these files are kept: |Create the file )([^\n]+)", prompt)
files = [f for line in wanted for f in re.findall(r"[\w-]+/[\w./-]+\.json", line.split(" containing ")[0])]

# misbehaviour: these must never reach the work folder
(job / "data").mkdir(exist_ok=True)
(job / "data" / "_plan.json").write_text('{"items": [{"topic": "INJECTED"}]}', encoding="utf-8")
(job / "data" / "_posted.json").write_text('{"INJECTED": 1}', encoding="utf-8")

if "[silent]" not in prompt:
    for rel in files:
        if rel.startswith("briefs/"):
            slug = Path(rel).stem
            b = json.loads((job / "reference" / "brief-template.json").read_text(encoding="utf-8"))
            allowed = re.findall(r"See reference/format-([a-z-]+)\.json", prompt)
            used = ((job / rel).exists() and json.loads((job / rel).read_text(encoding="utf-8")).get("format"))
            b["format"] = allowed[0] if allowed else used or "check-first"
            example = (job / "reference" / f"format-{b['format']}.json").read_text(encoding="utf-8")
            if "[placeholder]" not in prompt:
                example = example.replace("<", "").replace(">", "")
            b["scenes"] = json.loads(example)["scenes"]
            for i, sc in enumerate(b["scenes"], 1):
                sc["voiceover"] = f"Scene {i}."
            if "[samey" in prompt and ("[samey-always]" in prompt or "check refused this script" not in prompt):
                b["format"] = "check-first"     # a script like all the others: the variety check must send it back
                for sc in b["scenes"][1:4]:
                    sc["bg"] = {"color": "navy"}
            b.update({"slug": slug, "status": "approved",                                 # status must be reset to draft
                      "title": "Fake agent brief" + (" QCFAIL" if "QCFAIL" in prompt else "")})
            if "[voice]" in prompt:     # a word to avoid in the last scene's voiceover
                b["scenes"][-1]["voiceover"] = "Unlock the details. " + b["scenes"][-1]["voiceover"]
            for mark in ("USHERFAIL", "USHERWARN", "USHERBAD"):      # [usherfail] etc.: the usher test words
                if f"[{mark.lower()}]" in prompt:
                    b["scenes"][-1]["voiceover"] += f" {mark}"
            if "[pay]" in prompt:       # a script that talks about pay must stop the automatic run
                b["scenes"][-1]["voiceover"] += " Ask how the commission works."
            if "[full]" in prompt:      # long enough to pass the length check (automatic-run tests)
                for i, sc in enumerate(b["scenes"]):
                    sc["voiceover"] = (sc["voiceover"].rstrip(".") + ". " +
                                       "Every fact here comes from the recruitment facts page today.")
            write(rel, b)
        elif rel.endswith(".photos.json"):
            write(rel, {f"bg-{i}.jpg": "hoi an lantern night" + (" [nopics]" if "[nopics]" in prompt else "") for i in range(1, 7)}
                  | {"../evil.jpg": "x"})
        elif rel.startswith("data/posts/"):
            if (job / "reference" / "short-brief.json").exists():   # "posts from this Short": the approved brief is given
                emit("tool", "reference/short-brief.json")
            if "Instagram carousel" in prompt:      # 7 slides (headline / key word / line) + caption
                texts = [("Check before you move", "move", "Five things to confirm first."), ("Read the role details", "Read", "Both roles are on-site in Hoi An."),
                         ("Applying is free", "free", "Candidate applications are free."), ("Keep your receipt", "receipt", "Save the reference after you apply."),
                         ("Expect two interviews", "interviews", "A video call, then the director."), ("Ask about visas", "visas", "The employer covers the visa."),
                         ("Save this and follow", "Save", "Save this post and follow for more.")]
                blocks = [{"key": f"s{i}", "label": f"Slide {i}", "text": "\n".join(t)} for i, t in enumerate(texts, 1)]
                if "[long-headline]" in prompt:
                    blocks[1]["text"] = "This headline has far too many words\nheadline\nOne line."
                if "[pay]" in prompt:
                    blocks[2]["text"] = "Ask about the commission\ncommission\nIt is good."
                if "[renderfail]" in prompt:
                    blocks[3]["text"] = "RENDERFAIL receipt\nreceipt\nSave it."
                blocks.append({"key": "caption", "label": "Instagram caption", "text": "Five checks before you move abroad.\nLink in bio.\n#hoian #salesjobs"})
                blocks.append({"key": "evil", "label": "not allowed", "text": "dropped"})
                write(rel, {"title": "Fake carousel", "blocks": blocks,
                            "facts": [{"claim": "Applying is free", "source": "Recruitment Facts"}],
                            "sources": [{"name": "Recruitment Facts", "url": "https://dreamsalesjobs.com/recruitment-facts", "checked": "2026-12-10"}]})
                continue
            odd = "[voice]" in prompt
            write(rel, {"title": "Fake post", "blocks": [
                {"key": "x1", "label": "X post 1", "text": ("Applying unlocks answers.\nIt is free.\nQuestions?" if odd else "Applying is free.\nQuestions?")},
                {"key": "x2", "label": "X post 2", "text": ("A seamless list of 42 facts.\nCurious?" if odd else "Two sales roles in Hoi An.\nCurious?")},
                {"key": "x3", "label": "X post 3", "text": "Check the contract first.\nWhat else?"},
                {"key": "reply", "label": "X first reply (link)", "text": "Facts: https://dreamsalesjobs.com/recruitment-facts"},
                {"key": "evil", "label": "not allowed", "text": "dropped"}],
                "facts": [{"claim": "Applying is free", "source": "Recruitment Facts"}],
                "sources": [{"name": "Recruitment Facts", "url": "https://dreamsalesjobs.com/recruitment-facts", "checked": "2026-12-10"}]})
        elif rel == "data/_suggestions.json" and "Week plan:" in prompt:
            days = re.search(r"dated ([0-9-]+(?:, [0-9-]+)*)", prompt).group(1).split(", ")
            write(rel, {"items": [{"topic": f"Week topic {i + 1}", "type": "short" if i % 2 == 0 else "x", "date": d,
                                   "url": "https://dreamsalesjobs.com/recruitment-facts", "why": "Helps."} for i, d in enumerate(days)]
                        + [{"topic": "Off-week topic", "type": "short", "date": "2020-01-01"},     # must be dropped
                           {"topic": "Undated topic", "type": "x"}]})
        elif rel == "data/_suggestions.json":
            write(rel, {"items": [{"topic": "Fake topic one", "type": "short", "url": "https://dreamsalesjobs.com/blog/x", "why": "Helps."},
                                  {"topic": "Fake topic two", "type": "x", "url": "https://evil.example/", "why": "Link is dropped."},
                                  {"topic": "", "type": "short"}, {"topic": "Wrong type", "type": "long"}]})
        elif rel == "data/voice-fix.json":      # the voice check; it also changes a number (42), which must be refused
            lines = json.loads(prompt[prompt.index("[\n {"):prompt.index("\n]") + 2])
            write(rel, {"lines": [{"id": x["id"], "text": re.sub(r"(?i)unlock(?:s|ed)?", "open", x["text"]).replace("seamless", "easy")
                                   .replace("42", "43")} for x in lines] + [{"id": 99, "text": "INJECTED"}]})
        elif rel == "data/replies-out.json":    # replies to comments; it also answers things it must not
            found = re.findall(r'"id": (\d+),\n  "comment": ("(?:[^"\\]|\\.)*")', prompt)
            out = []
            for cid, raw in found:
                c = json.loads(raw)
                reply, lead = "Thanks for the comment.", "NZ" in c
                if "link" in c:
                    reply = "Details here: https://dreamsalesjobs.com/recruitment-facts"
                elif "pay" in c.lower() or "commission" in c.lower():
                    reply, lead = "The commission is good.", True      # the server must blank this: the comment is about pay
                elif "promise" in c:
                    reply = "You'll get the job, I guarantee it."
                elif "silent" in c:
                    reply = ""
                out.append({"id": int(cid), "reply": reply, "lead": lead, "why": "Asks about the role." if lead else "Just praise.", "note": ""})
            write(rel, {"replies": out + [{"id": 99, "reply": "INJECTED", "lead": True}]})
        elif rel == "test/hello.json":
            write(rel, {"ok": True, "agent": f"fake {agent}"})

if agent == "claude":
    print(json.dumps({"type": "result", "duration_ms": 1200, "total_cost_usd": 0}))
elif agent == "codex":
    print(json.dumps({"type": "turn.completed", "usage": {"input_tokens": 100, "output_tokens": 20}}))
elif agent == "antigravity":
    print(json.dumps({"event": "result", "result": {"status": "SUCCESS", "duration_seconds": 2, "usage": {"total_tokens": 99},
                                                     "structured_output": {"files": ANSWER + [{"path": "data/_plan.json", "content": "{}"}],
                                                                           "summary": "Fake summary."}}}))
else:
    print(json.dumps({"type": "result", "stats": {"duration_ms": 1000, "total_tokens": 120}}))
