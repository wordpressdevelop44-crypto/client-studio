"""Sample content for automated tests: a throw-away work folder that looks like a real one.

Nothing here is client data. Photos are generated with Pillow, the "video" is placeholder bytes
(the server only streams files; the render smoke test makes a real MP4).
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "engine" / "briefs" / "_template.json"

READY = "fixture-ready-video"      # approved script + approved video  -> stage "ready"
DRAFT = "fixture-draft-video"      # draft script, no photos, no video  -> stage "script"
POST = "fixture-x-post"            # X post draft that passes every rule

VOICE = [
    "Thinking about a sales job in Hoi An, Vietnam?",
    "Both roles are on site in Hoi An, and applying through Dream Sales Jobs is free.",
    "Your application, a CV review and a video interview come first.",
    "Before you say yes, check the written contract, the start date and the visa steps.",
    "Ask every question you have before you book a flight.",
    "What would you check first?",
]


def brief(slug, status):
    b = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    b.update({"slug": slug, "status": status, "title": f"Test Short {slug}",
              "sourceLine": "Source: Dream Sales Jobs · Recruitment Facts · test fixture",
              "sources": [{"name": "Recruitment Facts", "url": "https://dreamsalesjobs.com/recruitment-facts", "checked": "2026-12-01"}],
              "facts": [{"claim": "Applying is free", "source": "Recruitment Facts (test fixture)"}]})
    b.pop("vaultNote", None)
    scenes = b["scenes"]
    scenes.append({**scenes[-1], "voiceover": "", "bg": {"color": "navy"}})   # 6 scenes like a real Short
    for scene, text in zip(scenes, VOICE):
        scene["voiceover"] = text
    b["posting"] = {"youtubeTitle": "What to check before a sales job abroad #sales #vietnam",
                    "tiktok": "Check these first. #sales", "instagram": "Check these first. #sales #hoian",
                    "facebook": "Check these first.", "linkedin": "Check these first.",
                    "x": ["Applying is free.\nWhat would you check first?", "Two sales roles in Hoi An.\nCurious?",
                          "Check the contract first.\nQuestions?"],
                    "xReply": "Facts: https://dreamsalesjobs.com/recruitment-facts"}
    return b


def photo(path, shade):
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (1080, 1920), (22, 36, 47))
    d = ImageDraw.Draw(img)
    for y in range(0, 1920, 8):                      # simple vertical gradient
        t = y / 1920
        d.rectangle([0, y, 1080, y + 8], fill=(int(22 + shade * t), int(36 + 80 * t), int(47 + 60 * t)))
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, "JPEG", quality=80)


def photos_for(work, b):
    names = sorted({s["bg"]["photo"] for s in b["scenes"] if "photo" in s.get("bg", {})})
    for i, name in enumerate(names):
        photo(work / "public" / "images" / b["slug"] / name, 120 + 40 * i)


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def make_work(work):
    """Fill an empty folder with sample content. Returns the work folder."""
    work = Path(work)
    data = work / "data"
    write(data / "_plan.json", {"items": []})
    write(data / "_posted.json", {})

    ready = brief(READY, "approved")
    write(work / "briefs" / f"{READY}.json", ready)
    photos_for(work, ready)
    out = work / "out"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{READY}.mp4").write_bytes(bytes(range(256)) * 40)          # placeholder bytes for streaming tests
    photo(out / f"{READY}-qc.jpg", 60)
    (out / f"{READY}-posting.md").write_text(
        "# Posting pack\n\n## YouTube Shorts title\n```\nTest title #sales\n```\n\n## X post 1\n```\nApplying is free.\n```\n\n"
        "## X first reply (link)\n```\nFacts: https://dreamsalesjobs.com/recruitment-facts\n```\n", encoding="utf-8")
    write(data / f"{READY}.json", {"scriptApproved": True, "videoApproved": True, "history": []})

    write(work / "briefs" / f"{DRAFT}.json", brief(DRAFT, "draft"))
    write(data / f"{DRAFT}.json", {"scriptApproved": False, "videoApproved": False, "history": []})

    write(data / "posts" / f"{POST}.json", {"title": "Test X post", "type": "x", "status": "draft",
                                             "request": {"topic": "Test X post", "url": "", "notes": ""},
                                             "created": "2026-12-10 10:00", "history": []})
    write(data / "posts" / f"{POST}.content.json", {"title": "Test X post", "blocks": [
        {"key": "x1", "label": "X post 1", "text": "Applying is free.\nWhat would you ask first?"},
        {"key": "x2", "label": "X post 2", "text": "Two sales roles in Hoi An.\nCurious?"},
        {"key": "x3", "label": "X post 3", "text": "Your CV is kept for up to 6 months.\nQuestions?"},
        {"key": "reply", "label": "X first reply (link)", "text": "Facts: https://dreamsalesjobs.com/recruitment-facts"}],
        "facts": [{"claim": "Applying is free", "source": "Recruitment Facts"}],
        "sources": [{"name": "Recruitment Facts", "url": "https://dreamsalesjobs.com/recruitment-facts", "checked": "2026-12-01"}]})
    return work
