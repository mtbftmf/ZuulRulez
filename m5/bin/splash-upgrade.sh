#!/usr/bin/env bash
# splash-upgrade.sh — upgrade (or roll back) the pinned Homebrew Splash that serves Qwen4, then check it.
#
# Usage (same as mlx-upgrade.sh, whose steps it runs with UPGRADE_FORMULA=incoai/tap/splash):
#   ~/bin/splash-upgrade.sh --check      report only: installed, pinned, latest, rollback anchor
#   ~/bin/splash-upgrade.sh              upgrade to the tap's latest stable (skips if already current)
#   ~/bin/splash-upgrade.sh 1.9.3        install a specific version (use this to roll back)
#
# Only while Qwen4 runs on Splash (llm-stack.py engine splash); otherwise only --check runs.
# Stops com.$USER.splash-qwen4, upgrades with the old keg kept, restarts it with flash-up.sh (Open WebUI
# untouched), re-pins, then runs llm-compat.py against :11234. A FAIL there means: roll back with the version
# printed above, or go back to mlx-serve with llm-stack.py engine mlx-serve. The long-context loop check is
# separate and slow (about 5 min, the live server stopped):
#   STOP_OWUI=0 ~/bin/flash-down.sh && ENGINE=splash TRIAL_TESTS=only ... model-trial.sh (HANDOFF 3a)
# Logs: ~/Library/Logs/splash-upgrade/.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
export UPGRADE_FORMULA="incoai/tap/splash"
export UPGRADE_LOG_DIR="$HOME/Library/Logs/splash-upgrade"
"$HERE/mlx-upgrade.sh" "$@"
case "${1:-}" in --check|-h|--help) exit 0 ;; esac
echo "→ llm-compat.py against http://127.0.0.1:11234/v1"
"$HERE/llm-compat.py" --url http://127.0.0.1:11234/v1
