"""Publish a finished Short (all platforms) or a text post (X, LinkedIn) after a person confirmed it.
Design: docs/publish-meta.md, docs/publish-youtube.md and docs/publish-buffer.md. key = "short:<slug>" or "post:<slug>".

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

import buffer
import meta
import youtube

PLATFORMS = ("instagram", "facebook", "youtube", "tiktok", "x", "linkedin")
TEXT_PLATFORMS = ("x", "linkedin")        # posts without a video
NAMES = {"instagram": "Instagram", "facebook": "Facebook", "youtube": "YouTube", **buffer.NAMES}
ACTIVE = ("preparing", "uploading", "processing", "publishing")
CONFIRM_SECONDS = 15 * 60
TRIES = 3
UPLOAD_TRIES = 5          # nothing is visible yet, and Meta's upload server fails at random now and then
POLL_SECONDS, POLLS = 60, 30              # Meta: ask about once a minute
GONE = 3                  # a new video can be missing from YouTube's answers for a moment: believe it after 3 times
IG_CAPTION_LIMIT, IG_HASHTAGS, TIKTOK_LIMIT = 2200, 5, 2200
AI_LINE = "Video made with AI tools."          # LinkedIn has no AI label for other programs: the text says it
MAX_BYTES = 300 * 1024 * 1024


class Publisher:
    def __init__(self, data_dir, out_dir, engine, read_json, write_json, ready_item, rule_on, text_rules, post_rules, mark, log, port=3838, on_fail=None):
        self.file, self.dir = data_dir / "_publish.json", data_dir / "publish"
        self.out, self.engine = out_dir, engine
        self.read_json, self.write_json = read_json, write_json
        self.ready_item, self.rule_on, self.text_rules, self.post_rules = ready_item, rule_on, text_rules, post_rules
        self.mark, self.log, self.on_fail = mark, log, on_fail
        self.client = meta.Client(data_dir / "_meta.json", read_json, write_json, port)
        self.youtube = youtube.Client(data_dir / "_youtube.json", read_json, write_json, port)
        self.buffer = buffer.Client(data_dir / "_buffer.json", read_json, write_json, port)
        self.api = {"instagram": meta.Instagram(self.client), "facebook": meta.Facebook(self.client),
                    "youtube": youtube.YouTube(self.youtube), **{p: buffer.Channel(self.buffer, p) for p in buffer.SERVICES}}
        self.test = bool(self.client.fake or self.youtube.fake or self.buffer.fake)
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

    def rec(self, key, pf):
        return (self.records().get(key) or {}).get(pf) or {}

    def save(self, key, pf, event=None, **values):
        with self.lock:
            all_ = self.records()
            r = all_.setdefault(key, {}).setdefault(pf, {})
            r.update(values)
            if event:
                r.setdefault("events", []).append({"at": time.strftime("%Y-%m-%d %H:%M"), "text": event})
                r["events"] = r["events"][-60:]
            self.write_json(self.file, all_)
            return r

    def view(self, key, pf):
        """What the dashboard shows for one platform (no ids)."""
        try:
            r = self.rec(key, pf)
        except ValueError as e:
            return {"status": "failed", "error": str(e), "link": None, "account": None, "retry": False}
        if not r.get("status"):
            return None
        return {"status": r["status"], "error": r.get("error"), "link": r.get("link"), "account": r.get("accountName"),
                "retry": r["status"] in ("failed", "needs_reconnect") and self.has_copy(r)}

    def connections(self):
        """{platform: {"id", "name"}}, only the connected ones. Meta, YouTube and Buffer do not depend on each other."""
        return {**(self.client.connection() or {}), **(self.youtube.connection() or {}), **(self.buffer.connection() or {})}

    def status(self):
        return {"platforms": [p for p in PLATFORMS if p in self.connections()], "test": self.test}

    def busy(self):
        """Something is being published, so the connection must stay as it is."""
        return any(r.get("status") in ACTIVE for short in self.records().values() for r in short.values())

    def copy_of(self, r):
        return self.dir / str(r.get("file") or "-")

    def has_copy(self, r):
        return not r.get("file") or self.copy_of(r).exists()      # a text post has no video

    @staticmethod
    def platforms_of(key):
        return PLATFORMS if key.startswith("short:") else TEXT_PLATFORMS

    # ------------------------------------------------------------- prepare
    def blocked(self, key, pf, item, sha=None):
        """Why this platform cannot be published now, or None."""
        r = self.rec(key, pf)
        if item.get("hold"):
            return "On hold for review."
        if item["platforms"][pf]["posted"]:
            return "Already posted."
        if r.get("status") in ACTIVE:
            return "Is being published right now."
        if r.get("status") == "unknown":
            return "Not certain whether it was posted. Use “Check again” first."
        if r.get("status") == "published" and (sha is None or r.get("sourceSha") == sha):
            return "This was already published here."
        return None

    def caption_rules(self, pf, text, title="", reply="", video=True):
        if pf == "youtube":
            return self.youtube_rules(title, text)
        if pf in ("x", "linkedin"):
            problems, warnings = self.post_rules("x1" if pf == "x" else pf, f"{NAMES[pf]} post", text)
            if pf == "x" and (reply or self.rule_on("xlink")):
                bad, warn = self.post_rules("reply", "X first reply", reply)
                problems, warnings = problems + bad, warnings + warn
            if pf == "linkedin" and video and not re.search(r"\bAI\b", text):
                problems.append(f"LinkedIn post must say that the video is made with AI, for example “{AI_LINE}”")
            return problems, warnings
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
        if pf == "tiktok" and (size := len(text.encode("utf-16-le")) // 2) > TIKTOK_LIMIT:       # an emoji counts as 2
            problems.append(f"{label} is {size}/{TIKTOK_LIMIT} characters.")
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

    def prepare(self, key):
        item = self.ready_item(key)
        if item and item.get("hold"):
            raise ValueError("This is on hold for review. Release the hold first.")
        conn = self.connections()
        if not conn:
            raise ValueError("No account is connected yet. Open Settings > Connections.")
        if not item:
            raise ValueError("This is not ready to post.")
        pfs = [p for p in self.platforms_of(key) if p in item["platforms"] and p in conn]
        if not pfs:
            raise ValueError("There is no text for a connected platform.")
        if all(item["platforms"][p]["posted"] for p in pfs):
            raise ValueError(f"Already posted on {' and '.join(NAMES[p] for p in pfs)}.")
        with self.prepare_lock:
            self.cleanup()
            file, sha, problems = self.freeze(key)
            out = {}
            for p in pfs:
                blocks, title, more = item["platforms"][p]["texts"], "", {}
                texts = [t["text"] for t in blocks]
                if p == "youtube":                # the first text is the title, the rest the description
                    title, texts = " ".join(texts[0].split()), texts[1:]
                    more = {"title": title}
                elif p == "x":                    # several options for one post, and the first reply with the link
                    options = [{"label": t["label"], "text": t["text"].strip()} for t in blocks if "reply" not in t["label"].lower()]
                    more = {"options": options, "reply": "\n\n".join(t["text"] for t in blocks if "reply" in t["label"].lower()).strip()}
                    texts = [options[0]["text"]] if options else []
                elif p == "linkedin" and file and not re.search(r"\bAI\b", " ".join(texts)):
                    texts.append(AI_LINE)
                caption = "\n\n".join(texts).strip()
                bad, warn = self.caption_rules(p, caption, title, more.get("reply", ""), bool(file))
                out[p] = {"account": conn[p]["name"], "caption": caption, **more, "blocked": self.blocked(key, p, item, sha),
                          "problems": bad, "warnings": warn}
            if all(x["blocked"] for x in out.values()):
                raise ValueError(" ".join(f"{NAMES[p]}: {x['blocked']}" for p, x in out.items()))
            cid = secrets.token_urlsafe(24)
            with self.lock:
                self.confirms[cid] = {"key": key, "file": file.name if file else "", "sha": sha, "until": time.time() + CONFIRM_SECONDS,
                                      "ok": not problems, "accounts": {p: dict(conn[p]) for p in pfs}}
        return {"confirmId": cid, "title": item["title"], "video": bool(file), "platforms": out, "problems": problems}

    def slot_plan(self, key, pf, at):
        """What would be posted on one platform, and a fingerprint of it (video, text, account and time).
        Used when a person confirms a scheduled slot and again when its time comes: only if both are the same is it posted."""
        p = self.prepare(key)
        x = p["platforms"].get(pf)
        if x is None:
            raise ValueError(f"{NAMES.get(pf, pf)} is not connected.")
        c = self.confirms[p["confirmId"]]
        fp = hashlib.sha256(json.dumps([key, pf, at, c["sha"], c["accounts"][pf]["id"], x["caption"], x.get("title", ""), x.get("reply", "")],
                                       ensure_ascii=False).encode("utf-8")).hexdigest()
        return {"cid": p["confirmId"], "title": p["title"], "video": p["video"], "platform": pf, "at": at,
                "account": x["account"], "caption": x["caption"], "postTitle": x.get("title", ""), "reply": x.get("reply", ""),
                "blocked": x["blocked"], "problems": list(p["problems"]) + list(x["problems"]), "warnings": x["warnings"], "fp": fp}

    def freeze(self, key):
        """A private copy of the video in the format Meta asks for (no edit lists, 128 kbps sound; picture untouched).
        A text post has no video: nothing to copy."""
        kind, _, slug = key.partition(":")
        if kind != "short":
            return None, "text", []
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
            return self.dir / c["file"] if c and c["file"] and c["until"] > time.time() else None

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
    def start(self, cid, platforms, captions, title=None, reply=None, slot_at=None, slot_confirm=None):
        if not isinstance(platforms, list) or not isinstance(captions, dict) or not all(isinstance(p, str) for p in platforms):
            raise ValueError("Choose at least one platform.")
        with self.lock:
            c = self.confirms.get(cid)
            if not c or c["until"] < time.time():
                raise ValueError("This confirmation has expired. Close this window and click Publish again.")
            key, pfs = c["key"], [p for p in PLATFORMS if p in platforms]
            if not pfs or any(p not in c["accounts"] for p in platforms):
                raise ValueError("Choose at least one platform.")
            if not c["ok"]:
                raise ValueError("The video has problems and cannot be published.")
            conn = self.connections()
            if any(p not in conn or conn[p]["id"] != c["accounts"][p]["id"] for p in pfs):
                raise ValueError("The connected account has changed. Click Publish again.")
            item = self.ready_item(key)
            if not item or self.sha_now(key) != c["sha"]:
                raise ValueError("The video has changed. Click Publish again and look at the new one." if c["file"] else "This is not ready to post any more.")
            title, reply = " ".join(str(title or "").split()), str(reply or "").replace("\r\n", "\n").strip()
            texts, bad = {}, []
            for p in pfs:
                why = None if p in item["platforms"] else "Not available."
                why = why or self.blocked(key, p, item, c["sha"])
                if why:
                    bad.append(f"{NAMES[p]}: {why}")
                texts[p] = str(captions.get(p) or "").replace("\r\n", "\n").strip()
                bad += self.caption_rules(p, texts[p], title, reply, bool(c["file"]))[0]
            if bad:
                raise ValueError(" ".join(bad))
            del self.confirms[cid]                 # works once
            for p in pfs:
                old = self.rec(key, p)
                self.save(key, p, f"Confirmed for {c['accounts'][p]['name']}", status="preparing", error=None, link=None,
                          account=c["accounts"][p]["id"], accountName=c["accounts"][p]["name"], caption=texts[p],
                          title=title if p == "youtube" else "", reply=reply if p == "x" else "",
                          file=c["file"], sourceSha=c["sha"], postId=None, id=None, uploaded=False, sent=False, taken=False,
                          runId=secrets.token_hex(8), fromSlot=bool(slot_at), slotAt=slot_at or None,
                          slotConfirm=slot_confirm or None, recovered=False,
                          # an earlier publish call that was never clearly refused: looked at once more before a new one
                          earlier=old.get("id") if old.get("sent") and old.get("status") != "published" else old.get("earlier"))
        self.spawn(key, pfs, self.publish_one)
        return key

    def sha_now(self, key):
        kind, _, slug = key.partition(":")
        if kind != "short":
            return "text"
        h = hashlib.sha256()
        try:
            with (self.out / f"{slug}.mp4").open("rb") as f:
                for part in iter(lambda: f.read(1 << 20), b""):
                    h.update(part)
        except OSError:
            return None
        return h.hexdigest()

    def retry(self, key, pf):
        with self.lock:
            r = self.rec(key, pf)
            if r.get("status") not in ("failed", "needs_reconnect"):
                raise ValueError("There is nothing to try again here.")
            item = self.ready_item(key)
            if not item or pf not in item["platforms"] or self.sha_now(key) != r.get("sourceSha") or not self.has_copy(r):
                raise ValueError("The video has changed. Click Publish and look at the new one.")
            why = self.blocked(key, pf, item)
            if why:
                raise ValueError(why)
            self.save(key, pf, "Trying again", status="preparing", error=None, runId=secrets.token_hex(8),
                      fromSlot=False, slotAt=None, slotConfirm=None, recovered=False)
        self.spawn(key, [pf], self.publish_one)

    def check(self, key, pf):
        """Only asks the platform; never publishes."""
        with self.lock:
            if self.rec(key, pf).get("status") != "unknown":
                raise ValueError("There is nothing to check here.")
            self.save(key, pf, status="processing", error=None)
        self.spawn(key, [pf], self.look_one)

    def not_there(self, key, pf):
        """The person looked at the account: the post is not there."""
        with self.lock:
            if self.rec(key, pf).get("status") != "unknown":
                raise ValueError("There is nothing to answer here.")
            self.save(key, pf, "A person checked: the post is not there", status="failed", error="It was not posted.")

    def marked_by_hand(self, key, pf):
        """“Mark as posted” was clicked while it was not certain: that settles it."""
        with self.lock:
            if self.rec(key, pf).get("status") == "unknown":
                self.save(key, pf, "A person checked: the post is there", status="published", error=None)

    def boot(self):
        """After a restart: what was not sent has failed; what may have been sent is looked up."""
        try:
            self.cleanup()
            records = self.records()
        except ValueError as e:
            return print(e, flush=True)
        for key, rec in records.items():
            for pf, r in rec.items():
                if r.get("status") not in ACTIVE:
                    continue
                if r.get("sent"):
                    self.save(key, pf, f"Client Studio was restarted: asking {NAMES.get(pf, pf)}", status="processing", recovered=True)
                    self.spawn(key, [pf], self.look_one)
                else:
                    err = "Client Studio was closed before this was posted."
                    saved = self.save(key, pf, "Client Studio was closed before publishing", status="failed", error=err, recovered=True)
                    self._notify_fail(key, pf, saved, "failed", err, recovered=True)

    # -------------------------------------------------------------- worker
    def spawn(self, key, pfs, what):
        def run():
            for pf in pfs:
                with self.run_lock:
                    try:
                        what(key, pf)
                    except meta.MetaError as e:
                        self.failed(key, pf, e)
                    except Exception as e:  # noqa: BLE001
                        self.failed(key, pf, meta.MetaError("refused", f"Unexpected problem ({type(e).__name__})."))
            with self.prepare_lock:
                self.cleanup()
        threading.Thread(target=run, daemon=True).start()

    def _notify_fail(self, key, pf, rec, status, error, recovered=False):
        if not self.on_fail:
            return
        try:
            self.on_fail(key, pf, rec, status, error, recovered=recovered)
        except Exception:  # noqa: BLE001
            pass

    def failed(self, key, pf, e):
        r = self.rec(key, pf)
        status = "needs_reconnect" if e.kind == "reconnect" else "failed"
        if r.get("sent"):              # the publish call went out and nobody has said it is off
            status = "unknown"
        saved = self.save(key, pf, f"Stopped: {e}", status=status, error=str(e))
        self.log(key, f"{NAMES[pf]}: " + ("not certain whether it was posted" if status == "unknown" else f"not posted. {e}"))
        self._notify_fail(key, pf, saved, status, str(e), recovered=bool(saved.get("recovered")))

    def published(self, key, pf, post_id=None):
        r = self.rec(key, pf)
        post_id = post_id or r.get("postId")
        self.save(key, pf, "Published", status="published", error=None, postId=post_id, recovered=False)      # first of all: no second post
        try:
            self.mark(key, pf)
        except Exception as e:  # noqa: BLE001      the post is live: a problem in our own list must not look like a failure
            self.save(key, pf, f"Could not be marked as posted ({type(e).__name__})")
        try:
            link = self.api[pf].link(r["id"], post_id)
        except meta.MetaError:
            link = None
        if link and urlparse(str(link)).scheme == "https":
            with self.lock:                  # only if this is still the same post (a new video may have been confirmed)
                now = self.rec(key, pf)
                if now.get("status") == "published" and now.get("id") == r["id"]:
                    self.save(key, pf, link=str(link)[:500])

    def dead(self, key, pf):
        """The platform dropped this upload: nothing was posted and the next try starts fresh."""
        r, why = self.rec(key, pf), None
        if r.get("sent") and hasattr(self.api[pf], "why"):
            why, partly = self.api[pf].why(r["id"])
            if partly:                            # X: perhaps only the reply is missing. A person must look
                raise meta.MetaError("refused", why)
        self.save(key, pf, id=None, uploaded=False, sent=False, taken=False)
        raise meta.MetaError("refused", why or f"{NAMES[pf]} could not process the video.")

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

    def publish_one(self, key, pf):
        api, r = self.api[pf], self.rec(key, pf)
        conn = self.connections().get(pf)
        if not conn or conn["id"] != r["account"]:
            raise meta.MetaError("refused", "The connected account has changed. Click Publish again.")
        if r.get("earlier"):                       # from a confirmation before this one
            state = api.state(r["earlier"])
            if state == "published":
                self.save(key, pf, "The earlier try was posted after all", id=r["earlier"], sent=True)
                return self.published(key, pf)
            if state == "working":                 # it may still go live by itself
                raise meta.MetaError("temporary", f"{NAMES[pf]} is still busy with the earlier try. Try again later.")
            self.save(key, pf, earlier=None)
        if r.get("id"):                            # trying again: the same id first
            state = api.state(r["id"])
            if state == "published":
                return self.published(key, pf)
            if state == "dead" or not r.get("uploaded"):
                r = self.save(key, pf, id=None, uploaded=False, sent=False, taken=False)
        if not r.get("id"):
            r = self.send_video(key, pf, r)
        if api.waits_before_publish:
            self.save(key, pf, status="processing")
            state = self.poll(pf, r["id"], ("ready",))
            if state == "published":
                return self.published(key, pf)
            if state == "dead":
                self.dead(key, pf)
            if state is None:
                raise meta.MetaError("temporary", f"{NAMES[pf]} is still processing the video. Try again in a while.")
        item = self.ready_item(key)
        if item and (item["platforms"].get(pf) or {}).get("posted"):
            raise meta.MetaError("refused", "Stopped: it was marked as posted by hand meanwhile.")
        was_sent = r.get("sent")
        self.save(key, pf, "Publishing", status="publishing", sent=True)     # saved before the call
        try:
            post_id = api.publish(r["account"], r["id"], r["caption"])
        except meta.MetaError as e:
            if e.lost or was_sent:
                self.save(key, pf, f"No clear answer to the publish call: {e}")
                return self.look_one(key, pf)
            self.save(key, pf, sent=False)        # clearly refused: nothing was posted
            raise
        self.save(key, pf, postId=post_id, taken=True)
        if api.live_at_once:
            return self.published(key, pf, post_id)
        self.look_one(key, pf)

    def send_video(self, key, pf, r):
        """New id + upload. Nothing is visible yet, so this part may simply be repeated."""
        for n in range(UPLOAD_TRIES):
            try:
                self.save(key, pf, "Uploading", status="uploading")
                rid = self.api[pf].create(r["account"], r["caption"], r.get("title") or r.get("reply") or "")
                self.save(key, pf, id=rid)
                rid = self.api[pf].upload(rid, self.copy_of(r) if r.get("file") else None) or rid     # YouTube and Buffer give the id only now
                return self.save(key, pf, "Upload finished", id=rid, uploaded=True)
            except meta.MetaError as e:
                self.save(key, pf, f"Upload try {n + 1}: {e}", id=None)
                if e.kind != "temporary" or n == UPLOAD_TRIES - 1:
                    raise
                time.sleep(20 * (n + 1) * self.pace)

    def look_one(self, key, pf):
        """The publish call was sent: find out what happened. Never publishes."""
        r = self.save(key, pf, status="processing")
        if self.api[pf].waits_before_publish:
            calm = 0
            for _ in range(POLLS):
                state = self.poll(pf, r["id"], ("ready",))
                calm = calm + 1 if state == "ready" else 0
                if state != "ready" or calm == TRIES:      # "ready" three times in a row: it was not published
                    break
            if state == "ready":
                err = f"{NAMES[pf]} did not publish it. You can try again."
                saved = self.save(key, pf, f"{NAMES[pf]}: not published", status="failed", error=err)
                self.log(key, f"{NAMES[pf]}: not posted")
                self._notify_fail(key, pf, saved, "failed", err, recovered=bool(saved.get("recovered")))
                return
        else:
            state = self.poll(pf, r["id"], ())
        if state == "published":
            return self.published(key, pf)
        if state == "dead":
            self.dead(key, pf)
        raise meta.MetaError("temporary", f"{NAMES[pf]} gives no clear answer yet." if not r.get("taken") else
                             f"{NAMES[pf]} accepted the post but has not shown it yet.")
