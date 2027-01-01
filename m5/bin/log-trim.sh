#!/bin/zsh
# log-trim.sh — copy-truncate the logs on this Mac that nothing else rotates.
# mlx-serve rotates its own ~/.mlx-serve/logs at 32 MB; Open WebUI's daemon output, Caddy's brew-services log,
# the System Monitor's stderr and the mlx-serve launchd outputs only grow. Each file over LOG_TRIM_MB is copied
# to FILE.1, emptied in place and the copy gzipped; LOG_TRIM_KEEP copies are kept (FILE.1.gz newest).
# Emptying in place (not renaming) keeps the writer's file descriptor valid: launchd opens StandardOutPath for
# append, so the next write lands at the start of the emptied file. Lines written between the copy and the
# truncation (milliseconds) are lost. m5-drift.sh counts a shrunken Open WebUI stderr from its start.
#   log-trim.sh            trim what is over the limit
#   log-trim.sh --dry-run  print what it would do
# Env: LOG_TRIM_MB=20  LOG_TRIM_KEEP=4  LOG_TRIM_FILES (space separated, replaces the list below)
# Runs daily from com.$USER.log-trim (m5/launchd/log-trim.plist.template). A file it cannot write is skipped
# with a note in ~/Library/Logs/log-trim.log.
set -u
LIMIT_MB=${LOG_TRIM_MB:-20}; KEEP=${LOG_TRIM_KEEP:-4}; DRY=0
[[ "${1:-}" == --dry-run ]] && DRY=1
[[ "$LIMIT_MB" == <1-> && "$KEEP" == <1-> ]] || { print -u2 "LOG_TRIM_MB and LOG_TRIM_KEEP must be positive numbers"; exit 1; }
files=(
  /usr/local/var/open-webui/serve.stdout.log
  /usr/local/var/open-webui/serve.stderr.log
  /opt/homebrew/var/log/caddy.log
  $HOME/Library/Logs/macmonitor.err
  $HOME/Library/Logs/mlx-serve-qwen4.log
  $HOME/Library/Logs/splash-qwen4.log
  $HOME/Library/Logs/mlx-serve.log
  $HOME/Library/Logs/mlx-serve-gemma.log
)
[[ -n "${LOG_TRIM_FILES:-}" ]] && files=(${=LOG_TRIM_FILES})
stamp() { date '+%F %T' }
for f in $files; do
  [[ -f "$f" ]] || continue
  size=$(stat -f %z "$f")
  (( size > LIMIT_MB * 1048576 )) || continue
  mb=$(( size / 1048576 ))
  if [[ ! -w "$f" || ! -w "${f:h}" ]]; then print "$(stamp) skip $f (${mb} MB, not writable by $USER)"; continue; fi
  if (( DRY )); then print "would trim $f (${mb} MB), keep $KEEP"; continue; fi
  rm -f "$f.$KEEP.gz"
  for (( i = KEEP - 1; i >= 1; i-- )); do [[ -f "$f.$i.gz" ]] && mv -f "$f.$i.gz" "$f.$(( i + 1 )).gz"; done
  if cp -p "$f" "$f.1" && : > "$f" && gzip -f "$f.1"; then
    print "$(stamp) trimmed $f (${mb} MB -> $f.1.gz)"
  else
    print "$(stamp) FAILED on $f; check $f and $f.1"
  fi
done
exit 0
