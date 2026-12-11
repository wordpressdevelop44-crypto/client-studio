"""Stand-in for engine/scripts/make_video.py in tests: no voice, no Remotion.
Writes a tiny out/<slug>.mp4 and exits 0, or exits 2 (like a QC failure) when the brief title contains "QCFAIL"."""
import json
import os
import sys
from pathlib import Path

slug = sys.argv[1]
work = Path(os.environ["CLIENT_STUDIO_HOME"])
brief = json.loads((work / "briefs" / f"{slug}.json").read_text(encoding="utf-8-sig"))
print(f"fake render of {slug}")
(work / "out").mkdir(exist_ok=True)
(work / "out" / f"{slug}.mp4").write_bytes(b"fake video")
if "QCFAIL" in brief.get("title", ""):
    print("DONE WITH QC FAILURES")
    sys.exit(2)
print("DONE")
