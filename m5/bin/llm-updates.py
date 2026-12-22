#!/usr/bin/env python3
"""Check every LLM stack component for updates. Read-only: it never installs anything.

  llm-updates.py                    check now and print a report
  llm-updates.py --notify           same, plus a macOS notification when something new appears
  llm-updates.py --install-weekly   run with --notify every Monday at 09:00 (a LaunchAgent)
  llm-updates.py --uninstall        remove that schedule

Checks: mlx-serve, Caddy, Open WebUI, macOS, your Qwen pack, and new Qwen models.
Exit code: 0 = all current, 1 = updates available, 2 = at least one check failed.
Overrides: LLM_PACK_REPO, LLM_PACK_DIR, LLM_OWUI_URL. Standard library only.
"""
import datetime
import hashlib
import json
import os
import plistlib
import re
import subprocess
import sys
import urllib.parse
import urllib.request

HOME = os.path.expanduser("~")
PACK_REPO = os.environ.get("LLM_PACK_REPO", "ddalcu/Qwen4-35B-A3B-MLX-Serve-8bit")
PACK_DIR = os.path.expanduser(os.environ.get("LLM_PACK_DIR", "~/.mlx-serve/packs/" + PACK_REPO.split("/")[1]))
OWUI_URL = os.environ.get("LLM_OWUI_URL", "http://127.0.0.1:8080")
STATE = os.path.join(HOME, ".local/state/llm-updates.json")
LABEL = "com.user.llm-updates"
PLIST = os.path.join(HOME, "Library/LaunchAgents", LABEL + ".plist")
LOG = os.path.join(HOME, "Library/Logs/llm-updates.log")
SECURITY = re.compile(r"\bsecurity\b|CVE-\d|GHSA-", re.I)
SKIP_MODEL = re.compile(r"FP8|GGUF|Image|ASR|TTS|Audio|Embedding|Reranker|Aligner|Drive", re.I)
DOC_FILE = re.compile(r"(\.md|\.png|\.jpe?g|\.gif|\.svg|\.gitattributes|\.gitignore|LICENSE.*)$", re.I)
FIRST_RUN_DAYS = 30


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "llm-updates", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def run(*cmd, timeout=30):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    return r.stdout + r.stderr


def ver(text):
    m = re.search(r"\d+\.\d+(?:\.\d+)*", text or "")
    if not m:
        raise ValueError("no version number found")
    return tuple(int(x) for x in m.group().split("."))


def dot(v):
    return ".".join(map(str, v))


def check_release(installed, repo, how):
    """Compare an installed version with every newer stable GitHub release."""
    have = ver(installed)
    newer = []
    for r in fetch(f"https://api.github.com/repos/{repo}/releases?per_page=50"):
        if r.get("draft") or r.get("prerelease"):
            continue
        try:
            v = ver(r["tag_name"])
        except ValueError:
            continue
        if v > have:
            newer.append((v, r))
    if not newer:
        return False, f"{dot(have)} is current", None
    newer.sort(key=lambda x: x[0])
    sec = [dot(v) for v, r in newer if SECURITY.search(r.get("body") or "")]
    msg = f"{dot(have)} -> {dot(newer[-1][0])} ({len(newer)} release{'s' * (len(newer) > 1)} behind)"
    if sec:
        msg += f"; notes mention security: {', '.join(sec)}"
    return True, msg, f"{how}\n{newer[-1][1].get('html_url', '')}"


def check_mlx(_):
    return check_release(run("mlx-serve", "--version"), "ddalcu/mlx-serve", "mlx-upgrade.sh")


def check_caddy(_):
    return check_release(run("caddy", "version"), "caddyserver/caddy", "caddy-upgrade.sh")


def check_owui(_):
    return check_release(str(fetch(OWUI_URL + "/api/version")["version"]), "open-webui/open-webui",
                         "your Open WebUI upgrade script")


def check_macos(_):
    out = run("softwareupdate", "-l", timeout=240)
    titles = [t.strip() for t in re.findall(r"Title:\s*([^,\n]+(?:,\s*Version:\s*[^,\n]+)?)", out)]
    if titles:
        return True, "; ".join(titles), "System Settings > General > Software Update"
    if "No new software" in out:
        return False, f"{run('sw_vers', '-productVersion').strip()} is current", None
    raise RuntimeError("softwareupdate gave no usable answer")


def git_blob(path):
    with open(path, "rb") as f:
        data = f.read()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def check_pack(_):
    """Compare local pack files with the published ones: exact for small files, by size for weights."""
    if not os.path.isdir(PACK_DIR):
        raise RuntimeError(f"pack folder not found: {PACK_DIR}")
    info = fetch(f"https://huggingface.co/api/models/{PACK_REPO}?blobs=true")
    diff, seen = [], 0
    for s in info.get("siblings", []):
        name = s["rfilename"]
        if DOC_FILE.search(name):
            continue
        seen += 1
        local = os.path.join(PACK_DIR, name)
        if not os.path.isfile(local):
            diff.append(name + " (missing locally)")
        elif s.get("size") is not None and os.path.getsize(local) != s["size"]:
            diff.append(name)
        elif not s.get("lfs") and s.get("blobId") and git_blob(local) != s["blobId"]:
            diff.append(name)
    if not seen:
        raise RuntimeError("no model files listed for " + PACK_REPO)
    when = (info.get("lastModified") or "")[:10]
    if diff:
        more = f" and {len(diff) - 4} more" if len(diff) > 4 else ""
        return True, f"{len(diff)} file(s) differ from the published pack ({when}): {', '.join(diff[:4])}{more}", \
            f"https://huggingface.co/{PACK_REPO}/commits/main"
    return False, f"matches the published pack ({when})", None


def check_models(state):
    """New Qwen releases, and new packs from the mlx-serve author, since the last run."""
    found = {}
    for q in ({"author": "Qwen"}, {"author": PACK_REPO.split("/")[0], "search": "Qwen"}):
        q.update(sort="createdAt", direction="-1", limit="40")
        for m in fetch("https://huggingface.co/api/models?" + urllib.parse.urlencode(q)):
            if not SKIP_MODEL.search(m["id"]):
                found[m["id"]] = m.get("createdAt", "")[:10]
    if not found:
        raise RuntimeError("Hugging Face returned no models")
    known = state.get("models")
    if known is None:
        since = (datetime.date.today() - datetime.timedelta(days=FIRST_RUN_DAYS)).isoformat()
        new = [m for m, d in found.items() if d >= since and m != PACK_REPO]
        label = f"in the last {FIRST_RUN_DAYS} days"
    else:
        new, label = [m for m in found if m not in known], "since the last check"
    state["models"] = sorted(set(known or []) | set(found))
    if not new:
        return False, f"nothing new {label}", None
    new.sort(key=lambda m: found[m], reverse=True)
    return True, f"{len(new)} new {label}: " + ", ".join(f"{m} ({found[m]})" for m in new[:6]), \
        "\n".join("https://huggingface.co/" + m for m in new[:6])


CHECKS = [("mlx-serve", check_mlx), ("Caddy", check_caddy), ("Open WebUI", check_owui),
          ("macOS", check_macos), ("Qwen pack", check_pack), ("New models", check_models)]


def load_state():
    try:
        with open(STATE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_state(state):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    tmp = STATE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, indent=1)
    os.replace(tmp, STATE)


def notify(title, text):
    subprocess.run(["osascript", "-e", "on run a", "-e",
                    "display notification (item 2 of a) with title (item 1 of a)", "-e", "end run",
                    title, text], capture_output=True, timeout=20)


def check_all(want_notify):
    state = load_state()
    updates, failed = {}, []
    print(f"LLM stack updates  {datetime.datetime.now():%Y-%m-%d %H:%M}\n")
    for name, fn in CHECKS:
        try:
            is_new, msg, how = fn(state)
        except Exception as e:
            failed.append(name)
            print(f"  ??      {name:<11} could not check: {e}")
            continue
        print(f"  {'UPDATE' if is_new else 'ok':<7} {name:<11} {msg}")
        if is_new:
            updates[name] = msg
            for line in filter(None, (how or "").splitlines()):
                print(f"{'':22}{line}")
    print(f"\n{len(updates)} update(s), {len(failed)} check(s) failed")
    if want_notify:
        told = state.get("notified", {})
        fresh = [n for n, m in updates.items() if told.get(n) != m]
        if fresh:
            notify("LLM stack: updates available", ", ".join(fresh) + ". Run llm-updates.py")
        gone = state.get("failed", [])
        repeat = [n for n in failed if n in gone]
        if repeat:
            notify("LLM stack: update check failing", ", ".join(repeat))
        state["notified"] = {**{n: told[n] for n in failed if n in told}, **updates}
        state["failed"] = failed
    save_state(state)
    return 2 if failed else 1 if updates else 0


def install():
    me = os.path.abspath(__file__)
    if "/Downloads/" in me:
        sys.exit("Move this script to its permanent home first; the schedule stores its path.")
    os.makedirs(os.path.dirname(PLIST), exist_ok=True)
    with open(PLIST, "wb") as f:
        plistlib.dump({
            "Label": LABEL, "ProgramArguments": [sys.executable, me, "--notify"],
            "StartCalendarInterval": {"Weekday": 1, "Hour": 9, "Minute": 0},
            "EnvironmentVariables": {"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"},
            "StandardOutPath": LOG, "StandardErrorPath": LOG}, f)
    dom = f"gui/{os.getuid()}"
    subprocess.run(["launchctl", "bootout", f"{dom}/{LABEL}"], capture_output=True)
    r = subprocess.run(["launchctl", "bootstrap", dom, PLIST], capture_output=True, text=True)
    if r.returncode:
        sys.exit("launchctl bootstrap failed: " + r.stderr.strip())
    print("Scheduled for Mondays at 09:00. Reports: ~/Library/Logs/llm-updates.log")


def uninstall():
    subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/{LABEL}"], capture_output=True)
    if os.path.exists(PLIST):
        os.unlink(PLIST)
    print("Schedule removed.")


if __name__ == "__main__":
    arg = sys.argv[1:]
    if arg == ["--install-weekly"]:
        install()
    elif arg == ["--uninstall"]:
        uninstall()
    elif arg in ([], ["--notify"]):
        sys.exit(check_all(bool(arg)))
    else:
        sys.exit(__doc__)
