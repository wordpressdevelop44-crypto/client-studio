"""Try the Publish window safely: a separate dashboard with a sample Short and a pretend Meta, all on this computer.

    python tests/demo_publish.py           ->  http://127.0.0.1:3940/#/social
    python tests/demo_publish.py --login   ->  not connected yet: try Settings > Connections first
                                              (App ID 123456789, Configuration ID 987654321, App Secret: 16 times "ab")

Nothing is posted and the real work folder is not changed (its newest finished video is only copied, to have something
to look at). Everything here is thrown away on Ctrl+C.
"""
import os, shutil, subprocess, sys, tempfile, threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fake_meta
import fixtures

PORT, META = 3940, 3950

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
            "# Posting pack\n\n## Instagram Reels caption\n```\nCheck these first. Link in bio.\n#sales #hoian\n```\n\n"
            "## Facebook Reels caption\n```\nCheck these first. Applying is free.\nhttps://dreamsalesjobs.com/recruitment-facts\n```\n",
            encoding="utf-8")
        threading.Thread(target=fake_meta.serve(META).serve_forever, daemon=True).start()
        env = {**os.environ, "CLIENT_STUDIO_HOME": str(work), "CLIENT_STUDIO_PORT": str(PORT), "CLIENT_STUDIO_TEST": "1",
               "CLIENT_STUDIO_META_URL": f"http://127.0.0.1:{META}"}
        if "--login" in sys.argv:
            env["CLIENT_STUDIO_META_LOGIN"] = "1"
        env.pop("CLIENT_STUDIO_FAKE_RENDER", None)
        print(f"Publish demo: http://127.0.0.1:{PORT}/#/social   (Ctrl+C to stop)", flush=True)
        subprocess.run([sys.executable, str(fixtures.ROOT / "server.py")], env=env)
    except KeyboardInterrupt:
        pass
    finally:
        shutil.rmtree(work, ignore_errors=True)
