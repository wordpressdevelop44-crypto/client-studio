"""First real publish, safely: a separate dashboard with one neutral test video and the REAL connections (Meta, YouTube).

    python tests/trial_meta.py        ->  http://127.0.0.1:3942/#/social

Connect the test accounts first (Settings > Connections in the normal dashboard). The saved, sealed connections are copied
for the time this runs and the copies are removed on stop. Whatever is connected there is offered here. Nothing is posted until a person confirms it in the Publish window.
Client Shorts, the plan and the "posted" list stay untouched: this uses its own folder, ~/ClientStudio-trial. The folder
is kept, because its publish record is what prevents posting the same video twice.
"""
import json, os, shutil, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fixtures

PORT, SLUG = 3942, "publishing-trial-video"
REAL = Path(os.environ.get("CLIENT_STUDIO_HOME") or Path.home() / "ClientStudio")
WORK = Path.home() / "ClientStudio-trial"


def brief():
    def title(voice, first, second, color="navy"):
        return {"type": "title", "pill": "Test video", "bg": {"color": color}, "voiceover": voice,
                "headline": [{"text": first, "cue": 1}, {"text": second, "accent": True, "size": 136, "cue": 3}]}
    b = fixtures.brief(SLUG, "approved")
    b.update(title="Publishing trial: test video", sourceLine="Test video. Please ignore.",
             sources=[{"name": "Test", "url": "https://dreamsalesjobs.com/", "checked": "2026-12-12"}],
             facts=[{"claim": "This is a test video", "source": "Test"}],
             scenes=[title("Is this only a test video?", "Only a", "test?"),
                     title("Yes. It checks if our dashboard can send a video.", "Sending", "a video"),
                     title("The picture should be sharp, with no black frames.", "Sharp", "picture", "cream"),
                     title("The voice should be clear, and match these words.", "Clear", "voice"),
                     title("The caption should say test, below the video.", "Right", "caption", "cream"),
                     title("That is all. You can ignore this one.", "Please", "ignore")],
             posting={**b["posting"], "youtubeTitle": "Test video, please ignore", "instagram": "Test video, please ignore. #test", "facebook": "Test video, please ignore."})
    return b


def make_video():
    fixtures.write(WORK / "briefs" / f"{SLUG}.json", brief())
    env = {**os.environ, "CLIENT_STUDIO_HOME": str(WORK), "CLIENT_STUDIO_TEST": "1", "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run([sys.executable, str(fixtures.ROOT / "engine" / "scripts" / "make_video.py"), SLUG], env=env,
                       cwd=str(fixtures.ROOT / "engine"))
    if r.returncode or not (WORK / "out" / f"{SLUG}.mp4").exists():
        sys.exit("The test video could not be made.")
    fixtures.write(WORK / "data" / f"{SLUG}.json", {"scriptApproved": True, "videoApproved": True, "history": []})


if __name__ == "__main__":
    if not (WORK / "data" / f"{SLUG}.json").exists():
        make_video()
    if "--video-only" in sys.argv:
        sys.exit(0)
    names = [n for n in ("_meta.json", "_youtube.json", "_buffer.json") if (REAL / "data" / n).exists()
             and json.loads((REAL / "data" / n).read_text(encoding="utf-8")).keys() & {"tokens", "key"}]
    if not names:
        sys.exit("Connect the test accounts first: Settings > Connections in the normal dashboard.")
    try:
        for n in names:
            shutil.copy2(REAL / "data" / n, WORK / "data" / n)
        env = {**os.environ, "CLIENT_STUDIO_HOME": str(WORK), "CLIENT_STUDIO_PORT": str(PORT)}
        for name in ("CLIENT_STUDIO_TEST", "CLIENT_STUDIO_META_URL", "CLIENT_STUDIO_YOUTUBE_URL", "CLIENT_STUDIO_BUFFER_URL", "CLIENT_STUDIO_FAKE_RENDER"):
            env.pop(name, None)
        print(f"REAL publishing trial: http://127.0.0.1:{PORT}/#/social   (Ctrl+C to stop)", flush=True)
        subprocess.run([sys.executable, str(fixtures.ROOT / "server.py")], env=env)
    except KeyboardInterrupt:
        pass
    finally:
        for n in names:
            (WORK / "data" / n).unlink(missing_ok=True)
