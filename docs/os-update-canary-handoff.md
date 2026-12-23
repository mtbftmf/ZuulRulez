# macOS update gating: canary and production

Written 2026-12-14. Governs how a macOS update reaches the production
Mac Studio M5 Max, using the MacBook Pro as canary.

Every number here was measured on 2026-12-14 with
`macos-service-toggle.sh status`. Where a figure is inferred rather than
measured, it says so.

## 1. Scope

The production host runs one LLM: Qwen4-35B-A3B, MLX 8-bit, on mlx-serve.
There is no second engine, no router, and no memory split between models.
Everything here protects that service and the LAN tools around it.

This does not apply to the generic Gemma 4 builds on other M-series
Studios. Those are managed separately and are out of scope.

## 2. Machines

| | Production | Canary |
|---|---|---|
| Hardware | Mac Studio M5 Max | MacBook Pro 14" M3 Pro |
| ComputerName | studio | frobozz's MacBook Pro |
| User | ewagner, uid 503 | evwagner, uid 502 |
| RAM | 128 GB | 32 GB |
| FileVault | Off | On |
| OS at time of writing | 27.2.1 | 27.2.1 (26B131), arm64 |

FileVault is off on the Studio because enabling it breaks auto-login. This
is an accepted limitation. Do not re-investigate it.

## 3. Source of truth and deployment

The ZuulRulez repo, branch MacLLM, lives on the Studio and is managed only
from there. The hardening scripts are in `hardening/` at the repo root (moved from
`gemma/hardening/` on 2026-12-23). It is the shared hardening copy used by
the Studio, the canary and the generic builds.

The canary does not have the repo and should not clone it. It receives the
scripts as files.

Files in `hardening/`:

- `macos-service-toggle.sh` — disable/enable toggle. Requires sudo. Writes
  state to `/usr/local/var/macos-service-toggle/`. `status` verifies every
  recorded entry against live launchctl state.
- `macos-service-toggle-reassert.sh` with
  `com.macos-service-toggle.reassert.plist` — boot-time LaunchDaemon that
  re-applies the overrides. Without it, `launchctl disable` does not
  survive reboot.
- `block-telemetry.sh` — blocks Apple feedback and diagnostics hosts via
  `/etc/hosts`, not launchctl. Run through `gemma/rebuild/50-harden.sh
  telemetry`.
- `README.md` — install paths, undo, troubleshooting.

### Install on a host

Run from the directory holding the files.

```bash
sudo mkdir -p /usr/local/bin
sudo install -m 755 macos-service-toggle.sh macos-service-toggle-reassert.sh /usr/local/bin/
sudo install -m 644 -o root -g wheel com.macos-service-toggle.reassert.plist /Library/LaunchDaemons/
sudo xattr -c /Library/LaunchDaemons/com.macos-service-toggle.reassert.plist
sudo launchctl bootout system/com.macos-service-toggle.reassert 2>/dev/null
sudo launchctl bootstrap system /Library/LaunchDaemons/com.macos-service-toggle.reassert.plist
sudo /usr/local/bin/macos-service-toggle.sh on
sudo /usr/local/bin/macos-service-toggle.sh status
```

`xattr -c` is mandatory. Files copied by AirDrop, LocalSend, or a browser
carry `com.apple.quarantine` and `com.apple.metadata:kMDItemWhereFroms`,
and launchd refuses to bootstrap a quarantined plist. It returns
`Bootstrap failed: 5: Input/output error`, the same message it returns for
an already-loaded label. See section 12. This cost time on 2026-12-14.

### Transfer to the canary

Strip attributes before zipping, on the Studio:

```bash
xattr -cr ~/hardening
zip -j ~/Desktop/hardening.zip block-telemetry.sh macos-service-toggle-reassert.sh \
  macos-service-toggle.sh com.macos-service-toggle.reassert.plist README.md
```

Send by AirDrop or LocalSend, extract to `~/hardening/` on the canary, then
run the install block from there. Do not set up SSH keys between the two
machines for this; both are configured deliberately and a one-time file
copy is not a reason to change that.

### Undo

```bash
sudo /usr/local/bin/macos-service-toggle.sh off
sudo launchctl bootout system/com.macos-service-toggle.reassert
```

## 4. Baselines

`macos-service-toggle.sh status` is the authoritative view. Do not count
with `launchctl print-disabled | grep disabled`: that matches the header
line and misses the gui and user domains entirely.

| | Production | Canary before 2026-12-14 | Canary after |
|---|---|---|---|
| Managed entries | 63 | 62 | 63 |
| Domains | 11 system, 51 gui, 1 user | 10 system, 51 gui, 1 user | 11 system, 51 gui, 1 user |
| Unmanaged entries | 0 | 9 | 9 |
| `com.apple.ecosystemd` | disabled | absent from list | disabled |
| `com.apple.siri.context.service` | `user/503` | `user/502` | `user/502` |
| `iogpu.wired_limit_mb` | 114688, prev 0 | 0, prev 0 | 0, prev 0 |
| Toggle script | current | 2026-10-27 | 2026-10-31 |
| Reassert script | 2026-11-10 | 2026-11-09 | 2026-11-10 |
| reassert plist | `/bin/bash` form | direct-exec, 2026-09-18 | `/bin/bash` form |

The canary's system domain went from 10 to 11 because `ecosystemd` is a
system-domain entry. The difference is exactly that one entry, not a
miscount.

`iogpu.wired_limit_mb` resets to 0 on every reboot on both machines. The
Studio sets 114688 by hand before loading a model. The toggle can set it
with `on --gpu-limit-mb <mb>` and reverses it with `off`; it is a flag, not
a hardcoded value. A boot-time setter was declined, so this stays manual.

Spotlight indexing (`mdutil`) is enabled on both machines. Aligned; nothing
to reconcile.

### Reassert verification

The 2026-11-10 patch, which waits up to 120 s for a console user before
reasserting session agents and retries on failure, is verified on both
hosts.

Canary, rebooted 2026-12-14 with the patch installed: the boot run at
15:57:58 logged zero `FAILED` entries, `status` reported 63 managed and 0
`DRIFTED`, and `com.apple.siri.context.service` read disabled in
`user/502` after the reboot.

Production has been up 6 days with the patch installed and
`com.apple.siri.context.service` reading disabled in `user/503`, but has
not been rebooted since. A clean post-reboot check on the Studio is still
outstanding.

### Reading the reassert log

The log accumulates `FAILED` lines across every run since installation. As
of 2026-12-14 the canary's log held 49: 44 from the pre-patch run on
2026-11-09, which is the known error-125 batch, plus 5 from 2026-09-24.
Every run after the patch is clean.

Do not count total `FAILED` lines as a health measure. Scope the check to
the run you care about:

```bash
awk '/REASSERT run: <timestamp>/,0' \
  /usr/local/var/macos-service-toggle/reassert.log | grep -c FAILED
```

To see which runs failed and how often:

```bash
awk '/REASSERT run:/{run=$0} /FAILED/{print run}' \
  /usr/local/var/macos-service-toggle/reassert.log | sort | uniq -c
```

### Canary baseline snapshot

Taken 2026-12-14, one reboot after the hardening sync:

- swap 0.00M, no swap activity
- 670 processes
- top consumers: mds_stores 525 MB, System Settings 342 MB, WindowServer
  248 MB, CotEditor 131 MB, sharingd 127 MB
- Spotlight still indexing; System Settings, CotEditor, Terminal, and
  Remote Desktop open

Not a pristine idle snapshot. Its value is the before/after comparison on
the same machine, so record what is open at snapshot time and close the
same things after the update. An earlier snapshot the same day, taken with
Chrome and BlueMail open, showed 896 processes and is not comparable.

## 5. Audit method

Use the script. Everything else invites miscounts.

```bash
sudo /usr/local/bin/macos-service-toggle.sh status
```

Vocabulary:

- `[still disabled]` — recorded and still disabled. Good.
- `DRIFTED` — recorded disabled but currently enabled. Something
  re-enabled it, usually an update.
- `[SKIP] ... not found` — the label does not exist on this build.
  Expected, not a failure. The canary reported 29 of these on 27.2.1.
- `unknown` — the script cannot determine state. Re-run `on`.

To find entries disabled on the machine but not managed by the script,
compare the raw per-domain listing against the script's managed set. Both
machines were checked this way on 2026-12-14.

## 6. Pre-update, canary

1. Sync the hardening files from the Studio so both run the same version.
2. Install per section 3, including `xattr -c`.
3. Run `status` and confirm no `DRIFTED` lines.
4. Take a snapshot: `sysctl vm.swapusage`, `ps ax | wc -l`, top 15 by RSS.
   Record what apps are open. Check `mdutil -s /` first; if Spotlight is
   still indexing, the snapshot overstates baseline memory.
5. Record the build: `sw_vers -buildVersion`.
6. Reboot. Then confirm the daemon ran and nothing drifted:

```bash
grep 'REASSERT run:' /usr/local/var/macos-service-toggle/reassert.log | tail -2
sudo /usr/local/bin/macos-service-toggle.sh status | grep -c DRIFTED
```

## 7. Promotion gate

The Studio takes the update only when the canary, after installing it and
rebooting, **and after re-running `sudo macos-service-toggle.sh on`**,
shows:

- `status` grep of `DRIFTED|unknown` returns 0;
- the reassert log shows a run timestamped after the reboot, with 0
  `FAILED` scoped to that run;
- `com.apple.siri.context.service` still disabled in `user/<uid>`;
- mlx-serve responds and Qwen4 loads at the expected decode rate;
- Open WebUI reachable on the LAN;
- no swap activity under model load;
- System Settings, printing, audio, and file sharing behave normally.

**The reassert log is not the gate.** Both measured updates (27.2.1, 26C62)
wiped the gui domain and left 51 entries reading `unknown/not found`, even
when reassert logged 0 FAILED at boot. Reassert restores what it can at
boot; the gui domain needs a manual `on`. Section 14 has the measurements.

Run order after an update: reboot, `on`, then `status`. Judge the machine by
the post-`on` status, not by the boot-time reassert log.

An entry reading `not found` for a label the SKIP list shows as not present
on this build is not a failure. A new `DRIFTED` entry after `on` is.

## 8. Post-update, both machines

1. Run `sudo macos-service-toggle.sh on` on each, then `status`. The gui
   domain is wiped by every update (measured on 27.2.1 and 26C62), so `on`
   is unconditional, not a fix for a specific failure. Gate: the `status`
   grep of `DRIFTED|unknown` returns 0.
2. Confirm the daemon is loaded and ran:

```bash
sudo launchctl print system/com.macos-service-toggle.reassert | grep -E 'state =|last exit code'
grep 'REASSERT run:' /usr/local/var/macos-service-toggle/reassert.log | tail -2
```

3. Re-sync the canary's hardening files from the Studio. An update can
   replace files under `/usr/local/bin` and `/Library/LaunchDaemons`.
4. Telemetry blocking via `/etc/hosts` does not survive an update. Re-run
   `telemetry` through `50-harden.sh` on the Studio. `40-verify.sh` will
   fail until then; that is expected.
5. Set `iogpu.wired_limit_mb` on the Studio before loading a model.
6. Re-take the snapshot under the same conditions and compare.

## 9. Deliberate differences

Recorded so they are not mistaken for drift.

- **FileVault.** On for the canary, off for the Studio. The Studio's is off
  because FileVault breaks auto-login. The one difference found that
  correlates with the broken System Settings search on the Studio is this
  setting. Accepted. Do not re-investigate.
- **`com.openssh.sshd`.** Disabled on the canary, enabled on the Studio.
  It is in the script's protected list, so the canary's disabled state is a
  manual choice, not something the script manages.
- **GPU wired limit.** 114688 on the Studio, 0 on the canary. The canary
  does not run the model.
- **`mdutil`.** Enabled on both. Aligned.
- **`com.apple.airportd`.** Was disabled on the Studio and has been
  dropped. The script protects it, so nothing re-applies it. Recorded and
  closed.
- **RemoveMacAI.** A configuration profile that is the primary Siri and
  Apple Intelligence removal layer, separate from the toggle. Leave it in
  place through updates. It stalled the 27.2 download on the Studio once;
  27.2.1 installed on both machines with it present, and that was a
  one-off, not a pattern. Do not remove it as a precaution.
- **`com.apple.mobileassetd` and `com.apple.analyticsd`.** Script-managed
  and flagged HIGH_RISK. Do not disable them by hand.

## 10. Protected services

The script never disables these and reports on them regardless of state.
The list lives in `PROTECTED_SERVICES` in `macos-service-toggle.sh`. The
installed copies on both machines carried 15 entries as of 2026-12-14,
including `com.openssh.sshd`, `com.apple.airportd`, `com.apple.backupd`,
`com.apple.remotemanagementd`, `com.apple.watchdogd`, and
`com.apple.rapportd`.

Read it from the script rather than trusting a copy of it here:

```bash
grep -A20 PROTECTED_SERVICES /usr/local/bin/macos-service-toggle.sh
```

Earlier notes naming only `watchdogd` and `rapportd` were incomplete.

## 11. Unmanaged state

The Studio has no disabled entries outside the script's managed set.

The canary has nine. They are disabled but nothing manages or re-applies
them. Re-verify all nine after every update.

```
system  com.apple.CSCSupportd
system  com.apple.mdmclient.daemon.runatboot
system  com.apple.ftpd
system  com.openssh.sshd
gui     com.apple.ManagedClientAgent.enrollagent
gui     com.apple.Siri.agent
gui     com.apple.FolderActionsDispatcher
gui     com.apple.appleseed.seedusaged.postinstall
gui     com.apple.ScriptMenuApp
```

Either adopt these into the script's list or accept them as manual state.
Unmanaged state on the canary is the main weakness in this procedure: if an
update re-enables one, nothing on the canary notices except a manual
comparison.

## 12. Troubleshooting

### `Bootstrap failed: 5: Input/output error`

Two distinct causes, indistinguishable from the message.

1. The label is already loaded. `bootout` then `bootstrap`.
2. The plist carries a quarantine attribute. Check and clear:

```bash
xattr -l /Library/LaunchDaemons/com.macos-service-toggle.reassert.plist
sudo xattr -c /Library/LaunchDaemons/com.macos-service-toggle.reassert.plist
sudo launchctl bootstrap system /Library/LaunchDaemons/com.macos-service-toggle.reassert.plist
```

If `launchctl print` says the service cannot be found and the plist lints
clean with no quarantine attribute and is not disabled, the system domain's
on-disk state is stale. A reboot clears it. Note that the daemon still picks
up new scripts under `/usr/local/bin` at the next boot regardless, so this
is not urgent.

Do not test the domain's health by bootstrapping an already-loaded Apple
daemon; that returns error 5 for cause 1 and proves nothing.

### `last exit code = 78: EX_CONFIG`, `job state = spawn failed`

The plist runs the script directly instead of through `/bin/bash`. Install
the current plist and reload.

### No `reassert.log`

The daemon has never run. `sudo launchctl kickstart -k
system/com.macos-service-toggle.reassert`, then check again. The script
writes the log on every run, even with nothing to do.

### Session entries fail with error 125

The gui domain was not ready when the daemon ran. The 2026-11-10 patch
waits up to 120 s for a console user and retries. Confirm the installed
reassert script is dated 2026-11-10 or later.

### A disabled service still shows as a running process

Expected. `launchctl disable` prevents future spawns; it does not stop an
already-loaded one. `mobileassetd` and `Siri AI.app` were both observed
running on the canary while disabled. This is not drift. Check `status`.

### Update stalls

Check whether the download actually started before suspecting anything.
RemoveMacAI stalled the 27.2 download once on the Studio; 27.2.1 installed
fine with it present. If a stall recurs, test by removing the profile and
re-running the update, then restore it either way. Do not remove it
preemptively.

### `40-verify.sh` fails after an update

Expected. `/etc/hosts` was rewritten. Re-run `telemetry`.

## 13. Open items

- Clean post-reboot reassert verification on the Studio. It has not
  rebooted since the 2026-11-10 patch.
- The nine unmanaged canary entries are not adopted into the script.
- The canary's pristine idle snapshot was not taken; the recorded baseline
  has apps open and Spotlight indexing.


## 14. Measured update runs

### 2026-12-15 — canary, build 26C62

The MBP took the update first. Gate passed after one manual re-apply.

| Check | Result |
|---|---|
| Build | 26C62 |
| Reassert at boot | Ran twice (10:13:42, 10:31:13), 0 FAILED |
| gui/502 after update | Wiped: 51 entries `unknown/not found`; 12 survived (11 system + 1 user) |
| After `sudo macos-service-toggle.sh on` | All 63 re-applied and verified |
| `status` grep DRIFTED/unknown | 0 |
| RemoveMacAI | Survived: 12 payloads, installationDate 2026-10-27 unchanged |
| 9 unmanaged entries | Still disabled; nothing re-enabled them |

**The gate is `on` + status 0, not the reassert log.** Reassert ran clean at
boot and the gui domain was still wiped. On both measured updates (27.2.1 and
26C62) the post-update procedure is: reboot, run `on`, then
`status | grep -cE 'DRIFTED|unknown'` expecting 0. A clean reassert log does
not mean the gui domain survived.

SKIPs on 26C62 (`siri.morphunassetsupdaterd`, `coretelephony`, `avconferenced`,
`healthd`, `gamemode`, and others) are labels that do not exist on this build.
The script handles them; they are not failures.

Side effect, not hardening-related: the update reset the Local Network
permission for Chrome **and its privileged helper**. Symptom was
`ERR_NAME_NOT_RESOLVED` / `ERR_ADDRESS_UNREACHABLE` for local IPs in Chrome
only; curl and Safari were fine. Toggling Google Chrome alone is not
enough — the helper (`Aperitif.app`) is what actually makes the LAN
connections, and it needs its own toggle. Fix: System Settings → Privacy &
Security → Local Network → enable both "Google Chrome" and "Google Chrome
Helper (Aperitif.app)". Expect this after every major update.
