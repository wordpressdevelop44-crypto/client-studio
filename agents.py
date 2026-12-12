"""AI agent adapters for Client Studio: Google Antigravity CLI (default), Claude Code and OpenAI Codex CLI.
(Gemini CLI was removed 2026-12-11: Gemini models come with Antigravity.)

Security does not depend on the agent's own permission system. Every agent run happens in a fresh,
throw-away job folder (outside the work folder) that holds only:
  - the instructions (RULES.md, plus CLAUDE.md / AGENTS.md / GEMINI.md),
  - reference files (brief template + format),
  - source pages the server downloaded (sources/*.txt),
  - copies of the files the task may change.
When the agent stops, the server reads back only the files the task names, checks them, and writes them into
the work folder itself. Anything else the agent writes is thrown away with the job folder.
The agent's own sandbox/permissions are a second layer on top of that.
"""
import html.parser, ipaddress, json, os, re, shutil, socket, subprocess, sys, tempfile, time, urllib.parse, urllib.request
from pathlib import Path

WINDOWS = os.name == "nt"
TESTING = os.environ.get("CLIENT_STUDIO_TEST") == "1"

AGENTS = {
    "claude": {"name": "Claude", "maker": "Anthropic", "exe": "claude", "install": "https://claude.com/claude-code"},
    "codex": {"name": "Codex", "maker": "OpenAI", "exe": "codex", "install": "https://developers.openai.com/codex/cli"},
    "antigravity": {"name": "Antigravity", "maker": "Google", "exe": "agy", "install": "https://antigravity.google/docs/install/"},
}
PROMPT_AS_ARGUMENT = {"antigravity"}     # these take the task as the -p value instead of on stdin
# These run read-only and hand their files back in a structured answer; the server writes them into the job folder.
# (Antigravity: in "accept-edits" mode it can write outside its working folder, and one refused command throws away
# every file it wrote, so it runs in "plan" (read-only) mode instead.)
STRUCTURED = {"antigravity"}
STRUCTURED_SCHEMA = {"type": "object", "required": ["files", "summary"], "properties": {
    "files": {"type": "array", "items": {"type": "object", "required": ["path", "content"], "properties": {
        "path": {"type": "string"}, "content": {"type": "string"}}}},
    "summary": {"type": "string"}}}
STRUCTURED_NOTE = """

IMPORTANT for this run: you are in read-only mode. Do not create or edit files and do not run commands.
Instead, put every file you were asked to write into your structured answer: "files" is a list of
{"path": "<the path exactly as named above, e.g. briefs/<slug>.json>", "content": "<the complete file content as text>"},
and "summary" is your short summary. The dashboard checks the files and saves them."""
# Two ways to use an agent: "local" = the account signed in on this computer, "key" = an API key saved in Settings
# (server.py keeps it encrypted). The key reaches only that agent's own process, as an environment variable.
KEY_ENV = {"antigravity": "GEMINI_API_KEY", "claude": "ANTHROPIC_API_KEY", "codex": "CODEX_API_KEY"}
ALL_KEY_ENV = {*KEY_ENV.values(), "GOOGLE_API_KEY", "ANTHROPIC_AUTH_TOKEN", "OPENAI_API_KEY"}
KEY_RE = re.compile(r"[A-Za-z0-9_.\-]{20,400}")
DEFAULT_AGENT = "antigravity"     # user decision 2026-12-11: the dashboard uses Antigravity; Claude is for development only


# ------------------------------------------------------------- finding ----
def find_exe(agent_id):
    """Full path of the agent's command, or None. Tests can swap in a fake agent (a Python script)."""
    fake = os.environ.get("CLIENT_STUDIO_FAKE_AGENT")
    if TESTING and fake:
        return fake
    exe = AGENTS[agent_id]["exe"]
    found = shutil.which(exe)
    if found:
        return found
    home = Path.home()
    extra = [home / ".local" / "bin", Path("/opt/homebrew/bin"), Path("/usr/local/bin"), home / ".npm-global" / "bin"]
    if WINDOWS:
        extra.append(Path(os.environ.get("APPDATA", home)) / "npm")
        extra.append(Path(os.environ.get("LOCALAPPDATA", home)) / "agy" / "bin")
    for d in extra:
        for name in ([exe + ".exe", exe + ".cmd"] if WINDOWS else [exe]):
            if (d / name).exists():
                return str(d / name)
    return None


def base_cmd(agent_id):
    exe = find_exe(agent_id)
    if exe is None:
        return None
    if exe.endswith(".py"):                      # fake agent in tests
        return [sys.executable, exe, agent_id]
    return [exe]


def check_key(agent_id, key):
    """The cleaned key, or ValueError. Only its shape is checked; "Test" in Settings shows whether it works."""
    key = str(key or "").strip()
    if not KEY_RE.fullmatch(key):
        raise ValueError("That does not look like an API key. Copy the whole key, without spaces.")
    if key.startswith("sk-ant-") != (agent_id == "claude") or (agent_id == "antigravity" and key.startswith("sk-")):
        raise ValueError(f"That key belongs to another service, not to {AGENTS[agent_id]['name']}.")
    return key


def agent_env(agent_id, env, key=None):
    """Environment for one agent run. Keys that happen to be set on this computer are taken out, so "Local agent"
    really uses the signed-in account and no agent sees another one's key."""
    out = {k: v for k, v in env.items() if k.upper() not in ALL_KEY_ENV}
    if key:
        out[KEY_ENV[agent_id]] = key
    return out


def key_args(agent_id, key):
    # Antigravity uses a key only with this setting; --settings is for this run only, the person's own file stays as it is
    return ["--settings", '{"modelProvider":"gemini"}'] if key and agent_id == "antigravity" else []


_DETECT = {}
_MODELS = {}
MODEL_CHOICE = {"antigravity", "claude"}      # agents whose model can be picked in Settings
# Claude Code has no "list models" command; these are the aliases its --help names (always the latest of each family).
CLAUDE_MODELS = [{"id": "opus", "name": "Opus (latest)"}, {"id": "sonnet", "name": "Sonnet (latest)"},
                 {"id": "haiku", "name": "Haiku (latest)"}, {"id": "fable", "name": "Fable (latest)"}]
MODEL_RE = re.compile(r"[a-z0-9][a-z0-9.\-]{0,79}")


def list_models(agent_id, fresh=False, key=None):
    """[{id, name}] the agent can use: Antigravity asks the signed-in account (`agy models`, cached 10 min);
    Claude Code has fixed aliases; others: [] (they use their own default)."""
    if agent_id not in MODEL_CHOICE:
        return []
    if agent_id == "claude":
        return list(CLAUDE_MODELS)
    slot = (agent_id, bool(key))
    hit = _MODELS.get(slot)
    if hit and not fresh and time.time() - hit[0] < 600:
        return hit[1]
    cmd = base_cmd(agent_id)
    out = []
    if cmd:
        try:
            r = subprocess.run(cmd + key_args(agent_id, key) + ["models"], env=agent_env(agent_id, os.environ, key),
                               capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            for line in r.stdout.splitlines():
                mid, _, name = line.strip().partition("\t")
                # Antigravity's own models only (Gemini); the Claude/GPT models it also offers are left out on purpose:
                # Claude models are chosen with the Claude agent (user decision 2026-12-11).
                if MODEL_RE.fullmatch(mid) and mid.startswith("gemini"):
                    out.append({"id": mid, "name": (name.strip() or mid)[:80]})
        except (OSError, subprocess.TimeoutExpired):
            out = []
    if out:
        _MODELS[slot] = (time.time(), out)
    return out



def detect(agent_id, fresh=False):
    """{id, name, installed, path, version}; cached for 60 s (running --version takes a moment)."""
    hit = _DETECT.get(agent_id)
    if hit and not fresh and time.time() - hit[0] < 60:
        return hit[1]
    a = AGENTS[agent_id]
    cmd = base_cmd(agent_id)
    info = {"id": agent_id, "name": a["name"], "maker": a["maker"], "install": a["install"],
            "installed": bool(cmd), "path": find_exe(agent_id), "version": None}
    if cmd:
        try:
            r = subprocess.run(cmd + ["--version"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            line = (r.stdout or r.stderr).strip().splitlines()
            info["version"] = line[0][:80] if line else None
        except (OSError, subprocess.TimeoutExpired):
            info["installed"] = False
    _DETECT[agent_id] = (time.time(), info)
    return info


# -------------------------------------------------------------- source pages ----
class _Text(html.parser.HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "template", "iframe"}
    BLOCK = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section", "article", "header",
             "footer", "ul", "ol", "table", "blockquote", "time"}

    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base, self.out, self.links, self.skip = base, [], [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag in self.BLOCK:
            self.out.append("\n")
        if tag in ("h1", "h2", "h3"):
            self.out.append("## ")
        if tag == "li":
            self.out.append("- ")
        if tag == "a":
            href = dict(attrs).get("href")
            if href and not href.startswith(("#", "mailto:", "tel:", "javascript:")):
                self.links.append(urllib.parse.urljoin(self.base, href).split("#")[0])

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)

    def text(self):
        t = re.sub(r"[ \t\r\f\v]+", " ", "".join(self.out))
        return re.sub(r"\n\s*\n+", "\n\n", "\n".join(l.strip() for l in t.split("\n"))).strip()


def public_url(url):
    """Only http(s) pages on public hosts (never this computer or the local network)."""
    u = urllib.parse.urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname or u.hostname == "localhost":
        return False
    try:
        for info in socket.getaddrinfo(u.hostname, None):
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                return False
    except (OSError, ValueError):
        return False
    return True


class _PublicRedirects(urllib.request.HTTPRedirectHandler):
    """Any website can be a source, so a redirect may not lead to this computer or the home network either."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not public_url(newurl):
            raise ValueError("the page leads to an address that is not a public web page")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_page(url, timeout=25):
    """(text, links) of a web page, as plain text."""
    if not public_url(url):
        raise ValueError("not a public web page")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (ClientStudio; local dashboard)",
                                               "Accept": "text/html,application/xhtml+xml,text/plain"})
    with urllib.request.build_opener(_PublicRedirects).open(req, timeout=timeout) as r:
        raw = r.read(3_000_000)
        charset = r.headers.get_content_charset() or "utf-8"
        kind = r.headers.get_content_type()
        final = r.geturl()
    body = raw.decode(charset, "replace")
    if kind == "text/plain":
        return body[:120_000], []
    p = _Text(final)
    p.feed(body)
    return p.text()[:120_000], p.links


def save_sources(job, urls, follow=None, follow_max=0, log=print):
    """Download pages into job/sources. follow(url) picks linked pages to fetch too. Returns saved file names."""
    folder = job / "sources"
    folder.mkdir(exist_ok=True)
    if TESTING and os.environ.get("CLIENT_STUDIO_OFFLINE") == "1":
        log("[source] offline test: no pages downloaded")
        return []
    seen, saved, queue = set(), [], list(urls)
    extra = 0
    while queue:
        url = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)
        try:
            text, links = fetch_page(url)
        except Exception as e:  # noqa: BLE001
            log(f"[source] could not read {url}: {str(e)[:120]}")
            continue
        name = f"{len(saved) + 1:02d}-" + (re.sub(r"[^a-z0-9]+", "-", urllib.parse.urlparse(url).path.lower()).strip("-") or "home")[:60] + ".txt"
        same = sorted({l for l in links if urllib.parse.urlparse(l).hostname == urllib.parse.urlparse(url).hostname})
        (folder / name).write_text(f"URL: {url}\nDownloaded: {time.strftime('%Y-%m-%d')}\n\n{text}\n\n"
                                   + ("Links on this page:\n" + "\n".join(same[:200]) + "\n" if same else ""), encoding="utf-8")
        saved.append(name)
        log(f"[source] read {url} ({round(len(text) / 1000)}k characters) -> sources/{name}")
        if follow:
            for l in same:
                if extra < follow_max and l not in seen and l not in queue and follow(l):
                    queue.append(l)
                    extra += 1
    return saved


# --------------------------------------------------------------- job folder ----
def make_job_folder(studio, engine, inputs, fill=None):
    """inputs: {relative path in the job folder: source Path}. fill: {"{{NAME}}": text} for RULES.md (user, sources, rules
    from Settings). Returns the job folder Path."""
    job = Path(tempfile.mkdtemp(prefix="cs-agent-")).resolve()
    agent_dir = studio / "agent"
    rules = (agent_dir / "RULES.md").read_text(encoding="utf-8")
    for mark, text in (fill or {}).items():
        rules = rules.replace(mark, text)
    (job / "RULES.md").write_text(rules, encoding="utf-8")
    note = (agent_dir / "CLAUDE.md").read_text(encoding="utf-8")
    for name in ("CLAUDE.md", "AGENTS.md", "GEMINI.md"):          # each agent reads its own file name
        (job / name).write_text(note, encoding="utf-8")
    ref = job / "reference"
    ref.mkdir()
    template = json.loads((engine / "briefs" / "_template.json").read_text(encoding="utf-8"))
    # no example scenes here: every agent copied them, so every Short got the same order
    template |= {"format": "<the story format you chose>", "scenes": ["<see the scenes in the reference/format-*.json you chose>"]}
    (ref / "brief-template.json").write_text(json.dumps(template, indent=2, ensure_ascii=False), encoding="utf-8")
    shutil.copy2(engine / "briefs" / "README.md", ref / "brief-format.md")
    for rel, src in inputs.items():
        if src and Path(src).exists():
            dst = job / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
    return job


def read_output(job, rel):
    """Parsed JSON the agent wrote at job/rel, or raises ValueError with a plain reason."""
    p = (job / rel).resolve()
    if job not in p.parents:
        raise ValueError("outside the job folder")
    if not p.is_file():
        raise ValueError("not written")
    if p.stat().st_size > 500_000:
        raise ValueError("file too large")
    try:
        return json.loads(p.read_text(encoding="utf-8-sig"))
    except ValueError as e:
        raise ValueError(f"not valid JSON ({str(e)[:80]})") from None


# ------------------------------------------------------------- commands ----
def path_rule(p):
    """Absolute path in Claude Code permission-rule form: C:/x -> //c/x, /Users/x -> //Users/x."""
    s = Path(p).as_posix()
    return "//" + s[0].lower() + s[2:] if re.match(r"^[A-Za-z]:/", s) else "/" + s


def command(agent_id, job, engine, commands=(), domains=(), prompt="", model="", key=None):
    """Command line for one non-interactive run in the job folder. The prompt goes in on stdin,
    except for agents in PROMPT_AS_ARGUMENT, which get it here.
    commands: exact command prefixes the agent may run (the check commands). domains: web hosts Claude may open."""
    cmd = base_cmd(agent_id)
    if cmd is None:
        raise RuntimeError(f"{AGENTS[agent_id]['name']} is not installed on this computer.")
    if agent_id == "claude":
        shells = ["Bash"] + (["PowerShell"] if WINDOWS else [])
        hosts = sorted({d for d in domains if d})
        allowed = [f"Read({path_rule(job)}/**)", f"Edit({path_rule(job)}/**)", f"Read({path_rule(engine)}/**)",
                   *[f"{sh}({c} *)" for c in commands for sh in shells], "WebSearch", *[f"WebFetch(domain:{d})" for d in hosts]]
        extra = ["--model", model] if model and MODEL_RE.fullmatch(model) else []
        return cmd + ["-p", "--output-format", "stream-json", "--verbose", "--add-dir", str(engine), *extra, "--allowedTools", *allowed]
    if agent_id == "codex":
        # workspace-write: may only write inside the job folder; no network from commands.
        return cmd + ["exec", "--json", "--sandbox", "workspace-write", "--skip-git-repo-check", "-C", str(job), "-"]
    if agent_id == "antigravity":
        # plan = read-only: no file writes, no commands (tested). Files come back in the structured answer.
        # Never --dangerously-skip-permissions. (--disable-slash-commands would switch plan mode off.)
        schema = job / ".answer-schema.json"
        schema.write_text(json.dumps(STRUCTURED_SCHEMA), encoding="utf-8")
        extra = ["--model", model] if model and MODEL_RE.fullmatch(model) else []     # chosen in Settings; else the CLI default
        return cmd + key_args(agent_id, key) + ["-p", prompt + STRUCTURED_NOTE, "--output-format", "stream-json", "--mode", "plan", "--json-schema", str(schema),
                      *extra]
    raise KeyError(agent_id)


def picture_command(job, prompt, schema, model="", key=None):
    """Antigravity choosing or making background pictures (pictures.py). Read-only like every other run: its image
    generator still works in plan mode and keeps the pictures in Antigravity's own folder. None = not installed."""
    cmd = base_cmd("antigravity")
    if cmd is None:
        return None
    path = Path(job) / ".picture-schema.json"
    path.write_text(json.dumps(schema), encoding="utf-8")
    extra = ["--model", model] if model and MODEL_RE.fullmatch(model) else []
    return cmd + key_args("antigravity", key) + ["-p", prompt, "--output-format", "stream-json", "--mode", "plan", "--json-schema", str(path), *extra]


# --------------------------------------------------------- output parsing ----
TOOL_LABEL = {"Read": "reads", "Edit": "edits", "Write": "writes", "Bash": "runs", "PowerShell": "runs",
              "WebFetch": "opens", "WebSearch": "searches", "Glob": "finds files", "Grep": "searches text",
              "read_file": "reads", "read_many_files": "reads", "write_file": "writes", "replace": "edits",
              "run_shell_command": "runs", "web_fetch": "opens", "google_web_search": "searches", "glob": "finds files",
              "search_file_content": "searches text", "list_directory": "lists", "view_file": "reads", "list_dir": "lists",
              "run_command": "runs", "grep_search": "searches text", "find_by_name": "finds files", "search_web": "searches",
              "read_url_content": "opens", "write_to_file": "writes", "replace_file_content": "edits"}


def _what(inp):
    if not isinstance(inp, dict):
        return ""
    inp = {str(k).lower(): v for k, v in inp.items()}
    for k in ("url", "query", "file_path", "absolute_path", "path", "command", "commandline", "pattern", "prompt", "searchpath"):
        if inp.get(k):
            v = inp[k]
            return str(v if not isinstance(v, list) else " ".join(map(str, v)))[:140]
    return ""


class Parser:
    """Turns an agent's JSON-lines output into short readable log lines."""

    def __init__(self, agent_id):
        self.agent, self.name, self.buf, self.structured = agent_id, AGENTS[agent_id]["name"], "", None

    def flush(self):
        out, self.buf = ([self.buf.strip()] if self.buf.strip() else []), ""
        return out

    def feed(self, line):
        try:
            ev = json.loads(line)
        except ValueError:
            return [line] if line.strip() else []
        if not isinstance(ev, dict):
            return []
        return getattr(self, "_" + self.agent)(ev)

    def _claude(self, ev):
        out = []
        if ev.get("type") == "assistant":
            for b in ev.get("message", {}).get("content", []):
                if b.get("type") == "text" and b.get("text", "").strip():
                    out.append(b["text"].strip())
                elif b.get("type") == "tool_use":
                    out.append(f"› Claude {TOOL_LABEL.get(b.get('name'), b.get('name'))} {_what(b.get('input'))}")
        elif ev.get("type") == "result":
            for d in ev.get("permission_denials") or []:
                out.append(f"[blocked by permissions] {d.get('tool_name')}")
            cost = ev.get("total_cost_usd")
            out.append(f"[done{' · ' + str(round(ev.get('duration_ms', 0) / 1000)) + ' s' if ev.get('duration_ms') else ''}"
                       f"{' · est. $' + format(cost, '.2f') if cost else ''}]")
        return out

    def _codex(self, ev):
        t, item = ev.get("type", ""), ev.get("item") or {}
        it = item.get("type")
        if t == "item.started" and it == "command_execution":
            return [f"› Codex runs {str(item.get('command', ''))[:140]}"]
        if t == "item.completed":
            if it == "agent_message" and str(item.get("text", "")).strip():
                return [item["text"].strip()]
            if it == "file_change":
                paths = [c.get("path", "") for c in item.get("changes", []) if isinstance(c, dict)]
                return [f"› Codex edits {', '.join(paths)[:140]}"]
            if it == "web_search":
                return [f"› Codex searches {str(item.get('query', ''))[:140]}"]
            if it == "command_execution" and item.get("exit_code") not in (0, None):
                return [f"  (command exited with code {item.get('exit_code')})"]
            if it == "error":
                return [f"[error] {str(item.get('message', ''))[:300]}"]
        if t == "turn.completed":
            u = ev.get("usage") or {}
            tok = (u.get("input_tokens") or 0) + (u.get("output_tokens") or 0)
            return [f"[done{' · ' + format(tok, ',') + ' tokens' if tok else ''}]"]
        if t in ("turn.failed", "error"):
            msg = (ev.get("error") or {}).get("message") if isinstance(ev.get("error"), dict) else ev.get("message")
            return [f"[error] {str(msg or ev)[:300]}"]
        return []

    def _antigravity(self, ev):
        kind = ev.get("event")
        if kind == "step_update":
            su = ev.get("step_update") or {}
            stype, state = su.get("step_type"), su.get("state")
            if stype == "agent_response":
                self.buf += su.get("text_delta") or ""
                if state != "DONE":
                    return []
                text, self.buf = self.buf.strip(), ""
                return [text[:2000]] if text and not text.startswith("{") else []
            if stype == "subagent" and state == "ACTIVE":
                subs = (su.get("subagent_info") or {}).get("subagents") or [{}]
                return ["› Antigravity makes a picture" if subs[0].get("type_name") == "image-generator"
                        else f"› Antigravity starts a helper ({str(subs[0].get('type_name'))[:60]})"]
            if stype == "tool":
                info = su.get("tool_info") or {}
                name = su.get("tool_name") or info.get("name")
                if state == "ACTIVE":
                    return [f"› Antigravity {TOOL_LABEL.get(name, name)} {_what(info.get('parameters'))}"]
                if state not in ("DONE", None):
                    err = info.get("error") or {}
                    return [f"  (refused: {str(err.get('message') if isinstance(err, dict) else err).splitlines()[0][:200]})"]
            return []
        if kind == "result":
            r = ev.get("result") or {}
            out = []
            self.structured = r.get("structured_output") if isinstance(r.get("structured_output"), dict) else None
            if self.structured and str(self.structured.get("summary", "")).strip():
                out.append(str(self.structured["summary"]).strip()[:2000])
            for d in r.get("denied_actions") or []:
                out.append(f"[blocked by permissions] {d.get('display_name') or d.get('action')}")
            if str(r.get("status", "")).upper() != "SUCCESS":
                out.append(f"[error] {str(r.get('error') or r.get('status'))[:300]}")
            secs, tok = r.get("duration_seconds"), (r.get("usage") or {}).get("total_tokens")
            out.append(f"[done{' · ' + str(round(secs)) + ' s' if secs else ''}{' · ' + format(tok, ',') + ' tokens' if tok else ''}]")
            return out
        return []


def write_structured(job, answer, allowed):
    """Put the files from a read-only agent's structured answer into the job folder. Only paths in `allowed`."""
    written = []
    for f in (answer or {}).get("files") or []:
        if not isinstance(f, dict):
            continue
        rel = str(f.get("path", "")).replace("\\", "/").lstrip("./")
        if rel in allowed and isinstance(f.get("content"), str):
            p = job / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(f["content"], encoding="utf-8")
            written.append(rel)
    return written
