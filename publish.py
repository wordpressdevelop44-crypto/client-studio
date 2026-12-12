"""Publish a finished Short to Instagram, Facebook and YouTube after a person confirmed it.
Design: docs/publish-meta.md and docs/publish-youtube.md.

    prepare()  checks + a frozen upload copy + a one-time confirm id (the person looks at exactly this)
    start()    publishes what was confirmed, in the background, one platform after the other
    retry() / check()   after a failure / when it is not certain whether it was published

No double posts: every step is saved BEFORE the call. Once the publish call was sent ("sent"), the same id of that
platform is always used again, never a new one, unless the platform says that id is dead. A restart only looks; it never publishes.
"""
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import threading
import time
from urllib.parse import urlparse

import meta
import youtube

PLATFORMS = ("instagram", "facebook", "youtube")
NAMES = {"instagram": "Instagram", "facebook": "Facebook", "youtube": "YouTube"}
ACTIVE = ("preparing", "uploading", "processing", "publishing")
CONFIRM_SECONDS = 15 * 60
TRIES = 3
UPLOAD_TRIES = 5          # nothing is visible yet, and Meta's upload server fails at random now and then
POLL_SECONDS, POLLS = 60, 30              # Meta: ask about once a minute
GONE = 3                  # a new video can be missing from YouTube's answers for a moment: believe it after 3 times
IG_CAPTION_LIMIT, IG_HASHTAGS = 2200, 5
MAX_BYTES = 300 * 1024 * 1024


class Publisher:
    def __init__(self, data_dir, out_dir, engine, read_json, write_json, ready_item, rule_on, text_rules, mark, log, port=3838):
        self.file, self.dir = data_dir / "_publish.json", data_dir / "publish"
        self.out, self.engine = out_dir, engine
        self.read_json, self.write_json = read_json, write_json
        self.ready_item, self.rule_on, self.text_rules = ready_item, rule_on, text_rules
        self.mark, self.log = mark, log
        self.client = meta.Client(data_dir / "_meta.json", read_json, write_json, port)
        self.youtube = youtube.Client(data_dir / "_youtube.json", read_json, write_json, port)
        self.api = {"instagram": meta.Instagram(self.client), "facebook": meta.Facebook(self.client),
                    "youtube": youtube.YouTube(self.youtube)}
        self.test = bool(self.client.fake or self.youtube.fake)
        self.pace = 0.002 if self.test and os.environ.get("CLIENT_STUDIO_FAKE_RENDER") else 1     # tests do not wait
        self.lock = threading.RLock()             # records and confirmations
        self.prepare_lock = threading.Lock()      # one upload copy at a time
        self.run_lock = threading.Lock()          # one platform at a time
        self.confirms = {}

    # ------------------------------------------------------------- records
    def records(self):
        d = self.read_json(self.file, None)
        if not isinstance(d, dict):
            if self.file.exists():           # damaged: never treat it as "nothing was published yet"
                raise ValueError("The list of published posts (data/_publish.json) cannot be read. Publishing is paused.")
            return {}
        return d

    def rec(self, slug, pf):
        return (self.records().get(f"short:{slug}") or {}).get(pf) or {}

    def save(self, slug, pf, event=None, **values):
        with self.lock:
            all_ = self.records()
            r = all_.setdefault(f"short:{slug}", {}).setdefault(pf, {})
            r.update(values)
            if event:
                r.setdefault("events", []).append({"at": time.strftime("%Y-%m-%d %H:%M"), "text": event})
                r["events"] = r["events"][-60:]
            self.write_json(self.file, all_)
            return r

    def view(self, slug, pf):
        """What the dashboard shows for one platform (no ids)."""
        try:
            r = self.rec(slug, pf)
        except ValueError as e:
            return {"status": "failed", "error": str(e), "link": None, "account": None, "retry": False}
        if not r.get("status"):
            return None
        return {"status": r["status"], "error": r.get("error"), "link": r.get("link"), "account": r.get("accountName"),
                "retry": r["status"] in ("failed", "needs_reconnect") and self.copy_of(r).exists()}

    def connections(self):
        """{platform: {"id", "name"}}, only the connected ones. Meta and YouTube do not depend on each other."""
        return {**(self.client.connection() or {}), **(self.youtube.connection() or {})}

    def status(self):
        return {"platforms": [p for p in PLATFORMS if p in self.connections()], "test": self.test}

    def busy(self):
        """Something is being published, so the connection must stay as it is."""
        return any(r.get("status") in ACTIVE for short in self.records().values() for r in short.values())

    def copy_of(self, r):
        return self.dir / str(r.get("file") or "-")

    # ------------------------------------------------------------- prepare
    def blocked(self, slug, pf, item, sha=None):
        """Why this platform cannot be published now, or None."""
        r = self.rec(slug, pf)
        if item["platforms"][pf]["posted"]:
            return "Already posted."
        if r.get("status") in ACTIVE:
            return "Is being published right now."
        if r.get("status") == "unknown":
            return "Not certain whether it was posted. Use “Check again” first."
        if r.get("status") == "published" and (sha is None or r.get("sourceSha") == sha):
            return "This video was already published here."
        return None

    def caption_rules(self, pf, text, title=""):
        if pf == "youtube":
            return self.youtube_rules(title, text)
        label = f"{NAMES[pf]} caption"
        if not text.strip():
            return [f"{label} is empty."], []
        problems, warnings = self.text_rules(label, text)
        if pf == "instagram":
            tags = len(re.findall(r"#\w+", text))
            if tags > IG_HASHTAGS and self.rule_on("hashtags"):
                problems.append(f"{label} has {tags} hashtags. The maximum is {IG_HASHTAGS}.")
            if len(text) > IG_CAPTION_LIMIT:
                problems.append(f"{label} is {len(text)}/{IG_CAPTION_LIMIT} characters.")
        return problems, warnings

    def youtube_rules(self, title, text):
        problems, warnings = self.text_rules("YouTube title", title)
        bad, warn = self.text_rules("YouTube description", text)
        problems, warnings = problems + bad, warnings + warn
        if not title.strip():
            problems.append("YouTube title is empty.")
        for label, value, limit in (("YouTube title", title, youtube.TITLE_LIMIT), ("YouTube description", text, youtube.DESCRIPTION_LIMIT)):
            size = len(value) if value is title else len(value.encode("utf-8"))      # older YouTube pages count the description in bytes
            if size > limit:
                problems.append(f"{label} is {size}/{limit} characters.")
            if re.search(r"[<>]", value):
                problems.append(f"{label} has a < or >. YouTube does not allow these.")
        return problems, warnings

    def prepare(self, slug):
        conn = self.connections()
        if not conn:
            raise ValueError("No account is connected yet. Open Settings > Connections.")
        item = self.ready_item(slug)
        if not item:
            raise ValueError("This Short is not ready to post.")
        pfs = [p for p in PLATFORMS if p in item["platforms"] and p in conn]
        if not pfs:
            raise ValueError("This Short has no text for a connected platform.")
        if all(item["platforms"][p]["posted"] for p in pfs):
            raise ValueError(f"Already posted on {' and '.join(NAMES[p] for p in pfs)}.")
        with self.prepare_lock:
            self.cleanup()
            file, sha, problems = self.freeze(slug)
            out = {}
            for p in pfs:
                texts, title = [t["text"] for t in item["platforms"][p]["texts"]], ""
                if p == "youtube":                # the first text is the title, the rest the description
                    title, texts = " ".join(texts[0].split()), texts[1:]
                caption = "\n\n".join(texts).strip()
                bad, warn = self.caption_rules(p, caption, title)
                out[p] = {"account": conn[p]["name"], "caption": caption, **({"title": title} if p == "youtube" else {}), "blocked": self.blocked(slug, p, item, sha),
                          "problems": bad, "warnings": warn}
            if all(x["blocked"] for x in out.values()):
                raise ValueError(" ".join(f"{NAMES[p]}: {x['blocked']}" for p, x in out.items()))
            cid = secrets.token_urlsafe(24)
            with self.lock:
                self.confirms[cid] = {"slug": slug, "file": file.name, "sha": sha, "until": time.time() + CONFIRM_SECONDS,
                                      "ok": not problems, "accounts": {p: dict(conn[p]) for p in pfs}}
        return {"confirmId": cid, "title": item["title"], "platforms": out, "problems": problems}

    def freeze(self, slug):
        """A private copy of the video in the format Meta asks for (no edit lists, 128 kbps sound; picture untouched)."""
        self.dir.mkdir(parents=True, exist_ok=True)
        raw = self.dir / f"{slug}.raw.mp4"
        try:
            shutil.copy2(self.out / f"{slug}.mp4", raw)
            h = hashlib.sha256()
            with raw.open("rb") as f:
                for part in iter(lambda: f.read(1 << 20), b""):
                    h.update(part)
            sha = h.hexdigest()
            file = self.dir / f"{slug}-{sha[:12]}.mp4"
            if os.environ.get("CLIENT_STUDIO_FAKE_RENDER"):           # tests only: no ffmpeg
                shutil.copy2(raw, file)
                return file, sha, []
            if not file.exists():
                tmp = self.dir / f"{slug}.part.mp4"
                self.tool("ffmpeg", "-y", "-v", "error", "-i", str(raw), "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
                          "-ar", "48000", "-use_editlist", "0", "-movflags", "+faststart", str(tmp))
                os.replace(tmp, file)
            return file, sha, self.video_problems(file)
        except OSError as e:
            raise ValueError(f"The video could not be prepared ({e.strerror or e}).") from None
        finally:
            try:
                raw.unlink(missing_ok=True)
            except OSError:                  # still being scanned: cleanup() takes it next time
                pass

    def tool(self, name, *args):
        try:
            r = subprocess.run(["npx.cmd" if os.name == "nt" else "npx", "remotion", name, *args], cwd=str(self.engine),
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            raise ValueError("Preparing the video took too long.") from None
        if r.returncode:
            raise ValueError("The video could not be prepared. Open Settings > Setup & help to check the video engine.")
        return r.stdout

    def video_problems(self, file):
        out = self.tool("ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,codec_name,width,height",
                        "-of", "json", str(file))
        try:
            info = json.loads(out[out.index("{"):])
            seconds = float(info["format"]["duration"])
            video = next(s for s in info["streams"] if s["codec_type"] == "video")
            w, h = int(video["width"]), int(video["height"])
        except (ValueError, KeyError, StopIteration):
            return ["The video file could not be read."]
        bad = []
        if abs(w / h - 9 / 16) > 0.01:
            bad.append(f"The video is {w}×{h}. It must be 9:16.")
        if video.get("codec_name") != "h264":
            bad.append("The video is not H.264.")
        if not 3 <= seconds <= 90:
            bad.append(f"The video is {seconds:.0f} seconds. It must be 3 to 90 seconds.")
        if not any(s["codec_type"] == "audio" for s in info["streams"]):
            bad.append("The video has no sound.")
        if file.stat().st_size > MAX_BYTES:
            bad.append("The video is larger than 300 MB.")
        return bad

    def preview(self, cid):
        with self.lock:
            c = self.confirms.get(cid)
            return self.dir / c["file"] if c and c["until"] > time.time() else None

    def cleanup(self):
        """Remove upload copies nobody needs any more."""
        with self.lock:
            self.confirms = {k: c for k, c in self.confirms.items() if c["until"] > time.time()}
            keep = {c["file"] for c in self.confirms.values()}
            for rec in self.records().values():
                keep |= {r.get("file") for r in rec.values() if r.get("status") != "published"}
            for p in self.dir.glob("*.mp4") if self.dir.is_dir() else ():
                if p.name not in keep:
                    try:
                        p.unlink()
                    except OSError:          # still open in the preview player: next time
                        pass

    # --------------------------------------------------------------- start
    def start(self, cid, platforms, captions, title=None):
        if not isinstance(platforms, list) or not isinstance(captions, dict) or not all(isinstance(p, str) for p in platforms):
            raise ValueError("Choose at least one platform.")
        with self.lock:
            c = self.confirms.get(cid)
            if not c or c["until"] < time.time():
                raise ValueError("This confirmation has expired. Close this window and click Publish again.")
            slug, pfs = c["slug"], [p for p in PLATFORMS if p in platforms]
            if not pfs or any(p not in c["accounts"] for p in platforms):
                raise ValueError("Choose at least one platform.")
            if not c["ok"]:
                raise ValueError("The video has problems and cannot be published.")
            conn = self.connections()
            if any(p not in conn or conn[p]["id"] != c["accounts"][p]["id"] for p in pfs):
                raise ValueError("The connected account has changed. Click Publish again.")
            item = self.ready_item(slug)
            if not item or self.sha_now(slug) != c["sha"]:
                raise ValueError("The video has changed. Click Publish again and look at the new one.")
            title = " ".join(str(title or "").split())
            texts, bad = {}, []
            for p in pfs:
                why = None if p in item["platforms"] else "Not available."
                why = why or self.blocked(slug, p, item, c["sha"])
                if why:
                    bad.append(f"{NAMES[p]}: {why}")
                texts[p] = str(captions.get(p) or "").replace("\r\n", "\n").strip()
                bad += self.caption_rules(p, texts[p], title)[0]
            if bad:
                raise ValueError(" ".join(bad))
            del self.confirms[cid]                 # works once
            for p in pfs:
                old = self.rec(slug, p)
                self.save(slug, p, f"Confirmed for {c['accounts'][p]['name']}", status="preparing", error=None, link=None,
                          account=c["accounts"][p]["id"], accountName=c["accounts"][p]["name"], caption=texts[p],
                          title=title if p == "youtube" else "",
                          file=c["file"], sourceSha=c["sha"], postId=None, id=None, uploaded=False, sent=False, taken=False,
                          # an earlier publish call that was never clearly refused: looked at once more before a new one
                          earlier=old.get("id") if old.get("sent") and old.get("status") != "published" else old.get("earlier"))
        self.spawn(slug, pfs, self.publish_one)
        return slug

    def sha_now(self, slug):
        h = hashlib.sha256()
        try:
            with (self.out / f"{slug}.mp4").open("rb") as f:
                for part in iter(lambda: f.read(1 << 20), b""):
                    h.update(part)
        except OSError:
            return None
        return h.hexdigest()

    def retry(self, slug, pf):
        with self.lock:
            r = self.rec(slug, pf)
            if r.get("status") not in ("failed", "needs_reconnect"):
                raise ValueError("There is nothing to try again here.")
            item = self.ready_item(slug)
            if not item or pf not in item["platforms"] or self.sha_now(slug) != r.get("sourceSha") or not self.copy_of(r).exists():
                raise ValueError("The video has changed. Click Publish and look at the new one.")
            why = self.blocked(slug, pf, item)
            if why:
                raise ValueError(why)
            self.save(slug, pf, "Trying again", status="preparing", error=None)
        self.spawn(slug, [pf], self.publish_one)

    def check(self, slug, pf):
        """Only asks the platform; never publishes."""
        with self.lock:
            if self.rec(slug, pf).get("status") != "unknown":
                raise ValueError("There is nothing to check here.")
            self.save(slug, pf, status="processing", error=None)
        self.spawn(slug, [pf], self.look_one)

    def not_there(self, slug, pf):
        """The person looked at the account: the post is not there."""
        with self.lock:
            if self.rec(slug, pf).get("status") != "unknown":
                raise ValueError("There is nothing to answer here.")
            self.save(slug, pf, "A person checked: the post is not there", status="failed", error="It was not posted.")

    def marked_by_hand(self, slug, pf):
        """“Mark as posted” was clicked while it was not certain: that settles it."""
        with self.lock:
            if self.rec(slug, pf).get("status") == "unknown":
                self.save(slug, pf, "A person checked: the post is there", status="published", error=None)

    def boot(self):
        """After a restart: what was not sent has failed; what may have been sent is looked up."""
        try:
            self.cleanup()
            records = self.records()
        except ValueError as e:
            return print(e, flush=True)
        for key, rec in records.items():
            slug = key.partition(":")[2]
            for pf, r in rec.items():
                if r.get("status") not in ACTIVE:
                    continue
                if r.get("sent"):
                    self.save(slug, pf, f"Client Studio was restarted: asking {NAMES.get(pf, pf)}", status="processing")
                    self.spawn(slug, [pf], self.look_one)
                else:
                    self.save(slug, pf, "Client Studio was closed before publishing", status="failed",
                              error="Client Studio was closed before this was posted.")

    # -------------------------------------------------------------- worker
    def spawn(self, slug, pfs, what):
        def run():
            for pf in pfs:
                with self.run_lock:
                    try:
                        what(slug, pf)
                    except meta.MetaError as e:
                        self.failed(slug, pf, e)
                    except Exception as e:  # noqa: BLE001
                        self.failed(slug, pf, meta.MetaError("refused", f"Unexpected problem ({type(e).__name__})."))
            with self.prepare_lock:
                self.cleanup()
        threading.Thread(target=run, daemon=True).start()

    def failed(self, slug, pf, e):
        r = self.rec(slug, pf)
        status = "needs_reconnect" if e.kind == "reconnect" else "failed"
        if r.get("sent"):              # the publish call went out and nobody has said it is off
            status = "unknown"
        self.save(slug, pf, f"Stopped: {e}", status=status, error=str(e))
        self.log(slug, f"{NAMES[pf]}: " + ("not certain whether it was posted" if status == "unknown" else f"not posted. {e}"))

    def published(self, slug, pf, post_id=None):
        r = self.rec(slug, pf)
        post_id = post_id or r.get("postId")
        self.save(slug, pf, "Published", status="published", error=None, postId=post_id)      # first of all: no second post
        try:
            self.mark(slug, pf)
        except Exception as e:  # noqa: BLE001      the post is live: a problem in our own list must not look like a failure
            self.save(slug, pf, f"Could not be marked as posted ({type(e).__name__})")
        try:
            link = self.api[pf].link(r["id"], post_id)
        except meta.MetaError:
            link = None
        if link and urlparse(str(link)).scheme == "https":
            with self.lock:                  # only if this is still the same post (a new video may have been confirmed)
                now = self.rec(slug, pf)
                if now.get("status") == "published" and now.get("id") == r["id"]:
                    self.save(slug, pf, link=str(link)[:500])

    def dead(self, slug, pf):
        """The platform dropped this upload: nothing was posted and the next try starts fresh."""
        self.save(slug, pf, id=None, uploaded=False, sent=False, taken=False)
        raise meta.MetaError("refused", f"{NAMES[pf]} could not process the video.")

    def wait(self, n):
        time.sleep((15 if n == 0 else POLL_SECONDS) * self.pace)

    def poll(self, pf, rid, until):
        """Ask until the state is one of `until` (or dead / published). None = still working after all polls."""
        gone = 0
        for n in range(POLLS):
            self.wait(n)
            try:
                state = self.api[pf].state(rid)
            except meta.MetaError as e:
                if e.kind != "temporary":
                    raise
                continue
            gone = gone + 1 if state == "gone" else 0
            if gone == GONE:
                return "dead"
            if state in until or state in ("published", "dead"):
                return state
        return None

    def publish_one(self, slug, pf):
        api, r = self.api[pf], self.rec(slug, pf)
        conn = self.connections().get(pf)
        if not conn or conn["id"] != r["account"]:
            raise meta.MetaError("refused", "The connected account has changed. Click Publish again.")
        if r.get("earlier"):                       # from a confirmation before this one
            state = api.state(r["earlier"])
            if state == "published":
                self.save(slug, pf, "The earlier try was posted after all", id=r["earlier"], sent=True)
                return self.published(slug, pf)
            if state == "working":                 # it may still go live by itself
                raise meta.MetaError("temporary", f"{NAMES[pf]} is still busy with the earlier try. Try again later.")
            self.save(slug, pf, earlier=None)
        if r.get("id"):                            # trying again: the same id first
            state = api.state(r["id"])
            if state == "published":
                return self.published(slug, pf)
            if state == "dead" or not r.get("uploaded"):
                r = self.save(slug, pf, id=None, uploaded=False, sent=False, taken=False)
        if not r.get("id"):
            r = self.send_video(slug, pf, r)
        if api.waits_before_publish:
            self.save(slug, pf, status="processing")
            state = self.poll(pf, r["id"], ("ready",))
            if state == "published":
                return self.published(slug, pf)
            if state == "dead":
                self.dead(slug, pf)
            if state is None:
                raise meta.MetaError("temporary", f"{NAMES[pf]} is still processing the video. Try again in a while.")
        item = self.ready_item(slug)
        if item and (item["platforms"].get(pf) or {}).get("posted"):
            raise meta.MetaError("refused", "Stopped: it was marked as posted by hand meanwhile.")
        was_sent = r.get("sent")
        self.save(slug, pf, "Publishing", status="publishing", sent=True)     # saved before the call
        try:
            post_id = api.publish(r["account"], r["id"], r["caption"])
        except meta.MetaError as e:
            if e.lost or was_sent:
                self.save(slug, pf, f"No clear answer to the publish call: {e}")
                return self.look_one(slug, pf)
            self.save(slug, pf, sent=False)        # clearly refused: nothing was posted
            raise
        self.save(slug, pf, postId=post_id, taken=True)
        if api.waits_before_publish:
            return self.published(slug, pf, post_id)
        self.look_one(slug, pf)

    def send_video(self, slug, pf, r):
        """New id + upload. Nothing is visible yet, so this part may simply be repeated."""
        for n in range(UPLOAD_TRIES):
            try:
                self.save(slug, pf, "Uploading", status="uploading")
                rid = self.api[pf].create(r["account"], r["caption"], r.get("title") or "")
                self.save(slug, pf, id=rid)
                rid = self.api[pf].upload(rid, self.copy_of(r)) or rid          # YouTube gives the id only now
                return self.save(slug, pf, "Upload finished", id=rid, uploaded=True)
            except meta.MetaError as e:
                self.save(slug, pf, f"Upload try {n + 1}: {e}", id=None)
                if e.kind != "temporary" or n == UPLOAD_TRIES - 1:
                    raise
                time.sleep(20 * (n + 1) * self.pace)

    def look_one(self, slug, pf):
        """The publish call was sent: find out what happened. Never publishes."""
        r = self.save(slug, pf, status="processing")
        if self.api[pf].waits_before_publish:
            calm = 0
            for _ in range(POLLS):
                state = self.poll(pf, r["id"], ("ready",))
                calm = calm + 1 if state == "ready" else 0
                if state != "ready" or calm == TRIES:      # "ready" three times in a row: it was not published
                    break
            if state == "ready":
                self.save(slug, pf, f"{NAMES[pf]}: not published", status="failed",
                          error=f"{NAMES[pf]} did not publish it. You can try again.")
                return self.log(slug, f"{NAMES[pf]}: not posted")
        else:
            state = self.poll(pf, r["id"], ())
        if state == "published":
            return self.published(slug, pf)
        if state == "dead":
            self.dead(slug, pf)
        raise meta.MetaError("temporary", f"{NAMES[pf]} gives no clear answer yet." if not r.get("taken") else
                             f"{NAMES[pf]} accepted the video but has not shown it yet.")
