"""Render smoke test: makes a real Short from sample content (voice -> render -> QC -> posting pack).

Needs Node.js with engine/node_modules installed, Pillow, edge-tts and an internet connection (for the voice).
Uses a throw-away work folder; real client data is never touched. Takes a few minutes.

    python tests/render_smoke.py [--keep DIR]     # --keep copies the MP4 + QC sheet to DIR
Exit code 0 = a playable video was made.
"""
import argparse, os, shutil, subprocess, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fixtures

STUDIO = Path(__file__).resolve().parent.parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", help="folder to copy the finished video and QC files into")
    a = ap.parse_args()
    work = Path(tempfile.mkdtemp(prefix="cs-render-"))
    try:
        fixtures.make_work(work)
        slug = fixtures.READY
        for f in (work / "out").glob(f"{slug}*"):      # remove the placeholder video and QC files
            f.unlink()
        env = {**os.environ, "CLIENT_STUDIO_HOME": str(work), "CLIENT_STUDIO_TEST": "1", "PYTHONIOENCODING": "utf-8"}
        r = subprocess.run([sys.executable, str(STUDIO / "engine" / "scripts" / "make_video.py"), slug],
                           env=env, cwd=str(STUDIO / "engine"), text=True, encoding="utf-8", errors="replace",
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        print(r.stdout)
        out = work / "out"
        video = out / f"{slug}.mp4"
        problems = []
        if r.returncode != 0:
            problems.append(f"make_video.py exit code {r.returncode}")
        if not any(line.startswith("DONE") for line in r.stdout.splitlines()):
            problems.append("pipeline did not finish")
        if not video.exists() or video.stat().st_size < 100_000:
            problems.append("no video (or too small)")
        for name in (f"{slug}-qc.jpg", f"{slug}-qc.md", f"{slug}-posting.md"):
            if not (out / name).exists():
                problems.append(f"missing {name}")
        if a.keep:
            keep = Path(a.keep)
            keep.mkdir(parents=True, exist_ok=True)
            for f in out.glob(f"{slug}*"):
                shutil.copy2(f, keep / f.name)
        if problems:
            print("RENDER SMOKE TEST FAILED:\n  " + "\n  ".join(problems))
            return 1
        print(f"RENDER SMOKE TEST OK: {video.name}, {round(video.stat().st_size / 1024)} KB")
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
