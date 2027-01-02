#!/bin/bash
# model-trial.sh: try a candidate MLX model next to the running stack, then remove it.
#
#   ~/bin/model-trial.sh rarevector/Swift-1.5-Qwen3.8-27B-VectorCut-MLX-4bit
#
# Steps: download the repo into ~/llm-trial/<name> (its own folder, not the shared Hugging Face cache,
# so deleting it frees the space) -> stop Gemma (Flash + Gemma + a 15-25 GB candidate would pass the
# 112 GiB GPU limit) -> start a second mlx-serve on 127.0.0.1:11236 -> llm-bench -> llm-compare grade
# (base tier once, hard tier HARD_RUNS times) -> grade-diff against Flash's baselines -> stop the
# candidate, delete its folder, start Gemma again. Flash and Open WebUI stay up throughout; Auto's
# Gemma route is down while the trial runs.
#
# Engines: ENGINE=mlx-serve (default) or ENGINE=mometal (github.com/tinjakr/mometal, built from source into
#   ~/llm-trial/mometal-src at MOMETAL_REF (branch, tag or commit; default main) and removed afterwards, with a
#   disk prefix cache in ~/llm-trial/mometal-cache (MOMETAL_CACHE=0 turns it off); GPU-only: --ane-models off,
#   because its Neural Engine mode needs SIP disabled). DRAFT_REPO=owner/repo adds a DFlash drafter to either
#   engine (mlx-serve --drafter, mometal --dflash); with a drafter, mlx-serve gets no --mtp.
#   ENGINE=dankattn (github.com/Dankpaws/DankAttn at DANKATTN_REF, default main) builds the engine and a
#   Python 3.11+ venv inside ~/llm-trial/dankattn-src and serves a DankAttn pack (manifest.json, not MLX), e.g.
#   ENGINE=dankattn model-trial.sh Dankpaws/Qwen4-35B-A3B-DankAttn-w4g64. Qwen4 templates accept reasoning
#   effort xhigh/high/low/off only, so grading uses TRIAL_EFFORT=high there (DankAttn maps OpenAI medium to high).
#   TRIAL_PIP_PINS (default "opentelemetry-api<1.46": 1.46.0, released 2026-12-04, breaks FastAPI's telemetry and
#   every request then fails with HTTP 500) is installed after its requirements; set it empty once fixed upstream.
#   TRIAL_LOAD_TIMEOUT=600 seconds to wait for a model; a server answering HTTP 5xx for 30 s stops the trial early.
#   ENGINE=splash serves an MLX or GGUF folder with Splash (github.com/incoai/splash, Homebrew incoai/tap/splash).
#   It needs DRAFT_REPO (its DFlash2 draft, e.g. RadixArk/Qwen4-35B-A3B-Dflash2) so the draft stays in ~/llm-trial;
#   SPLASH_DATA_DIR points at ~/llm-trial/splash-data. A GGUF repo works on Splash only: TRIAL_INCLUDE picks the files
#   (space-separated globs, e.g. TRIAL_INCLUDE="*Q8_0* *mmproj*"), the trial serves the one GGUF target with
#   --model-dir and its BF16/F16/F32 mmproj with --mmproj (without one, text only and the vision tier fails).
#   mlx-serve also takes a GGUF repo: it serves the target with its llama.cpp engine (TRIAL_MLX_GGUF=1: its experimental
#   MLX path), drafting with the GGUF's own MTP head or an mtp-*.gguf beside it if TRIAL_INCLUDE fetched one.
#   TRIAL_LOOP_REPO=sliderforthewin/Looped-Qwen4-35B-A3B (Splash only) downloads TRIAL_LOOP_INCLUDE (default "mlx/*")
#   and serves with --loop-adapter <the folder holding loop_adapter_mlx.json>; several such folders need
#   TRIAL_LOOP_MATCH=<text in the wanted folder's path>. Labels get "-loop-<folder>" unless TRIAL_TAG is set. If Splash was not installed, the trial installs it and
#   uninstalls it (and the tap) afterwards, unless KEEP=1.
#   Same model on two engines:  KEEP=1 DRAFT_REPO=d/r model-trial.sh m/r, then ENGINE=mometal DRAFT_REPO=d/r model-trial.sh m/r
# Settings (environment): TRIAL_DL_TRIES=3  TRIAL_PORT=11236  TRIAL_CTX=131072  HARD_RUNS=3  MTP=1 (0 = no --mtp)
#   KEEP=1 keeps the download for another run   STOP_GEMMA=0 leaves Gemma running (watch memory)
#   STOP_FLASH=1 also stops Flash for the trial (both models unloaded; Open WebUI stays up but has no models)
#   BASELINE=mlx-26.12 (Flash on 26.12.2; grade-diff compares with BASELINE and BASELINE-hard)
#   TRIAL_TESTS=bench runs llm-bench only (no grading); TRIAL_TESTS=vision runs only the vision tier (13 image
#   tasks, VISION_RUNS=3 runs, no bench) and compares with VISION_BASELINE=gemma-vision; TRIAL_TESTS=chat runs only
#   the 12-turn chat (CHAT_RUNS=3) against CHAT_BASELINE=mlx-26.12-chat; TRIAL_TESTS=full runs everything (bench,
#   base, hard, vision, chat, long). TRIAL_TESTS=long runs the three ~110K-token codebase tasks (LONG_RUNS=3)
#   against LONG_BASELINE=mlx-26.12-long. Grade the baselines first, with both models up:
#   llm-compare.py grade --label gemma-vision --url http://127.0.0.1:11235/v1 --model gemma-4-26b-a4b-it-qat --tier vision --runs 3
#   llm-compare.py grade --label mlx-26.12-chat --url http://127.0.0.1:11234/v1 --tier chat --runs 3
#   llm-compare.py grade --label mlx-26.12-long --url http://127.0.0.1:11234/v1 --tier long --runs 3
#   Every graded run flags thinking loops ([LOOP xN]) and saves each reply's reasoning tail.
#   TRIAL_SWEEP=32768 adds a long-prompt prefill sweep
#   TRIAL_TESTS=compat runs only llm-compat.py against the trial server (model id, thinking on/off, tools, images)
#   TRIAL_TESTS=only runs llm-bench, then only the tasks in TRIAL_ONLY (default hard-ctx-100k, the ~116K lookup)
#   ONLY_RUNS=6 times, compared with ONLY_BASELINE if set (a label graded with the same --only and --runs)
#   TRIAL_TAG=metal3 is appended to the result labels, for A/B runs of the same model and engine
#   TRIAL_SERVE_ARGS="--kv-format bf16" appends server flags (space-separated, any engine), for A/B runs of one setting
#   Other variables (e.g. MOMETAL_DISABLE_METAL4=1) reach the server unchanged
# Remove a kept download:  ~/bin/model-trial.sh --remove <name>   (names are listed in ~/llm-trial)
# Log: ~/Library/Logs/model-trial/<name>-<time>.log
set -uo pipefail

PORT="${TRIAL_PORT:-11236}"; CTX="${TRIAL_CTX:-131072}"; HARD_RUNS="${HARD_RUNS:-3}"
MTP="${MTP:-1}"; KEEP="${KEEP:-0}"; STOP_GEMMA="${STOP_GEMMA:-1}"; STOP_FLASH="${STOP_FLASH:-0}"; BASELINE="${BASELINE:-mlx-26.12}"
TRIAL_DIR="${TRIAL_DIR:-$HOME/llm-trial}"; LOG_DIR="${TRIAL_LOG_DIR:-$HOME/Library/Logs/model-trial}"
BIN="${TRIAL_BIN:-$HOME/bin}"
SERVE_BIN="${SERVE_BIN:-$(brew --prefix 2>/dev/null)/opt/mlx-serve/bin/mlx-serve}"
HF_BIN="${HF_BIN:-$(command -v hf || command -v huggingface-cli || true)}"
GEMMA_URL="${GEMMA_URL:-http://127.0.0.1:11235}"
ENGINE="${ENGINE:-mlx-serve}"; DRAFT_REPO="${DRAFT_REPO:-}"
MOMETAL_GIT="${MOMETAL_GIT:-https://github.com/tinjakr/mometal}"; MOMETAL_REF="${MOMETAL_REF:-main}"
MOMETAL_CACHE="${MOMETAL_CACHE:-1}"
DANKATTN_GIT="${DANKATTN_GIT:-https://github.com/Dankpaws/DankAttn}"; DANKATTN_REF="${DANKATTN_REF:-main}"
TRIAL_EFFORT="${TRIAL_EFFORT:-}"
TRIAL_PIP_PINS="${TRIAL_PIP_PINS-opentelemetry-api<1.46}"; TRIAL_LOAD_TIMEOUT="${TRIAL_LOAD_TIMEOUT:-600}"
TRIAL_INCLUDE="${TRIAL_INCLUDE:-}"; TRIAL_LOOP_REPO="${TRIAL_LOOP_REPO:-}"; TRIAL_LOOP_INCLUDE="${TRIAL_LOOP_INCLUDE:-mlx/*}"
TRIAL_LOOP_MATCH="${TRIAL_LOOP_MATCH:-}"; TRIAL_TESTS="${TRIAL_TESTS:-all}"; VISION_RUNS="${VISION_RUNS:-3}"; VISION_BASELINE="${VISION_BASELINE:-gemma-vision}";
CHAT_RUNS="${CHAT_RUNS:-3}"; CHAT_BASELINE="${CHAT_BASELINE:-mlx-26.12-chat}";
LONG_RUNS="${LONG_RUNS:-3}"; LONG_BASELINE="${LONG_BASELINE:-mlx-26.12-long}"; TRIAL_SWEEP="${TRIAL_SWEEP:-}"; TRIAL_TAG="${TRIAL_TAG:-}"
TRIAL_ONLY="${TRIAL_ONLY:-hard-ctx-100k}"; ONLY_RUNS="${ONLY_RUNS:-6}"; ONLY_BASELINE="${ONLY_BASELINE:-}"

die() { echo "error: $*" >&2; exit 1; }
tilde() { local s="$1" t='~'; echo "${s//"$HOME"/$t}"; }

if [[ "${1:-}" == "--remove" ]]; then
  [[ -n "${2:-}" && "$2" != */* ]] || die "usage: $(basename "$0") --remove <name>"
  [[ -d "$TRIAL_DIR/$2" ]] || die "nothing at $(tilde "$TRIAL_DIR/$2")"
  du -sh "$TRIAL_DIR/$2"; rm -rf "${TRIAL_DIR:?}/$2" && echo "removed $(tilde "$TRIAL_DIR/$2")"; exit 0
fi
REPO="${1:-}"
[[ "$REPO" == */* && "$REPO" != *" "* ]] || die "usage: $(basename "$0") owner/repo   (or --remove <name>)"
case "$ENGINE" in mlx-serve|mometal|dankattn|splash) ;; *) die "ENGINE must be mlx-serve, mometal, dankattn or splash";; esac
[[ "$ENGINE" != splash || -n "$DRAFT_REPO" ]] || die "ENGINE=splash needs DRAFT_REPO (e.g. RadixArk/Qwen4-35B-A3B-Dflash2)"
[[ -z "$TRIAL_LOOP_REPO" || "$ENGINE" == splash ]] || die "TRIAL_LOOP_REPO needs ENGINE=splash (--loop-adapter)"
[[ -n "$TRIAL_EFFORT" ]] || { [[ "$ENGINE" == dankattn ]] && TRIAL_EFFORT=high || TRIAL_EFFORT=medium; }
case "$TRIAL_TESTS" in all|bench|vision|chat|long|full|only|compat) ;; *) die "TRIAL_TESTS must be all, bench, vision, chat, long, full, only or compat";; esac
[[ "$ONLY_RUNS" =~ ^[1-9][0-9]*$ ]] || die "ONLY_RUNS must be a positive number"
[[ -z "$TRIAL_SWEEP" || "$TRIAL_SWEEP" =~ ^[0-9,]+$ ]] || die "TRIAL_SWEEP must be token counts, e.g. 32768"
[[ -z "$TRIAL_TAG" || "$TRIAL_TAG" =~ ^[A-Za-z0-9._-]+$ ]] || die "TRIAL_TAG: letters, digits, . _ - only"
[[ -z "$DRAFT_REPO" || ( "$DRAFT_REPO" == */* && "$DRAFT_REPO" != *" "* ) ]] || die "DRAFT_REPO must be owner/repo"
NAME="${REPO##*/}"; DIR="$TRIAL_DIR/$NAME"; URL="http://127.0.0.1:$PORT"
DRAFT_DIR=""; [[ -n "$DRAFT_REPO" ]] && DRAFT_DIR="$TRIAL_DIR/${DRAFT_REPO##*/}"
LOOP_ROOT=""; LOOP_DIR=""; [[ -n "$TRIAL_LOOP_REPO" ]] && LOOP_ROOT="$TRIAL_DIR/${TRIAL_LOOP_REPO##*/}"
SRC_DIR="$TRIAL_DIR/mometal-src"; CACHE_DIR="$TRIAL_DIR/mometal-cache"
[[ "$ENGINE" == dankattn ]] && SRC_DIR="$TRIAL_DIR/dankattn-src"
[[ "$ENGINE" == splash ]] && SRC_DIR="$TRIAL_DIR/splash-data"
mkdir -p "$LOG_DIR" "$TRIAL_DIR"
LOG="$LOG_DIR/$NAME-$ENGINE-$(date +%Y%m%d-%H%M%S).log"; SERVE_LOG="${LOG%.log}.serve.log"
exec > >(tee -a "$LOG") 2>&1

if [[ "$ENGINE" == mlx-serve ]]; then
  [[ -x "$SERVE_BIN" ]] || die "mlx-serve not found at $SERVE_BIN"
elif [[ "$ENGINE" == splash ]]; then
  command -v brew >/dev/null || die "Homebrew not found"
elif [[ "$ENGINE" == dankattn ]]; then
  command -v git >/dev/null || die "git not found"
  xcode-select -p >/dev/null 2>&1 || die "Xcode command line tools not found (xcode-select --install)"
  PY311=""
  for c in python3.13 python3.12 python3.11 /opt/homebrew/bin/python3 python3; do
    command -v "$c" >/dev/null 2>&1 || continue
    "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null && { PY311="$(command -v "$c")"; break; }
  done
  [[ -n "$PY311" ]] || die "DankAttn needs Python 3.11+ (brew install python@3.12)"
else
  command -v cmake >/dev/null || die "cmake not found (brew install cmake)"
  command -v git >/dev/null || die "git not found"
  xcode-select -p >/dev/null 2>&1 || die "Xcode command line tools not found (xcode-select --install)"
fi
[[ -n "$HF_BIN" ]] || die "hf CLI not found (brew install huggingface-cli, or pip install -U huggingface_hub)"
command -v python3 >/dev/null || die "python3 not found"
if curl -fsS -m 3 "$URL/v1/models" >/dev/null 2>&1; then die "something already answers on $URL; set TRIAL_PORT"; fi
free_gb=$(df -g "$TRIAL_DIR" 2>/dev/null | awk 'NR==2{print $4}')
[[ -z "$free_gb" || "$free_gb" -ge 40 ]] || die "only ${free_gb} GB free on the trial disk; need about 40"

DL_FAILED=""; SERVE_PID=""; GEMMA_STOPPED=0; FLASH_STOPPED=0; SPLASH_INSTALLED=0; SPLASH_TAPPED=0
cleanup() {
  local rc=$?
  trap - EXIT INT TERM HUP
  if [[ -n "$SERVE_PID" ]] && kill -0 "$SERVE_PID" 2>/dev/null; then
    echo "→ Stopping the trial server (pid $SERVE_PID)"
    pkill -TERM -P "$SERVE_PID" 2>/dev/null || true   # DankAttn's front end runs the engine as a child
    kill "$SERVE_PID" 2>/dev/null
    for _ in $(seq 1 60); do kill -0 "$SERVE_PID" 2>/dev/null || break; sleep 1; done
    kill -9 "$SERVE_PID" 2>/dev/null || true
  fi
  if [[ "$ENGINE" == dankattn ]]; then pkill -f "$SRC_DIR/build/dankattn" 2>/dev/null || true; fi
  if [[ "$SPLASH_INSTALLED" == 1 && "$KEEP" != 1 ]]; then
    echo "→ Uninstalling Splash (the trial installed it)"
    brew uninstall --formula splash >/dev/null 2>&1 || echo "  brew uninstall splash failed; remove it by hand"
    [[ "$SPLASH_TAPPED" == 1 ]] && { brew untap incoai/tap >/dev/null 2>&1 || true; }
  elif [[ "$SPLASH_INSTALLED" == 1 ]]; then
    echo "  kept Splash (KEEP=1); remove later with: brew uninstall --formula splash$([[ "$SPLASH_TAPPED" == 1 ]] && echo " && brew untap incoai/tap")"
  fi
  local d
  for d in "$DIR" "$DRAFT_DIR" "$LOOP_ROOT" "$([[ "$ENGINE" != mlx-serve ]] && echo "$SRC_DIR")" "$([[ "$ENGINE" == mometal ]] && echo "$CACHE_DIR")"; do
    [[ -n "$d" && -d "$d" ]] || continue
    if [[ "$d" == "$DL_FAILED" ]]; then
      echo "  kept the partial download $(tilde "$d") ($(du -sh "$d" 2>/dev/null | cut -f1)): the same command resumes it;"
      echo "  remove it with: $(basename "$0") --remove ${d##*/}"
    elif [[ "$KEEP" != 1 ]]; then
      echo "→ Removing $(tilde "$d") ($(du -sh "$d" 2>/dev/null | cut -f1))"; rm -rf "${d:?}"
    else
      echo "  kept $(tilde "$d"); remove later with: $(basename "$0") --remove ${d##*/}"
    fi
  done
  if [[ "$GEMMA_STOPPED" == 1 || "$FLASH_STOPPED" == 1 ]]; then
    echo "→ Starting the stopped model(s) again"
    OWUI_LABEL= "$BIN/flash-up.sh" | sed 's/^/  /'
  fi
  echo "log: $(tilde "$LOG")"
  exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM HUP

# hf_get DIR REPO [hf download options]: up to TRIAL_DL_TRIES attempts (default 3), resuming each time; attempts
# after the first set HF_HUB_DISABLE_XET=1 (plain HTTPS), since Xet transfers can fail mid-file ("CAS Client
# Error ... error decoding response body", Dec 23, 35 of ~61 GB in). A download that still fails is kept, not
# removed, so running the same command again resumes it.
hf_get() {
  local dest="$1" repo="$2"; shift 2
  local n tries="${TRIAL_DL_TRIES:-3}"
  for (( n = 1; n <= tries; n++ )); do
    if (( n == 1 )); then
      "$HF_BIN" download "$repo" --local-dir "$dest" "$@" >/dev/null && return 0
    else
      echo "  retry $n of $tries over plain HTTPS (HF_HUB_DISABLE_XET=1)"
      HF_HUB_DISABLE_XET=1 "$HF_BIN" download "$repo" --local-dir "$dest" "$@" >/dev/null && return 0
    fi
    (( n < tries )) && sleep 10
  done
  DL_FAILED="$dest"
  return 1
}

echo "→ Downloading $REPO to $(tilde "$DIR") (resumes if interrupted)${TRIAL_INCLUDE:+, only: $TRIAL_INCLUDE}"
if [[ -n "$TRIAL_INCLUDE" ]]; then
  read -r -a PATS <<<"$TRIAL_INCLUDE"          # read, not word-splitting: the globs must reach hf unexpanded
  for p in "${PATS[@]}"; do                     # one call per pattern: hf and huggingface-cli parse --include differently
    hf_get "$DIR" "$REPO" --include "$p" || die "download of $p failed"
  done
else
  hf_get "$DIR" "$REPO" || die "download failed"
fi
du -sh "$DIR" | sed 's/^/  /'
GGUF=""; MMPROJ=""
# Not targets: vision projectors (mmproj-*) and MTP draft heads shipped beside the model (mtp-*; Splash drafts with DFlash2)
gguf_targets() { find "$DIR" -name '*.gguf' ! -iname '*mmproj*' ! -iname 'mtp-*' ! -iname '*-mtp.gguf' "$@"; }
if [[ -n "$(gguf_targets -print -quit 2>/dev/null)" ]]; then
  [[ "$ENGINE" == splash || "$ENGINE" == mlx-serve ]] || die "$REPO is a GGUF repo: only ENGINE=splash or mlx-serve serves GGUF"
  targets=$(gguf_targets | sed -E 's/-[0-9]{5}-of-[0-9]{5}\.gguf$/.gguf/' | sort -u)
  [[ $(wc -l <<<"$targets") -eq 1 ]] || die "several GGUF targets in $(tilde "$DIR"); pick one with TRIAL_INCLUDE (e.g. \"*Q8_0* *mmproj*\"):
$(sed "s|$HOME|~|; s/^/  /" <<<"$targets")"
  GGUF=$(gguf_targets | sort | head -1)
  for want in bf16 f16 f32; do
    MMPROJ=$(find "$DIR" -iname '*mmproj*.gguf' -iname "*$want*" | sort | head -1)
    [[ -n "$MMPROJ" ]] && break
  done
  echo "  GGUF: $(tilde "$GGUF")"
  if [[ -n "$MMPROJ" ]]; then echo "  mmproj: $(tilde "$MMPROJ")"; else echo "  mmproj: none (text only; the vision tier will fail)"; fi
elif [[ "$ENGINE" == dankattn ]]; then
  [[ -f "$DIR/manifest.json" ]] || die "no manifest.json at the repo root; is this a DankAttn pack?"
else
  [[ -f "$DIR/config.json" ]] || die "no config.json at the repo root; is this an MLX model folder?"
fi
if [[ -n "$DRAFT_REPO" ]]; then
  echo "→ Downloading drafter $DRAFT_REPO to $(tilde "$DRAFT_DIR")"
  hf_get "$DRAFT_DIR" "$DRAFT_REPO" || die "drafter download failed"
  du -sh "$DRAFT_DIR" | sed 's/^/  /'
fi
if [[ -n "$TRIAL_LOOP_REPO" ]]; then
  echo "→ Downloading loop adapter $TRIAL_LOOP_REPO ($TRIAL_LOOP_INCLUDE) to $(tilde "$LOOP_ROOT")"
  hf_get "$LOOP_ROOT" "$TRIAL_LOOP_REPO" --include "$TRIAL_LOOP_INCLUDE" || die "loop adapter download failed"
  loops=$(find "$LOOP_ROOT" -name loop_adapter_mlx.json -not -path '*/.cache/*' -exec dirname {} \; | sort)
  [[ -n "$TRIAL_LOOP_MATCH" ]] && loops=$(grep -F -- "$TRIAL_LOOP_MATCH" <<<"$loops" || true)
  [[ -n "$loops" ]] || die "no loop_adapter_mlx.json under $(tilde "$LOOP_ROOT")${TRIAL_LOOP_MATCH:+ matching $TRIAL_LOOP_MATCH} (try TRIAL_LOOP_INCLUDE)"
  [[ $(wc -l <<<"$loops") -eq 1 ]] || die "several loop adapters; pick one with TRIAL_LOOP_MATCH:
$(sed "s|$HOME|~|; s/^/  /" <<<"$loops")"
  LOOP_DIR="$loops"
  echo "  loop adapter: $(tilde "$LOOP_DIR") ($(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(", ".join(f"{k}={d[k]}" for k in d if isinstance(d[k], (int, str)) and len(str(d[k])) < 40)[:160])' "$LOOP_DIR/loop_adapter_mlx.json" 2>/dev/null))"
fi
if [[ "$ENGINE" == mometal ]]; then
  echo "→ Building mometal ($MOMETAL_REF) in $(tilde "$SRC_DIR")"
  if [[ ! -d "$SRC_DIR/.git" ]]; then
    git clone -q --filter=blob:none "$MOMETAL_GIT" "$SRC_DIR" || die "clone failed"
  fi
  git -C "$SRC_DIR" fetch -q origin 2>/dev/null || true
  git -C "$SRC_DIR" checkout -q --detach "$MOMETAL_REF" 2>/dev/null \
    || git -C "$SRC_DIR" checkout -q --detach "origin/$MOMETAL_REF" 2>/dev/null \
    || die "no branch, tag or commit $MOMETAL_REF in $MOMETAL_GIT"
  echo "  commit $(git -C "$SRC_DIR" log -1 --format='%h %ad %s' --date=short)"
  ( cd "$SRC_DIR" && cmake -B build -DCMAKE_BUILD_TYPE=Release >/dev/null && cmake --build build -j >/dev/null ) \
    || die "mometal build failed (rerun with KEEP=1 and look in $(tilde "$SRC_DIR"))"
  SERVE_BIN="$SRC_DIR/build/mometal"
  [[ -x "$SERVE_BIN" ]] || die "build finished but $SERVE_BIN is missing"
fi
if [[ "$ENGINE" == splash ]]; then
  if ! command -v splash >/dev/null 2>&1; then
    echo "→ Installing Splash (brew install incoai/tap/splash; removed afterwards)"
    brew tap | grep -qx 'incoai/tap' || SPLASH_TAPPED=1
    SPLASH_INSTALLED=1
    HOMEBREW_NO_AUTO_UPDATE=1 brew install incoai/tap/splash >/dev/null || die "brew install incoai/tap/splash failed"
  fi
  SERVE_BIN="$(command -v splash)"
  echo "  $("$SERVE_BIN" --version 2>/dev/null | head -1)"
  export SPLASH_DATA_DIR="$SRC_DIR"; mkdir -p "$SRC_DIR"
fi
if [[ "$ENGINE" == dankattn ]]; then
  echo "→ Building DankAttn ($DANKATTN_REF) in $(tilde "$SRC_DIR")"
  if [[ ! -d "$SRC_DIR/.git" ]]; then
    git clone -q --filter=blob:none "$DANKATTN_GIT" "$SRC_DIR" || die "clone failed"
  fi
  git -C "$SRC_DIR" fetch -q origin 2>/dev/null || true
  git -C "$SRC_DIR" checkout -q --detach "$DANKATTN_REF" 2>/dev/null \
    || git -C "$SRC_DIR" checkout -q --detach "origin/$DANKATTN_REF" 2>/dev/null \
    || die "no branch, tag or commit $DANKATTN_REF in $DANKATTN_GIT"
  echo "  commit $(git -C "$SRC_DIR" log -1 --format='%h %ad %s' --date=short)"
  ( cd "$SRC_DIR" && sh build.sh >/dev/null ) || die "DankAttn build failed (rerun with KEEP=1 and look in $(tilde "$SRC_DIR"))"
  [[ -x "$SRC_DIR/build/dankattn" ]] || die "build finished but $SRC_DIR/build/dankattn is missing"
  if [[ ! -x "$SRC_DIR/.venv/bin/python" ]]; then
    "$PY311" -m venv "$SRC_DIR/.venv" || die "venv failed"
    "$SRC_DIR/.venv/bin/pip" install --quiet --upgrade pip >/dev/null
    "$SRC_DIR/.venv/bin/pip" install --quiet -r "$SRC_DIR/requirements.txt" || die "pip install failed"
  fi
  if [[ -n "$TRIAL_PIP_PINS" ]]; then
    # shellcheck disable=SC2086
    "$SRC_DIR/.venv/bin/pip" install --quiet $TRIAL_PIP_PINS || die "pip pin ($TRIAL_PIP_PINS) failed"
  fi
  echo "  $("$SRC_DIR/.venv/bin/pip" list 2>/dev/null | awk '/^(fastapi|opentelemetry-api|uvicorn) /{printf "%s %s  ", $1, $2}')"
  echo "  python $("$SRC_DIR/.venv/bin/python" -V 2>&1 | cut -d' ' -f2)"
  SERVE_BIN="$SRC_DIR/.venv/bin/python"
fi

if [[ "$STOP_FLASH" == 1 ]]; then
  echo "→ Stopping Flash and Gemma for the trial (both models unloaded)"
  STOP_OWUI=0 "$BIN/flash-down.sh" | sed 's/^/  /'
  FLASH_STOPPED=1; GEMMA_STOPPED=1
elif [[ "$STOP_GEMMA" == 1 ]] && curl -fsS -m 3 "$GEMMA_URL/v1/models" >/dev/null 2>&1; then
  echo "→ Stopping Gemma for the trial (memory headroom)"
  STOP_MLX=0 STOP_OWUI=0 "$BIN/flash-down.sh" | sed 's/^/  /'
  GEMMA_STOPPED=1
fi

if [[ "$ENGINE" == mlx-serve ]]; then
  ARGS=(--model "${GGUF:-$DIR}" --host 127.0.0.1 --port "$PORT" --ctx-size "$CTX" --max-concurrent 1 --metrics)
  if [[ -n "$GGUF" ]]; then
    # GGUF: mlx-serve's llama.cpp engine (--engine auto), MTP from the file's own head or an mtp-*.gguf beside it
    # (--llama-mtp-drafts, on by default); TRIAL_MLX_GGUF=1 tries its experimental native MLX path instead
    [[ "${TRIAL_MLX_GGUF:-0}" == 1 ]] && ARGS+=(--mlx-gguf)
    if [[ -n "$MMPROJ" ]] && "$SERVE_BIN" --help 2>&1 | grep -q -- '--mmproj'; then ARGS+=(--mmproj "$MMPROJ")
    elif [[ -n "$MMPROJ" ]]; then echo "  (this mlx-serve has no --mmproj; it may find $(basename "$MMPROJ") beside the model, or serve text only)"; fi
  elif [[ -n "$DRAFT_DIR" ]]; then ARGS+=(--drafter "$DRAFT_DIR"); elif [[ "$MTP" == 1 ]]; then ARGS+=(--mtp); fi
elif [[ "$ENGINE" == splash ]]; then
  # --model must look like a Hub ID (owner/repo) even with --model-dir; it is only the name the API reports
  ARGS=(serve --model "local/$NAME" --model-dir "${GGUF:-$DIR}" --draft-model "$DRAFT_DIR" --host 127.0.0.1 --port "$PORT"
        --max-context "$((CTX / 1024))K" --idle-release off)
  [[ -n "$MMPROJ" ]] && ARGS+=(--mmproj "$MMPROJ")
  [[ -n "$LOOP_DIR" ]] && ARGS+=(--loop-adapter "$LOOP_DIR")
elif [[ "$ENGINE" == dankattn ]]; then
  ARGS=("$SRC_DIR/server/dankattn_server.py" --pack "$DIR" --engine "$SRC_DIR/build/dankattn" --port "$PORT" \
        --cap "$CTX" --model-id "$NAME")
else
  ARGS=(serve --model "$DIR" --ane-models off --max-seq "$CTX" --kv-bits 8 --host 127.0.0.1 --port "$PORT")
  [[ -n "$DRAFT_DIR" ]] && ARGS+=(--dflash "$DRAFT_DIR")
  if [[ "$MOMETAL_CACHE" == 1 ]]; then mkdir -p "$CACHE_DIR"; ARGS+=(--cache-dir "$CACHE_DIR"); fi
fi
if [[ -n "${TRIAL_SERVE_ARGS:-}" ]]; then read -r -a EXTRA_ARGS <<< "$TRIAL_SERVE_ARGS"; ARGS+=("${EXTRA_ARGS[@]}"); fi
echo "→ Starting $ENGINE on $URL: $(tilde "${ARGS[*]}")"
"$SERVE_BIN" "${ARGS[@]}" >"$SERVE_LOG" 2>&1 &
SERVE_PID=$!
disown "$SERVE_PID" 2>/dev/null || true    # no "Terminated: 15" job notice when cleanup stops it
printf "  waiting for the model to load "
ID=""; ERRS=0; BODY="$LOG_DIR/.models-$$.json"
for _ in $(seq 1 $((TRIAL_LOAD_TIMEOUT / 2))); do
  kill -0 "$SERVE_PID" 2>/dev/null || { echo; tail -20 "$SERVE_LOG"; die "$ENGINE exited during load (log above)"; }
  CODE="$(curl -sS -m 3 -o "$BODY" -w '%{http_code}' "$URL/v1/models" 2>/dev/null || true)"
  if [[ "$CODE" == 200 ]]; then
    ID="$(python3 -c 'import json,sys;d=json.load(open(sys.argv[1]))["data"];print(d[0]["id"] if d else "")' "$BODY" 2>/dev/null || true)"
    [[ -n "$ID" ]] && break
  elif [[ "$CODE" == 5* ]]; then
    ERRS=$((ERRS + 1))
    if (( ERRS >= 15 )); then
      echo; tail -12 "$SERVE_LOG"; rm -f "$BODY"
      die "server is up but every request fails with HTTP $CODE (log above)"
    fi
  fi
  printf "."; sleep 2
done
rm -f "$BODY"; echo
[[ -n "$ID" ]] || die "no model listed on $URL after ${TRIAL_LOAD_TIMEOUT}s (see $(tilde "$SERVE_LOG"))"
echo "  serving \"$ID\" (pid $SERVE_PID)"
grep -iE 'mtp|draft|dflash|ane|metal4|nax|ready' "$SERVE_LOG" | head -5 | sed 's/^/  log: /'
command -v vm_stat >/dev/null && vm_stat | awk '/Pages wired/{gsub("\\.","",$4); printf "  wired now: %.1f GB\n", $4*16384/1e9}'

LABEL="trial-$NAME"; [[ "$ENGINE" != mlx-serve ]] && LABEL="trial-$ENGINE-$NAME"
[[ -n "$TRIAL_TAG" ]] && LABEL="$LABEL-$TRIAL_TAG"
[[ -z "$TRIAL_TAG" && -n "$LOOP_DIR" ]] && LABEL="$LABEL-loop-${LOOP_DIR##*/}"
extra_tier() {   # tier runs baseline
  echo "→ grade, $1 tier ($2 runs)"
  python3 "$BIN/llm-compare.py" grade --label "$LABEL-$1" --url "$URL/v1" --model "$ID" --effort "$TRIAL_EFFORT" --tier "$1" --runs "$2"
  if [[ -f "$HOME/llm-compare/$3.graded.json" ]]; then
    echo "→ against $3"
    python3 "$BIN/llm-compare.py" grade-diff "$3" "$LABEL-$1"
  else
    echo "  (no $3 run in ~/llm-compare to compare with)"
  fi
}
if [[ "$TRIAL_TESTS" == vision ]]; then extra_tier vision "$VISION_RUNS" "$VISION_BASELINE"; echo "✓ vision trial of $REPO on $ENGINE done"; exit 0; fi
if [[ "$TRIAL_TESTS" == chat ]]; then extra_tier chat "$CHAT_RUNS" "$CHAT_BASELINE"; echo "✓ chat trial of $REPO on $ENGINE done"; exit 0; fi
if [[ "$TRIAL_TESTS" == long ]]; then extra_tier long "$LONG_RUNS" "$LONG_BASELINE"; echo "✓ long-context trial of $REPO on $ENGINE done"; exit 0; fi
if [[ "$TRIAL_TESTS" == compat ]]; then
  echo "→ llm-compat (what the stack relies on: model id, thinking on/off, tools, images, streaming, endpoints)"
  python3 "$BIN/llm-compat.py" --url "$URL/v1" --model "$ID" || true
  echo "✓ compatibility check of $REPO on $ENGINE done"; exit 0
fi
echo "→ llm-bench"
BENCH=(--model "$ID" --url "$URL/v1" --label "$LABEL")
[[ -n "$TRIAL_SWEEP" ]] && BENCH+=(--sweep "$TRIAL_SWEEP")
python3 "$BIN/llm-bench.py" "${BENCH[@]}" | grep -E 'run [0-9]|Share|llm-bench v2'
if [[ "$TRIAL_TESTS" == bench ]]; then echo "✓ bench-only trial of $REPO on $ENGINE done"; exit 0; fi
if [[ "$TRIAL_TESTS" == only ]]; then
  echo "→ grade, only $TRIAL_ONLY ($ONLY_RUNS runs)"
  python3 "$BIN/llm-compare.py" grade --label "$LABEL-only" --url "$URL/v1" --model "$ID" --effort "$TRIAL_EFFORT" \
    --only "$TRIAL_ONLY" --runs "$ONLY_RUNS"
  if [[ -n "$ONLY_BASELINE" && -f "$HOME/llm-compare/$ONLY_BASELINE.graded.json" ]]; then
    echo "→ against $ONLY_BASELINE"; python3 "$BIN/llm-compare.py" grade-diff "$ONLY_BASELINE" "$LABEL-only"
  fi
  echo "✓ focused trial of $REPO on $ENGINE done"; exit 0
fi
echo "→ grade, base tier (1 run)"
python3 "$BIN/llm-compare.py" grade --label "$LABEL" --url "$URL/v1" --model "$ID" --effort "$TRIAL_EFFORT" | grep -E 'FAIL|LOOP|passed|Saved'
echo "→ grade, hard tier ($HARD_RUNS runs)"
python3 "$BIN/llm-compare.py" grade --label "$LABEL-hard" --url "$URL/v1" --model "$ID" --effort "$TRIAL_EFFORT" --tier hard --runs "$HARD_RUNS"
echo "→ against Flash"
python3 "$BIN/llm-compare.py" grade-diff "$BASELINE" "$LABEL" | tail -3
python3 "$BIN/llm-compare.py" grade-diff "$BASELINE-hard" "$LABEL-hard"
if [[ "$TRIAL_TESTS" == full ]]; then
  extra_tier vision "$VISION_RUNS" "$VISION_BASELINE"
  extra_tier chat "$CHAT_RUNS" "$CHAT_BASELINE"
  extra_tier long "$LONG_RUNS" "$LONG_BASELINE"
fi
echo "✓ trial of $REPO on $ENGINE done"
