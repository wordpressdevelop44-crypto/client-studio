"""Copy client content from the old layout into the Client Studio work folder.

Old layout: dashboard data in <studio>/data, client briefs/photos/audio/videos inside a video engine folder.
New layout: everything in the work folder (~/ClientStudio, or CLIENT_STUDIO_HOME).

Copies only (never moves or deletes) and never overwrites a file that already exists in the work folder.
Only the engine's client Shorts are copied: slugs that have a brief in <engine>/briefs (not _template),
so other projects in the same engine folder (images/audio at the top level) are left alone.

    python tools/migrate_data.py --engine "C:/old/engine"            # show what would be copied
    python tools/migrate_data.py --engine "C:/old/engine" --apply    # copy it
"""
import argparse, os, re, shutil
from pathlib import Path

STUDIO = Path(__file__).resolve().parent.parent
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def plan(engine, work):
    pairs = []

    def add_tree(src, dst):
        if src.is_dir():
            for f in src.rglob("*"):
                if f.is_file():
                    pairs.append((f, dst / f.relative_to(src)))

    add_tree(STUDIO / "data", work / "data")
    if engine:
        slugs = sorted(p.stem for p in (engine / "briefs").glob("*.json") if SLUG_RE.match(p.stem))
        for slug in slugs:
            for f in (engine / "briefs" / f"{slug}.json", engine / "briefs" / ".resolved" / f"{slug}.json"):
                if f.exists():
                    pairs.append((f, work / f.relative_to(engine)))
            add_tree(engine / "public" / "images" / slug, work / "public" / "images" / slug)
            add_tree(engine / "public" / "audio" / slug, work / "public" / "audio" / slug)
            for f in (engine / "out").glob(f"{slug}*"):
                if f.is_file() and (f.name.startswith(slug + ".") or f.name.startswith(slug + "-")):
                    pairs.append((f, work / "out" / f.name))
    return pairs


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--engine", help="old video engine folder that holds client briefs/photos/videos")
    ap.add_argument("--work", default=os.environ.get("CLIENT_STUDIO_HOME") or str(Path.home() / "ClientStudio"))
    ap.add_argument("--apply", action="store_true", help="copy (without it: only list)")
    a = ap.parse_args()
    engine = Path(a.engine).expanduser().resolve() if a.engine else None
    work = Path(a.work).expanduser().resolve()
    if engine and not (engine / "briefs").is_dir():
        raise SystemExit(f"No briefs folder in {engine}")
    copied = skipped = 0
    for src, dst in plan(engine, work):
        if dst.exists():
            skipped += 1
            continue
        print(("copy  " if a.apply else "would copy  ") + f"{src}  ->  {dst}")
        if a.apply:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
        copied += 1
    print(f"\n{'Copied' if a.apply else 'Would copy'} {copied} file(s); {skipped} already in {work} (left as is).")


if __name__ == "__main__":
    main()
