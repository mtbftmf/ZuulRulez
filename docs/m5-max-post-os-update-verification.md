# M5 Max post-OS-update verification

Scope: the M5 Max Mac Studio (128 GB) and its canary, the M3 Pro MBP. Since 2026-10-28 the generic Gemma 4 builds use the same hardening (RemoveMacAI plus `macos-service-toggle.sh` and its reassert LaunchDaemon), applied after the build verifies; see `gemma/docs/rebuild-runbook.md` phase H. The update order and lessons below apply to them too.

> **Superseded for gating.** `docs/os-update-canary-handoff.md` (2026-12-14) is the current canary/production update procedure, with measured baselines for both hosts. This file is kept for the post-update verification results and the update-order lessons.

| Machine | User (uid) | Role |
|---|---|---|
| M5 Max Mac Studio, 128 GB | ewagner (503) | Open WebUI, mlx-serve (Flash and Gemma; LM Studio until Nov 3) |
| M3 Pro 14" MBP, 18 GB | evwagner (502) | Canary: takes each macOS update first |

## Update order

1. Update the MBP first, then run the checklist below on it.
2. Take a Carbon Copy Cloner backup of the M5.
3. **Remove the RemoveMacAI profile** on the machine being updated (see below):
   ```
   sudo profiles remove -identifier io.github.omlahore.removemacai
   ```
4. Update the M5 only after the MBP result is clean. The command line is more reliable than System Settings and shows real progress:
   ```
   softwareupdate --list
   sudo softwareupdate --install "macOS 27.2-26B123" --restart --user mach5
   ```
   Use the label that `--list` prints.
5. After the update, reinstall the profile: `open ~/Downloads/RemoveMacAI.mobileconfig`, then approve it in System Settings › General › Device Management. Confirm with `sudo profiles list`.

### RemoveMacAI blocks macOS updates

The profile forces settings in `com.apple.MobileAsset` to stop Apple Intelligence models from downloading. That also stalls macOS updates. On the M5, the 27.2 download stopped at about 27.71% three times:

- System Settings
- `softwareupdate --install`
- the full installer (`softwareupdate --fetch-full-installer`)

A reboot didn't help. With the profile removed, the download passed that point straight away and the install completed.

The MBP's update worked with the profile installed only because the MBP got the profile about 40 minutes before its update. 27.2 had most likely already been downloaded in the background. Expect the MBP's next update to stall the same way.

### Volume owner

Apple silicon only lets a **volume owner** (an admin with a secure token) authorize a macOS update. On the M5 that is **mach5**. ewagner (uid 503) has no secure token, so the update prompt rejects its password. To check:

```
sysadminctl -secureTokenStatus ewagner
sudo diskutil apfs listUsers /
```

## Post-update checklist

Run on each machine after the post-update reboot.

1. **Reboot the other Mac too.** After the M5's update, AirDrop from the MBP to the Studio stuck at "Waiting". The Studio's `sharingd` logged `Unable to decrypt activity level … error -6727` for the MBP: the MBP still held a stale Continuity key. Turning Handoff off and on, and Bluetooth and Wi-Fi off and on, didn't fix it. Rebooting the MBP did.
2. **Overrides held** (toggle machines only): `sudo /usr/local/bin/macos-service-toggle.sh status`. Expect 0 `DRIFTED` and the machine's baseline count still disabled.
3. **Live processes.** `status` alone doesn't prove a service is off, so also check:
   ```
   cut -d'|' -f1 /usr/local/var/macos-service-toggle/disabled.state > /tmp/labels.txt
   launchctl list | grep -F -f /tmp/labels.txt | awk '$1 ~ /^[0-9]+$/'
   ```
4. **watchdogd enabled:** `sudo launchctl print-disabled system | grep watchdogd` should show `enabled` or nothing.
5. **GPU limit:** `iogpu.wired_limit_mb` resets to 0 on every reboot, and the reassert does not reapply it. Set it again before loading models. The M5 uses 114688 (112 GB, 16 GB headroom):
   ```
   sudo sysctl iogpu.wired_limit_mb=114688
   ```
6. **Profile reinstalled:** `sudo profiles list` shows `io.github.omlahore.removemacai`.
7. **Features:** AirDrop (both directions), Universal Control, ARD (both directions), sleep/wake, reboot.

## Baselines

| Machine | Entries | System | Session |
|---|---|---|---|
| MBP | 62 | 10 | 52 |
| M5 | 63 | 11 | 52 |

The MBP was 63 before `com.apple.watchdogd` was removed (2026-10-27). The script's list has about 88 labels; labels missing on the OS build are skipped.

## MBP canary result: macOS 27.2 (Golden Gate), passed

- The reassert daemon, scripts and plist survived the update. 63 of 63 overrides held, 0 drifted (before the watchdogd fix).
- AirDrop (both directions), Universal Control, ARD (both directions), sleep/wake and reboot all worked. ARD works with `com.apple.screensharing` disabled.
- The latest RemoveMacAI release was installed about 40 minutes before the 27.2 install. System Settings search works with it on the MBP.

## M5 result: macOS 27.2 (26B123), installed 2026-10-27

- The update needed the profile removed and the volume-owner account (mach5). See Update order.
- GPU limit set to 114688.
- AirDrop: Studio to MBP worked. MBP to Studio worked after rebooting the MBP (checklist step 1).
- Universal Control and ARD: **not yet tested** after the update. Universal Control worked the night before, but that was before the update and the key refresh.
- The RemoveMacAI profile was reinstalled after the update.
- At the time of this check the toggle and reassert daemon were not installed; they were re-applied on 2026-11-01 (see the 27.2.1 section). The recommendation then was to skip them: the disables only partly take effect, the saving is small on 128 GB, and the script has the bugs listed under Lessons. Keep the GPU limit and the Spotlight exclusion of the model directory.

## Open issue: System Settings search broken on the M5

The search bar shows a dropdown, then empties, and no query returns results. Cmd-Space can still open Settings panes. The fault is system-wide (a new test user shows it too), and the M5 was a clean install (no Migration Assistant).

Ruled out:
- Spotlight index and load
- service disables (all are also disabled on the MBP)
- Siri.agent
- per-user cache
- the old RemoveMacAI release
- 27.0.1: it persists on 27.2
- the profile being installed: it persists with the profile removed

**Earlier lead, superseded on 2026-11-10 (see the update below):** `/System/Library/AssetsV2/com_apple_MobileAsset_LinguisticData` exists on the MBP but not on the M5. The M5 has had the profile since Oct 5, which probably kept this asset from downloading. With the profile removed, neither searching nor `sudo killall mobileassetd` made it download right away. The profile was reinstalled, so the asset will likely stay missing.

To try again: remove the profile, leave it off for a day, and check:

```
ls /System/Library/AssetsV2 | grep -i linguistic
```

Then test search. Apple Intelligence models may download while the profile is off.

### Update 2026-11-10: search still broken on 27.2.1

A `log stream` capture while typing a query shows the failure. Each query ends in `CSSearchQueryErrorDomain -2001`. `corespotlightd` cannot open its class-A index (`cs_pc_a`): `ContentIndexOpenBulk failed(-1)`, `Failed to open index ... canCreate:0`, `Failed to write to .../errorFile1: 1`. On the MBP, where search works, the same query skips both `NSFileProtectionComplete` classes and runs only the Priority index. The Studio also tries the class-A index, which does not exist and cannot be created.

The one difference found so far is FileVault: on for the MBP, off for the Studio. That is a correlation, not tested on a third Mac. FileVault stays off on the Studio because it breaks auto-login, so the fault is accepted as a known limitation. Workarounds: Cmd-Space opens panes, and a pane can be opened directly with `open` and an `x-apple.systempreferences:` URL.

Also ruled out on 2026-11-10:

- `DisabledBundlesFromSiriTCC` in `com.apple.Spotlight`. It listed `com.apple.systempreferences` on the Studio and was absent on the MBP; deleting it changed nothing.
- `DisabledUTTypes`: empty on both.
- `mobileassetd` being disabled. It was enabled for a cold boot; `/System/Library/AssetsV2` stayed at 81 entries against 91 on the MBP.
- The missing `com_apple_MobileAsset_LinguisticData`. It is probably a legacy-generation asset (the Studio has `UAF_LinguisticData`), and no asset error appears in the log.

## Lessons

- `launchctl disable` survives reboot only because the reassert daemon reapplies it. It doesn't stop jobs that are already loaded.
- The reassert ran about 94 s after boot, after the disabled services had already started. About 40 of 52 session agents were still running (about 700 MB resident on the MBP).
- **The feature tests above prove less than they appear to.** Their dependencies (for example `identityservicesd`, `appleaccountd`, `cloudd`, `suggestd`) were mostly running, so a pass doesn't show those services can safely be stopped.
- SIP blocks `launchctl bootout` for Apple services. Don't disable SIP.
- Killing the processes doesn't stick: several restart on demand. A kill-after-disable patch was tried and reverted.
- Never disable `com.apple.rapportd`. It breaks inbound AirDrop and Universal Control.
- The reassert script replays only `disabled.state` and doesn't check `PROTECTED_SERVICES`.
- Known bug in `on`: `find_domain` uses `launchctl print`, which can't find a disabled, unloaded service. Rerunning `on` then drops that service from `disabled.state`, leaving an override `off` can't restore.
- A profile that blocks MobileAsset blocks more than AI models: it can block macOS updates and system assets that other features rely on.
- When comparing two Macs, check when each one got the change (`installationDate` in `sudo profiles show -type configuration`). The MBP looked like it proved the profile harmless, but it had only had the profile for 40 minutes.

## Correction: com.apple.watchdogd (2026-10-27)

The toggle list labeled `com.apple.watchdogd` as "Apple Watch pairing/sync". It is the system watchdog, which detects userspace hangs and can force a recovery panic or reboot. That is why launchd kept restarting it. On the MBP it was:

- re-enabled with `sudo launchctl enable system/com.apple.watchdogd`
- removed from `SERVICE_DATA`
- added to `PROTECTED_SERVICES`
- removed from `disabled.state`

The pre-fix script is at `/usr/local/bin/macos-service-toggle.sh.bak`. The M5's unused copy in `~/Downloads` still has the old line.

## macOS 27.2.1 (2026-11-10)

**M5.** Installed with the RemoveMacAI profile left in place and `mobileassetd` disabled; the install did not stall. AirDrop and Universal Control (both directions), ARD, and chats on Gemma, Flash and Flash auto all passed. After the patched reassert was installed, the first reboot logged `gui/503 ready after 1s`, 52 of 52 session entries OK, no FAILED, and 63 of 63 entries still disabled. The RAID mounted a few seconds late for some startup scripts; a longer sleep in those scripts covered it.

**MBP.** 27.2.1 reset 44 of 52 session overrides (error 125, see the reassert fix in `hardening/`). The patch is the same one confirmed on the M5.

**GPU limit.** `iogpu.wired_limit_mb` read 0 after the update reboot and again after a cold boot the same day. Nothing reapplies it. Set `sudo sysctl iogpu.wired_limit_mb=114688` by hand after each boot. A RunAtLoad daemon was considered and declined for now.

**Baseline.** The M5 baseline is 63 (11 system, 52 session).

## macOS 27.3.1 (26C91), Studio only (checked 2027-01-01)

Installed on the M5 by Dec 26; last boot Dec 26 11:58. The MacBook Pro items (1, 7) were deferred by the owner.

| Item | Result |
| --- | --- |
| 2. Overrides held | Pass: 63 of 63 `[still disabled]`, no `DRIFTED`; reassert finished 11:58:11, 11 s after boot, all `[OK]` |
| 3. Live processes | **Fail: 48 of the disabled services are running** (e.g. `com.apple.siriinferenced`, `suggestd`, `intelligenceplatformd`, `analyticsagent`, `imagent`, `triald`, `geoanalyticsd`) |
| 4. watchdogd enabled | Pass: not in `print-disabled system` |
| 5. GPU limit | Pass: 114688 |
| 6. Profile | Pass: `io.github.omlahore.removemacai` |
| powermetrics grant | Pass: `sudo -n /usr/local/bin/run-powermetrics` full sample, exit 0 |

**Why item 3 fails although item 2 passes.** `launchctl print-disabled gui/503` lists all 52 session labels as
disabled, so nothing was reset. `launchctl disable` only stops launchd from starting a service later; it does not stop
one that is running. These services start in early boot (PIDs 490-1,778) before the reassert finishes, and neither the
reassert nor `macos-service-toggle.sh on` boots them out, so they run until logout or the next reboot, where the same
race repeats. `status` cannot see this, which is why item 3 exists. Whether item 3 ever passed on earlier builds is not
recorded.

**Fix.** `launchctl bootout gui/$UID/com.apple.weatherd` is refused: `150: Operation not permitted while System
Integrity Protection is engaged`. Stopping the process works: `pkill -x weatherd` as the user, and a minute later
`weatherd` had not come back, because a disabled service is not restarted. The reassert
(`hardening/macos-service-toggle-reassert.sh`) now ends with a stop pass: for each session entry it reads the pid from
`launchctl print`, checks the process belongs to the console user, sends SIGTERM as that user, and 10 s later logs
`[STOPPED]`, `[STILL RUNNING]` or `[RESTARTED]` per service. `REASSERT_STOP=0` skips it.

**Result, run by hand 2027-01-01 12:23.** Of 43 running session services: 22 stopped, 18 ignored SIGTERM, 3 came
straight back (CommCenter, identityservicesd, familycircled: other processes ask for them, and launchd starts them
whatever the disable says). 26 still ran afterwards, 381 MB RSS in all (largest duetexpertd 47.6, CommCenter 42.1,
identityservicesd 40.1, spotlightknowledged.updater 33.2). SIGKILL on two: duetexpertd stayed down, analyticsagent came
back within a minute; and suggestd, stopped at 12:23, was running again by 12:26. So stopping these is whack-a-mole for
~0.4 GB on a 128 GB machine. **Item 3 accepted as is:** the SIGTERM pass stays (it costs nothing and removes about half
at boot); no SIGKILL escalation. Treat item 3 as "some disabled services still run" from now on, not as a failure.

