"""Try the Publish window safely: a separate dashboard with a sample Short, a pretend Meta, YouTube and Buffer, all on this computer.

    python tests/demo_publish.py           ->  http://127.0.0.1:3940/#/social
    python tests/demo_publish.py --login   ->  not connected yet: try Settings > Connections first
                                              (App ID 123456789, Configuration ID 987654321, App Secret: 16 times "ab";
                                              YouTube: CLIENT and SECRET in tests/fake_youtube.py;
                                              Buffer: KEY in tests/fake_buffer.py)

Nothing is posted and the real work folder is not changed (its newest finished video is only copied, to have something
to look at). Everything here is thrown away on Ctrl+C.
"""
import os, shutil, subprocess, sys, tempfile, threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fake_buffer
import fake_meta
import fake_youtube
import fixtures

PORT, META, TUBE, BUF = 3940, 3950, 3951, 3952

if __name__ == "__main__":
    real = Path(os.environ.get("CLIENT_STUDIO_HOME") or Path.home() / "ClientStudio") / "out"
    videos = sorted(real.glob("*.mp4"), key=lambda p: p.stat().st_mtime)
    if not videos:
        sys.exit("Make one Short first: the demo needs a finished video to show.")
    work = Path(tempfile.mkdtemp(prefix="cs-demo-"))
    try:
        fixtures.make_work(work)
        shutil.copy2(videos[-1], work / "out" / f"{fixtures.READY}.mp4")
        (work / "out" / f"{fixtures.READY}-posting.md").write_text(
            "# Posting pack\n\n## YouTube Shorts title\n```\nWhat to check before a sales job abroad #sales\n```\n\n## Instagram Reels caption\n```\nCheck these first. Link in bio.\n#sales #hoian\n```\n\n"
            "## Facebook Reels caption\n```\nCheck these first. Applying is free.\nhttps://dreamsalesjobs.com/recruitment-facts\n```\n\n"
            "## TikTok caption\n```\nCheck these first. Link in bio.\n```\n\n## LinkedIn post\n```\nThree checks before a sales job abroad.\nhttps://dreamsalesjobs.com/recruitment-facts\n```\n\n"
            "## X post 1\n```\nMoving abroad for sales?\n\nCheck these first.\n```\n\n## X post 2\n```\nTwo sales roles in Hoi An.\n\nWhat would you ask?\n```\n\n"
            "## X first reply (link)\n```\nAll facts with dates: https://dreamsalesjobs.com/recruitment-facts\n```\n",
            encoding="utf-8")
        for fake in (fake_meta.serve(META), fake_youtube.serve(TUBE), fake_buffer.serve(BUF)):
            threading.Thread(target=fake.serve_forever, daemon=True).start()
        env = {**os.environ, "CLIENT_STUDIO_HOME": str(work), "CLIENT_STUDIO_PORT": str(PORT), "CLIENT_STUDIO_TEST": "1",
               "CLIENT_STUDIO_META_URL": f"http://127.0.0.1:{META}", "CLIENT_STUDIO_YOUTUBE_URL": f"http://127.0.0.1:{TUBE}",
               "CLIENT_STUDIO_BUFFER_URL": f"http://127.0.0.1:{BUF}"}
        if "--login" in sys.argv:
            env["CLIENT_STUDIO_META_LOGIN"] = env["CLIENT_STUDIO_YOUTUBE_LOGIN"] = env["CLIENT_STUDIO_BUFFER_LOGIN"] = "1"
        env.pop("CLIENT_STUDIO_FAKE_RENDER", None)
        print(f"Publish demo: http://127.0.0.1:{PORT}/#/social   (Ctrl+C to stop)", flush=True)
        subprocess.run([sys.executable, str(fixtures.ROOT / "server.py")], env=env)
    except KeyboardInterrupt:
        pass
    finally:
        shutil.rmtree(work, ignore_errors=True)
