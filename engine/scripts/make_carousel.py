"""Render the slides of an Instagram carousel post to PNG files (1080x1350).

    python scripts/make_carousel.py <slug>

Reads WORK/data/posts/<slug>.content.json (blocks s1..s7: headline / key word / one short line, one per line),
writes WORK/out/<slug>-slide-1.png ... and prints "DONE". Exit code 1 = something is wrong with the text, 2 = render failed.
"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # engine code (Remotion project)
WORK = Path(os.environ["CLIENT_STUDIO_HOME"]).expanduser() if os.environ.get("CLIENT_STUDIO_HOME") else ROOT
OUT = WORK / "out"
SLIDE_KEYS = [f"s{n}" for n in range(1, 8)]


def slides_of(content):
    blocks = {b.get("key"): str(b.get("text") or "") for b in content.get("blocks", [])}
    slides = []
    for key in SLIDE_KEYS:
        lines = [x.strip() for x in blocks.get(key, "").splitlines() if x.strip()]
        if len(lines) < 3:
            raise ValueError(f"Slide {key[1:]} needs 3 lines: headline, key word, one short line.")
        slides.append({"headline": lines[0], "key": lines[1], "line": " ".join(lines[2:])})
    return slides


def settings():
    try:
        return json.loads((WORK / "data" / "_settings.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 1
    slug = sys.argv[1]
    try:
        content = json.loads((WORK / "data" / "posts" / f"{slug}.content.json").read_text(encoding="utf-8-sig"))
        slides = slides_of(content)
    except (OSError, ValueError) as e:
        print(f"PROBLEM: {e}")
        return 1
    st = settings()
    brand = ((st.get("client") or {}).get("brand") or "Dream Sales Jobs")[:60]
    exe = shutil.which("npx.cmd") or shutil.which("npx")
    if not exe:
        print("PROBLEM: npx not found (install Node.js)")
        return 2
    tmp = Path(tempfile.mkdtemp(prefix="cs-carousel-"))
    try:
        props = tmp / "props.json"
        props.write_text(json.dumps({"slides": slides, "brand": brand, "site": "dreamsalesjobs.com"}), encoding="utf-8")
        frames = tmp / "frames"
        print(f"Rendering {len(slides)} slides (about a minute)")
        r = subprocess.run([exe, "remotion", "render", "OrangeCarousel", str(frames), "--sequence", "--image-format=png",
                            f"--props={props}", f"--public-dir={WORK / 'public'}", "--log=error"], cwd=ROOT)
        files = sorted(frames.glob("element-*.png"), key=lambda p: int(p.stem.split("-")[1])) if frames.exists() else []
        if r.returncode != 0 or len(files) != len(slides):
            print("PROBLEM: Remotion could not render the slides (see output above)")
            return 2
        OUT.mkdir(parents=True, exist_ok=True)
        for old in OUT.glob(f"{slug}-slide-*.png"):
            old.unlink()
        for n, f in enumerate(files, 1):
            shutil.copyfile(f, OUT / f"{slug}-slide-{n}.png")
            print(f"   out/{slug}-slide-{n}.png")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
