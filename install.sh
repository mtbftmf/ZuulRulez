#!/usr/bin/env zsh
# install.sh — link this repo's M5 scripts into ~/bin and (optionally) install the login LaunchAgent.
# Default is a dry run: it only prints what it would do.
#   ./install.sh            dry run
#   ./install.sh --apply    link scripts into ~/bin (existing files are moved to *.bak-YYYYMMDD)
#                           A real file in ~/bin that differs from the repo copy is never replaced (printed as
#                           "differs"); only byte-identical real files are converted to links.
#   ./install.sh --apply --launchd   also render and load the LaunchAgents in m5/launchd/
#                                    (com.$USER.flash-up, com.$USER.mlx-serve, com.$USER.mlx-serve-gemma,
#                                    com.$USER.m5-health-watch, com.$USER.m5-airplay-log,
#                                    com.$USER.log-trim)
#   LaunchDaemons in m5/launchd/system/ (com.user.m5-wired-limit) are deliberately NOT handled here: they
#   need root and the system/ domain, so render and install that one by hand.
set -euo pipefail
REPO="${0:A:h}"
APPLY=0; LAUNCHD=0
for a in "$@"; do
  case "$a" in --apply) APPLY=1;; --launchd) LAUNCHD=1;; *) echo "unknown option $a" >&2; exit 1;; esac
done
run() { if (( APPLY )); then "$@"; else print -r -- "would run: $*"; fi }
stamp=$(date +%Y%m%d)

mkdir -p "$HOME/bin"
for f in "$REPO"/m5/bin/*; do
  [[ -f "$f" ]] || continue   # skip __pycache__ and any other non-file in m5/bin/
  dest="$HOME/bin/${f:t}"
  if [[ -L "$dest" && "$(readlink "$dest")" == "$f" ]]; then print "ok      ${f:t}"; continue; fi
  if [[ -f "$dest" && ! -L "$dest" ]] && ! cmp -s "$f" "$dest"; then
    print "differs  ${f:t} (live copy kept; compare by hand, link it yourself if that is intended)"; continue
  fi
  [[ -e "$dest" || -L "$dest" ]] && run mv "$dest" "$dest.bak-$stamp"
  run ln -s "$f" "$dest"
  run chmod +x "$f"
done

if (( LAUNCHD )); then
#   Non-recursive on purpose: m5/launchd/system/ holds root-only daemons that must not become GUI agents.
  for tpl in "$REPO"/m5/launchd/*.plist.template; do
    name="${${tpl:t}%.plist.template}"
    label="com.$USER.$name"
    if [[ "$name" == (mlx-serve|mlx-serve-gemma) && "$(cat "$HOME/.config/macllm-stack/mode" 2>/dev/null)" == qwen4 ]]; then
      print "skip    $label (stack mode qwen4; llm-stack.py classic loads it)"; continue
    fi
    plist="$HOME/Library/LaunchAgents/$label.plist"
    tmp=$(mktemp)
    sed -e "s|__USER__|$USER|g" -e "s|__HOME__|$HOME|g" "$tpl" > "$tmp"
    if [[ -f "$plist" ]] && cmp -s "$tmp" "$plist"; then
      print "ok      $label (unchanged)"
    else
      [[ -f "$plist" ]] && { print "diff vs installed:"; diff "$plist" "$tmp" || true; }
      run launchctl bootout "gui/$UID/$label" 2>/dev/null || true
      run sleep 5
      [[ -f "$plist" ]] && run cp "$plist" "$plist.bak-$stamp"
      run cp "$tmp" "$plist"
      run launchctl bootstrap "gui/$UID" "$plist"
    fi
    rm -f "$tmp"
  done
fi
(( APPLY )) || print "\nDry run only. Re-run with --apply."
