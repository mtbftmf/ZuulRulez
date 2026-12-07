#!/usr/bin/env python3
"""
owui-prompt-lines.py — replace (or delete) single lines in the system prompts of Open WebUI personas,
leaving everything else in each prompt untouched. Python 3 stdlib only.

Use it when the same stale line (old engine, port or path) sits in many personas' system prompts;
owui-sync-flash.sh would overwrite whole prompts. With --user it edits your personal system prompt
instead (Settings → General → System Prompt, stored as ui.system in your user settings).

Rules file (JSON, default ~/.config/owui-prompt-lines.json; keep it out of the repo if it holds a
LAN address). Each rule replaces the first line whose text, after leading spaces, starts with "prefix" and
deletes later duplicates; "line": null deletes every matching line. "prefix" may be a list: any of them matches,
which renames a line (list the new prefix first, then the old ones). A replacement line must start with one of
its rule's prefixes, or the rule could never match its own output again and later runs would skip that line:
  [
    {"prefix": "- Scripts:",          "line": "- Scripts: ~/bin/ holds the stack scripts ..."},
    {"prefix": ["- UI:", "- API:"],   "line": "- UI: http://host:8080 (Open WebUI, LAN)"}
  ]
Example: m5/config/owui-prompt-lines.example.json

  export OWUI_TOKEN=...                       # session token or API key (see README)
  ~/bin/owui-prompt-lines.py                  # report: which personas carry each line, and what changes
  ~/bin/owui-prompt-lines.py --apply          # write the changes (backup of all models first)
  ~/bin/owui-prompt-lines.py --only flash-    # limit to model IDs containing this text
  ~/bin/owui-prompt-lines.py --user           # same rules on your personal system prompt (report)
  ~/bin/owui-prompt-lines.py --user --apply   # write it (backup of your settings first); then reload
                                              # every open Open WebUI tab before changing any setting,
                                              # or a stale tab can save the old prompt back

Env: OWUI_URL (default http://localhost:8080), OWUI_TOKEN (required).
"""
import argparse, json, os, sys, time, urllib.error, urllib.request

OWUI_URL = os.environ.get("OWUI_URL", "http://localhost:8080").rstrip("/")


def api(method, path, token, body=None):
    req = urllib.request.Request(OWUI_URL + path, method=method,
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def load_rules(path):
    try:
        with open(os.path.expanduser(path)) as f:
            rules = json.load(f)
    except FileNotFoundError:
        sys.exit(f"rules file not found: {path}  (see m5/config/owui-prompt-lines.example.json)")
    except json.JSONDecodeError as e:
        sys.exit(f"rules file is not valid JSON: {path}: {e}")
    if not isinstance(rules, list) or not rules:
        sys.exit("rules file must be a non-empty JSON list")
    for i, r in enumerate(rules):
        p = r.get("prefix") if isinstance(r, dict) else None
        prefixes = p if isinstance(p, list) else [p]
        if not prefixes or not all(isinstance(x, str) and x.strip() for x in prefixes) or "line" not in r \
                or not (r["line"] is None or isinstance(r["line"], str)):
            sys.exit(f"rule {i + 1}: needs a non-empty \"prefix\" (string or list of strings) and a \"line\" "
                     "(string or null)")
        if r["line"] is not None and "\n" in r["line"]:
            sys.exit(f"rule {i + 1}: \"line\" must be a single line")
        if r["line"] is not None and not any(r["line"].lstrip().startswith(x) for x in prefixes):
            sys.exit(f"rule {i + 1}: \"line\" does not start with its prefix {prefixes[0]!r}, so after one run the rule "
                     f"matches nothing. Use \"prefix\": [\"<new prefix>\", {prefixes[0]!r}] to rename a line.")
        r["prefixes"], r["prefix"] = prefixes, " | ".join(prefixes)
    return rules


def matches(rule, line):
    stripped = line.lstrip()
    return any(stripped.startswith(x) for x in rule["prefixes"])


def rewrite(prompt, rules):
    """Return (new_prompt, [(prefix, old_line, new_line_or_None)]) for lines that change.
    The first matching line of a rule is replaced; later matches of the same rule are removed."""
    out, changes, used = [], [], set()
    for line in prompt.split("\n"):
        rule = next((r for r in rules if matches(r, line)), None)
        if rule is None:
            out.append(line)
            continue
        if rule["line"] is None or rule["prefix"] in used:
            changes.append((rule["prefix"], line, None))
            continue
        used.add(rule["prefix"])
        if line != rule["line"]:
            changes.append((rule["prefix"], line, rule["line"]))
        out.append(rule["line"])
    return "\n".join(out), changes


def backup_path(stem):
    """~/<stem>-YYYYmmdd-HHMMSS.json, with -2, -3... if that name is taken."""
    base = os.path.expanduser(f"~/{stem}-{time.strftime('%Y%m%d-%H%M%S')}")
    path, n = base + ".json", 1
    while os.path.exists(path):
        n += 1
        path = f"{base}-{n}.json"
    return path


def user_prompt(token, rules, apply):
    """Apply the rules to ui.system in the signed-in user's settings."""
    try:
        settings = api("GET", "/api/v1/users/user/settings", token) or {}
    except urllib.error.HTTPError as e:
        sys.exit(f"settings read failed: HTTP {e.code} (token expired? sign in again)")
    except urllib.error.URLError as e:
        sys.exit(f"cannot reach {OWUI_URL}: {e.reason}")
    prompt = (settings.get("ui") or {}).get("system")
    if not isinstance(prompt, str) or not prompt:
        sys.exit("your personal system prompt (Settings → General → System Prompt) is empty")
    new_prompt, changes = rewrite(prompt, rules)
    for r in rules:
        n = sum(1 for l in prompt.split("\n") if matches(r, l))
        print(f"  {n:3}  {r['prefix']}")
    if not changes:
        print("\nYour personal system prompt already matches the rules.")
        return
    print("\nPersonal system prompt:")
    for prefix, old, new in changes:
        print(f"  - {short(old.strip())}")
        print(f"  + {short(new.strip())}" if new is not None else "  + (line removed)")
    if not apply:
        print("\nRe-run with --user --apply to write.")
        return
    backup = backup_path("owui-user-settings-backup")
    with open(backup, "x") as f:
        json.dump(settings, f)
    print(f"Backup: {backup}")
    settings["ui"] = dict(settings["ui"], system=new_prompt)
    try:
        api("POST", "/api/v1/users/user/settings/update", token, settings)
    except urllib.error.HTTPError as e:
        sys.exit(f"FAILED: HTTP {e.code} {e.read().decode('utf-8', 'ignore')[:200]}")
    print("Updated. Reload every open Open WebUI tab now (Cmd-Shift-R) before changing any setting.")


def short(s, n=110):
    return s if len(s) <= n else s[:n - 1] + "…"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rules", default="~/.config/owui-prompt-lines.json")
    ap.add_argument("--only", default="", help="only model IDs containing this text")
    ap.add_argument("--apply", action="store_true", help="write the changes (default: report only)")
    ap.add_argument("--user", action="store_true", help="edit your personal system prompt instead of personas")
    a = ap.parse_args()

    token = os.environ.get("OWUI_TOKEN", "")
    if not token:
        sys.exit("Set OWUI_TOKEN to an Open WebUI session token or API key")
    rules = load_rules(a.rules)
    if a.user:
        print("Lines found in your personal system prompt:")
        user_prompt(token, rules, a.apply)
        return

    try:
        resp = api("GET", "/api/v1/models/list", token)
    except urllib.error.HTTPError as e:
        sys.exit(f"model list failed: HTTP {e.code} (token expired? sign in again)")
    except urllib.error.URLError as e:
        sys.exit(f"cannot reach {OWUI_URL}: {e.reason}")
    models = resp if isinstance(resp, list) else (resp.get("items") or resp.get("data") or [])

    backup = backup_path("owui-models-backup")
    with open(backup, "x") as f:
        json.dump(resp, f)
    print(f"Backup: {backup}")

    seen = {r["prefix"]: 0 for r in rules}
    planned = done = 0
    for m in models:
        mid = m.get("id", "")
        if a.only and a.only not in mid:
            continue
        params = m.get("params") or {}
        prompt = params.get("system")
        if not isinstance(prompt, str) or not prompt:
            continue
        for r in rules:
            if any(matches(r, l) for l in prompt.split("\n")):
                seen[r["prefix"]] += 1
        new_prompt, changes = rewrite(prompt, rules)
        if not changes:
            continue
        print(f"\n{mid} ({m.get('name', '')}):")
        for prefix, old, new in changes:
            print(f"  - {short(old.strip())}")
            print(f"  + {short(new.strip())}" if new is not None else "  + (line removed)")
        planned += 1
        if a.apply:
            body = {k: v for k, v in m.items() if k not in ("created_at", "updated_at", "user", "user_id")}
            body["params"] = dict(params, system=new_prompt)
            try:
                api("POST", f"/api/v1/models/model/update?id={mid}", token, body)
                done += 1
                print("  done")
            except urllib.error.HTTPError as e:
                print(f"  FAILED: HTTP {e.code} {e.read().decode('utf-8', 'ignore')[:200]}")

    print("\nPersonas carrying each line:")
    for prefix, n in seen.items():
        print(f"  {n:3}  {prefix}")
    if a.apply:
        print(f"\nUpdated {done} of {planned} persona(s). Restore: {backup}")
    else:
        print(f"\n{planned} persona(s) would change. Re-run with --apply to write.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
