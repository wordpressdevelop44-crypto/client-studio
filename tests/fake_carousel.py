"""Stand-in for engine/scripts/make_carousel.py in tests: no Remotion. Writes 7 tiny PNGs, or exits 2 when a headline says RENDERFAIL."""
import json
import os
import sys
from pathlib import Path

from PIL import Image

slug = sys.argv[1]
work = Path(os.environ["CLIENT_STUDIO_HOME"])
content = json.loads((work / "data" / "posts" / f"{slug}.content.json").read_text(encoding="utf-8-sig"))
print(f"fake carousel render of {slug}")
if "RENDERFAIL" in json.dumps(content):
    print("PROBLEM: fake render failure")
    sys.exit(2)
(work / "out").mkdir(exist_ok=True)
for n in range(1, 8):
    Image.new("RGB", (108, 135), (22, 36, 47)).save(work / "out" / f"{slug}-slide-{n}.png")
print("DONE")
