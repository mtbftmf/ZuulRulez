# M5 Max Studio: current handoff

**Start here.** For any person or chat working on the M5 Max LLM stack. It replaces the three local November handoffs
(`handoff_mac_monitor_https.md`, its description file, and `handoff_code_maintenance.md`).

Live state read on the Studio 2026-12-22 (macOS and memory re-read 2026-12-26, Auto Router and tools checked 2026-12-27, quick-route sampling 2026-12-28);
repo history read to 2026-12-27. This is the only doc that has to carry current
version numbers. If another doc disagrees with this one, this one wins. If the Studio disagrees, the Studio wins.

## 1. Check before you trust any version here

Read-only. Run on the Studio:

```
~/bin/llm-stack.py status
mlx-serve --version
~/bin/llm-updates.py
sw_vers
```

Whoever upgrades a component updates section 2 in the same commit as the CHANGELOG line.

## 2. Live state

| Component | Now | Notes |
| --- | --- | --- |
| Mode | `qwen4` since Dec 6 | One model. Flash-Next and Gemma 4 are stopped, their agents disabled, and their packs deleted Dec 26: `llm-stack.py classic` stops before touching Qwen4 and prints the `hf download` commands (~110 GB) |
| Model | Qwen4-35B-A3B, 8-bit | ID `qwen4-35b-a3b`, pack `ddalcu/Qwen4-35B-A3B-MLX-Serve-8bit`; local files matched the published pack Dec 22 |
| Engine | **Splash 1.9.3** since Jan 1 | `incoai/tap/splash`, `brew pin`ned; LaunchAgent `com.$USER.splash-qwen4`, engine file `~/.config/macllm-stack/engine`. Switched with `llm-stack.py engine splash`: llm-compat 11 pass 0 fail, live graded base 20/20, vision 12/13 (the serial number, as always). Back: `llm-stack.py engine mlx-serve` |
| mlx-serve (fallback) | **26.12.6** (MLX 0.33.0), installed, agent disabled | Production Dec 22 to Jan 1; `brew pin`ned. Never use 26.12.3 (wrong KV-cache values on Qwen4). Retire later, maybe |
| Open WebUI | **0.14.3** | Upgraded from 0.14.0 on Dec 22 (security fixes) |
| Caddy | **2.11.9** | Upgraded from 2.11.7 on Dec 22 |
| macOS | **27.3.1** (26C91) | Installed on the Studio by Dec 26. After reboot `iogpu.wired_limit_mb` read 114688. The `run-powermetrics` sudo grant works on 27.3.1: `sudo -n -l` check `exit=0`, and `llm-energy.py` ran it with `sudo -n` on Dec 26 |
| System model (Task Model before Open WebUI 0.14) | `qwen4-tasks` (Jan 1) | Workspace model on Qwen4: thinking off, max_tokens 2048, hidden; `SYSTEM_MODEL_PARAMS` also sends thinking off and the cap. Open WebUI 0.14.3 serves it at `/api/v1/system_model/config` (the old `/api/v1/tasks/config` returns the web page). Needed because requests without a thinking setting now think; before, a search-query check could think for minutes and hold up the reply |
| Auto Router | v1.7.0 | Both routes go to Qwen4 through saved valves. The code defaults still name Gemma and Flash. Tools pass through since Dec 27 (section 2a). Quick route (thinking off) samples at temperature 0.7, top_p 0.8, top_k 20 since Dec 28 (`llm-stack.py valves`); no presence_penalty, which cost 30-50% speed |

| Service | Listens on | Job |
| --- | --- | --- |
| Qwen4 | `127.0.0.1:11234` | LaunchAgent `com.$USER.splash-qwen4` (Splash); `com.$USER.mlx-serve-qwen4` is disabled, loaded only after `llm-stack.py engine mlx-serve` |
| Open WebUI | `127.0.0.1:8080` | LaunchDaemon `com.openwebui.serve` |
| System Monitor | `127.0.0.1:9090` | LaunchDaemon `com.user.macmonitor` |
| Caddy, LAN HTTPS | `:8443` (Open WebUI), `:9443` (monitor) | LaunchAgent `sh.brew.caddy`, managed by `brew services` |
| Caddy admin | `127.0.0.1:2019` | |

Nothing should listen on `:11235`. Gemma being down is correct in qwen4 mode.

KV cache int8 (Splash's default; `--kv-format bf16` tested Jan 2: no better on the ~116K lookup or the ~110K code
tier, ~10% slower decode, so not used), activations `auto` (M5 default, confirmed in `/status`), cached states int8.
On this pack KV is ~11 KB per token at int8 (10 attention layers, 2 KV heads): Splash budgets 76.5 GB for it, 6.9M
tokens, so context length and concurrency are not memory-bound. Splash runs `local/qwen4-35b-a3b` from the pack link with `--served-model-name qwen4-35b-a3b --announce-served-name`,
Inco's DFlash2 draft (`~/.splash/drafts/`), `--max-context 192K --max-concurrent-requests 2 --idle-release off
--default-reasoning-effort none` (template `m5/launchd/qwen4/splash-qwen4.plist.template`). A request with no thinking
setting does not think (the log shows `effort absent → none · thinking off`); Auto, personas and `qwen4-tasks` set it
anyway. Metrics: `/status` (JSON) and `/metrics` (Prometheus); there is no `/metrics.json`. mlx-serve, if switched
back, runs with `--ctx-size 196608 --mtp --max-concurrent 2 --metrics`. `iogpu.wired_limit_mb` is 114688 on
purpose, set at boot by `com.user.m5-wired-limit`. It is a ceiling, not reserved memory.

**Memory.** On Splash 1.9.3, idle a few minutes after the switch (Jan 1): `/status` `memory_actual` 41.8 GB (peak
41.8), memory pressure normal; `top` 45G wired, 902M compressor, no swap. The 119G "used" is mostly file cache, not
the model. That is about 15 GB less wired than mlx-serve 26.12.6 (~60G), so more room for KV and other work. The mlx-serve history below stays for
the fallback. **On mlx-serve, memory at idle is the whole pack.** On 26.12.6 the server holds all weights resident from start: Dec 26, 3 minutes
after a reboot, `/metrics.json` showed `weights_live_bytes` 60.1 GB, `live_kv_bytes` 0, `mlx_cache_bytes` 0,
`hot_cache_bytes` 0.13 GB; `top` showed mlx-serve at 56G and PhysMem 60G wired, no swap, one model server, nothing
else above 1.7 GB (Open WebUI). It is not a leak and not the macOS update. The idle figure grew in two steps:

| Period | mlx-serve | Idle (`top`) | Likely cause |
| --- | --- | --- | --- |
| Dec 6-8 | 26.12.2 | ~40 GB | Only part of the pack resident; the rest loaded on first use |
| Dec 10-21 | 26.12.2 | ~45 GB | The new MTP head (swapped in and restarted Dec 10) |
| Dec 22 on | 26.12.6 | ~56 GiB (60.1 GB of weights) | The whole pack loaded up front |

That leaves roughly 50 GB under the wired limit for KV (196K context, two requests) and the rest of the system. A
second large model does not fit beside it: stop the live model first with `STOP_OWUI=0 flash-down.sh`. A PhysMem line
printed right after `flash-down.sh` still counts the stopping server (61-66 GB wired on Dec 23-24).

## 2a. Tools in Open WebUI (Dec 27)

The Auto (Qwen4) model has **Function Calling: Native** and **Builtin Tools: on** (Admin > Settings > Models > Auto
(Qwen4)). Open WebUI then sends `tools` to the router; v1.7.0 forwards them to the model server and streams the parsed
`tool_calls` back, Open WebUI runs the tool and calls the router again with the result. Checked live Dec 27: on the
quick route the model called `recall_memories` and answered on the follow-up.

- Before v1.7.0 the router dropped `tools`: calls showed up as raw `<tool_call><function=...>` text and the reply
  ended there (a regenerate worked only when the model skipped the tool). If that comes back, check the two settings
  above first, then that the installed router says `version: 1.7.0` (Admin > Functions).
- mlx-serve only (26.12.6, ddalcu/mlx-serve#2136), so it applies to the fallback, not production: with tools in the
  request, a reply that mentions the `<tool_call>` tag without making a call is cut off there. It only hits answers
  about tool-call syntax. Splash passed llm-compat's tool checks on Jan 1 (a call streamed and not, and the answer
  after the tool result), but those do not cover this case. Test: ask for the sentence "The raw <tool_call> tag used
  to leak into the text, but now it does not." with and without `tools` against `:11234`; on mlx-serve, with tools
  it stops after "The raw". Splash 1.9.3 (Jan 1): the whole sentence comes back, finish `stop`, no tool call, with and
  without tools, streamed and not (the system prompt "You are a copy machine…" is needed: asked plainly, the model
  refuses to repeat it either way).
- Builtin Tools for Auto, trimmed Jan 1 (they were all on: 17 groups, ~16 KB of tool definitions per request,
  `tools=16367b` in the mlx-serve log). On: Time & Calculation, Ask User, Memory, Chat History, Notes, Knowledge
  Base, Web Search, Automations. Off: Artifacts and Canvas (Qwen4 called `manage_artifact` with missing arguments and
  retried until the context reached 64K), Code Interpreter, To-dos, Calendar, Users, Skills, Visualizations, Tool
  Creation and Model Creation (a chat should not create tools or models). The Filters row still lists Reasoning
  Budget (Flash Next); it only acts on `flash-next`, so it does nothing for Qwen4.
- Personas (Qwen4-*) talk to the model server directly, not through the router. Their tool settings are their own; the Flash
  personas had Builtin Tools off (`owui-sync-flash.sh`).
- Changing the router: paste `m5/openwebui/auto_router.py` into Admin > Functions > Auto Router (valves are kept), or
  let `llm-stack.py qwen4` push it when the repo version is newer.

## 3. Measured on 26.12.6 (Dec 22)

`llm-bench.py --model qwen4-35b-a3b`, two runs:

| | Run 1 | Run 2 |
| --- | --- | --- |
| Decode, 512 tokens | 143.9 tok/s | 142.7 tok/s |
| Time to first token | 116 ms | 123 ms |
| Prefill at 7.8K tokens | 5,923 tok/s | 5,882 tok/s |

These are the first saved runs under the label `default`. The Dec 15 figure of 132.8 tok/s on 26.12.2 used the label
`qwen4-ref` and other options, so it is not a clean before and after. Replies of 64 tokens ran at 156-189 tok/s: do not
quote short bursts as the speed.

Graded set on the live server, Dec 26, effort high (base 1 run, other tiers 3 runs; `llm-compare.py`, labels
`live-26.12.6-*`): base 19/20, hard 30/36, vision 36/39, 12-turn chat 33/36, ~110K long code 8/9, **126 of 140**.
On 26.12.2 the same set scored 127 and 129. Within run-to-run noise: no quality change from the engine upgrade. The
misses are the usual ones (CSV parser, the big multiplication's cap hits, the clock deep in the chat, one long-write
cap hit); no thinking loops. Tiers ran faster (chat 1.9 vs 4.3 min).

Energy, Dec 26, `llm-energy.py` (powermetrics Combined Power = CPU + GPU + ANE, sampled back to back, 100%
coverage of every phase):

| Phase | Work | Average power | Wh per 1K tokens |
| --- | --- | --- | --- |
| Idle, model loaded | 30 s | 1.3 W | |
| Decode, thinking off | 9,000 output tokens in 62.8 s (143.4 tok/s) | 46.2 W | **0.090** (0.087 above idle) |
| Prefill | 104,199 prompt tokens in 18.1 s (5,747 tok/s) | 76.9 W | **0.0037** |

Generating a token costs about 24 times as much energy as reading one. A 3,000-token reply is about 0.27 Wh. The
Flash-era estimate (58.8 W at 83.5 tok/s, about 0.196 Wh per 1K) was about twice this. These cover the chip only:
memory, SSD, fans and power-supply losses are not included, so the wall reads more.

## 3a. Other engines, the long-context loop, sampling (Dec 21-28)

**Splash** (incoai) was tried with the live 8-bit pack linked in, not copied (`model-trial.sh`, `ENGINE=splash`,
`TRIAL_TESTS=only` for a 5-minute check). Latest, 1.9.2 on Dec 26: decode 152-166 tok/s, prefill 9,034 tok/s at
7.8K, TTFT 48 ms, against mlx-serve 26.12.6's ~143, ~5,900 and 116 ms. It is faster, mostly at reading prompts.
The full trial (1.9.3, Jan 1) graded 126/140 like mlx-serve 26.12.6, in 9.4 against 13.8 minutes; Splash has been
production since Jan 1 (section 2).

**The ~116K thinking loop.** On `hard-ctx-100k` (a two-hop lookup in a ~116K-token log of near-identical lines) the
model sometimes repeats one line of the log in its thinking until the 8,192-token cap. A tally of every saved run in
`~/llm-compare` (Dec 27):

| Engine and weights | Runs | Loops |
| --- | --- | --- |
| Splash 1.7.7-1.9.3, the 8-bit MLX pack | 45 | 5 |
| mlx-serve, the same files | 15 | 1 |
| Splash 1.7.7 and 1.9.3, unsloth UD-Q8_K_XL GGUF | 9 | 2 |
| Splash, OpenUncensored Q8_0 GGUF | 3 | 1 |

Updated Jan 1 with the two full trials on Splash 1.9.3: the MLX pack 2/3 (one cap hit, no repeated line), the GGUF
1/3 with its first two loops (x5 and x4). Jan 2, KV format A/B on the MLX pack, 12 runs each: int8 11/12 and bf16 11/12,
one loop each, both repeating a "locker code" line. The mlx-serve loop (Dec 6) repeated the same line as Splash 1.8.0's. 3/18 against 1/15 is not a significant
difference (Fisher p = 0.61): the loop is a Qwen4 behaviour that both engines show. Notes before Dec 27 said it was
Splash-only; that was wrong. The pack is 8-bit throughout, so 4-bit attention (the theory in Splash issue #1050) is
not the whole cause. The move to Splash on Jan 1 was for speed and memory, not the loop.
Retest Splash with `TRIAL_TESTS=only` when a release mentions long-context repetition.

**Sampling with thinking off** (the quick route), Dec 28, live server, 3 runs:

| Settings | Base | Vision | Base time | Vision time |
| --- | --- | --- | --- | --- |
| temperature 1.0, top_p 0.95, top_k 20 (Dec 6-28) | 57/60 | 36/39 | 2.1 min | 2.1 min |
| Qwen's non-thinking: 0.7, 0.8, 20, presence_penalty 1.5 | 60/60 | 36/39 | 2.8 min | 3.3 min |
| the same without presence_penalty (**now live**) | 60/60 | 36/39 | 1.8 min | 2.2 min |

The penalty made tasks 30-50% slower on mlx-serve 26.12.6 for no score difference, so it is left out. The thinking
routes keep temperature 1.0, top_p 0.95, top_k 20. Vision with thinking off now scores 36/39 (30/39 on Dec 6).

**Other candidates looked at and not adopted** (details in CHANGELOG): Qwen4 official FP8 as MLX mxfp8 (mlx-serve
refuses it, `EmbeddedPleMissing`), Qwen4 GGUFs on mlx-serve's llama.cpp (26.12.2 refused the `qwen4` tokenizer;
not retried on 26.12.6), the Splash loop adapter (27-42% slower), Muse Glimmer 1.5 30B (dense, slow), Mistral 5 Nano
(text-only builds or new engines). A thinking budget on image turns (`reasoning_budget_tokens`, honoured per
request) turned long-chat stalls into wrong answers (Dec 20), so it is not used.

## 4. Updates: check automatically, install by hand

Owner's rule: nothing installs itself. `llm-updates.py` only reports; `--install-weekly` runs it Mondays at 09:00 and
sends a notification. Do not add an auto-install.

| Component | Command |
| --- | --- |
| Splash (production) | `splash-upgrade.sh --check`, then `splash-upgrade.sh` (ends with `llm-compat.py`); roll back with `splash-upgrade.sh 1.9.3` |
| mlx-serve (fallback) | Only while it serves: `llm-stack.py engine mlx-serve` first, then `mlx-upgrade.sh`; `--check` works any time |
| Open WebUI | `owui-upgrade.sh` (backs up first), then send a real chat message |
| Caddy | `caddy-upgrade.sh`, then load both pages from another device |
| macOS | MacBook Pro first: `docs/os-update-canary-handoff.md` |

- Avoid a bare `brew upgrade`: it upgrades Caddy without the firewall step.
- After an mlx-serve upgrade: `llm-bench.py --model qwen4-35b-a3b`, update section 2 here and the memory text in
  `M5_MAX_SYSTEM_PROFILE.md`, then `owui-memories.py` and `owui-memories.py --apply`.
- `--model` takes the model ID, not a version. An unknown ID falls back to `:11235` and fails with "Connection refused".
- After a macOS update: `sudo -n -l /usr/local/bin/run-powermetrics; echo "exit=$?"` must print `exit=0`.

## 5. System Monitor

Source: `~/ZuulRulez-monitor/src/mac_monitor.py`, branch `M-ProcessorSystemMonitor`. `~/.local/bin/mac_monitor.py` is a
symlink to it, so an edit or branch switch there is live at the next restart. There is no copy step.

Restart:

```
sudo launchctl bootout system/com.user.macmonitor
while pgrep -f '[m]ac_monitor\.py' >/dev/null; do sleep 1; done
sudo launchctl bootstrap system /Library/LaunchDaemons/com.user.macmonitor.plist
sleep 15
pgrep -f '[m]ac_monitor\.py'
```

A new PID proves the restart. **Never wait on `pgrep -x mac_monitor`**: the process is named Python, so it always prints
nothing and the wait does nothing. Do not use `kickstart -k` here; it once left the old process running.

- **`/api`** returns `models` (a list with id, icon, text, colour). The old `FLS` and `G4` keys are gone.
- **Peaks file:** `~/.local/share/macmonitor_peaks.json`, schema 3, keys `q4`, `fls`, `g4`. Edit it only after the
  `pgrep -f` wait above, with a backup.
- **Peak guard:** works since Dec 22. From Nov 16 to Dec 22 it could not reject anything (the median helper returned
  `None` and the completion count was never saved), so any peak stamped in that window is unverified.
- **What counts as a peak:** one solo reply of at least 256 tokens, not above 1.3x the median of recent replies. The
  median needs 5 replies after each monitor restart, so the first replies after a restart are not checked. `fls` was
  cleared; `g4` 152.0 is unverified.
- **`q4` on Splash (Jan 1):** the first Splash reader timed rates by the poll clock and set 235 (it read 195 then 145
  on a ~153 tok/s reply). That peak was removed, with a backup, after the engine-clock fix; the old mlx-serve peak
  (~153) went with it. It now reads 160, set by one check reply that matched Splash's own 159.8. To do: after a few
  days of real traffic, check it against the everyday 150-160; if it sits well above, clear it again (bootout, the
  wait above, backup, delete `q4` from `max_tps` and `max_tps_ts`, bootstrap) and let traffic set it.
- **Rejections:** `grep 'peak guard' ~/Library/Logs/macmonitor.err | tail -5`. On mlx-serve, two or more replies
  landing in one 5 s poll are rejected on purpose. On Splash each reply is measured over its own decode span on
  Splash's clock, and overlapping replies never set a rate. Repeated single-reply rejections at similar speeds mean
  1.3x is too tight.
- **Power:** 121.5 W (Nov 27) is the highest reading, workload unknown. 92.7 W is the highest with a known solo workload.
- **Log noise:** `NSXPCSharedListener` lines are harmless.

## 6. HTTPS and client devices

Setup, CA trust per device and the PKI controls: `m5-max-https.md`.

- **Checking the Caddyfile:** use `caddy adapt --config /opt/homebrew/etc/Caddyfile`. From a login shell,
  `caddy validate` can create a second CA under your user.
- **Firewall:** the macOS firewall lists Caddy by its versioned path. The old entry must be removed before the new one is
  added, or the add is ignored without an error. `caddy-upgrade.sh` does this.
- **Works in Terminal but not in Chrome, on one Mac:** Chrome's Local Network permission, not the Studio. Try Safari
  first. Then System Settings > Privacy & Security > Local Network: **Google Chrome** and **Google Chrome Helper
  (Aperitif)** must both be on; toggle them off and on, reopen Chrome. Duplicate Chrome rows can be removed with the
  minus button; Chrome asks again, possibly only after a restart.
- **502 from Caddy:** the service behind it is down. For Open WebUI, usually `flash-down.sh` without `STOP_OWUI=0`.

## 7. Claims in older notes that are wrong

| Old claim | Correct |
| --- | --- |
| Flash-Next and Gemma 4 are the running models | Qwen4 alone since Dec 6 |
| mlx-serve thinks only when a request asks | Since 26.12.6 a request without a thinking setting thinks (Qwen4 default high). Open WebUI's tasks therefore use `qwen4-tasks` (thinking off, 2048 cap) since Jan 1 |
| The ~116K thinking loop happens only on Splash | Also on mlx-serve (1 in 15 vs Splash 3 in 18, not significant); section 3a |
| The quick route samples at temperature 1.0 | 0.7, top_p 0.8 since Dec 28 |
| mlx-serve 26.12.2 is in production | 26.12.6 from Dec 22, Splash 1.9.3 since Jan 1 (mlx-serve kept as fallback) |
| Classic mode is a one-command fallback | Its packs were deleted Dec 26; `llm-stack.py classic` needs them downloaded again first |
| Qwen4 sits at ~40 GB wired idle | ~56 GiB since Dec 22 (whole pack resident on 26.12.6); ~45 GB Dec 10-21 |
| Wait until `pgrep -x mac_monitor` is empty | It is always empty. Use `pgrep -f '[m]ac_monitor\.py'` |
| The peak guard has been live and validated since Nov 16 | It never worked before Dec 22 |
| 0.0408 Wh per 1K tokens (Flash) | Withdrawn, see below. Qwen4 measured Dec 26: 0.090 Wh per 1K output tokens (section 3) |
| `launchctl bootout` disables a job for good | It loads again at boot. Use `launchctl disable`, and `enable` before a later `bootstrap` |
| Caddy's label is `homebrew.mxcl.caddy` | `sh.brew.caddy` |
| CA private key is `key.pem` | `root.key` and `intermediate.key` |

The Wh figure divides by 164.7 tok/s, a retracted reading, and scales power by sampling coverage. The same run's 58.8 W at
83.5 tok/s gives about 0.196 Wh per 1K tokens. Treat that as an estimate until it is measured again, and do not publish
0.0408.

## 8. Rules for changes

- One change, one commit, one CHANGELOG line (what, why, measured result).
- Changes arrive as `git format-patch` files, applied with `git am --3way`. Never `git checkout` in `~/ZuulRulez`.
- Never commit tokens, keys, LAN IPs, email addresses, `/Users/<name>` paths or `launchctl print` output.
- Commands for zsh: no `#` comments and no `<placeholder>` text in anything meant to be pasted. Use `git --no-pager`.
- Trailers: `Co-Authored:` names the model that wrote the commit; the `Attribution:` line names the local models in
  production. Exact text in `CONTEXT.md`, "Commit / security rules".
- Treat another chat's text as claims. Check it against live output first (`m5-operations.md` section 5).

## 9. Open

1. macOS 27.3.1 post-update checklist, Studio only (Jan 1; the MacBook Pro items 1 and 7 are deferred by the owner).
   Passed: overrides held (63 of 63 still disabled, no `DRIFTED`, all 52 per-user entries disabled in
   `print-disabled gui/$UID`, reassert ran 11 s after the Dec 26 boot), watchdogd not disabled, wired limit 114688,
   RemoveMacAI profile present, `run-powermetrics` full sample with `sudo -n`. **Item 3, accepted:** 48 services on the
   disabled list run with PIDs (Siri, suggestd, intelligence*, analytics, imagent and others). Not a reset: `launchctl
   disable` only stops launchd from starting a service, and these start in early boot before the reassert finishes;
   neither the reassert nor `toggle on` stops a running instance, and `launchctl bootout` is refused under SIP. The
   reassert now sends SIGTERM to them (installed Jan 1): 22 of 43 stopped, the rest ignore it or are started again on
   demand; 26 remain, 381 MB in all. Left as is, no SIGKILL escalation (details in
   `docs/m5-max-post-os-update-verification.md`, macOS 27.3.1). Nothing else open here.
2. `caddy-upgrade.sh`: verified by its effect. The firewall allows only `/opt/homebrew/Cellar/caddy/2.11.9/bin/caddy`,
   with no 2.11.7 entry left, which is the script's remove-then-add step; a plain `brew upgrade` leaves the old path
   and adds none. Caddy is 2.11.9 (Dec 22 upgrade). No log of the run itself: the script keeps none.
3. Upstream mlx-serve issues to watch. Since Jan 1 they matter only for the fallback engine:
   - ddalcu/mlx-serve#2136: reply cut off at `<tool_call>` when tools are present (section 2a). Splash does not have
     it (tested Jan 1).
   - ddalcu/mlx-serve#1801: Qwen4 GGUFs do not load. UD-Q8_K_XL failed Dec 15 on 26.12.2 and 26.12.4, on both
     the llama.cpp path (`unknown pre-tokenizer type: 'qwen4'`) and `--mlx-gguf` (missing `k_proj.scales`); not
     yet tried on 26.12.6. A release binary can be tried without touching production: unpack
     `mlx-serve-bin-macos-arm64.tar.gz` into `~/llm-trial` and pass `SERVE_BIN` (plus `TRIAL_MLX_GGUF=1` for the MLX
     path) to `model-trial.sh`.
   - UD-Q8_K_XL on Splash 1.9.3, full trial Jan 1: 124/140 (base 19, hard 31, vision 36, chat 30, long 8), against
     126 for the MLX pack on both engines; ~116K lookup 1/3 with two loops; clock deep in the chat 1/3 (MLX pack 2/3);
     decode 118.6 tok/s on the 512-token bench (MLX pack 160-175), prefill 7,256 tok/s at 7.8K (9,009), TTFT 50 ms.
     The score gap is noise; the ~30% slower decode is not, and its Dec leads (the ~116K lookup, the clock) did not
     come back. **Closed: production stays on the MLX pack.** #1801 now matters only if mlx-serve comes back.

4. Qwen4 moved to Splash on Jan 1 (done; section 2; idle memory recorded). Left: retest the
   ~116K loop on Splash with `TRIAL_TESTS=only` when a release mentions long-context repetition; decide later whether
   to retire mlx-serve (then `brew uninstall`, remove its plist, and drop `engine mlx-serve`).

## 10. Other docs

| File | Use it for |
| --- | --- |
| `README.md` | Commands, modes, benchmarks |
| `CHANGELOG.md` | What changed, when and why |
| `m5/docs/M5_MAX_SYSTEM_PROFILE.md` | Server settings, metrics fields, Open WebUI memory text |
| `m5/docs/m5-operations.md` | launchd rules, drift check, working across chats |
| `m5/docs/m5-max-https.md` | Caddy, CA trust, PKI controls |
| `m5/docs/CONTEXT.md` | History: Flash and Gemma era measurements, commit rules |
| `docs/os-update-canary-handoff.md` | macOS updates |
