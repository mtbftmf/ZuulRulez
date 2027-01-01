#!/usr/bin/env python3
"""
llm-stack.py — switch the M5 LLM stack between two modes, both ways, with one command.
Python 3 stdlib only.

  classic  Flash-Next on :11234 (com.$USER.mlx-serve) and Gemma 4 on :11235 (com.$USER.mlx-serve-gemma),
           Flash-* and Gemma-* personas, Auto Router Gemma ⇄ Flash.
  qwen4    Qwen4-35B-A3B alone on :11234 (com.$USER.mlx-serve-qwen4, 196K context, MTP), Qwen4-* personas,
           Auto Router with both routes on Qwen4 (quick route thinking off, strong high, deep xhigh).

  export OWUI_TOKEN=...               # Open WebUI session token or API key (README: Open WebUI token)
  ~/bin/llm-stack.py status           # mode, agents, servers, router valves, personas
  ~/bin/llm-stack.py qwen4            # switch to Qwen4 (first run: moves the trial pack, clones personas)
  ~/bin/llm-stack.py classic          # switch back; Flash and Gemma packs are never touched (deleted
                                      # Dec 26: classic stops with the hf commands to fetch them again)
  ~/bin/llm-stack.py pack 8bit        # which Qwen4 pack qwen4 mode serves: 8bit (ddalcu, 57 GB, default) or
                                      # 4bit (unsloth, 33 GB); restarts Qwen4 if it is running. Same model ID,
                                      # so router and personas need nothing
  ~/bin/llm-stack.py engine splash    # which server runs Qwen4 on :11234: mlx-serve (com.$USER.mlx-serve-qwen4) or
  ~/bin/llm-stack.py engine mlx-serve #   splash (com.$USER.splash-qwen4, Inco DFlash2 draft, thinking off by default);
                                      # same pack, port and model ID, so Open WebUI needs nothing. Stops one,
                                      # starts the other, checks thinking; if the new one does not come up,
                                      # the old one is started again. The other stays installed, disabled
  ~/bin/llm-stack.py valves           # push this file's Auto Router valves and task model for the current
                                      # mode (qwen4: task model qwen4-tasks, thinking off), switching nothing else
  ~/bin/llm-stack.py connections      # Open WebUI model connection to Gemma's :11235: disabled in qwen4 mode,
                                      # enabled in classic (switches do this too); lists every model connection
                                      # and tool server (Integrations -> Machines, read from
                                      # Open WebUI's database) with whether it answers
  add --dry-run to print what would change, --no-owui to switch the servers only

What a switch does, in order:
  1. Checks Open WebUI (token, Auto Router function) before touching any server.
  2. qwen4, first time: links the pack as ~/.mlx-serve/models/qwen4-35b-a3b. The pack is moved from
     ~/llm-trial (model-trial.sh KEEP=1) if it is there, else downloaded with hf (33 GB) into ~/.mlx-serve/packs.
     Renders m5/launchd/qwen4/mlx-serve-qwen4.plist.template into ~/Library/LaunchAgents.
  3. Stops the other mode's agents (bootout, waits for the old processes to exit) and launchctl-disables
     them, so a login or reboot starts only this mode's agents; enables and loads this mode's agents and
     waits for the model. flash-up.sh, flash-down.sh, mlx-upgrade.sh and m5-health.sh read the mode from
     ~/.config/macllm-stack/mode. If Qwen4 does not come up, classic is restored.
  4. Open WebUI: pushes the repo's Auto Router if it is newer than the installed one; sets the router valves
     and the task model (titles, tags), saving the classic values first in ~/.config/macllm-stack/; creates the
     Qwen4-* personas from the Flash-* ones (effort medium -> high; xhigh kept) and shows only this mode's
     personas. classic restores the saved values and the Flash-*/Gemma-* personas.
  5. qwen4: checks that a quick request does not think and a strong one does.

Env: OWUI_URL (http://localhost:8080), OWUI_TOKEN, OWUI_DB (~/open-webui-data/webui.db), ROUTER_FUNCTION_ID (default: the pipe named "Auto Router"),
QWEN4_WAIT (240 s). Backups and state: ~/.config/macllm-stack/ (mode, engine, pack).
"""
import argparse, getpass, json, os, re, shutil, subprocess, sys, time, urllib.error, urllib.request

HOME = os.path.expanduser("~")
USER = getpass.getuser()
UID = os.getuid()
DOM = f"gui/{UID}"
REPO = os.path.realpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", ".."))
STATE = os.path.join(HOME, ".config", "macllm-stack")
MODE_FILE = os.path.join(STATE, "mode")
AGENTS = os.path.join(HOME, "Library", "LaunchAgents")
LAUNCHCTL = os.environ.get("LLM_STACK_LAUNCHCTL", "launchctl")
FLASH_UP = os.environ.get("LLM_STACK_FLASH_UP", os.path.join(HOME, "bin", "flash-up.sh"))
HF = os.environ.get("HF_BIN") or shutil.which("hf") or shutil.which("huggingface-cli") or "hf"

FLASH, GEMMA, QWEN = f"com.{USER}.mlx-serve", f"com.{USER}.mlx-serve-gemma", f"com.{USER}.mlx-serve-qwen4"
SPLASH = f"com.{USER}.splash-qwen4"
FLASH_ID, GEMMA_ID, QWEN_ID = "flash-next", "gemma-4-26b-a4b-it-qat", "qwen4-35b-a3b"
# Open WebUI's background tasks (titles, tags, follow-ups, search and retrieval query checks) send no thinking
# setting. Since mlx-serve 26.12.6 a request without one thinks (Qwen4's template default, reasoning_effort high),
# with max_tokens "auto" (~190K): a search-query check thought until Open WebUI hung up and the reply never
# started (Jan 1). The task model is a workspace model on Qwen4 with thinking off and a cap.
TASK_ID = "qwen4-tasks"
TASK_MODEL = {"id": TASK_ID, "name": "Qwen4 tasks (no thinking)", "base_model_id": QWEN_ID, "is_active": True,
              "meta": {"description": "Task model for titles, tags, follow-ups and query checks: thinking off, "
                                      "2048-token cap. Set by llm-stack.py; not for chatting.", "hidden": True},
              "params": {"max_tokens": 2048, "temperature": 0.7, "top_p": 0.8, "top_k": 20,
                         "custom_params": {"chat_template_kwargs": '{"enable_thinking": false}'}}}
# Qwen4 packs (Dec 6, same evals): 8bit beat 4bit on base 20/20 vs 19/20, hard 33/36 vs 31/36, 12-turn chat
# 31/36 vs 27/36 and 110K code 8/9 vs 7/9, and decoded faster (135 vs 115 tok/s); ~11 GB more wired.
PACKS = {"8bit": ("ddalcu/Qwen4-35B-A3B-MLX-Serve-8bit", "Qwen4-35B-A3B-MLX-Serve-8bit"),
         "4bit": ("unsloth/Qwen4-35B-A3B-MLX-4bit", "Qwen4-35B-A3B-MLX-4bit")}
PACK_FILE = os.path.join(STATE, "pack")
QWEN_LINK = os.path.join(HOME, ".mlx-serve", "models", QWEN_ID)


def pack_paths(name):
    repo, folder = PACKS[name]
    return repo, os.path.join(HOME, ".mlx-serve", "packs", folder), os.path.join(HOME, "llm-trial", folder)


def chosen_pack():
    """The pack the link points at, else the saved choice, else 8bit."""
    real = os.path.realpath(QWEN_LINK) if os.path.islink(QWEN_LINK) else ""
    for name, (_, folder) in PACKS.items():
        if real.endswith("/" + folder):
            return name
    try:
        name = open(PACK_FILE).read().strip()
        return name if name in PACKS else "8bit"
    except FileNotFoundError:
        return "8bit"
# Qwen4's server (~/.config/macllm-stack/engine): mlx-serve (the default) or splash. Both agents serve the same
# pack on :11234 as qwen4-35b-a3b; only one is loaded. flash-up.sh, flash-down.sh, m5-health.sh, m5-report.sh,
# mlx-upgrade.sh and the monitor read the same file.
ENGINE_FILE = os.path.join(STATE, "engine")
ENGINES = {
    "mlx-serve": {"label": QWEN, "bin": "/opt/homebrew/bin/mlx-serve", "log": "~/Library/Logs/mlx-serve-qwen4.log",
                  "template": os.path.join(REPO, "m5", "launchd", "qwen4", "mlx-serve-qwen4.plist.template")},
    "splash": {"label": SPLASH, "bin": "/opt/homebrew/bin/splash", "log": "~/Library/Logs/splash-qwen4.log",
               "template": os.path.join(REPO, "m5", "launchd", "qwen4", "splash-qwen4.plist.template"),
               "brew": "incoai/tap/splash"},
}
SPLASH_DRAFT_REPO = "incoai/Qwen4-35B-A3B-DFlash2"
SPLASH_DRAFT = os.path.join(HOME, ".splash", "drafts", "Qwen4-35B-A3B-DFlash2")


def read_engine():
    try:
        e = open(ENGINE_FILE).read().strip()
        return e if e in ENGINES else "mlx-serve"
    except FileNotFoundError:
        return "mlx-serve"


def eng(engine=None):
    """label, plist path, template and log of an engine (default: the current one)."""
    e = ENGINES[engine or read_engine()]
    return e["label"], os.path.join(AGENTS, f"{e['label']}.plist"), e["template"], e["log"]


URL = "http://127.0.0.1:11234"
OWUI_URL = os.environ.get("OWUI_URL", "http://localhost:8080").rstrip("/")
QWEN_WAIT = int(os.environ.get("QWEN4_WAIT", "240"))

QWEN_VALVES = {
    "FAST_URL": "http://127.0.0.1:11234/v1", "STRONG_URL": "http://127.0.0.1:11234/v1",
    "FAST_MODEL": QWEN_ID, "STRONG_MODEL": QWEN_ID,
    "FAST_KWARGS": '{"enable_thinking": false}', "FAST_LABEL": "Qwen4 quick", "STRONG_LABEL": "Qwen4",
    "STRONG_THINKING": True, "STRONG_EFFORT": "high", "DEEP_EFFORT": "xhigh",
    # quick route = thinking off: Qwen's non-thinking sampling (temperature 0.7, top_p 0.8, top_k 20) minus its
    # presence_penalty 1.5, which made thinking-off tasks 30-50% slower on mlx-serve 26.12.6 for no score
    # difference (Dec 28: base 60/60 and vision 36/39 with and without it; 57/60 at temperature 1.0)
    "FAST_PARAMS": '{"temperature": 0.7, "top_p": 0.8, "top_k": 20, "min_p": 0.0}',
    "STRONG_MAX_TOKENS": 16384, "DEEP_MAX_TOKENS": 32768, "FAST_CTX": 0,
}
DRY = False


def say(msg):
    print(msg, flush=True)


def die(msg):
    sys.exit(f"error: {msg}")


def tilde(p):
    return p.replace(HOME, "~", 1) if p.startswith(HOME) else p


def act(desc, fn=None, *args):
    """Do a change, or only print it with --dry-run."""
    if DRY:
        say(f"  would: {desc}")
        return None
    say(f"  {desc}")
    return fn(*args) if fn else None


# ---------------------------------------------------------------- mode file

def read_mode():
    try:
        return open(MODE_FILE).read().strip() or "classic"
    except FileNotFoundError:
        return "classic"


def write_engine(engine):
    def w():
        os.makedirs(STATE, exist_ok=True)
        with open(ENGINE_FILE, "w") as f:
            f.write(engine + "\n")
    act(f"engine file -> {engine} ({tilde(ENGINE_FILE)})", w)


def write_mode(mode):
    def w():
        os.makedirs(STATE, exist_ok=True)
        with open(MODE_FILE, "w") as f:
            f.write(mode + "\n")
    act(f"mode file -> {mode} ({tilde(MODE_FILE)})", w)


# ---------------------------------------------------------------- launchd

def lctl(*args, check=False):
    p = subprocess.run([LAUNCHCTL, *args], capture_output=True, text=True)
    if check and p.returncode != 0:
        die(f"launchctl {' '.join(args)} failed: {(p.stderr or p.stdout).strip()[:200]}")
    return p


def loaded(label):
    return lctl("print", f"{DOM}/{label}").returncode == 0


def agent_pid(label):
    m = re.search(r"^\s*pid = (\d+)", lctl("print", f"{DOM}/{label}").stdout, re.M)
    return int(m.group(1)) if m else None


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def stop_agent(label, wait=90):
    if not loaded(label):
        say(f"  {label}: not loaded")
        return
    pid = agent_pid(label)

    def stop():
        lctl("bootout", f"{DOM}/{label}")
        t0 = time.time()
        while time.time() - t0 < wait and (loaded(label) or (pid and alive(pid))):
            time.sleep(0.5)
        if loaded(label) or (pid and alive(pid)):
            die(f"{label} (pid {pid}) still running after {wait}s; nothing else was changed")
    act(f"stop {label} (pid {pid or 'none'})", stop)


def set_enabled(label, on):
    act(f"launchctl {'enable' if on else 'disable'} {label}", lctl, "enable" if on else "disable", f"{DOM}/{label}")


def start_agent(label, plist):
    if loaded(label):
        say(f"  {label}: already loaded")
        return
    act(f"load {label}", lctl, "bootstrap", DOM, plist)


def get_json(url, timeout=5):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.load(r)


def served_ids(url):
    try:
        return [m.get("id") for m in get_json(f"{url}/v1/models").get("data", [])]
    except Exception:
        return []


OWUI_DB = os.environ.get("OWUI_DB", os.path.join(HOME, "open-webui-data", "webui.db"))


def tool_servers():
    """Tool servers and machines (Admin -> Settings -> Integrations) from Open WebUI's database, read-only.
    The API path and JSON shape for these changed across Open WebUI versions (TOOL_SERVER_CONNECTIONS with
    config.enable, then Integrations -> Machines with a top-level enabled), so this walks every JSON value in
    the config tables for lists of objects with a url. Returns {(id or url): (name, url, spec_url, enabled)};
    a server stored twice (an older record beside the current one) counts as enabled if either copy is."""
    import sqlite3
    found = {}
    if not os.path.isfile(OWUI_DB):
        return found

    def walk(v):
        if isinstance(v, list):
            if v and all(isinstance(x, dict) for x in v) and any("url" in x for x in v):
                for x in v:
                    u = str(x.get("url") or "").rstrip("/")
                    if not u.startswith("http"):
                        continue
                    path = str(x.get("path") or "openapi.json")
                    spec = path if path.startswith("http") else f"{u}/{path.lstrip('/')}"
                    on = x.get("enabled", (x.get("config") or {}).get("enable", True))
                    k = x.get("id") or u
                    name = str(x.get("name") or "").strip() or u
                    prev = found.get(k)
                    found[k] = (name, u, spec, bool(on) or bool(prev and prev[3]))
            else:
                for x in v:
                    walk(x)
        elif isinstance(v, dict):
            for x in v.values():
                walk(x)

    con = sqlite3.connect(f"file:{OWUI_DB}?mode=ro", uri=True, timeout=5)
    try:
        tables = [r[0] for r in con.execute("select name from sqlite_master where type='table' and name like '%config%'")]
        for t in tables:
            for row in con.execute(f'select * from "{t}"'):
                for val in row:
                    if isinstance(val, str) and val[:1] in "[{":
                        try:
                            walk(json.loads(val))
                        except ValueError:
                            pass
    finally:
        con.close()
    return found


def report_tool_servers():
    try:
        ts = tool_servers()
    except Exception as e:   # a locked or changed database must not break status
        say(f"  tool servers: could not read {tilde(OWUI_DB)} ({e})")
        return
    if not ts:
        say(f"  tool servers: none in {tilde(OWUI_DB)}")
    for name, u, spec, on in sorted(ts.values(), key=lambda t: t[1]):
        state = ("reachable" if reachable(spec) else "NOT reachable") if on else "not checked"
        say(f"  tool server {name} ({u}): {'enabled' if on else 'disabled'}, {state}")


def reachable(url, timeout=3):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status < 500
    except urllib.error.HTTPError as e:
        return e.code < 500
    except (urllib.error.URLError, OSError, ValueError):
        return False


def wait_model(url, mid, secs):
    if DRY:
        say(f"  would: wait for {mid} at {url}")
        return True
    sys.stdout.write(f"  waiting for {mid} at {url} ")
    t0 = time.time()
    while time.time() - t0 < secs:
        if mid in served_ids(url):
            say("✓")
            return True
        sys.stdout.write(".")
        sys.stdout.flush()
        time.sleep(3)
    say("")
    return False


def chat(mid, kwargs, max_tokens, timeout=180):
    body = {"model": mid, "max_tokens": max_tokens, "messages": [{"role": "user", "content": "What is 17 + 25? Answer with the number."}]}
    if kwargs is not None:
        body["chat_template_kwargs"] = kwargs
    req = urllib.request.Request(f"{URL}/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        m = (json.load(r).get("choices") or [{}])[0].get("message") or {}
    return m.get("reasoning_content") or m.get("reasoning") or "", m.get("content") or ""


# ---------------------------------------------------------------- Qwen4 pack and agent

def ensure_pack(name=None, relink=False):
    name = name or chosen_pack()
    repo, pack, trial = pack_paths(name)
    if not relink and os.path.isdir(QWEN_LINK) and os.path.isfile(os.path.join(QWEN_LINK, "config.json")):
        say(f"  pack: {tilde(QWEN_LINK)} -> {tilde(os.path.realpath(QWEN_LINK))}")
        return
    if not os.path.isfile(os.path.join(pack, "config.json")):
        if os.path.isfile(os.path.join(trial, "config.json")):
            act(f"move {tilde(trial)} -> {tilde(pack)} (no copy, same disk)",
                lambda: (os.makedirs(os.path.dirname(pack), exist_ok=True), shutil.move(trial, pack)))
        else:
            def dl():
                os.makedirs(pack, exist_ok=True)
                if subprocess.run([HF, "download", repo, "--local-dir", pack]).returncode != 0:
                    die(f"download of {repo} failed; run it again (it resumes)")
            act(f"download {repo} -> {tilde(pack)}", dl)
    def link():
        os.makedirs(os.path.dirname(QWEN_LINK), exist_ok=True)
        if os.path.islink(QWEN_LINK):
            os.remove(QWEN_LINK)
        os.symlink(pack, QWEN_LINK)
        os.makedirs(STATE, exist_ok=True)
        open(PACK_FILE, "w").write(name + "\n")
    act(f"link {tilde(QWEN_LINK)} -> {tilde(pack)} ({name})", link)


def ensure_plist(engine=None):
    label, plist, template, _ = eng(engine)
    if not os.path.isfile(template):
        die(f"template missing: {template}")
    text = open(template).read().replace("__USER__", USER).replace("__HOME__", HOME)
    if os.path.isfile(plist) and open(plist).read() == text:
        say(f"  plist: {tilde(plist)} (unchanged)")
        return
    def write():
        os.makedirs(AGENTS, exist_ok=True)
        if os.path.isfile(plist):
            shutil.copy(plist, plist + time.strftime(".bak-%Y%m%d-%H%M%S"))
            if loaded(label):
                lctl("bootout", f"{DOM}/{label}")
        with open(plist, "w") as f:
            f.write(text)
    act(f"write {tilde(plist)}", write)


def ensure_engine(engine):
    """The engine's binary (pinned in brew) and, for Splash, its local DFlash2 draft."""
    e = ENGINES[engine]
    if not os.path.exists(e["bin"]):
        hint = f"brew install {e['brew']} && brew pin {e['brew'].rsplit('/', 1)[-1]}" if "brew" in e else "brew install ddalcu/mlx-serve/mlx-serve"
        die(f"{e['bin']} not found; install it first: {hint}")
    if "brew" in e and shutil.which("brew"):
        keg = e["brew"].rsplit("/", 1)[-1]
        pinned = subprocess.run(["brew", "list", "--pinned"], capture_output=True, text=True).stdout.split()
        if keg not in pinned:
            act(f"brew pin {keg} (upgrades go through splash-upgrade.sh)", subprocess.run, ["brew", "pin", keg])
    if engine == "splash":
        if os.path.isfile(os.path.join(SPLASH_DRAFT, "config.json")):
            say(f"  draft: {tilde(SPLASH_DRAFT)}")
        else:
            def dl():
                os.makedirs(SPLASH_DRAFT, exist_ok=True)
                env = dict(os.environ, HF_HUB_DISABLE_XET="1")   # Xet failed on Dec 20; plain HTTPS resumes
                if subprocess.run([HF, "download", SPLASH_DRAFT_REPO, "--local-dir", SPLASH_DRAFT], env=env).returncode != 0:
                    die(f"download of {SPLASH_DRAFT_REPO} failed; run it again (it resumes). Nothing was stopped")
            act(f"download {SPLASH_DRAFT_REPO} -> {tilde(SPLASH_DRAFT)}", dl)


# ---------------------------------------------------------------- Open WebUI

class NotJSON(Exception):
    pass


class OWUI:
    def __init__(self, token):
        self.token = token
        self.fid = None

    def api(self, method, path, body=None, write=False):
        if write and DRY:
            say(f"  would: {method} {path}")
            return None
        req = urllib.request.Request(OWUI_URL + path, method=method,
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            raw, ctype = r.read(), r.headers.get("Content-Type", "")
        if not raw.strip():
            return None
        if "json" not in ctype:
            # an address Open WebUI no longer serves falls through to the web app's HTML page with 200
            raise NotJSON(f"{method} {path} returned {ctype or 'no content type'}, not JSON")
        return json.loads(raw)

    def preflight(self):
        try:
            self.models()
        except urllib.error.HTTPError as e:
            die(f"Open WebUI rejected the token (HTTP {e.code}); get a fresh one (README: Open WebUI token)")
        except urllib.error.URLError as e:
            die(f"cannot reach Open WebUI at {OWUI_URL}: {e.reason}")
        fid = os.environ.get("ROUTER_FUNCTION_ID")
        if not fid:
            fns = self.api("GET", "/api/v1/functions/") or []
            fns = fns if isinstance(fns, list) else (fns.get("items") or fns.get("data") or [])
            hits = [f for f in fns if "auto router" in (f.get("name") or "").lower()]
            if len(hits) != 1:
                die(f"found {len(hits)} functions named 'Auto Router'; set ROUTER_FUNCTION_ID to its ID (Admin -> Functions)")
            fid = hits[0]["id"]
        self.fid = fid
        say(f"  Open WebUI ok, router function '{fid}'")

    def models(self):
        resp = self.api("GET", "/api/v1/models/list")
        return resp if isinstance(resp, list) else (resp.get("items") or resp.get("data") or [])

    # router code
    def push_router(self):
        f = self.api("GET", f"/api/v1/functions/id/{self.fid}")
        repo_code = open(os.path.join(REPO, "m5", "openwebui", "auto_router.py")).read()
        ver = lambda c: tuple(int(x) for x in (re.search(r"^version:\s*([\d.]+)", c or "", re.M) or re.search(r"(0)", "0")).group(1).split("."))
        have, want = ver(f.get("content")), ver(repo_code)
        if have >= want:
            say(f"  router code: v{'.'.join(map(str, have))} installed (repo v{'.'.join(map(str, want))})")
            return
        bak = os.path.join(STATE, f"auto_router-v{'.'.join(map(str, have))}-{time.strftime('%Y%m%d-%H%M%S')}.py")
        if not DRY:
            os.makedirs(STATE, exist_ok=True)
            open(bak, "w").write(f.get("content") or "")
        body = {"id": self.fid, "name": f.get("name"), "meta": f.get("meta") or {}, "content": repo_code}
        self.api("POST", f"/api/v1/functions/id/{self.fid}/update", body, write=True)
        say(f"  router code: v{'.'.join(map(str, have))} -> v{'.'.join(map(str, want))} (old code {'would be ' if DRY else ''}saved: {tilde(bak)})")

    # valves
    def valves(self):
        return self.api("GET", f"/api/v1/functions/id/{self.fid}/valves") or {}

    def set_valves(self, mode):
        cur = self.valves()
        bak = os.path.join(STATE, "router-valves-classic.json")
        if mode == "qwen4":
            if cur.get("FAST_MODEL") != QWEN_ID or not os.path.isfile(bak):
                saved = {k: cur.get(k) for k in QWEN_VALVES}
                if cur.get("FAST_MODEL") == QWEN_ID:
                    saved = {k: None for k in QWEN_VALVES}   # already qwen4 and no backup: restore = defaults
                if not DRY:
                    os.makedirs(STATE, exist_ok=True)
                    json.dump(saved, open(bak, "w"), indent=1)
                say(f"  {'would save' if DRY else 'saved'} classic router valves: {tilde(bak)}")
            new = dict(cur, **QWEN_VALVES)
        else:
            if not os.path.isfile(bak):
                say("  no saved classic router valves: valves left as they are (defaults are classic)")
                return
            new = dict(cur)
            for k, v in json.load(open(bak)).items():
                if v is None:
                    new.pop(k, None)
                else:
                    new[k] = v
        changed = {k: new.get(k) for k in set(new) | set(cur) if new.get(k) != cur.get(k)}
        if not changed:
            say("  router valves: already set")
            return
        self.api("POST", f"/api/v1/functions/id/{self.fid}/valves/update", new, write=True)
        say("  router valves: " + ", ".join(f"{k}={'(default)' if v is None else repr(v)}" for k, v in sorted(changed.items())))

    # model connections: Gemma's :11235 server is stopped in qwen4 mode, and an enabled connection to it makes
    # Open WebUI retry a dead address on every model-list refresh ("Cannot connect to host" in serve.stdout.log)
    def connections(self, mode):
        cfg = self.api("GET", "/openai/config") or {}
        urls = cfg.get("OPENAI_API_BASE_URLS") or []
        confs = {str(k): dict(v or {}) for k, v in (cfg.get("OPENAI_API_CONFIGS") or {}).items()}
        want = mode == "classic"
        hits = [(i, u) for i, u in enumerate(urls) if ":11235" in u]
        if not hits:
            say("  model connections: none to :11235")
            return
        changed = []
        for i, u in hits:
            key = u if u in confs and str(i) not in confs else str(i)
            c = confs.setdefault(key, {})
            if bool(c.get("enable", True)) != want:
                c["enable"] = want
                changed.append(u)
        if not changed:
            say(f"  model connections: {hits[0][1]} already {'enabled' if want else 'disabled'}")
            return
        bak = os.path.join(STATE, "owui-openai-config.json")
        if not DRY:
            os.makedirs(STATE, exist_ok=True)
            with open(os.open(bak, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
                json.dump(cfg, f, indent=1)
        self.api("POST", "/openai/config/update", dict(cfg, OPENAI_API_CONFIGS=confs), write=True)
        if not DRY:
            after = self.api("GET", "/openai/config") or {}
            ac = {str(k): v or {} for k, v in (after.get("OPENAI_API_CONFIGS") or {}).items()}
            bad = [u for i, u in hits if bool((ac.get(str(i)) or ac.get(u) or {}).get("enable", True)) != want]
            if bad:
                die(f"Open WebUI did not keep the change for {', '.join(bad)}; previous config in {tilde(bak)}")
        say(f"  model connections: {'enabled' if want else 'disabled'} {', '.join(changed)} (previous: {tilde(bak)})")

    def report_connections(self):
        cfg = self.api("GET", "/openai/config") or {}
        confs = {str(k): v or {} for k, v in (cfg.get("OPENAI_API_CONFIGS") or {}).items()}
        for i, u in enumerate(cfg.get("OPENAI_API_BASE_URLS") or []):
            on = bool((confs.get(str(i)) or confs.get(u) or {}).get("enable", True))
            say(f"  connection {u}: {'enabled' if on else 'disabled'}, {'reachable' if reachable(u.rstrip('/') + '/models') else 'NOT reachable'}")

    # task model (titles, tags, follow-ups)
    # Open WebUI 0.14 renamed the Task Model to the System Model: /api/v1/system_model/config with SYSTEM_MODEL,
    # SYSTEM_MODEL_EXTERNAL and SYSTEM_MODEL_PARAMS (params applied to every background task request). Older
    # versions serve /api/v1/tasks/config with TASK_MODEL and TASK_MODEL_EXTERNAL; there the old address is used.
    SYSTEM_API = ("/api/v1/system_model/config", ("SYSTEM_MODEL", "SYSTEM_MODEL_EXTERNAL", "SYSTEM_MODEL_PARAMS"))
    TASK_API = ("/api/v1/tasks/config", ("TASK_MODEL", "TASK_MODEL_EXTERNAL"))
    SYSTEM_PARAMS = {"max_tokens": 2048, "custom_params": {"chat_template_kwargs": '{"enable_thinking": false}'}}

    def task_config(self):
        for path, keys in (self.SYSTEM_API, self.TASK_API):
            try:
                cfg = self.api("GET", path)
            except (urllib.error.HTTPError, NotJSON):
                continue
            if isinstance(cfg, dict) and keys[0] in cfg:
                return path, keys, cfg
        return None, None, None

    def set_task_model(self, mode):
        path, keys, cfg = self.task_config()
        if not path:
            say("  system/task model: no settings address answered; set it by hand: Admin -> Settings -> "
                "Interface -> System Model (Task Model before 0.14): Qwen4 tasks (no thinking)")
            if mode == "qwen4":
                self.ensure_task_model()
            return
        bak = os.path.join(STATE, "task-model-classic.json")
        if mode == "qwen4":
            self.ensure_task_model()
            if any(cfg.get(k) and cfg.get(k) not in (QWEN_ID, TASK_ID) for k in keys[:2]) or not os.path.isfile(bak):
                if not DRY:
                    os.makedirs(STATE, exist_ok=True)
                    json.dump({k: cfg.get(k) for k in keys}, open(bak, "w"))
            want = {k: TASK_ID for k in keys[:2]}
            if len(keys) > 2:
                want[keys[2]] = dict(cfg.get(keys[2]) or {}, **self.SYSTEM_PARAMS)
            new = dict(cfg, **want)
        else:
            if not os.path.isfile(bak):
                say("  system/task model: nothing saved to restore")
                return
            saved = json.load(open(bak))
            new = dict(cfg, **{k: v for k, v in saved.items() if k in keys})
        if all(new.get(k) == cfg.get(k) for k in keys):
            say(f"  system/task model: already {cfg.get(keys[1]) or cfg.get(keys[0]) or '(current chat model)'}"
                + (f", params {json.dumps(cfg.get(keys[2]))}" if len(keys) > 2 else ""))
            return
        self.api("POST", path.replace("/config", "/config/update"), new, write=True)
        if not DRY:
            _, _, after = self.task_config()
            kept = after and all(after.get(k) == new.get(k) for k in keys[:2]) and (
                len(keys) < 3 or mode != "qwen4" or (after.get(keys[2]) or {}).get("max_tokens") == 2048)
            if not kept:
                die(f"Open WebUI did not keep the system/task model settings ({path}); previous values in {tilde(bak)}")
        say("  system/task model: " + ", ".join(f"{k} {cfg.get(k)!r} -> {new.get(k)!r}"
                                                 for k in keys if cfg.get(k) != new.get(k)))

    def ensure_task_model(self):
        cur = next((m for m in self.models() if m.get("id") == TASK_ID), None)
        if cur is None:
            self.api("POST", "/api/v1/models/create", TASK_MODEL, write=True)
            say(f"  task model created: {TASK_MODEL['name']} ({TASK_ID}), thinking off, max_tokens 2048")
            return
        want = {k: TASK_MODEL[k] for k in ("base_model_id", "params")}
        if all(cur.get(k) == v for k, v in want.items()) and cur.get("is_active", True):
            return
        body = {k: v for k, v in cur.items() if k not in ("created_at", "updated_at", "user", "user_id")}
        body.update(want, is_active=True)
        self.api("POST", f"/api/v1/models/model/update?id={TASK_ID}", body, write=True)
        say(f"  task model {TASK_ID}: params reset to thinking off, max_tokens 2048")

    # personas
    @staticmethod
    def clone_id(mid):
        return re.sub(r"-flash$", "", mid) + "-qwen4"

    @staticmethod
    def high_effort(params):
        p = json.loads(json.dumps(params or {}))
        cp = p.get("custom_params")
        if isinstance(cp, dict) and "chat_template_kwargs" in cp:
            k = cp["chat_template_kwargs"]
            obj = json.loads(k) if isinstance(k, str) else dict(k or {})
            if obj.get("reasoning_effort") in (None, "medium"):
                obj["reasoning_effort"] = "high"
            obj["enable_thinking"] = True
            cp["chat_template_kwargs"] = json.dumps(obj) if isinstance(k, str) else obj
        if p.get("reasoning_effort") == "medium":
            p["reasoning_effort"] = "high"
        return p

    def personas(self, mode):
        models = self.models()
        ids = {m.get("id") for m in models}
        classic = [m for m in models if m.get("base_model_id") in (FLASH_ID, GEMMA_ID)]
        clones = [m for m in models if m.get("base_model_id") == QWEN_ID]
        if mode == "qwen4":
            for m in classic:
                if m.get("base_model_id") != FLASH_ID or self.clone_id(m["id"]) in ids:
                    continue
                c = {k: v for k, v in m.items() if k not in ("created_at", "updated_at", "user", "user_id")}
                c["id"] = self.clone_id(m["id"])
                c["name"] = re.sub(r"^Flash-", "Qwen4-", m.get("name") or "") if (m.get("name") or "").startswith("Flash-") \
                    else f"{m.get('name')} (Qwen4)"
                c["base_model_id"] = QWEN_ID
                c["params"] = self.high_effort(m.get("params"))
                c["is_active"] = True
                self.api("POST", "/api/v1/models/create", c, write=True)
                say(f"  persona created: {c['name']} ({c['id']})")
                clones.append(c)
        show, hide = (clones, classic) if mode == "qwen4" else (classic, clones)
        n = 0
        for m, on in [(m, True) for m in show] + [(m, False) for m in hide]:
            if bool(m.get("is_active", True)) == on:
                continue
            body = {k: v for k, v in m.items() if k not in ("created_at", "updated_at", "user", "user_id")}
            body["is_active"] = on
            self.api("POST", f"/api/v1/models/model/update?id={m['id']}", body, write=True)
            n += 1
        if not DRY and n:
            after = {m["id"]: m.get("is_active", True) for m in self.models()}
            for m, on in [(m, True) for m in show] + [(m, False) for m in hide]:
                if m["id"] in after and bool(after[m["id"]]) != on:
                    self.api("POST", f"/api/v1/models/model/toggle?id={m['id']}", None, write=True)
        say(f"  personas: {len(show)} shown, {len(hide)} hidden ({n} changed)")


# ---------------------------------------------------------------- commands

def owui_client(args):
    if args.no_owui:
        return None
    token = os.environ.get("OWUI_TOKEN", "")
    if not token:
        die("set OWUI_TOKEN (README: Open WebUI token), or pass --no-owui to switch the servers only")
    o = OWUI(token)
    o.preflight()
    return o


def to_qwen4(args):
    say("→ Checks")
    engine = read_engine()
    label, plist, template, log = eng(engine)
    if not os.path.isfile(template):
        die(f"template missing: {template}")
    o = owui_client(args)
    say(f"→ Qwen4 pack and agent ({engine})")
    ensure_pack()
    ensure_engine(engine)
    ensure_plist(engine)
    say("→ Stopping classic (Flash, Gemma)")
    write_mode("qwen4")
    for label in (FLASH, GEMMA):
        stop_agent(label)
        set_enabled(label, False)
    say(f"→ Starting Qwen4 ({engine})")
    set_enabled(label, True)
    start_agent(label, plist)
    if not wait_model(URL, QWEN_ID, QWEN_WAIT):
        say(f"Qwen4 did not come up in {QWEN_WAIT}s (log: {log}). Restoring classic.")
        restore_classic_servers()
        sys.exit(1)
    if not DRY:
        t0 = time.time()
        chat(QWEN_ID, {"enable_thinking": False}, 1)
        say(f"  warmed ({time.time() - t0:.0f} s)")
    if o:
        say("→ Open WebUI")
        o.push_router()
        o.set_valves("qwen4")
        o.set_task_model("qwen4")
        o.personas("qwen4")
        o.connections("qwen4")
    else:
        say("→ Open WebUI skipped (--no-owui): Auto still points at Gemma/Flash; run again without --no-owui")
    if not DRY:
        thinking_check()
    say("✓ qwen4 mode. Back: ~/bin/llm-stack.py classic")


def thinking_check():
    """Quick route must not think, strong must; returns False if either is wrong."""
    say("→ Thinking check")
    r, c = chat(QWEN_ID, {"enable_thinking": False}, 256)
    ok = not r
    say(f"  quick (thinking off): {'no reasoning ✓' if not r else f'REASONING {len(r)} chars: set FAST_KWARGS by hand'}; answer {c.strip()[:20]!r}")
    r, c = chat(QWEN_ID, {"enable_thinking": True, "reasoning_effort": "high"}, 1024)
    ok = ok and bool(r)
    say(f"  strong (high): {'reasoning ✓' if r else 'NO REASONING: check the template efforts'}; answer {c.strip()[:20]!r}")
    r, c = chat(QWEN_ID, None, 1024)
    say(f"  no setting: {'thinks' if r else 'no thinking'} (mlx-serve thinks at high; Splash here is set to none)")
    return ok


def restore_classic_servers():
    for label in (QWEN, SPLASH):
        if loaded(label):
            stop_agent(label)
        set_enabled(label, False)
    write_mode("classic")
    for label in (FLASH, GEMMA):
        set_enabled(label, True)
    act("flash-up.sh (Flash and Gemma)", lambda: subprocess.run([FLASH_UP], env=dict(os.environ, OWUI_LABEL="")))


# Classic packs, deleted from the Studio on Dec 26 (HANDOFF.md section 9). classic refuses to stop Qwen4 until
# both are back, so a switch can no longer leave the Mac with no model at all.
CLASSIC_PACKS = [("flash-next", "ddalcu/Qwen3.8-Flash-Next-MLX-Serve-mixed-4-8bit"),
                 ("gemma-4-26b-a4b-it-qat", "mlx-community/gemma-4-26B-A4B-it-qat-4bit")]


def to_classic(args):
    say("→ Checks")
    missing = [(n, r) for n, r in CLASSIC_PACKS
               if not os.path.isfile(os.path.join(HOME, ".mlx-serve", "models", n, "config.json"))]
    if missing:
        die("classic mode needs its packs, and these are missing (deleted Dec 26):\n" +
            "\n".join(f"    hf download {r} --local-dir ~/.mlx-serve/models/{n}" for n, r in missing) +
            "\n  about 110 GB together; Qwen4 keeps running until they are back")
    o = owui_client(args)
    say("→ Stopping Qwen4, starting classic")
    restore_classic_servers()
    if not DRY and not (FLASH_ID in served_ids(URL) and GEMMA_ID in served_ids("http://127.0.0.1:11235")):
        die("Flash or Gemma is not serving after flash-up.sh; see ~/Library/Logs/flash-up.log and the mlx-serve logs")
    if o:
        say("→ Open WebUI")
        o.connections("classic")
        o.set_valves("classic")
        o.set_task_model("classic")
        o.personas("classic")
    say("✓ classic mode. Qwen4 again: ~/bin/llm-stack.py qwen4")


def set_pack(args):
    name = args.pack
    if name not in PACKS:
        die(f"pack must be one of: {', '.join(PACKS)}")
    if chosen_pack() == name and os.path.isfile(os.path.join(QWEN_LINK, "config.json")):
        say(f"  pack already {name}: {tilde(os.path.realpath(QWEN_LINK))}")
        return
    say(f"→ Qwen4 pack -> {name} ({PACKS[name][0]})")
    ensure_pack(name, relink=True)
    label, plist, _, log = eng()
    if read_mode() == "qwen4" and loaded(label):
        say(f"→ Restarting Qwen4 ({read_engine()}) on the new pack")
        stop_agent(label)
        start_agent(label, plist)
        if not wait_model(URL, QWEN_ID, QWEN_WAIT):
            die(f"Qwen4 did not come up on the {name} pack (log: {log}); "
                f"go back with: llm-stack.py pack {'4bit' if name == '8bit' else '8bit'}")
        if not DRY:
            r, c = chat(QWEN_ID, {"enable_thinking": True, "reasoning_effort": "high"}, 1024)
            say(f"  check: {'reasoning ✓' if r else 'NO REASONING'}; answer {c.strip()[:20]!r}")
    else:
        say("  Qwen4 is not running: the next 'llm-stack.py qwen4' serves this pack")
    say(f"✓ pack {name}")


def set_engine(args):
    new, old = args.pack, read_engine()
    nlabel, nplist, _, nlog = eng(new)
    olabel, oplist, _, _ = eng(old)
    if read_mode() != "qwen4":
        say(f"→ Engine -> {new}: not in qwen4 mode, so only the file changes; the next 'llm-stack.py qwen4' starts it")
        ensure_engine(new)
        write_engine(new)
        return
    if new == old and loaded(nlabel) and QWEN_ID in served_ids(URL):
        say(f"  Qwen4 already runs on {new} ({nlabel}, pid {agent_pid(nlabel)})")
        return
    say(f"→ Checks ({old} -> {new}); Open WebUI is not touched: same port and model ID")
    ensure_pack()
    ensure_engine(new)
    ensure_plist(new)
    say(f"→ Stopping {old}" + ("" if new != old else " (restart)"))
    for label in {olabel, nlabel}:
        stop_agent(label)
    set_enabled(olabel, False)
    write_engine(new)
    say(f"→ Starting {new}")
    set_enabled(nlabel, True)
    start_agent(nlabel, nplist)
    up = wait_model(URL, QWEN_ID, QWEN_WAIT)
    if DRY:
        return
    if up:
        t0 = time.time()
        chat(QWEN_ID, {"enable_thinking": False}, 1)
        say(f"  warmed ({time.time() - t0:.0f} s)")
        if thinking_check():
            say(f"✓ Qwen4 on {new}. Check: ~/bin/llm-compat.py (expect 0 FAIL). Back: ~/bin/llm-stack.py engine {old}")
            return
        say(f"{new} serves but failed the thinking check.")
    else:
        say(f"{new} did not serve {QWEN_ID} in {QWEN_WAIT}s (log: {nlog}).")
    if new == old:
        die("nothing to go back to; see the log")
    say(f"→ Going back to {old}")
    stop_agent(nlabel)
    set_enabled(nlabel, False)
    write_engine(old)
    set_enabled(olabel, True)
    start_agent(olabel, oplist)
    if not wait_model(URL, QWEN_ID, QWEN_WAIT):
        die(f"{old} did not come back either; run ~/bin/flash-up.sh and read {eng(old)[3]}")
    die(f"Qwen4 is back on {old}; {new} left installed and disabled")


def status(args):
    mode = read_mode()
    say(f"mode: {mode} ({tilde(MODE_FILE)}), Qwen4 engine: {read_engine()} ({tilde(ENGINE_FILE)})")
    for label in (FLASH, GEMMA, QWEN, SPLASH):
        st = "loaded, pid " + str(agent_pid(label)) if loaded(label) else "not loaded"
        dis = lctl("print-disabled", DOM).stdout
        off = re.search(rf'"{re.escape(label)}" => (true|disabled)', dis)
        say(f"  {label}: {st}{' (disabled)' if off else ''}")
    for port in (11234, 11235):
        ids = served_ids(f"http://127.0.0.1:{port}")
        say(f"  :{port}: {', '.join(ids) if ids else 'nothing'}")
    say(f"  Qwen4 pack: {chosen_pack()}, {tilde(os.path.realpath(QWEN_LINK)) if os.path.exists(QWEN_LINK) else 'not linked'}")
    report_tool_servers()
    token = os.environ.get("OWUI_TOKEN", "")
    if not token or args.no_owui:
        say("  (Open WebUI not checked: no OWUI_TOKEN)")
        return
    o = OWUI(token)
    o.preflight()
    v = o.valves()
    say(f"  router: FAST_MODEL={v.get('FAST_MODEL', '(default)')} STRONG_MODEL={v.get('STRONG_MODEL', '(default)')} "
        f"STRONG_EFFORT={v.get('STRONG_EFFORT', '(default)')}")
    ms = o.models()
    for base in (FLASH_ID, GEMMA_ID, QWEN_ID):
        mine = [m for m in ms if m.get("base_model_id") == base]
        say(f"  personas on {base}: {sum(1 for m in mine if m.get('is_active', True))} shown, "
            f"{sum(1 for m in mine if not m.get('is_active', True))} hidden")
    o.report_connections()


def sync_valves(args):
    o = owui_client(args)
    if not o:
        die("valves needs Open WebUI (drop --no-owui)")
    mode = read_mode()
    say(f"→ Auto Router valves and task model for {mode} mode")
    o.set_valves(mode)
    o.set_task_model(mode)


def sync_connections(args):
    o = owui_client(args)
    if not o:
        die("connections needs Open WebUI (drop --no-owui)")
    mode = read_mode()
    say(f"→ Open WebUI connections for {mode} mode")
    o.connections(mode)
    o.report_connections()
    report_tool_servers()


def main():
    global DRY
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["status", "qwen4", "classic", "pack", "engine", "connections", "valves"])
    ap.add_argument("pack", nargs="?", default="", help="for 'pack': 8bit or 4bit; for 'engine': mlx-serve or splash")
    ap.add_argument("--dry-run", action="store_true", help="print what would change; change nothing")
    ap.add_argument("--no-owui", action="store_true", help="switch the servers only; leave Open WebUI as it is")
    a = ap.parse_args()
    DRY = a.dry_run
    if a.mode == "pack" and not a.pack:
        die("usage: llm-stack.py pack 8bit|4bit")
    if a.mode == "engine" and a.pack not in ENGINES:
        die("usage: llm-stack.py engine mlx-serve|splash")
    {"status": status, "qwen4": to_qwen4, "classic": to_classic, "pack": set_pack, "engine": set_engine,
     "connections": sync_connections, "valves": sync_valves}[a.mode](a)


if __name__ == "__main__":
    main()
