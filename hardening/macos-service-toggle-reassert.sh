#!/bin/bash
# macos-service-toggle-reassert.sh — production fix for the Golden Gate
# early-boot revert bug (see handoff doc, gotcha #5 correction).
#
# Reads /usr/local/var/macos-service-toggle/disabled.state (written by
# macos-service-toggle.sh's `on`) and re-issues `launchctl disable` for
# every entry in it, at boot, before the OS's own early-boot reset can
# take effect for GUI/system-domain overrides.
#
# - system-domain entries: disabled immediately, no dependency on login.
# - gui/<uid> or user/<uid> entries: the ORIGINAL uid recorded in the
#   state file may not match the uid of whoever is actually logged in
#   on this boot (different user, different machine, etc.), so this
#   script waits for a REAL human console session (uid >= 500, skips
#   placeholder accounts like _windowserver) and re-targets using the
#   CURRENT console uid rather than the one baked into the state file.
#
# - then stops any session-domain service that is still running. `launchctl
#   disable` only stops launchd from STARTING a service; many of these start in
#   early boot before this script gets there, and kept running until logout
#   (macOS 27.3.1, 2027-01-01: 63/63 disabled, yet 48 running). `launchctl
#   bootout` of an Apple service is refused under SIP (error 150), but the
#   console user may SIGTERM its own processes, and a disabled service is not
#   restarted (weatherd stayed down). REASSERT_STOP=0 skips this pass.
#
# Install as a RunAtLoad LaunchDaemon. Does nothing if disabled.state
# doesn't exist (i.e. `on` was never run / `off` already reverted it).
# Safe to run by hand (sudo) at any time: the disables are idempotent.

set -uo pipefail

STATE_FILE="/usr/local/var/macos-service-toggle/disabled.state"
LOGFILE="/usr/local/var/macos-service-toggle/reassert.log"
mkdir -p "$(dirname "$LOGFILE")"

if [[ ! -f "$STATE_FILE" ]]; then
  {
    echo "$(date '+%Y-%m-%d %H:%M:%S %Z')  no state file — nothing to reassert, exiting."
  } >> "$LOGFILE"
  exit 0
fi

{
  echo "===================================================================="
  echo "REASSERT run: $(date '+%Y-%m-%d %H:%M:%S %Z')"
  echo "Boot time: $(sysctl -n kern.boottime)"
  echo "State file: $STATE_FILE"
  echo "--------------------------------------------------------------------"

  # Split state entries into system-domain (act now) and session-domain
  # (need a real console user first). bash 3.2 safe — no mapfile.
  SYSTEM_LINES=()
  SESSION_LINES=()
  while IFS='|' read -r svc domain desc || [ -n "$svc" ]; do
    [ -z "$svc" ] && continue
    if [[ "$domain" == "system" ]]; then
      SYSTEM_LINES+=("$svc|$domain|$desc")
    else
      SESSION_LINES+=("$svc|$domain|$desc")
    fi
  done < "$STATE_FILE"

  echo "-- system domain (${#SYSTEM_LINES[@]} entries, immediate) --"
  for line in "${SYSTEM_LINES[@]}"; do
    IFS='|' read -r svc domain desc <<< "$line"
    if launchctl disable "system/$svc" 2>>"$LOGFILE"; then
      echo "  [OK] $svc ($desc)"
    else
      echo "  [FAILED] $svc ($desc)"
    fi
  done

  if [ "${#SESSION_LINES[@]}" -eq 0 ]; then
    echo "-- no gui/user-domain entries to reassert --"
  else
    echo "-- waiting for a REAL console user session (up to 120s) --"
    CONSOLE_USER=""
    CONSOLE_UID=""
    for i in $(seq 1 120); do
      _cu="$(stat -f%Su /dev/console 2>/dev/null)"
      if [[ -n "$_cu" && "$_cu" != "root" ]]; then
        _uid="$(id -u "$_cu" 2>/dev/null)"
        if [[ -n "$_uid" ]] && [ "$_uid" -ge 500 ]; then
          CONSOLE_USER="$_cu"
          CONSOLE_UID="$_uid"
          echo "  real console user found after ${i}s: $CONSOLE_USER (uid $CONSOLE_UID)"
          break
        fi
      fi
      sleep 1
    done

    if [[ -n "$CONSOLE_USER" ]]; then
      # The console user can exist before that user's graphical launchd domain
      # (gui/<uid>) does. After an OS update the first login is slow, and
      # `launchctl disable gui/<uid>/...` fails until the domain is up (observed
      # on 27.2.1: 44 of 52 session entries failed). Wait for the domain, then
      # retry anything that still fails.
      echo "-- waiting for gui/$CONSOLE_UID launchd domain (up to 120s) --"
      GUI_READY=0
      for i in $(seq 1 120); do
        if launchctl print "gui/$CONSOLE_UID" >/dev/null 2>&1; then
          echo "  gui/$CONSOLE_UID ready after ${i}s"
          GUI_READY=1
          break
        fi
        sleep 1
      done
      [ "$GUI_READY" -eq 1 ] || echo "  WARNING: gui/$CONSOLE_UID not ready after 120s; trying anyway"

      echo "-- session-domain (${#SESSION_LINES[@]} entries, re-targeted to gui/$CONSOLE_UID) --"
      FAILED_LINES=()
      for line in "${SESSION_LINES[@]}"; do
        IFS='|' read -r svc domain desc <<< "$line"
        # Re-target to the CURRENT console uid, not whatever uid was
        # recorded in the state file at disable-time — they may differ.
        if [[ "$domain" == user/* ]]; then
          target_domain="user/$CONSOLE_UID"
        else
          target_domain="gui/$CONSOLE_UID"
        fi
        if sudo -u "$CONSOLE_USER" launchctl disable "$target_domain/$svc" 2>>"$LOGFILE"; then
          echo "  [OK] $svc ($desc) [$target_domain]"
        else
          echo "  [FAILED] $svc ($desc) [$target_domain]"
          FAILED_LINES+=("$line")
        fi
      done

      retry=1
      while [ "${#FAILED_LINES[@]}" -gt 0 ] && [ "$retry" -le 6 ]; do
        sleep 5
        echo "-- retry pass $retry (${#FAILED_LINES[@]} entries) --"
        RETRY_LINES=("${FAILED_LINES[@]}")
        FAILED_LINES=()
        for line in "${RETRY_LINES[@]}"; do
          IFS='|' read -r svc domain desc <<< "$line"
          if [[ "$domain" == user/* ]]; then
            target_domain="user/$CONSOLE_UID"
          else
            target_domain="gui/$CONSOLE_UID"
          fi
          if sudo -u "$CONSOLE_USER" launchctl disable "$target_domain/$svc" 2>>"$LOGFILE"; then
            echo "  [OK] $svc ($desc) [$target_domain] (retry $retry)"
          else
            echo "  [FAILED] $svc ($desc) [$target_domain] (retry $retry)"
            FAILED_LINES+=("$line")
          fi
        done
        retry=$((retry + 1))
      done
      if [ "${#FAILED_LINES[@]}" -gt 0 ]; then
        echo "  GAVE UP on ${#FAILED_LINES[@]} entries after 6 retries"
      fi

      if [ "${REASSERT_STOP:-1}" = 1 ]; then
        echo "-- stopping disabled session services that are running --"
        STOPPED_PIDS=()
        STOPPED_SVCS=()
        for line in "${SESSION_LINES[@]}"; do
          IFS='|' read -r svc domain desc <<< "$line"
          if [[ "$domain" == user/* ]]; then target_domain="user/$CONSOLE_UID"; else target_domain="gui/$CONSOLE_UID"; fi
          pid="$(launchctl print "$target_domain/$svc" 2>/dev/null | awk '$1 == "pid" && $2 == "=" {print $3; exit}')"
          [[ "$pid" =~ ^[0-9]+$ ]] || continue
          # Only the console user's own processes, and as that user (no root kill).
          owner="$(ps -o user= -p "$pid" 2>/dev/null | tr -d ' ')"
          if [[ "$owner" != "$CONSOLE_USER" ]]; then
            echo "  [SKIP] $svc pid $pid owned by ${owner:-nobody}, not $CONSOLE_USER"
            continue
          fi
          if sudo -u "$CONSOLE_USER" kill -TERM "$pid" 2>>"$LOGFILE"; then
            STOPPED_PIDS+=("$pid"); STOPPED_SVCS+=("$svc|$target_domain")
          else
            echo "  [FAILED] $svc pid $pid: kill refused"
          fi
        done
        if [ "${#STOPPED_PIDS[@]}" -eq 0 ]; then
          echo "  none running"
        else
          sleep 10   # then check: still alive, or started again under a new pid?
          for i in "${!STOPPED_PIDS[@]}"; do
            pid="${STOPPED_PIDS[$i]}"; IFS='|' read -r svc target_domain <<< "${STOPPED_SVCS[$i]}"
            now="$(launchctl print "$target_domain/$svc" 2>/dev/null | awk '$1 == "pid" && $2 == "=" {print $3; exit}')"
            if kill -0 "$pid" 2>/dev/null; then echo "  [STILL RUNNING] $svc pid $pid"
            elif [[ "$now" =~ ^[0-9]+$ ]]; then echo "  [RESTARTED] $svc pid $pid -> $now"
            else echo "  [STOPPED] $svc pid $pid"; fi
          done
        fi
      fi
    else
      echo "  no real console user session appeared within 120s — session-domain entries skipped"
    fi
  fi

  echo "REASSERT run finished: $(date '+%Y-%m-%d %H:%M:%S %Z')"
  echo "===================================================================="
  echo
} >> "$LOGFILE"
