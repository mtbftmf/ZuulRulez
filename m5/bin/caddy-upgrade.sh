#!/bin/bash
# caddy-upgrade.sh - upgrade Homebrew Caddy, restart it and prove HTTPS still works.
# If Caddy is already current it only checks the firewall approval. Uses 'caddy adapt', not 'caddy validate',
# because validate run from a login shell can create a second CA under your user.
set -u
CFG=/opt/homebrew/etc/Caddyfile
CA=/opt/homebrew/var/lib/caddy/pki/authorities/local/root.crt
PORTS="8443 9443"
FW="${FW:-/usr/libexec/ApplicationFirewall/socketfilterfw}"
die() { echo "STOP: $*" >&2; exit 1; }

check_https() {
  local h p code bad=0
  h="$(scutil --get LocalHostName).local"
  for p in $PORTS; do
    code=$(curl -s -m 10 -o /dev/null -w '%{http_code}' --cacert "$CA" --resolve "$h:$p:127.0.0.1" "https://$h:$p/")
    case "$code" in 2*|3*) echo "  :$p ok ($code)" ;; *) echo "  :$p FAILED ($code)"; bad=1 ;; esac
  done
  return $bad
}

# The macOS firewall lists Caddy by its versioned path, so every upgrade needs a new entry.
# Order matters: while the deleted version was still listed, --add exited 0 but listed nothing
# (macOS 27.3, 2026-12-22). Remove dead entries first. Returns 0 if a change was made.
fw_listed() { "$FW" --listapps | grep -F -A1 "$1 " | grep -q 'Allow incoming'; }
allow_firewall() {
  local bin old
  "$FW" --getglobalstate | grep -q 'enabled' || { echo "Firewall is off: nothing to approve"; return 1; }
  bin=$(realpath /opt/homebrew/opt/caddy/bin/caddy) || die "caddy binary not found"
  if fw_listed "$bin"; then echo "Firewall already allows $bin"; return 1; fi
  echo "Approving $bin in the firewall (sudo)"
  for old in $("$FW" --listapps | grep -oE '/opt/homebrew/Cellar/caddy/[^ ]+/bin/caddy'); do
    [ "$old" = "$bin" ] || [ -e "$old" ] || sudo "$FW" --remove "$old"
  done
  sudo "$FW" --add "$bin"
  sudo "$FW" --unblockapp "$bin"
  sleep 3
  fw_listed "$bin" || die "the firewall did not list $bin: add it in System Settings > Network > Firewall > Options"
  return 0
}

echo "Updating Homebrew"
brew update >/dev/null || die "brew update failed"
if [ -z "$(brew outdated --formula --quiet | grep -x caddy)" ]; then
  echo "Homebrew has nothing newer: $(caddy version | cut -d' ' -f1)"
  if allow_firewall; then brew services restart caddy || die "restart failed"; fi
  exit 0
fi
OLD=$(caddy version | cut -d' ' -f1)
echo "HTTPS before upgrade"; check_https || die "HTTPS is already failing: fix that before upgrading"
caddy adapt --config "$CFG" >/dev/null 2>&1 || die "the Caddyfile does not parse"
ROOT=$(shasum -a 256 "$CA" | cut -d' ' -f1)

brew upgrade caddy || die "brew upgrade failed; the running Caddy was not restarted"
caddy adapt --config "$CFG" >/dev/null 2>&1 || die "the new version rejects the Caddyfile; Caddy was not restarted"
allow_firewall || true
brew services restart caddy || die "restart failed: check 'brew services list'"

echo "HTTPS after upgrade"
for _ in 1 2 3 4 5 6; do sleep 3; OUT=$(check_https) && break; done
echo "$OUT"
case "$OUT" in *FAILED*) die "HTTPS failed: tail /opt/homebrew/var/log/caddy.log" ;; esac
[ "$ROOT" = "$(shasum -a 256 "$CA" | cut -d' ' -f1)" ] || die "the CA root changed: clients must trust the new one"
echo "Done: $OLD -> $(caddy version | cut -d' ' -f1). Check https://<studio-ip>:9443 from another device."
