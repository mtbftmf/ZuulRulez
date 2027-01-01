#!/usr/bin/env bash
# flash-down.sh — stop Open WebUI, then the model agents (Flash and Gemma, or Qwen4 in qwen4 mode, on mlx-serve
# or Splash; both Qwen4 agents are stopped if loaded).
# Run: ~/bin/flash-down.sh            (STOP_OWUI=0 leaves Open WebUI running,
#                                      STOP_MLX=0 leaves the workhorse on :11234 running (Flash or Qwen4),
#                                      STOP_GEMMA=0 leaves Gemma's mlx-serve running)
set -euo pipefail

OWUI_LABEL="${OWUI_LABEL:-com.openwebui.serve}"
STOP_OWUI="${STOP_OWUI:-1}"
MLX_LABEL="${MLX_LABEL:-com.$USER.mlx-serve}"
STOP_MLX="${STOP_MLX:-1}"
GEMMA_LABEL="${GEMMA_LABEL:-com.$USER.mlx-serve-gemma}"
STOP_GEMMA="${STOP_GEMMA:-1}"
QWEN_LABEL="${QWEN_LABEL:-com.$USER.mlx-serve-qwen4}"
SPLASH_LABEL="${SPLASH_LABEL:-com.$USER.splash-qwen4}"

# Stop Open WebUI first so nothing sends requests to models as they unload.
if [[ "$STOP_OWUI" == 1 && -n "$OWUI_LABEL" ]]; then
  if sudo launchctl print "system/$OWUI_LABEL" >/dev/null 2>&1; then
    echo "→ Stopping Open WebUI ($OWUI_LABEL)"
    sudo launchctl bootout "system/$OWUI_LABEL" || true
  else
    echo "→ Open WebUI not running"
  fi
fi

# KeepAlive restarts mlx-serve if it is only killed, so take the agents out of launchd.
# flash-up.sh puts them back.
stop_agent() {
  if launchctl print "gui/$UID/$1" >/dev/null 2>&1; then
    echo "→ Stopping $2 ($1)"
    launchctl bootout "gui/$UID/$1" || true
  else
    echo "→ $2 not running"
  fi
}
if [[ "$(cat "$HOME/.config/macllm-stack/mode" 2>/dev/null)" == qwen4 ]] || launchctl print "gui/$UID/$QWEN_LABEL" >/dev/null 2>&1; then
  [[ "$STOP_MLX" == 1 ]] && stop_agent "$QWEN_LABEL" "Qwen4 mlx-serve"
fi
if launchctl print "gui/$UID/$SPLASH_LABEL" >/dev/null 2>&1; then
  [[ "$STOP_MLX" == 1 ]] && stop_agent "$SPLASH_LABEL" "Qwen4 Splash"
fi
[[ "$STOP_MLX" == 1 ]] && stop_agent "$MLX_LABEL" "Flash mlx-serve"
[[ "$STOP_GEMMA" == 1 ]] && stop_agent "$GEMMA_LABEL" "Gemma mlx-serve"

echo "→ Done."
top -l 1 -s 0 | grep PhysMem || true
