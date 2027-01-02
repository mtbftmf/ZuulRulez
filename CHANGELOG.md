# Changelog

Newest first. Entries before Oct 16, 2026 were reconstructed from chat history.

## 2027-01-02
- `--kv-format` A/B on the live 8-bit MLX pack (Splash 1.9.3, Inco DFlash2, trial port, 128K, live server stopped),
  same session: int8 (Splash's default, production) vs bf16. ~116K lookup, 12 runs each: 11/12 both, one loop each
  (x4, a repeated "locker code" line). ~110K code tier, 3 runs: int8 9/9, bf16 7/9 (long-write refund 74.72 vs 74.73
  twice, the known rounding item). llm-bench: decode 172.3 vs 154.0 tok/s (median of 3; int8 151-177, bf16 153-158),
  prefill 8,911 vs 8,702 tok/s at 7.8K, TTFT 48 vs 49 ms. Why: KV memory is no object on this pack, so bf16 was a
  pure quality bet on the measured weak spot. Result: no gain, ~10% slower decode; production stays int8. The lookup
  went 22/24 over both arms, the best run of it so far; loop table (HANDOFF 3a) now 5 in 45 runs for the MLX pack on
  Splash. Context (192K) and concurrency (2) left as they are.
- `model-trial.sh`: `TRIAL_SERVE_ARGS` appends server flags (space-separated, any engine), so one setting can be A/B
  tested on the same model, e.g. `TRIAL_SERVE_ARGS="--kv-format bf16"` with `TRIAL_TAG`. Why: Splash's `/status`
  memory plan shows the KV cache is not a constraint on this pack (10 attention layers, 2 KV heads, ~11 KB per token
  at int8; 76.5 GB budgeted, 6.9M tokens), so `--kv-format bf16` (twice the KV, ~4 GB at 192K) is a pure quality
  question, and the only one worth testing against the measured weak spot (the ~116K lookup: 3 loops in 21 runs on the
  MLX pack). Also recorded from `/status`: KV int8, activations `auto`, cached states int8, 2 concurrent requests,
  ~49.8 GB held after a day of chats. Result: `bash -n` clean; trial not run yet.

## 2027-01-01
- UD-Q8_K_XL (unsloth/Qwen4-35B-A3B-GGUF) on Splash 1.9.3 with DFlash2, full trial, live model stopped: 124/140
  (base 19/20, hard 31/36, vision 36/39, 12-turn chat 30/36, ~110K code 8/9), against 126 for the live MLX pack on
  Splash 1.9.3 that morning (20/31/35/33/7) and on mlx-serve 26.12.6. ~116K lookup 1/3: runs 1 and 3 hit the 8192 cap
  in loops (x5, x4), the first loops recorded for this GGUF (now 2 in 9 runs; MLX pack on Splash 3 in 21). Clock deep
  in the chat 1/3 (turn 5 read 4:40 and 4:37; MLX pack 2/3); clock as a single image 3/3 (MLX pack 2/3); serial
  failed as on every setup. `llm-bench`: decode 118.6 tok/s, prefill 7,256 tok/s at 7.8K, TTFT 50 ms (MLX pack 160-175,
  9,009, 48). Why: the Dec runs on Splash 1.7.7 (132 and 127) left open whether it should replace the MLX pack now
  that Splash is production. Result: no. The score gap is within noise, but decode is ~30% slower and prefill ~20%
  lower, and the Dec leads on the ~116K lookup and the clock did not repeat. HANDOFF section 3a loop table and section
  9 item 3, and the system profile's graded row, updated. A summary from another chat said the lookup went 4/6 and
  mlx-serve 6/6; the saved runs say 1/3 here, and the MLX pack was 3/6 in Dec.
- Reassert stop pass, run by hand on the Studio (12:23): of 43 running disabled session services, 22 stopped, 18
  ignored SIGTERM, 3 restarted at once (CommCenter, identityservicesd, familycircled). 26 remained, 381 MB RSS in all.
  SIGKILL test: duetexpertd stayed down, analyticsagent came back within a minute; suggestd, stopped at 12:23, was back
  by 12:26. Why: checking the fix before deciding on more. Result: item 3 of the 27.3.1 checklist accepted as is;
  the SIGTERM pass stays, no SIGKILL escalation (whack-a-mole for ~0.4 GB of 128 GB). HANDOFF item 1 closed apart from
  the deferred MacBook Pro items.
- `hardening/macos-service-toggle-reassert.sh`: after the disables, stop each disabled session service that is
  running (pid from `launchctl print`, only processes owned by the console user, SIGTERM sent as that user), then
  log `[STOPPED]`, `[STILL RUNNING]` or `[RESTARTED]` 10 s later; `REASSERT_STOP=0` skips it. Why: on macOS 27.3.1
  all 63 overrides held but 48 of the disabled services ran, started in early boot before the reassert;
  `launchctl bootout gui/$UID/com.apple.weatherd` is refused under SIP (error 150), while `pkill -x weatherd` stopped it
  and it did not come back within a minute. Result: `bash -n` clean; a mock run (fake launchctl/stat/id/ps/sudo, real
  processes) stopped two running services, reported a respawning one as `[RESTARTED]`, skipped a service that was not
  running and left the system entry alone. Not yet run on the Studio. hardening README, verification doc and HANDOFF
  item 1 updated.
- Three open items settled on the Studio. (1) ddalcu/mlx-serve#2136 does not affect Splash 1.9.3: a sentence with
  `<tool_call>` in it came back whole, finish `stop`, no call, in all four runs (tools on/off, streamed or not), as
  did a control sentence. The first try, asked plainly, was refused by the model both with and without tools, so it
  needs the copy-machine system prompt. (2) `caddy-upgrade.sh` verified by its effect: the firewall allows only
  Caddy 2.11.9's Cellar path, with no 2.11.7 entry, which only the script's remove-then-add step produces. (3) macOS
  27.3.1 checklist on the Studio (MacBook Pro items deferred): overrides held (63/63, 52/52 per-user disabled,
  reassert 11 s after boot), watchdogd, wired limit, profile and the powermetrics grant pass; item 3 fails: 48 disabled
  services run, because they start before the reassert and `launchctl disable` does not stop a running service. Why:
  the architecture review's stale-doc list. Result: HANDOFF section 2a and 9 and the post-update verification doc
  updated; the reassert bootout fix is written up, not applied.
- HANDOFF and system profile corrections from the architecture review. (1) Section 2a: the `<tool_call>` cut-off
  (ddalcu/mlx-serve#2136) is an mlx-serve bug, so it is now marked as the fallback's. Splash passed llm-compat's tool
  checks, which do not cover this case, so the repro is listed as not yet run on Splash. (2) Section 9 item 3: the
  mlx-serve issues matter only for the fallback; UD-Q8_K_XL already runs on Splash (Dec, 1.7.7: 132 and 127 of 140),
  so a full rerun on 1.9.3 is the open question, as separate GGUF files, not through the pack link. (3) Speed to quote:
  150-160 tok/s for real thinking-off replies (Splash's per-reply timings), 160-175 only as the 512-token benchmark;
  system profile and Open WebUI memory 3 changed (apply with `owui-memories.py --apply`). (4) Section 5: the `q4`
  peak history on Splash, why the guard does not check the first replies after a restart, and a to-do to check the
  peak against real traffic in a few days and clear it again if it sits well above 150-160. Why: stale statements
  after the Jan 1 switch. Section 9 items 1 and 2 (macOS 27.3.1 checks, `caddy-upgrade.sh`) are unchanged until
  their runs are recorded here.
- Splash idle memory, live, a few minutes after the switch: `/status` `memory_actual` 41.8 GB (peak 41.8), pressure
  normal; `top` 45G wired, 902M compressor, no swap (the 119G "used" is mostly file cache). Why: the last open
  number from the switch. Result: about 15 GB less wired than mlx-serve 26.12.6's ~60G idle; HANDOFF section 2 and
  the system profile updated. The Open WebUI memories (applied the same day, backup taken) still say 43.6 GB
  loaded, which is close enough to leave.
- Qwen4 now runs on Splash 1.9.3; mlx-serve 26.12.6 stays installed, pinned and disabled as the fallback. Done on
  the Studio with `brew install incoai/tap/splash` and `llm-stack.py engine splash`: the DFlash2 draft (791 MB)
  downloaded once, mlx-serve stopped, Splash served `qwen4-35b-a3b` about 25 s after loading, and the thinking check
  passed (quick route off, strong on, no setting off). `llm-compat.py`: 11 pass, 0 fail (the alias now passes;
  `/metrics.json` 404, `/status` and `/metrics` 200). Live graded spot check, effort high: base 20/20 in 0.4 min,
  vision 12/13 in 0.6 min (the serial number, missed on every engine). Splash's log showed Open WebUI's requests
  arriving with thinking off (`effort absent → none · enable_thinking false`), one of them 5,703 tokens.
  `brew list --pinned` lists splash. Why: same graded score as mlx-serve with ~30% less wall time, ~50% faster
  prefill and ~16 GB less wired (full trial, same day). Result: README, HANDOFF (sections 2, 3a, 4, 7, 9) and the
  system profile, including the three Open WebUI memories, now describe Splash; apply the memories with
  `owui-memories.py --apply`. Back: `llm-stack.py engine mlx-serve`.
- Qwen4 engine switch, mlx-serve or Splash, not run yet. New `llm-stack.py engine splash|mlx-serve` and
  `~/.config/macllm-stack/engine` (default mlx-serve). Splash runs as `com.$USER.splash-qwen4`
  (`m5/launchd/qwen4/splash-qwen4.plist.template`): the same pack link, `:11234`, `local/qwen4-35b-a3b` with
  `--served-model-name qwen4-35b-a3b --announce-served-name` (the alias that failed llm-compat), Inco's DFlash2
  draft in `~/.splash/drafts/` (downloaded once, so a start never fetches), `--max-context 192K`,
  `--max-concurrent-requests 2`, `--idle-release off`, `--default-reasoning-effort none`, ThrottleInterval 30 and
  ExitTimeOut 45 (Splash's launchd advice). The switch checks the binary (and pins it), pack and draft before it
  stops anything, stops and disables the old agent, starts the new one, warms it and runs the thinking check; if
  the model does not come up or the check fails it starts the old engine again. `qwen4`, `pack`, `classic` and
  `status` follow the engine. `flash-up.sh`, `flash-down.sh`, `m5-health.sh`, `m5-report.sh` (Splash `/status`
  instead of `/metrics.json`), `log-trim.sh` and `llm-compat.py` (`/status` as INFO) follow it too.
  `mlx-upgrade.sh` takes `UPGRADE_FORMULA`, and refuses, except `--check`, to upgrade the engine that is not
  serving; new `splash-upgrade.sh` runs it for `incoai/tap/splash` and then `llm-compat.py`. The System Monitor
  reads Splash in its own patch (M-ProcessorSystemMonitor). Why: Splash 1.9.3 scored the same 126/140 with ~30%
  less wall time, ~50% faster prefill and ~16 GB less wired; llm-compat passed everything but the alias. The user
  keeps mlx-serve installed as the fallback. Result: switch, switch back and the failed-start rollback checked
  with a stand-in launchctl and server; shell syntax checked (bash, zsh). Also: the Dec 29 entry sat above this
  date and is moved below it, with its home path taken out.
- New `llm-compat.py` and `model-trial.sh TRIAL_TESTS=compat`: a read-only check that a model server does what the
  stack relies on (the model id and the `qwen4-35b-a3b` alias used by the router, task model and personas; thinking
  off and on through chat_template_kwargs and the default with neither; effort low/high/xhigh; tool calls streamed
  and not, and the follow-up after a tool result; an image; usage in a stream; max_tokens; two requests at once;
  `/health`, `/metrics.json`, `/metrics`). FAIL exits 1. Why: before any move to Splash, the differences that would
  break Auto, the task model or the monitor have to be known. Result: checked against a stub server (12 pass,
  endpoint lines informational); to be run on mlx-serve (reference) and a trial Splash.
- Full Splash trial (brew installed 1.9.3), the live 8-bit pack linked in, Inco DFlash2 draft, effort high, live
  Qwen4 stopped (`STOP_OWUI=0`), compared with mlx-serve 26.12.6 (`live-26.12.6-*`, Dec 26):

  | | Splash 1.9.3 | mlx-serve 26.12.6 |
  | --- | --- | --- |
  | llm-bench decode, 512 tok sampled | 160-175 tok/s | ~143 |
  | Prefill at 7.8K / TTFT | 9,009 tok/s / 48 ms | ~5,900 / 116 ms |
  | Base / hard / vision / chat / long | 20 / 31 / 35 / 33 / 7 | 19 / 30 / 36 / 33 / 8 |
  | Total of 140 | **126** | **126** |
  | Tier wall time (base+hard+vision+chat+long) | 9.4 min | 13.8 min |
  | Thinking loops / cap hits | 0 / 3 | 0 / 4 |
  | Wired with the model loaded | 43.6 GB | ~60 GB |

  The ~116K lookup went 2/3 (one cap hit without a repeated line). Why: a Reddit user's 190-200 tok/s with Splash +
  DFlash2 in agentic coding, and the Dec 27 finding that the loop is not Splash-specific. Result: same quality,
  about 30% less wall time on the graded set (hard 4.4 vs 6.5 min, vision 1.3 vs 2.4, long 1.6 vs 2.3, chat 1.6 vs
  1.9), prefill ~50% faster, ~16 GB less wired. Splash is a real candidate for production; not switched yet (needs
  a plan: service, pinning, router and task-model IDs, monitor, tool calls). Splash, the draft and the link were
  removed afterwards; Qwen4 on mlx-serve came back with Open WebUI up throughout.
- Open WebUI, Auto (Qwen4) model, Builtin Tools trimmed from all 17 groups to 8 (Time & Calculation, Ask User,
  Memory, Chat History, Notes, Knowledge Base, Web Search, Automations). Why: Qwen4 looped on `manage_artifact`
  (Artifacts) with bad arguments in the chat that stalled; each request carried ~16 KB of tool definitions; Tool and
  Model Creation let a chat create tools and models. Result: set in the UI and saved; recorded in HANDOFF 2a.
- `llm-stack.py` task-model step for Open WebUI 0.14.3: the Task Model is now the System Model, served at
  `/api/v1/system_model/config` with `SYSTEM_MODEL`, `SYSTEM_MODEL_EXTERNAL` and `SYSTEM_MODEL_PARAMS` (params applied
  to every background task). The old `/api/v1/tasks/config` answers 200 with the web app's HTML, so the first
  `valves` run crashed on JSON. Now: the System Model address is tried first, then the old one; in qwen4 mode both
  model keys point at `qwen4-tasks` and `SYSTEM_MODEL_PARAMS` gets `max_tokens` 2048 and thinking off; the change is
  re-read to confirm; classic restores the saved values. `api()` raises a clear "returned text/html, not JSON"
  instead of a JSON traceback. If neither address answers, it says to set the System Model by hand. Also: the
  Open WebUI token in the browser is now an API key (`sk-...`), and copying a command after the token replaced it
  on the clipboard; token prompts now use `read -rs`. Result: tested against a stub of both addresses (create,
  already set, classic restore).
- Replies sometimes never started until Regenerate. Cause: on mlx-serve 26.12.6 a request without a thinking setting
  thinks (Qwen4's template default, reasoning_effort high); checked with a bare request ("Reply with one word"):
  289 characters of reasoning. Open WebUI's background tasks send none, and its task model was plain
  `qwen4-35b-a3b`, so titles, tags and the search/retrieval query check thought, with max_tokens "auto" (~190K). The
  mlx-serve log showed the query check ("Analyze the chat history to determine the necessity of generating
  search...", stream=false, thinking=true) still thinking when Open WebUI hung up (`[cancel] client disconnected while
  decoding (non-stream)`); the reply waits for that check. mlx-serve has no option for the default (only
  `--thinking-temp` and the server-wide `--reasoning-budget`). Changes: `llm-stack.py` creates a hidden workspace
  model `qwen4-tasks` on Qwen4 (thinking off via custom_params chat_template_kwargs, max_tokens 2048, temperature
  0.7, top_p 0.8, top_k 20) and makes it the task model in qwen4 mode; `valves` now also syncs the task model.
  System profile memory 2, HANDOFF and README no longer say mlx-serve thinks only when asked. Why: a background
  task must not hold up a reply. Result: compiled; confirmation is the next task request in the mlx-serve log
  showing thinking=false. The same chat also had tool calls failing on arguments (`manage_artifact() missing ...
  'method'`, `Operation 0: Field required`); separate, not changed here.

## 2026-12-29
- New `m5/bin/ecc-rate` and `m5/bin/ecc-log`: per-boot ECC reporting from `vm.vm_ecc_corrected_count` and
  `vm.vm_ecc_uncorrected_count`, logging epoch, boot epoch, corrected and uncorrected to `~/ecc.log`. `ecc-rate`
  prints a boot-to-boot table plus a since-boot footer and flags any nonzero uncorrected count. Why: a raw
  `sysctl` read gave no context, and a rate computed across a reboot printed a negative rate and a bogus 3.1/hr
  window once a reset landed above the stale pre-reboot value. Result: the Dec 8 boot reads 218.0/hr over 49.6 h
  and the Dec 26 boot 104.6/hr over 68.4 h, both with 0 uncorrected; rates track DRAM traffic (0/hr idle, ~372/hr
  under sustained inference), so the box is healthy. The counters proved boot-bounded, not lifetime, across three
  boots (Dec 15, Dec 26). `~/ecc.log` and the baseline LaunchAgent are deliberately not committed: the log is
  machine data and the plist hard-codes the home path.
## 2026-12-28
- HANDOFF.md section 3a: Splash results, the corrected ~116K loop tally (Splash 3/18, mlx-serve 1/15, p = 0.61),
  the Dec 28 sampling table, and the candidates tried and not adopted. Why: the handoff had no record of the engine
  comparison, and older notes still said the loop was Splash-only. Result: one section a new chat can rely on.
- Auto Router quick route (thinking off) now samples with Qwen4's non-thinking settings: `FAST_PARAMS` temperature
  0.7, top_p 0.8, top_k 20, min_p 0 (was the thinking-mode 1.0 / 0.95 carried over on Dec 6). New `llm-stack.py
  valves` pushes the valves for the current mode without switching anything else. Live server, `--effort off`, 3
  runs: base 57/60 at temperature 1.0, 60/60 with Qwen's settings plus presence_penalty 1.5, 60/60 without the
  penalty; vision 36/39 in all three. With the penalty, tasks ran 30-50% slower (base 2.8 vs 2.1 min, vision 3.3 vs
  2.1); without it base took 1.8 min and vision 2.2. Why: Unsloth's Dec 28 Qwen4 card repeats Qwen's sampling
  advice for non-thinking mode, and the router still sent the thinking-mode values. Result: adopted without the
  penalty. Vision with thinking off now scores 36/39 (30/39 on Dec 6 with the old MTP head and mlx-serve 26.12.2).

## 2026-12-27
- HANDOFF: the `run-powermetrics` sudo check is marked passed on macOS 27.3.1 (section 2 macOS row, open item 1).
  Why: the handoff still said it was to be run. Result: `sudo -n -l /usr/local/bin/run-powermetrics` printed
  `exit=0` on the Studio, and the Dec 26 `llm-energy.py` run used `sudo -n` on it successfully. Open item 1 keeps
  only the post-update verification doc; item 2 (`caddy-upgrade.sh`) stays unverified, as no real run is recorded.
- HANDOFF: section 2a (tools in Open WebUI: the two Auto model settings, how the v1.7.0 path works, the #2136 limit,
  personas, how to install the router) and open item 3 (upstream issues #2136 and #1801 with the `SERVE_BIN` trial
  method). Why: today's router change and its live check were only in the README and CHANGELOG. Result: the
  handoff covers the Dec 27 state.
- Correction to the entry below and the README note: the `<tool_call>` truncation was seen on mlx-serve 26.12.6 (live
  since Dec 22), not 26.12.2. Why: the version was taken from an outdated handoff. Result: README fixed; the issue
  (ddalcu/mlx-serve#2136) gets a correction comment.
- Auto Router v1.7.0 checked live: Auto (Qwen4) on the quick route called `recall_memories` natively and answered
  on the follow-up turn (Function Calling Native, Builtin Tools on). Replies about tool-call syntax were still cut off
  where the model wrote `<tool_call>`; direct test on mlx-serve: with tools the reply ends there (finish stop, no
  calls), without tools it comes back whole (the special token skipped). README (Auto Router) notes it as a known
  limit; the duplicate Dec 27 heading from the v1.7.0 entry is merged. Why: so the truncation is not taken for a
  router fault. Result: reported as ddalcu/mlx-serve#2136.
- Auto Router v1.7.0: tool calling through the router. The router forwards `tools`, `tool_choice` and
  `parallel_tool_calls` from Open WebUI's request, streams the server's `tool_calls` deltas (and the
  `finish_reason` that ends them) back as OpenAI chunks, and returns the whole JSON for a non-streamed reply with
  tool calls. README (Auto Router), system profile, router policy and HANDOFF say v1.7.0. Why: on the quick route
  Qwen4 called Open WebUI's `recall_memories`, but v1.6.0 sent no `tools` to mlx-serve and passed only text, so the
  call arrived as raw `<tool_call><function=recall_memories>` XML and the reply ended with no answer (it worked only
  when a regenerate answered without the tool). Result: tested against a stub server: tools and `tool_choice` are
  forwarded with the route's kwargs; reasoning, then a tool call split over two chunks, then `finish_reason
  tool_calls` come back as `<think>` text plus three OpenAI chunks; the follow-up with a `tool` message is forwarded
  unchanged and answered as text; requests without tools are unchanged. Needs Function Calling Native on the Auto
  model in Open WebUI; to be checked live after install.
- Correction: the ~116K thinking loop is not Splash-only. Several entries (Dec 9, Dec 21 and Dec 26) said mlx-serve
  never looped on `hard-ctx-100k`. A tally of every saved run in `~/llm-compare` shows the Dec 6 mlx-serve trial of
  the same 8-bit pack (`trial-Qwen4-35B-A3B-MLX-Serve-8bit-hard`) looped once, on the same line as Splash 1.8.0
  (`"staffing note: the ghent office is managed by ada costa"` x4). Counts on that task: Splash, plain 8-bit MLX,
  3 loops in 18 runs (1.8.0, 1.9.1, 1.9.2; 1.7.7 none in 3); mlx-serve, same files, 1 in 15; Splash, UD-Q8_K_XL GGUF,
  0 in 6; Splash, OpenUncensored Q8_0 GGUF, 1 in 3 (x27). (The mlx-serve 4-bit flag of Dec 6 repeats a line 3
  times, under today's threshold of 4; it was a copied-log answer, as recorded then.) Fisher exact test on 3/18 vs
  1/15: p = 0.61, so the samples do not show that Splash loops more. Why: before reporting to Splash issue #1050,
  whose collaborator suspects the community MLX 4-bit checkpoint's 4-bit attention, router and shared experts.
  Result: the loop is a Qwen4 behaviour on this near-duplicate haystack that both engines show; an 8-bit-throughout
  MLX checkpoint still loops on both, so 4-bit attention cannot be the whole cause. Production stays on mlx-serve
  for stability, not because Splash loops; Splash 1.9.2 is faster (prefill ~9,000 vs ~5,900 tok/s, decode ~155 vs
  ~143). The earlier entries stand as written, corrected here.

## 2026-12-26
- Splash 1.9.2 focused check (`TRIAL_TESTS=only`, live 8-bit pack linked, Inco DFlash2 draft, live Qwen4 stopped
  first): llm-bench decode 152-166 tok/s (1.9.1: 150-164; mlx-serve 26.12.6: ~143), TTFT 48 ms, prefill 9,034 tok/s
  at 7.8K (1.9.1: 6,672; mlx-serve: ~5,900); wired 43.9 GB with the model loaded. The ~116K lookup 6 times: 5/6, one
  thinking loop (`"staffing note: the riga office is managed by gus"` x4 to the 8192 cap); mlx-serve's last six were
  6/6 with no loop. Why: the 1.9.2 notes claim faster Qwen4 prefill and decode (4-bit GGUF on a 36 GB M5 Max) and say
  nothing about loops. Result: prefill now ~50% faster than mlx-serve, decode ~10% faster, and the loop is still
  there: four Splash releases (1.7.7, 1.8.0, 1.9.1, 1.9.2) have looped on this task, mlx-serve never. Production
  stays on mlx-serve. Splash, the draft and the link were removed afterwards.
- First `llm-energy.py` run on the Studio (Qwen4 8-bit, mlx-serve 26.12.6, macOS 27.3.1): idle 1.3 W; decode 9,000
  tokens in 62.8 s (143.4 tok/s) at 46.2 W = 0.0895 Wh per 1K output tokens (0.087 above idle); prefill 104,199
  prompt tokens in 18.1 s (5,747 tok/s) at 76.9 W = 0.0037 Wh per 1K prompt tokens; coverage 100% in every phase.
  Why: HANDOFF open item 2. Result: about half the Flash-era estimate (~0.196); chip only (CPU + GPU + ANE).
  Recorded in HANDOFF section 3; the item is closed.
- New `llm-energy.py`: energy per 1K tokens on the live model. A sampler thread calls the System Monitor's
  `sudo -n /usr/local/bin/run-powermetrics` back to back and reads Combined Power (CPU + GPU + ANE); idle, decode
  (thinking off, tokens from usage.completion_tokens) and prefill (max_tokens 1, usage.prompt_tokens) are timed on
  the same clock; each sample's energy is split across phase boundaries by overlap; phases are summed only after
  the sample in flight has finished; coverage is printed. Reports Wh/1K tokens total and above idle. Why: HANDOFF
  open item 2 (the Dec 22 0.0408 figure was withdrawn). Result: phase arithmetic and overlap split checked with a
  stand-in powermetrics and server (100% coverage, figures match hand arithmetic); first real run follows.
- Graded set on mlx-serve 26.12.6 (live server, effort high, labels `live-26.12.6-*`): base 19/20, hard 30/36,
  vision 36/39, chat 33/36, long 8/9 = 126 of 140, against 127 and 129 on 26.12.2. Why: HANDOFF open item 2. Result:
  within noise, no quality change; misses are the known volatile tasks (CSV parser, multiplication cap hits, the
  clock late in the chat, one long-write cap hit), no loops. HANDOFF section 3 records it; the item is closed.
- Flash-Next and Gemma 4 packs deleted from the Studio (owner's decision after three weeks in qwen4 mode and the
  tests since). `llm-stack.py classic` now checks both packs first (`config.json` under `~/.mlx-serve/models/`)
  and, if either is missing, stops before touching Qwen4 and prints the `hf download` commands. Why: classic mode
  will not come back, and the packs held ~110 GB; without the check a switch would stop Qwen4 and then fail to
  start anything. Result: compiled; the check reads only local files. HANDOFF, README rollback row updated.
- HANDOFF.md and system profile: idle memory and macOS 27.3.1. Read on the Studio 3 minutes after a reboot on macOS
  27.3.1 (26C91): one model server, `/metrics.json` `weights_live_bytes` 60.1 GB with KV and caches near 0, `top`
  56G for mlx-serve, 60G wired, no swap, `iogpu.wired_limit_mb` 114688. Why: wired memory looked higher than the
  ~40 GB in older notes and the OS update was suspected. Result: the whole pack is resident on mlx-serve 26.12.6;
  idle grew ~40 GB (Dec 6-8) -> ~45 GB (Dec 10-21, new MTP head, both on 26.12.2) -> ~56 GiB (26.12.6, Dec 22). Not
  a leak, not the update. The 61-66 GB "after stopping" PhysMem lines of Dec 23-24 were printed before the server
  exited. HANDOFF section 2 now says macOS 27.3.1 (post-update checks still open, section 9).

## 2026-12-23
- `repo`: moved `gemma/hardening/` to `hardening/` (`git mv`, history kept). Why: the scripts are shared by the Studio,
  the MBP canary and the generic Gemma builds and contain no host-specific code, so a path under `gemma/` misdescribed
  them (the canary handoff already called the name historical). Result: paths updated in `gemma/rebuild/40-verify.sh`,
  `m5/bin/interim-archive.sh` (reports ABSENT until the repo is pulled) and the docs that name it; `50-harden.sh` found
  the folder by a relative path (`../hardening`), now `../../hardening`. The `# >>> gemma block-telemetry
  (gemma/hardening/block-telemetry.sh)` marker in `block-telemetry.sh` is unchanged on purpose: hosts files already
  carry it. Installed copies in `/usr/local/bin` and the reassert LaunchDaemon are untouched.

## 2026-12-24
- README: `OWUI_TOKEN` now comes from an Open WebUI API key. Why: Open WebUI 0.14 keeps the browser session in a cookie
  and removes `localStorage.token` on load (`src/lib/stores/session.ts`, v0.14.3), so the documented console command
  copies nothing usable. A 428 on `/auths/sessions/refresh/browser` in the console is that session's normal first step.
  Result: read from the v0.14.3 source; the scripts already accept API keys.
- docs: new `m5/docs/HANDOFF.md`, the one place for live versions, ports, restart steps and known-wrong older claims; it
  replaces three local November handoffs. README, system profile, router policy, HTTPS, operations and `CONTEXT.md`
  updated to match. Why: mlx-serve went to 26.12.6 on Dec 22 but every doc still said 26.12.2, so another chat found out
  only from an error message; and `CONTEXT.md` told new sessions to load a Nov 8 picture with Flash and Gemma running.
  Also recorded: Open WebUI 0.14.0 -> 0.14.3 and Caddy 2.11.7 -> 2.11.9 (both Dec 22). Withdrawn: 0.0408 Wh/1k (divided
  by the retracted 164.7 tok/s). Local account name removed from `m5-max-https.md`. Result: Dec 22 bench on 26.12.6,
  two runs: decode 143.9 / 142.7 tok/s, TTFT 116 / 123 ms, prefill 5,923 / 5,882 tok/s at 7.8K.
- `caddy-upgrade.sh`: remove the deleted version's firewall entry before adding the new one. Why: 07881e6 committed the
  earlier draft, which adds first; on macOS 27.3 `socketfilterfw --add` exits 0 but lists nothing while the old
  versioned path is still listed, so the script stops before restarting Caddy. The Dec 22 entry describes the fixed
  order, the file did not have it. Result: with a stand-in firewall that behaves that way, the committed version stops
  and this one lists the new path, drops the old one and changes nothing on a second run. The same order by hand worked
  on the Studio on Dec 22. Not yet run through a real Caddy upgrade.

- FP8 trial, second attempt (`STOP_OWUI=0 flash-down.sh`, Open WebUI stayed up): the Xet transfer failed again
  at 29 of 34 files; the HTTPS retry finished in 1 min 43 s (54 GB). mlx-serve then refused the pack at load:
  `error: EmbeddedPleMissing`. That mlx-serve reported itself as 26.12.6 (MLX 0.33.0), not the 26.12.2 recorded
  for production. `flash-up.sh` brought Qwen4 back and found Open WebUI already running, with no password prompt.
  Why: divinetribe/Qwen4-35B-A3B-FP8-MLX-mxfp8 (official FP8 weights in MLX mxfp8) won a 36-job community test on
  a 128 GB M5 at 94.3% vs 91.4% (one job). Result: not testable on mlx-serve; even a better score would need
  another engine in production, so it is dropped. The pack was removed (no `KEEP=1`).

- The FP8 trial itself never ran: `hf download` failed 20 minutes and 35 GB in, with a Xet transfer error (`CAS
  Client Error: Format error: I/O error: error decoding response body`), and model-trial.sh then deleted the 35 GB
  partial download. Changes: downloads (model, drafter, loop adapter) go through `hf_get`, which tries up to
  `TRIAL_DL_TRIES` times (default 3), resuming each time, the second and later attempts with
  `HF_HUB_DISABLE_XET=1` (plain HTTPS). A download that still fails is kept, whatever `KEEP` says, so the same
  command resumes it; `--remove` deletes it. Why: a transient transfer error should not cost a 60 GB re-download.
  Result: retry and fallback order checked with a stand-in `hf` (fails three times and keeps the folder; succeeds
  on the HTTPS retry).
- Open WebUI was down overnight (Caddy 502 on every device). Cause: the FP8 trial command started with
  `flash-down.sh`, which also boots out Open WebUI by default (`STOP_OWUI=1`); the closing `flash-up.sh` ran ~45
  minutes later, its `sudo launchctl print` asked for a password nobody typed (sudo's cached credentials had
  expired), the prompt timed out, and Open WebUI was never bootstrapped. Its stderr stopped at Dec 23 17:49; Qwen4
  itself came back. Fixed by hand (`launchctl bootstrap`, WebSocket handshake 101). Changes: `flash-up.sh` decides
  "already running" by Open WebUI's `/health`, not by a root-only launchctl query or by having no terminal; it
  tries `sudo -n` first (no prompt), prompts only when there is a terminal, kickstarts a loaded daemon that does
  not answer, and when Open WebUI is still not answering after 2 minutes prints the bootstrap command and exits 1
  (both modes). README: use `STOP_OWUI=0 flash-down.sh` before a trial that needs the live model's memory. Why: a
  chained command must not leave the web UI down silently. Result: `bash -n` clean; the paths were reviewed by hand
  (no macOS launchd here).

## 2026-12-22
- added llm-updates.py (read-only update check for the whole stack) and caddy-upgrade.sh. The Caddy script also renews the firewall entry, which is tied to the versioned path. The old entry has to be removed first, or the new one is silently ignored.
- `llm-stack.py`: tool servers are now read from Open WebUI's database (read-only, `OWUI_DB`, default
  `~/open-webui-data/webui.db`), not from `/api/v1/configs/tool_servers`. This Open WebUI lists them under Admin ->
  Settings -> Integrations -> Machines with a top-level `enabled`; the API path the first version asked returned
  nothing, so the stale `http://127.0.0.1:8001/github` entry (an mcpo bridge, nothing listening, no LaunchAgent) was
  found by searching the database instead. The scan walks every JSON value in the config tables for lists of objects
  with a `url`; a server stored twice counts as enabled if either copy is; disabled ones are listed but not probed.
  `status` shows them without a token. Why: the report missed the one tool server that was failing. Result: tested
  against a stub database with both record shapes and with no database; the GitHub entry was deleted in the UI and
  its remaining copy is the older record marked disabled.
- Log audit and fixes. A read-only scan of every stack log (size, growth, error-like lines in the last 5,000):
  live mlx-serve logs clean (0 errors); classic and trial logs idle since Dec 6 / Dec 15; macmonitor.err is mostly
  the known NSXPCSharedListener line. Found: (1) macmonitor.err `powermetrics error: cannot access local variable
  'now'` 369 times; the branch head's `_data_loop` assigns `now` before every use, so the timestamps decide whether
  it predates the Nov 8 T/W fixes (checked on the M5, next entry if it is current). (2) Open WebUI
  `send_get_request ... Cannot connect to host` 41 times in serve.stdout.log: a model connection to a stopped server.
  (3) A `/github` OpenAPI tool server that does not answer (3 times). (4) serve.stdout.log 58.6 MB at ~0.7 MB/day
  with no rotation (also Caddy, macmonitor.err and the mlx-serve launchd outputs). Changes: `llm-stack.py
  connections` disables the Gemma `:11235` Open WebUI connection in qwen4 mode and enables it in classic (backs up
  `/openai/config` to `~/.config/macllm-stack/owui-openai-config.json`, mode 600; re-reads to confirm), the qwen4 and
  classic switches now do the same, and `status` / `connections` list every model connection and tool server with
  whether it answers. New `log-trim.sh` with LaunchAgent `com.$USER.log-trim` (daily 03:17): copy-truncate over 20
  MB, 4 gzipped copies; skips files it cannot write. Why: an enabled connection to a dead port costs a timeout on
  every model-list refresh, and the daemon logs only grow. Result: `connections()` tested against a stub Open WebUI
  (disable, already-disabled, enable, empty configs); log-trim.sh not run here (no zsh in the workspace), first
  run on the M5 with `--dry-run`.

## 2026-12-21
- Focused Splash check with `TRIAL_TESTS=only` (brew installed Splash 1.9.1, newer than the 1.8.2 notes that prompted
  it): live 8-bit pack linked, Inco DFlash2 draft, effort high, trial port beside the live server (wired 88.0 GB).
  llm-bench: decode 150-164 tok/s on 512 tokens (live mlx-serve ~133), TTFT 50 ms (134), prefill 6,672 tok/s at
  7.8K (5,905). The ~116K lookup 6 times each, back to back: live mlx-serve 6/6, no loops; Splash 5/6, one thinking
  loop (`"maintenance: badge reader 97 at the ghent office"` x13 to the 8192 cap). Splash at ~116K now: a loop on
  1.7.7 (uncensored Q8_0), 1.8.0 (8-bit MLX) and 1.9.1 (8-bit MLX); mlx-serve misses on this task were wrong answers
  or cap hits without a repeated line. Why: Splash 1.8.1/1.8.2 claimed faster Qwen4 decode and long-context
  changes. Result: Splash is now ~20% faster on decode and ~13% on prefill, but still loops at ~116K, so production
  stays on mlx-serve. Retest only when a Splash release mentions long-context loops. Splash, the draft and the link
  were removed afterwards; the hf check re-hashed the live pack's swapped MTP file (metadata outdated since Dec 10)
  and downloaded nothing.
- model-trial.sh: `TRIAL_TESTS=only` runs llm-bench, then only the tasks in `TRIAL_ONLY` (default `hard-ctx-100k`, the
  ~116K lookup) `ONLY_RUNS` times (default 6), compared with `ONLY_BASELINE` when set. Why: a 15-minute check of
  Splash 1.8.2 for the ~116K thinking loop seen twice on Splash (1.7.7, 1.8.0) without a full 40-minute trial.
  Result: syntax and option checks pass here; the Splash run follows in the next entry.

## 2026-12-20
- Thinking budget for image turns, tested and not adopted. mlx-serve 26.12.2 has a server-wide `--reasoning-budget`
  (would also cap deep xhigh) and honours a per-request `reasoning_budget_tokens` in the request body; probe with a
  200-token budget on the multiplication prompt: thinking stopped early, answer given, finish `stop`. Ignored (ran
  to the 6000 cap like the baseline): `reasoning_budget`, `thinking_budget`, and both inside `chat_template_kwargs`.
  Live server, effort high, `llm-compare.py --extra '{"reasoning_budget_tokens": 4096}'`, 3 runs: vision 36/39 (same
  as unbudgeted run2; standalone images never needed more than ~2.5K thinking tokens); 12-turn chat 26/36 vs 32/36, no
  cap hits, 2.1 vs 4.3 min. The clock image deep in the chat used the whole budget and answered 4:37, 5:38, 4:37
  (0/3), and the wrong time carried into the turns that recall it (minutes, clock hour, final summary); unbudgeted,
  that turn passed 1/3 with one wrong answer and one cap hit, and the cap hit cost fewer later turns. MTP depth:
  `--mtp-min-depth` / `--mtp-max-depth` exist (default adaptive, an expected-value planner up to 8 on M5-class chips;
  equal values pin one depth); not pinned, since the Dec 15 measurements found MTP worth ~1.18x with the planner as is.
  Why: a suggestion to cap thinking on image turns and to pin MTP depth for 5-8%. Result: a budget bounds latency but
  turns long-chat image stalls into wrong answers; Auto already sends images with thinking off, so nothing changed.
  `reasoning_budget_tokens` is noted for the router if a real stall shows up in daily use.

## 2026-12-15
- Qwen4 GGUF on mlx-serve, retried with `model-trial.sh` (unsloth/Qwen4-35B-A3B-GGUF, UD-Q8_K_XL + mmproj, trial port,
  production untouched): 26.12.2 with `TRIAL_MLX_GGUF=1` (`--mlx-gguf`) fails at `MISSING WEIGHT:
  language_model.model.layers.3.self_attn.k_proj.scales` after reporting the file as "4-bit affine quant"; 26.12.4 (release
  binary via `SERVE_BIN`) fails the same way on that path and with `unknown pre-tokenizer type: 'qwen4'` on its default
  llama.cpp engine. README (trial row, upgrade notes) and system profile ("Not used") updated. Why: the 26.12.2 notes say
  unsloth's Qwen4 GGUF sets load with `--mlx-gguf`, and 26.12.3/26.12.4 suggest that path when a Qwen4 GGUF fails. Result:
  no mlx-serve build loads this GGUF yet; UD-Q8_K_XL still runs only on Splash. The mixed quant keeps some attention
  tensors unquantized, which the MLX loader does not expect.
- Measurements after the Dec 10 MTP head swap, recorded in the README (qwen4 Measured) and the system profile. Live
  server, mlx-serve 26.12.2, new head. (1) `llm-bench.py` reference, label `qwen4-ref` (`--mem --sweep
  32000,64000,120000 --streams 2`): gen decode 132.8 tok/s, TTFT 134 ms, prefill 5,905 @ 7.8K / 5,674 @ 32K / 5,513 @
  64K / 5,310 @ 121K (TTFT 22.9 s), decode 160 / 142 / 124 at those depths, 2 streams 83.8 each / 164.4 total, peak
  wired 51.4 GB, no swap. (2) MTP on vs off, same prompt alternated per request with `enable_mtp`, 512 tokens,
  thinking off: short prompt 125.9 vs 107.0 tok/s (1.18x); 123.5K-token prompt 116-131 (temp 0) and 97-114 (temp
  0.6) vs ~96 (about 1.1-1.36x); prefix-cache hits do not hurt MTP; once, at temp 0.6, the adaptive controller switched
  MTP off mid-request (`runtime_disabled true`). (3) Base-tier A/B of the two heads re-checked against the log (20
  decodes each, found by matching totals): attempts 2,703 vs 1,786, drafted per attempt 2.06 vs 3.39, per-draft 69.7%
  vs 68.3%, accepted per attempt 1.44 vs 2.32. (4) Determinism at temp 0: MTP off gives identical text across requests;
  MTP on gives identical text across requests but not the same text as MTP off. Why: the Dec 10 entry left the
  head's speed open and inferred the mechanism. Result: MTP is worth ~1.18x short and holds at ~120K, so no
  `--max-mtp-ctx`; the new head is neutral on speed because its gain is entirely deeper drafting at flat per-draft
  acceptance, which costs what fewer verify rounds save. Corrections to the Dec 10 entry (moved into date order
  above, text unchanged): "answers cannot change" holds for the distribution only, since batched verification
  changes float order and flips near-tie greedy picks; `depth=` in `[spec-stats]` is the planner's ceiling (6 on
  every decode), not the depth used; drafts per attempt from the log are 2.06 and 3.39 (the entry estimated ~2.07
  and ~3.30). The 4-bit trials of Dec 6 ran without MTP (unsloth added a head to that repo on Dec 7), so their
  114-115 tok/s is plain decode, about 7% above the 8-bit with MTP off.

- docs/os-update-canary-handoff.md — section 14, measured update runs;
  recorded the 26C62 canary result. Why: second measured update confirms the
  promotion gate is `on` + status 0, not a clean reassert log — the gui domain
  is wiped both times. RemoveMacAI survived with 12 payloads; the 9 unmanaged
  entries stayed disabled. Also logged the Chrome Local Network permission
  reset as a recurring post-update side effect.

- docs/os-update-canary-handoff.md — section 14, measured update runs;
  recorded the 26C62 canary result. Why: second measured update confirms the
  promotion gate is `on` + status 0, not a clean reassert log — the gui domain
  is wiped both times. RemoveMacAI survived with 12 payloads; the 9 unmanaged
  entries stayed disabled. Also logged the Chrome Local Network permission
  reset as a recurring post-update side effect.
- docs/os-update-canary-handoff.md — section 7 promotion gate rewritten:
  the gate is post-`on` status 0, not the boot-time reassert log. Why:
  26C62 wiped the gui domain with reassert logging 0 FAILED; the old gate
  wording would have failed a healthy machine.

- docs/os-update-canary-handoff.md — section 8 step 1 made `on`
  unconditional after an update. Why: it read as a conditional fix for
  `unknown` entries, but the gui domain is wiped on every measured update;
  `on` is the normal path, not an exception.

- docs/os-update-canary-handoff.md — corrected the Chrome Local Network
  fix: the helper (Aperitif.app) needs its own toggle, not just Chrome.
  Why: toggling Chrome alone did not restore LAN access on the Studio after
  its update; the helper is what makes the connections.

## 2026-12-14
- docs/os-update-canary-handoff.md — RemoveMacAI stays in place through
  updates. Why: it stalled the 27.2 download once on the Studio; 27.2.1
  installed on both hosts with it present. The previous framing implied a
  precautionary removal that has not been needed since.
- docs/os-update-canary-handoff.md — measured update-gating procedure for
  the M5 Max Studio with the MBP as canary. Both hosts at 63 managed
  entries after syncing the canary to the 2026-10-31 toggle and 2026-11-10
  reassert. Found launchd returns `Bootstrap failed: 5` for a quarantined
  plist as well as an already-loaded label; documented `xattr -c` after
  install. Recorded 9 unmanaged canary entries and the 15-entry
  PROTECTED_SERVICES list.
- docs/m5-max-post-os-update-verification.md — added a pointer to
  os-update-canary-handoff.md as the current gating procedure. Why: two
  docs describing the same procedure with different baselines is how stale
  numbers get followed. Kept the file for its measured results.

## 2026-12-10
- mtp: live pack model-mtp.safetensors updated to ddalcu 9b3ef1d4 (Qwen e45bb95, MTP only; heads archived at ~/.mlx-serve/mtp-heads/{new-9f37796b,old-0830ee0f}). Why: upstream MTP weight refresh; answers cannot change, only speed. Result: base 19/20, per-draft flat 69.7%, accepted/round 1.44→2.30 (drafts/round ~2.07→~3.30, depth 6); same-day decode A/B old 136.1 vs new 134.5 tok/s (−1.2%, noise). No measured gain; new head kept (official ddalcu content, MTP-only). Went live without trial gate; open item 2 and Dec 12 graft fallback closed.
- pack: deleted ~/.mlx-serve/packs/Qwen4-35B-A3B-MLX-4bit (33 GB). Why: 8-bit live since Dec 6, observation window closed early on user decision. Result: used space 459→428 GiB (~31 GiB freed); production symlink and classic-mode packs untouched.

## 2026-12-09
- Splash 1.8.0 trial (stopped during the chat tier): the live ddalcu 8-bit MLX pack (linked, not re-downloaded) with
  Inco's new DFlash2 draft (incoai/Qwen4-35B-A3B-DFlash2), effort high, the live server beside it (wired 87.2 GB). Decode
  136-148 tok/s on 512 tokens (1.7.7 with RadixArk's draft: 139; live mlx-serve: 135), TTFT 65 ms, prefill 5,474 tok/s
  at 7.8K (1.7.7: 5,020; live 5,910). Base 19/20 (Luhn); hard 29/36 (multiplication 1/3 with two cap hits, DST 1/3, CSV
  1/3, ~116K lookup 2/3); vision 36/39. The ~116K miss was a thinking loop: the "staffing note" line x6 to the 8192
  cap, the same line the uncensored Q8_0 looped on under Splash 1.7.7. Two loops on Splash at ~116K, none in four
  mlx-serve runs of that task family. Why: the release claims +16.5% Qwen4 agent decode and lower long-chat TTFT.
  Result: no decode gain on this pack and these prompts, hard tier no better; option C (Splash in production) stays
  off. Release figures were for a 4-bit GGUF on an M5 Pro with greedy agent replays.

## 2026-12-07
- `vis-serial` at 2x (1400x600 scratch copy from `make-vision-images.py --only serial --scale 2`, graded on the live
  8-bit, effort high, 3 runs): 0/3, "Q008-1lI7-B8S5-Z2" every run; every other character right, including 1, l and I.
  System profile: the graded row's misses add the serial number. Why: check whether the 1x misses came from glyph size
  or from the model. Result: the model reads the slashed zero right and the plain O next to it as a zero too, at both
  sizes, so the cause is the model's own reading (probably a prior that serials are digits), not resolution. The
  committed 1x image stays; `vis-serial` remains a fair task that no setup has passed yet.
- `make-vision-images.py`: `--out DIR` writes scratch copies plus `DIR/graded-tasks.json` holding only their tasks
  (image paths next to them, so `llm-compare.py grade --tasks DIR/graded-tasks.json` grades them); `--only` picks
  drawing functions; `--scale N` (1-4) draws `serial()` at N x and needs `--out`, so the committed image cannot change
  by accident. Why: the slashed-zero image still scored 0/3 on the live 8-bit (vision 36/39 again): every run answered
  "Q008", reading the plain O as a zero too, and one run also wrote "1li7". A 2x copy checks whether the misses come
  from resolution (~20 px glyphs) or from the model's prior. Result: with no options the 13 committed PNGs regenerate
  byte-identical; `--out` at scale 1 gives the same 13 images; the 2x serial (1400x600) loads through
  `llm-compare.py`'s image path; `--scale` without `--out` and an unknown `--only` name are refused.
- Vision task `vis-serial` redrawn: every 0 in the serial now carries a slash (drawn over DejaVu Sans Mono's zero,
  which has no dotted or slashed form, not even as an OpenType alternate). Answer, prompt and grading unchanged.
  Why: every model so far scored 0/3, each reading the O in "Q0O8" as a zero; the two glyphs differed only in width,
  so the task measured the font, not the model. Result: `make-vision-images.py` regenerates only `serial.png` (the
  other 12 images are byte-identical). `vis-serial` scores from before this commit are not comparable with later
  ones; vision-tier totals may rise by up to 3. A model that answers with "Ø" for the slashed zero is still wrong.
- `owui-prompt-lines.py`: a rule's "prefix" may be a list (any of them matches), and a rule whose replacement
  line does not start with one of its prefixes is refused with a hint. The example rules file's UI rule is now
  `"prefix": ["- UI:", "- API:"]`. Why: the rule matched "- API:" but wrote a "- UI:" line, so after the first
  apply it matched nothing and the UI line could never be updated again. Result: tested against a stub Open WebUI API: the old rules file is refused with the hint; the new rule
  renames a stray "- API:" line in a persona, drops a later duplicate in the personal prompt and keeps the "- UI:"
  line under management; re-runs report nothing to change; a non-string prefix is refused; other settings and
  persona params untouched. The live `~/.config/owui-prompt-lines.json` needs the same prefix change.
- Commit trailer: the Attribution line now reads `Qwen4-35B-A3B 8-bit (deep analysis, routing & quick response)`
  (`m5/docs/CONTEXT.md`, Commit / security rules; the attribution note under the published-copy corrections records
  both periods and now says "trailers, where present"). Why: since Dec 6 qwen4 mode serves every route, so the old line
  credited Flash-Next and Gemma 4 for work they no longer do; commits before Oct 16 carry no trailers. Result: this
  commit is the first with the new line; earlier commits keep theirs (history is forward-only). The local commit-msg
  hook checks only that the pair is present and that no session URL appears, so it needs no change.

## 2026-12-06
- Personal system prompt rules (`m5/config/owui-prompt-lines.example.json`; the live copy is `~/.config/owui-prompt-lines.json`):
  the LLM stack line describes qwen4 mode (one model, Qwen4-35B-A3B at :11234; Auto thinking off for quick replies, high or
  xhigh otherwise; classic hidden), the Scripts line adds llm-stack.py, llm-compare.py and model-trial.sh. Why: the prompt
  still told every chat that Flash and Gemma were live. Result: example JSON validated; live copy updated on the M5 with the
  same text, then `owui-prompt-lines.py --user --apply`.
- Docs pass for qwen4 mode. README: title and intro name both modes; Stack table gains Mode and qwen4 rows, classic rows
  labelled, rollback row says `llm-stack.py classic` / `pack 4bit` and mlx-serve 26.12.2; a qwen4 Measured section
  (decode 135, prefill 5,910 @ 7.8K, ~40 GB wired idle, 127 / 129 of 140); daily-operations rows for mode status and
  switching, health and logs per mode; known limits updated with the two-run counts. System profile: new "Current
  mode" section (pack, server, router, personas, measured, backups, what was tried and not used), classic sections
  labelled, Still open replaced. Open WebUI memory text rewritten for qwen4 under new keys (M5 Max LLM engine, M5 Max
  LLM effort; measured performance keeps its key). `owui-memories.py`: a "Retired keys: a; b" line in the doc section
  deletes memories with those keys (reported first, deleted with `--apply` after the usual backup); it refuses a key
  that is also a current item. `m5-report.sh`: the models section and log tail follow the mode (Qwen4 :11234 only).
  Why: README, profile and memories still described Flash + Gemma as live, so local models answered from stale facts.
  Result: `owui-memories.py` tested against a stub memory API (report and apply: 2 adds, 1 replace, 2 retired deletes,
  other memories untouched); m5-report.sh not syntax-checked here (no zsh in the workspace).
- Second run of the live 8-bit MLX (ddalcu pack on mlx-serve 26.12.2 at :11234, graded in place, effort high): base
  20/20; hard 32/36 (116K lookup 1/3: one "None, retired" and one 8192 cap hit with no loop; LRU 2/3 on a missing
  `import time`; CSV 3/3; multiplication 2/3, a cap hit); vision 36/39 (serial only); 12-turn chat 32/36 (clock turn
  failed in 2 of 3 runs: 4:37, and a cap hit with no loop); 110K long tier 9/9. All 140 graded items: 129, against 127
  in run 1. Why: one run against UD-Q8_K_XL's two. Result: two-run means 128 (8-bit MLX, mlx-serve) vs 129.5
  (UD-Q8_K_XL, Splash): a tie overall. The two places UD-Q8_K_XL led in both runs: the ~116K lookup (5/6 vs 3/6) and
  the clock image deep in the chat (5/6 vs 2/6). Six samples each, so a lean, not a finding. Production unchanged.
- UD-Q8_K_XL, second round. On mlx-serve 26.12.2 it does not load: the embedded llama.cpp picks the right engine
  (arch qwen4exp, 2 shards) but stops at `unknown pre-tokenizer type: 'qwen4'`, so its llama.cpp predates Qwen4 GGUFs.
  A repeat on Splash 1.7.7 + DFlash2 (run2): decode 118-126 tok/s, prefill 4,980 tok/s at 7.8K; base 19/20 (duration
  parser); hard 31/36 again (116K lookup 3/3, multiplication 3/3, CSV 0/3 with unterminated string literals, DST 1/3,
  one cap hit); vision 36/39 again (only the serial, as everywhere); 12-turn chat 33/36 (one run spent 8192 tokens on
  the clock turn and the follow-up, no loop found); 110K long tier 8/9 (one refund rounded 74.72 vs 74.73). All 140
  graded items: 127, against 132 in run 1 and 127 for the live 8-bit MLX on mlx-serve. Why: check whether 132 holds,
  and whether production could serve the GGUF without Splash. Result: two-run mean 129.5 vs 127 is noise-sized; same
  quality, Splash's drafter gives shorter tier times but ~8% lower 512-token decode (124 vs 135). Production stays on
  the 8-bit MLX pack. The model-trial mlx-serve GGUF path is kept for a later mlx-serve with a newer llama.cpp.
- unsloth/Qwen4-35B-A3B-GGUF UD-Q8_K_XL (2 parts, BF16 mmproj; 61 GB with the three projectors) on Splash 1.7.7 with the
  DFlash2 draft, the live 8-bit beside it (wired 84.2 GB), against the 8-bit MLX on mlx-serve: decode 120-129 vs 135
  tok/s, TTFT 80 vs 134 ms, prefill 4,983 vs 5,910 tok/s; base 20/20 both; hard 31/36 in 6.3 min vs 33/36 in 8.0 (DST
  2/3, multiplication 2/3, one ~116K cap hit, no loop); vision 36/39 vs 35/39; 12-turn chat 36/36 vs 31/36, the first
  setup to read the clock deep in the chat 3/3 (others 0-1/3); 110K long tier 9/9 vs 8/9, refund rounding right in all
  three runs. All 140 graded items: 132, against 127 for the live 8-bit MLX, 128 / 126 / 123 for 8-bit MLX on Splash with
  3 / 2 / no loop passes, 124 for the uncensored Q8_0 and 120 for the unsloth MLX 4-bit. One run per setup, so a
  5-item lead is a lead, not a finding.
- model-trial.sh: mlx-serve takes a GGUF repo too (26.12.2 serves GGUF with its embedded llama.cpp engine, MTP from the
  file's head or an mtp-*.gguf beside it; TRIAL_MLX_GGUF=1 adds its experimental --mlx-gguf), passing --mmproj only if
  that mlx-serve's --help has it, and no --mtp (an MLX flag). Why: run UD-Q8_K_XL on the production engine before any
  move to Splash. Result: syntax-checked; argument selection tested with stand-ins; on the M5 the engine is chosen correctly but the model does not load (next entry up).
- Loop adapter trial (sliderforthewin/Looped-Qwen4-35B-A3B, mlx/default_t2 and default_t3: middle layers 12-27 run 2 or
  3 times a token; format mlx_serve_looped_qwen4_exp_v1), Splash 1.7.7, ddalcu 8-bit MLX + RadixArk DFlash2, effort
  high, all tiers, the live 8-bit Qwen4 beside it (wired 82-86 GB). No loop / 2 passes / 3 passes: decode 139 / 101 /
  81 tok/s on 512 tokens, prefill 5,020 / 3,572 / 2,755 tok/s at 7.8K, TTFT 76 / 104 / 133 ms; base 19 / 20 / 19 of
  20; hard 30 / 31 / 33 of 36 (multiplication 0 / 1 / 2 of 3, seating 2 / 3 / 3, DST 2 / 1 / 3, CSV 2 / 2 / 1) in
  6.1 / 6.9 / 8.8 min; vision 36/39 all three; 12-turn chat 30 / 31 / 32 of 36; 110K long tier 8/9 all three in
  1.9 / 3.0 / 3.9 min; all 140 graded items 123 / 126 / 128. The no-loop Splash hard run was low: the same pack on
  mlx-serve without a loop scored 33/36 (multiplication 3/3), so 3 passes matches production rather than beating it.
  mlx-serve 26.12.2 has no loop-adapter option. A first attempt ran on mlx-serve at effort medium because zsh does
  not split an unquoted `$S` (env got one variable, KEEP="1 ENGINE=splash ..."); its results were deleted and the
  runs repeated with `export` in a subshell. Why: the thread's first post measured the adapter's speed cost only.
  Result: small gains on hard reasoning, none on vision or long code, for -27% / -42% decode; not adopted.
- Uncensored GGUF trial: OpenUncensored/Qwen4-35B-A3B-Uncensored-GGUF Q8_0 (+ BF16 mmproj) on Splash 1.7.7 with the
  RadixArk DFlash2 draft, the live 8-bit Qwen4 beside it (wired 83.4 GB with both), against ddalcu's 8-bit MLX on
  mlx-serve: decode 134-141 vs 135 tok/s on 512 tokens, TTFT 77 vs 134 ms, prefill 5,093 vs 5,910 tok/s at 7.8K;
  base 20/20 both; hard 32/36 in 5.2 min vs 33/36 in 8.0 (DST 1/3 vs 3/3, CSV 2/3 vs 1/3, ~116K lookup 2/3 both);
  vision 36/39 in 1.7 min vs 35/39 in 2.9; 12-turn chat 28/36 vs 31/36 (clock read 4:40 and 5:39); 110K long tier
  8/9 both in 1.9 vs 3.3 min. One ~116K miss was a real thinking loop: the same "staffing note" line 27 times to the
  8192 cap, on Splash at long context like the Reddit report. Why: a Reddit user found it "faster, more direct and
  sometimes smarter". Result: quality within run-to-run noise of the 8-bit MLX; the 35-45% shorter tier times are the
  Splash drafter, measured before on the 4-bit MLX pack too; "smarter" not seen.
- llm-compare.py: the answer-text loop check ignores lines with no letters or digits (an LRU-cache answer that
  passed was flagged x6 for a repeated `# ----------` divider). model-trial.sh `TRIAL_LOOP_REPO` (Splash only):
  downloads `TRIAL_LOOP_INCLUDE` (default `mlx/*`) of a looped-Qwen4 adapter repo, serves with
  `--loop-adapter <folder with loop_adapter_mlx.json>` (Splash 1.7.7: runs the middle layers two or three times a
  token, with their own KV and state), `TRIAL_LOOP_MATCH` picks among several folders, labels get
  `-loop-<folder>`. Why: the thread's first post benchmarked Splash's loop adapter for speed only (161 -> 107 / 98
  tok/s at 2 / 3 passes); its author claims LiveCodeBench v6 48.3% -> 66.7%, an independent RTX 5090 run found
  88/110 -> 91/110 at two passes and 88/110 at three. Result: tested with stand-ins (one adapter folder found and
  passed; several refused with the list; MATCH picks one); not yet run on the M5.
- model-trial.sh: MTP draft heads shipped beside a GGUF (`mtp-*.gguf`, `*-mtp.gguf`) are not counted as targets.
  Why: OpenUncensored/Qwen4-35B-A3B-Uncensored-GGUF ships `mtp-Qwen4-35B-A3B-Uncensored-Q8_0.gguf`, which
  `*Q8_0*` also matched, and the trial stopped at "several GGUF targets" after the 58 GB download (kept with
  KEEP=1). Result: tested with a stand-in repo holding both files: the model is the one target.
- model-trial.sh `TRIAL_INCLUDE` (space-separated globs, one `hf download --include` per pattern, since hf and
  huggingface-cli parse repeated --include differently) and GGUF on Splash: a repo holding one GGUF target is served
  with `--model-dir <file>` and its BF16, F16 or F32 mmproj with `--mmproj` (Splash takes no Q8_0 projector for
  Qwen4); several targets stop the trial with the list; a GGUF repo on any other engine is refused. Why: a Reddit
  user reports OpenUncensored/Qwen4-35B-A3B-Uncensored-GGUF Q8_0 as faster and sometimes smarter than the 8-bit
  MLX build, and a whole GGUF repo is every quant. Result: tested with stand-ins (several quants refused; with
  "*Q8_0* *mmproj*" two downloads, the Q8_0 target and the BF16 projector passed, served, cleaned up; mlx-serve
  refused); not yet run on the M5.
- Qwen4 8-bit pack trial (ddalcu/Qwen4-35B-A3B-MLX-Serve-8bit: 8-bit affine g64 everywhere, routers and vision
  tower bf16, 8-bit MTP head; 57 GB on disk), mlx-serve 26.12.2, `TRIAL_TESTS=full`, effort high, the 4-bit Qwen4 live
  beside it (wired 68.6 GB with both loaded), compared with the unsloth 4-bit runs: decode 134.6 vs 115.2 tok/s,
  prefill 5,910 vs 6,011 tok/s at 7.8K; base 20/20 vs 19/20; hard 33/36 in 8.0 min vs 31/36 in 12.9 min
  (multiplication 3/3 vs 1/3, ~116K lookup 2/3 vs 1/3 with one miss flagged as a loop re-quoting log lines 4 times,
  CSV parser 1/3 vs 2/3); vision 35/39 vs 36/39 (counting 2/3); 12-turn chat 31/36 vs 27/36 (the clock passed in one
  run); 110K long tier 8/9 vs 7/9 (the same refund rounding miss once). Why: a Reddit user runs the 8-bit build and
  called the 4-bit one "too much behind", and the best Qwen4 hard score so far was DankAttn's W8 (33/36). Result:
  8-bit is better or equal on every tier but vision (one miss) and faster; ~11 GB more wired is cheap on 128 GB.
- llm-stack.py `pack 8bit|4bit`: chooses the Qwen4 pack (8bit is the default for new installs), moves it from
  ~/llm-trial or downloads it into ~/.mlx-serve/packs, relinks ~/.mlx-serve/models/qwen4-35b-a3b and restarts a running
  Qwen4 on it with a reasoning check; same model ID, so router and personas need nothing. `status` shows the pack.
  Tested with the stand-ins (4bit -> 8bit -> 8bit again (no change) -> 4bit while running; 8bit while classic).
- Switched to single-model mode on the M5 (12:21): `llm-stack.py qwen4` moved the kept pack, loaded
  com.$USER.mlx-serve-qwen4 (Qwen4 served in ~6 s), stopped and disabled Flash and Gemma, pushed Auto Router
  v1.5.0 -> v1.6.0 (old code and default valves saved in ~/.config/macllm-stack/), set the task model to Qwen4,
  created 8 Qwen4-* personas and hid the 8 Flash-* and 7 Gemma-* ones; the thinking check passed (quick: no
  reasoning; high: reasoning). Open WebUI's database was copied first (sqlite3 .backup, 289 MB). Images go to
  the quick route, thinking off, as they went to Gemma: vision tier with thinking off 30/39 in 1.9 min (Gemma
  with thinking on 31/39 in 9.5 min; Qwen4 with thinking on 36/39). Thinking off loses counting (0/3, read 9-10
  of 11 blue circles) and the clock (0/3: 4:40, 4:35, 7:30), both 3/3 with thinking; everything else 3/3 or the
  serial number (0/3 for every model). `/flash` with an image sends it to the strong route (high) for those.
- Single-model mode, step 2 of the plan: `m5/bin/llm-stack.py qwen4 | classic | status` switches the whole stack both
  ways. qwen4: Qwen4-35B-A3B (unsloth MLX 4-bit) alone on :11234 from a new agent `com.$USER.mlx-serve-qwen4`
  (`m5/launchd/qwen4/mlx-serve-qwen4.plist.template`: 196K context, MTP, 2 concurrent, metrics); the pack is moved
  from ~/llm-trial (or downloaded) to ~/.mlx-serve/packs and linked as qwen4-35b-a3b; Flash and Gemma agents are
  stopped (waits for their processes to exit) and `launchctl disable`d so a reboot keeps the mode. Open WebUI, via
  its API and checked before any server is touched: router code pushed if older, valves set (both routes on
  Qwen4; quick route `{"enable_thinking": false}`; strong high with cap 16384, deep xhigh 32768; context guard off),
  task model Qwen4, Qwen4-* personas cloned from the Flash-* ones (effort medium -> high, xhigh kept) and shown
  while Flash-* and Gemma-* are hidden; classic values saved in ~/.config/macllm-stack/ and restored by classic.
  Ends with a check that a quick request does not reason and a strong one does. If Qwen4 does not come up,
  classic is restored. Auto Router v1.6.0: efforts high and off accepted (Qwen4's template has no medium; v1.5.0
  turned "high" into medium), `FAST_KWARGS` for the quick route and classifier, `FAST_LABEL` / `STRONG_LABEL`;
  defaults keep v1.5.0 behaviour and the classic Auto name. flash-up.sh, flash-down.sh, mlx-upgrade.sh, m5-health.sh
  and install.sh --launchd read the mode from ~/.config/macllm-stack/mode. Why: Qwen4 matched Flash on hard and
  110K-token code tasks, beat Gemma on images and showed no loops; one ~45 GB model in place of ~88-102 GB.
  Result: tested against stand-ins for launchctl (spawning fake servers from the plists), mlx-serve and Open WebUI:
  dry run, classic -> qwen4 -> qwen4 again (no changes) -> classic restored valves, task model and personas
  exactly; flash-up and flash-down in qwen4 mode; a Qwen4 that never answers restores classic and leaves Open WebUI
  untouched; router v1.6.0 sends the right kwargs and caps per route. Not yet run on the M5.
- Long tier with long-write, 3 tasks x 3 at 110K tokens in (settle / bug / write): Flash 3/3, 3/3, 2/3 (~89 tok/s
  while writing); Qwen4-35B-A3B MLX 4-bit on mlx-serve 26.12.2 with MTP 3/3, 3/3, 1/3 (~100 tok/s); on mlx-serve
  with `--drafter` RadixArk/Qwen4-35B-A3B-Dflash2 3/3, 3/3, 2/3 (~100 tok/s), but the log says `qwen4_exp: the
  drafter ... needs the plugin's trunk_weight and layer capture: served without it`, so that run had no speculation
  at all and MTP gains nothing at this length; on Splash 1.7.7 with the same drafter 3/3, 3/3, 2/3 at ~200-210
  tok/s. No loops in the reasoning or the answer in any of the 36 replies. Four of the five long-write misses,
  Flash's included, are one rule: refund_line computed 61.25 x 1.22 = 74.725 -> 74.72 instead of rounding the tax
  first (13.475 -> 13.48, total 74.73), as policy rule 4 says. The fifth, on Splash, used all 8192 tokens
  reasoning (32.7K characters) with no answer: the saved tail shows the whole module drafted inside the reasoning
  and then re-checked (the zero-discount sign, how `:.2f` rounds), progress rather than a loop; its neighbour run
  passed at 8,048 tokens. Why: test the Reddit report (Splash, MLX pack, drafter, ~120K, coding agent) with a long
  answer at long context. Result: not reproduced. Qwen4 matches Flash on long-context code on both engines;
  mlx-serve's weak spot stays the ~116K near-duplicate lookup; Splash's drafter doubles decode at 110K; Qwen4
  drafts code inside its reasoning, so an 8192-token router cap is too low for long code answers.
- Long tier, first runs (110K tokens in, measured; 2 tasks x 3): Flash 6/6 in 1.8 min (445-1,763 tokens per
  answer), Qwen4-35B-A3B MLX 4-bit on mlx-serve 26.12.2 with MTP 6/6 in 0.9 min (343-815), on Splash 1.7.7 with
  the DFlash2 drafter 6/6 in 0.7 min (289-703); no loops, no cap hits; every planted rule applied on both engines.
  So mlx-serve's misses on the ~116K lookup are specific to finding one line among thousands of near-identical
  ones: in the two failed runs the saved reasoning copies log stretches from memory, guesses ("I remember ...
  no wait") and plans to "search region by region" until the cap; the passing run quotes the two lines and
  answers in 280 tokens. The Reddit user's loop was on Splash with the MLX pack and its drafter, at ~120K, in a
  coding agent; our answers stay under 2K tokens, so a long answer is the untested part.
- llm-compare.py `long-write`: on the same ~110K codebase, write billing/invoice_tools.py in full (five functions:
  validate_order, settle_invoice, render_invoice, refund_line, statement; docstrings, type hints and step comments
  asked for, so the answer runs to a few thousand tokens), graded by hidden tests in the codebase's namespace
  (a reference passes; the retired rate in refund_line, a wrong zero-discount line, a trailing newline and a
  float quantity each fail). The loop flag now also checks the answer: the same 30+ character line 6+ times, or
  its last 200 characters 4+ times. Long-tier titles say ~110K. model-trial.sh says "kept Splash" with the
  removal command when KEEP=1 left a Splash it installed (it was kept silently). Why: test the drafter in a long
  answer at long context, on mlx-serve with MTP, mlx-serve with the DFlash2 drafter (`DRAFT_REPO`, `TRIAL_TAG=dflash`)
  and Splash with it. Result: tested against a stand-in server (pass; a 40-times repeated line flagged); not yet
  run on the M5.
- llm-compare.py grade `--tier long`: two tasks on one generated Python codebase of ~100K tokens (a billing service,
  390 small modules, seed 7; 367K characters, about 101K tokens at 3.3 characters per token, to be confirmed by the
  new `[NK in]` size shown for prompts over 20K tokens). Billing rules are planted at depths 0.10-0.91: a retired
  tax table, current rates, loyalty rates whose old docstring says "after tax", half-even and half-up rounding
  helpers, shipping fees and a policy file (discount cap, free shipping after the discount, tax on discounted
  subtotal plus shipping, round as you go). `long-settle` asks for `settle_invoice`; the answer runs in the
  codebase's namespace against six orders computed from the planted rules. `long-bug` asks which function outside
  the legacy module still charges the retired rates (`refund_amount`, via `legacy_tax`). Both tasks send the same
  prefix. model-trial.sh `TRIAL_TESTS=long` (`LONG_RUNS=3`, against `LONG_BASELINE=mlx-26.12-long`), also in
  `full`. Why: on the ~116K lookup the Qwen4 MLX 4-bit pack reasoned to the 8192 cap in 3 of 6 runs on mlx-serve
  26.12.2 but answered 3/3 in ~300 tokens on Splash 1.7.7 with the same pack, and DankAttn W4 and W8 went 9/9;
  the pack keeps attention, the sparse-attention indexer, linear attention, the shared expert and embeddings at
  8-bit (routed experts 4/5-bit), so the engine, not the weights, is the suspect. A Reddit user saw Qwen4 loop at
  ~120K in a coding agent on Splash with the MLX pack and not with Unsloth's 4-bit GGUF. Result: a reference
  solution passes; seven misreadings (retired table, no cap, half-up rounding, free shipping before the discount,
  tax without shipping, discount after tax, rounding only at the end) each fail; tested against a stand-in
  server; not yet run on the M5.
- Loop check and 12-turn chat, first runs (effort high for Qwen4, medium for Flash, thinking on for all; chat
  counted per turn, 3 runs x 12): Flash 33/36, no cap hits; Qwen4-35B-A3B MLX 4-bit on mlx-serve 26.12.2 27/36, 2
  cap hits, no loops; Gemma 16/36, 6 cap hits, 10 loops (it re-quoted log lines 6-32 times in turns 1, 2, 8 and 12:
  Gemma with thinking on over a long document is unreliable; in production only the Gemma-* personas think). All
  nine Qwen4 misses are the clock: turn 5 (read 4:37 once, reasoned to the cap twice) and the two turns built on
  it. The reasoning tails show overthinking, not a loop: pixel geometry for both hands, 4:37 against 4:38, once
  7:24, every pass different. Alone the same clock is 3/3 in 1,100-1,500 tokens, so the cost comes from reading an
  image after ~19K tokens of log; Flash misread it there once too (4:40). Same run (`TRIAL_TESTS=full`, Gemma
  stopped, Flash loaded): decode 115.2 tok/s, prefill 6,011 tok/s at 7.8K, TTFT 119 ms, base 19/20 (Luhn, one run),
  hard 31/36 (DST 3/3, Flash 0/3; ~116K lookup 1/3), vision 36/39 again; its two hard-tier loop flags (a log line
  quoted 3 times, a `raise` line redrafted 3 times) were false alarms. Why: the loop gate before option B. Result:
  the reported loop does not show on mlx-serve; the risk for a Qwen4-only stack is a turn that thinks to the
  8192-token router cap and returns nothing after ~75 s, so option B needs a lower effort for image turns or a
  higher cap.
- llm-compare.py: a chat run is tallied per turn in summaries and grade-diff (a run with one missed image turn
  scored 0/1 before); the loop flag needs 4 repeats, not 3, and ignores fenced code and code-like lines. model-trial.sh
  `BASELINE` default is now `mlx-26.12` (it still compared with the 26.11 run). Why: the first chat and loop runs
  above. Result: the two Qwen4 false flags no longer fire, Gemma's x6-x32 loops still do; stand-in chat 20/24 per
  turn with loops flagged.
- llm-compare.py grade: thinking-loop check and a long-chat tier. Every graded reply now saves its reasoning
  (`reasoning_content`, `reasoning` or inline `<think>`; last 1,500 characters and the length) and a `loop` flag:
  the same line or sentence of 40+ characters 3+ times, or the reasoning's last 200 characters 3+ times in its last
  20,000. Lines show `[LOOP xN: ...]` or `[cap hit while reasoning, no loop found]`, and the summary counts loops and
  cap hits. `--tier chat`: one 12-turn conversation (`chat-long`): a ~19K-token log lookup, then three of the vision
  images and follow-ups that need earlier turns (tax on the invoice total, minutes from the clock, the invoice number,
  a JSON recall, a 3-bullet summary, a final one-line recall); each turn is sent with the whole history (answers
  only, as Open WebUI sends them) and graded on its own. An unclosed `<think>` cut off at the cap no longer counts
  as an answer. model-trial.sh `TRIAL_TESTS=chat` (`CHAT_RUNS=3`, against `CHAT_BASELINE=mlx-26.12-chat`), `full`
  now includes it, and the base-tier output shows LOOP lines. Why: a Reddit user reported the Qwen4 MLX 4-bit pack
  going into thinking loops, and the cap hits so far had no reasoning text to tell a loop from long reasoning.
  Result: tested against a stand-in server (12/12 turns; a looping turn flagged x60, a long non-repeating one
  reported as a cap hit without a loop); not yet run on the M5.
- Vision tier, first runs (13 tasks x 3, thinking on; Qwen4 at effort high with Gemma stopped, Flash loaded):
  Qwen4-35B-A3B MLX 4-bit on mlx-serve 26.12.2 36/39 in 3.6 min, Flash 35/39 in 3.3 min, Gemma 31/39 in 9.5 min.
  Gemma lost the clock 0/3 (4:35-4:40), code 2/3 and counting 2/3 (both misses hit the 8192 cap on easy tasks);
  Flash missed one clock. The serial number was 0/3 for all three: each read the O in "Q0O8" as a zero (DejaVu Sans
  Mono's 0 has no dot, so only its width differs), and Qwen4 twice added spaces around the hyphens; the task ranks
  nothing as drawn. Why: step 1 of the single-model plan, whether Qwen4 can take Gemma's vision route. Result: it
  can; on these tasks it reads images better than Gemma and about as well as Flash, at Gemma's per-task speed or
  better. Thinking-loop check after a report that the MLX 4-bit pack loops: across Qwen4's graded runs, cap hits
  (all with no visible answer) were 0/20 base, 0/39 vision and 4/36 hard on mlx-serve (116K lookup, CSV parser,
  multiplication x2), 2/36 hard on Splash and 1-2/36 on DankAttn, all on tasks where long reasoning is expected
  (Flash also hits the cap on the multiplication). No loop on an easy task so far; reasoning text is not saved, so a
  loop on a hard task can't be told from long reasoning yet.
- llm-compare.py grade `--tier vision`: 13 image tasks with mechanical checks (bar chart 2nd largest, line chart
  minimum, invoice total from qty x price with the Amount column blank, receipt to JSON, which failing test matches a
  commit in a terminal screenshot, switches off in a settings screen, top-memory PID in a process list, output of a
  code screenshot, an exact serial number with 0/O and 1/l/I, counting blue circles among look-alikes, grid
  position, an analog clock, a flowchart path). Images are PNGs in m5/tests/vision/ (128 KB in all) drawn from fixed
  values by m5/tests/make-vision-images.py; a task's `image` is sent as an OpenAI `image_url` data URI. The answer
  grader now strips backticks and quotes and accepts `any` (alternatives, e.g. 4:38 or 04:38). model-trial.sh
  `TRIAL_TESTS=vision` (vision tier only, `VISION_RUNS=3`, diff against `VISION_BASELINE=gemma-vision`) and
  `TRIAL_TESTS=full`. Why: step 1 of the single-model plan; dropping Gemma for Qwen4-35B-A3B needs evidence that
  Qwen4 reads images at least as well, and no task tested vision. Result: tested against a stand-in server (13/13
  with right answers, 9/13 with four altered); not yet run on the M5.
- Recorded from the Dec 5-6 runs (Qwen4-35B-A3B, hard tier x3): Splash 1.7.7 with RadixArk/Qwen4-35B-A3B-Dflash2,
  Flash loaded: decode 155-160 tok/s on 512 tokens (204-256 in other runs), prefill 5,232 tok/s at 7.8K, hard
  30/36 in 4.5 min, wired 102.4 GB. DankAttn W8 pack, rerun after the opentelemetry pin, Flash unloaded: decode
  83-101 tok/s, prefill 5,021 at 7.8K, hard 33/36, wired 48.7 GB. Splash cannot load Gemma, so a single-engine
  stack on Splash means a single model.
- mlx-serve 26.11.3 -> 26.12.2 with mlx-upgrade.sh (new PIDs, re-pinned, wired limit still 114688). Flash on 26.12.2:
  decode 92.7 tok/s, prefill 2,675 tok/s at 7.8K (2,590 before), base 60/60, hard 30/36 in 10.3 min (multiplication
  0/3 at the 8192 cap, DST 0/3); labels mlx-26.12 and mlx-26.12-hard are the new baselines.
- Qwen4-35B-A3B on mlx-serve 26.12.2 (unsloth/Qwen4-35B-A3B-MLX-4bit, 33 GB, native MTP head, effort high, Flash
  loaded, Gemma stopped): decode 112-115 tok/s on 512 tokens and 108 in long-prompt runs, prefill 5,264 tok/s at
  7.8K and 5,086 at 33K, TTFT 124 ms, first ~116K pass 27.5 s; wired 97.8 GB. Base 20/20, hard 28/36 in 12.3 min:
  four of eight misses hit the 8192 cap (one 116K lookup, one DST attempt, two multiplications); CSV parser 1/3.
  Same speed class as DankAttn's W4 on the same chip, on the production engine, with vision available.
- Splash stage failed at start: `splash serve` requires `--model` in owner/repo form even with `--model-dir`;
  the trial now passes `local/<name>` (Splash's own README example uses `local/qwen`). Cleanup worked (Splash
  uninstalled, tap removed, pack, draft and data deleted, Gemma restarted).
- model-trial.sh `ENGINE=splash`: serves an MLX or GGUF folder with Splash (incoai/splash, `splash serve --model-dir
  --draft-model`), with `SPLASH_DATA_DIR` in `~/llm-trial/splash-data`. It requires `DRAFT_REPO` (Splash pairs every
  model with a DFlash2 draft; RadixArk/Qwen4-35B-A3B-Dflash2 for Qwen4) so nothing lands in the shared Hugging Face
  cache. If Splash is not installed, the trial installs it with Homebrew and uninstalls it and the incoai tap
  afterwards. Why: mlx-serve 26.12.1 added Qwen4-35B-A3B (MLX packs, vision, tool calls, Qwen4 efforts) and a
  Splash 1.7.7 user reported 161-289 tok/s on an M5 Pro with the same MLX 4-bit pack, so the plan compares one
  pack on both engines against a re-baselined Flash on 26.12. Result: tested with stand-ins (missing draft refused,
  install, serve, both tiers, uninstall and untap, nothing left).

## 2026-12-04
- DankAttn v2026.12.04 (8f0da2d), W4-g64 pack re-uploaded with a DFlash2 overlay drafter, Flash loaded: prefill
  5,089 tok/s at 7.8K and 4,892 at 33K (2,994 and 2,866 at e9b5d81, ~1.7x), first ~116K pass 27.6 s (52.8), decode
  152 tok/s in the 33K sweep (~125) and 94-120 on 512 tokens (about the same); wired 102.3 GB. Hard tier 31/36 in
  7.1 min (32/36 in 8.6 yesterday; noise), base 19/20. Prefill is now about twice Flash's on mlx-serve.
- W8 pack (48 GB, both models unloaded) never served: every request, /v1/models included, failed with HTTP 500
  from FastAPI's telemetry (`get_logger() takes 1 positional argument`). Cause: opentelemetry-api 1.46.0, released
  2026-12-04 17:20 UTC, between the W4 venv build (got 1.45.x, fine) and the W8 one; reproduced with a bare FastAPI
  app (1.46.0 -> 500, 1.45.0 and 1.45.3 -> 200). model-trial.sh now installs `TRIAL_PIP_PINS` (default
  `opentelemetry-api<1.46`) after a pack's requirements, prints the fastapi/opentelemetry/uvicorn versions, takes
  `TRIAL_LOAD_TIMEOUT` (600 s), and stops after 30 s of HTTP 5xx instead of waiting the full timeout. Tested with a
  stand-in that answers 500 (stopped in 33 s, nothing left) and with the pin (1.45.3 installed, served).
- DankAttn trial, Qwen4-35B-A3B W4-g64 pack at e9b5d81 (v2026.12.03.1), Flash loaded and Gemma stopped: decode
  109.9/112.2/111.4 tok/s on 512 tokens (124-144 on shorter outputs), prefill 2,994 tok/s at 7.8K and 2,866 at 33K,
  TTFT 56 ms; the 116,391-token lookup took 52.8 s first time (1,521 output tokens) and 2.6-2.7 s on repeats. Base
  20/20, hard 32/36 in 8.6 min at effort high (Flash 31/36 at medium in 9.0 min): DST code 2/3 (every other model
  0/3), multiplication 2/3, CSV parser 1/3 (Flash 3/3), tool chains 9/9. Wired 115.4 GB with Flash loaded, close to
  the 112 GiB limit; state buffers 6.5 GiB. First model to match Flash's score faster and at about a third of the
  memory; not adoptable as is (DankAttn-only pack format, no vision, two-week-old engine). Revisit if mlx-serve
  supports Qwen4. Results posted to the author.
- mometal decode drop, recorded late (Nov 30, 66cece8): with Flash and Gemma both unloaded (`STOP_FLASH=1`, wired
  67 GB) prefill was unchanged (586 tok/s at 7.8K, 478 at 33K), so memory pressure is ruled out. The serve log
  shows four identical temperature-0 requests, none from the prefix cache, with draft acceptance 34%, 100%, 39%
  and 55% (decode 75, 219, 83, 112 tok/s); at 620d86a the same runs held 170 tok/s. Points at speculative
  decoding changes between 620d86a and 68f2578; reported to the author with the log lines.
- Macs Fan Control (already installed, free version) stays the fan tool; ThermalForge was read and found sound
  (MIT, root daemon with an owner-only socket, watchdog hand-back) but not needed after the fan test. Macs Fan
  Control's privileged helper predates this record; check it first if m5-secops reports an unexpected helper.
- model-trial.sh `ENGINE=dankattn`: clones github.com/Dankpaws/DankAttn at `DANKATTN_REF` into `~/llm-trial/dankattn-src`,
  builds it (`build.sh`, clang++/Metal), makes a Python 3.11+ venv there from its requirements, and serves a DankAttn
  pack (manifest.json; its own format, not MLX) on :11236 with its FastAPI front end, which runs the engine as a child;
  cleanup stops both and removes the source, venv and pack. `TRIAL_EFFORT` sets the grading effort; it defaults to
  `high` for DankAttn because Qwen4 templates accept only xhigh/high/low/off (DankAttn itself maps OpenAI medium to
  high). Why: DankAttn v2026.12.03.1 shipped day-0 Qwen4-35B-A3B (W4-g64, ~21 GB mapped, text only, M5 Ultra and
  32 GB MacBook numbers only). Code read before use: MIT, loopback-only servers, no sudo, curl only for URL-given
  model paths. Result: tested with stand-ins (build, venv, both tiers, child engine stopped, nothing left).
- Fan test, Dec 1: no thermal throttling on the M5 Max. Three back-to-back 182,536-token Flash prefills (~4 min)
  read 2,415/2,459/2,459 tok/s with fans on Auto and 2,459/2,454/2,461 at 3,600+ rpm (Macs Fan Control); GPU held
  1.60-1.615 GHz of 1.62 at ~67-80 W, thermal pressure Nominal. GPU residency alternated ~83%/~91% during long
  prefill: idle time at full clock, an engine matter, not cooling. Fans stay on Auto.

## 2026-12-02
- `docs`: record the internal-vs-RAID0 fio comparison and correct the stripe's stated role in the Storage row of
  `m5/docs/M5_MAX_SYSTEM_PROFILE.md`. Why: only the Nov 4 dd figures were in the repo, and the row said the stripe
  "earns its keep on writes", resting on single-stream dd write figures (4.6 internal vs 7.7 stripe) that the fio
  results contradict. Result: sequential read QD1 11.0-11.4 GB/s at 90-93 us internal vs 4.5-4.8 GB/s at 217-231 us
  stripe; QD8 14.1 vs 12.6 GB/s; random 4K QD1 67-68 vs 61-62 MB/s (Nov 10); sequential write at QD8 11.3-11.4 GB/s
  internal vs 10.9 GB/s stripe, runs within 1% (Dec 2). The stripe is documented as capacity, not speed. The Nov 9
  entry's "earns its keep on writes" wording is superseded.

## 2026-11-30
- model-trial.sh `STOP_FLASH=1`: stops Flash as well as Gemma for the trial and restarts both afterwards (Open
  WebUI stays up with no models). Why: mometal's short-generation decode fell from 170 to 81-100 tok/s while wired
  memory rose to 102-103 GB with 1.6-3.9 GB free; a run with both models unloaded tests memory pressure as the cause.
  Result: tested with stand-ins (both stopped, both restarted).
- mometal third trial at 66cece8 (Metal 4 matmul2d prefill, auto-enabled on M5 with SIP on; banner `Metal4-NAX`),
  A/B against `MOMETAL_DISABLE_METAL4=1` on the same build: prefill 588 vs 288 tok/s at 7.8K, 478 vs 258 at 33K,
  TTFT 211 vs 428 ms on an 83-token prompt; first 116K pass 417 s (~620 s at 68f2578). Prefix cache fixed (e8f630a):
  hard-tier repeats 72.4 -> 4.7 -> 2.2 s at 33K and 417 -> 5.8 -> 7.0 s at 116K; hard tier 18.5 min (46.7 before).
  Quality unchanged: 20/20, 31/36. Short-generation decode still 81-100 tok/s (170 at 620d86a) with Metal 4 on or
  off; wired 102-103 GB with 1.6-3.9 GB free at start, so memory pressure is a candidate cause, not yet tested.
  mlx-serve 26.11.3 on the same model still prefills faster (~896 tok/s at 7.8K). Reported to the author.
- model-trial.sh: `TRIAL_TESTS=bench` (llm-bench only, no grading), `TRIAL_SWEEP=` (long-prompt prefill sweep)
  and `TRIAL_TAG=` (suffix for result labels), so an A/B of one engine setting costs minutes instead of an hour.
  Why: mometal 66cece8 adds a Metal 4 matmul2d prefill path for M5 (MOMETAL_DISABLE_METAL4=1 turns it off) and
  e8f630a fixes identical-prompt prefix reuse; the author asked for M5 prefill numbers with and without it.
- Correction: mlx-serve was 26.11.3 (upgraded 2026-11-25 05:44, per the Nov 28 era note; `mlx-upgrade.sh --check`
  confirms 26.11.3 pinned) for every run labelled or described as 26.11.2 from Nov 25 on: the `grade` baselines
  (files `mlx-26.11.2*.graded.json`, 60/60 and 31/36; names kept so grade-diff paths stay valid), the hard-tier
  baseline entry and the token-cap note, and the Nov 26-27 model-trial runs. Scores stand; the engine label was wrong.
  Also: the hard-context logs are 32,576 and 116,391 tokens in Qwen's tokenizer, not ~28K and ~100K (the generator's
  4-characters-per-token estimate runs low); both fit the 131K trial context.
- mometal second trial at 68f2578 with `--cache-dir`: model id now the folder name (fixed); prefix cache never
  matched (`cached=0[none]` on all three identical 32,576- and 116,391-token prompts, ~125 s and ~620 s each,
  3.9 GB of snapshots written); decode on the short benchmark 88-123 tok/s against 170 at 620d86a, with wired
  memory up from 83.2 to 100.1 GB and ~3.4 GB free at start; prefill 288 tok/s at 7.8K; quality unchanged (20/20,
  31/36). Reported to the author. mlx-serve 26.11.4 is available; not taken yet.
- model-trial.sh: `MOMETAL_REF` takes a commit as well as a branch or tag (full clone without blobs, then a
  detached checkout); mometal gets `--cache-dir ~/llm-trial/mometal-cache` (removed afterwards; `MOMETAL_CACHE=0`
  turns it off); the trial server is disowned so stopping it no longer prints a `Terminated: 15` job notice. Why: the
  mometal author fixed the model-id path leak and prefix caching (609 s on each of three identical ~100K prompts
  at 620d86a) and asked for a second run. Result: syntax-checked; the stand-in harness did not cover a commit
  checkout.

## 2026-11-27
- model-trial.sh: first M5 run (Nov 26) finished cleanly in 26 min and left nothing behind. Swift-1.5-Qwen3.8-27B
  VectorCut MLX 4-bit on mlx-serve 26.11.2 with its own MTP head: ~70 tok/s decode, 963 tok/s prefill at 7.8K, base
  20/20, hard 28/36 (Flash 31/36): ~100K two-hop lookup 1/3 against Flash's 3/3, long multiplication 0/3 at the
  8192 cap. Wired memory reached 100.4 GB with Gemma stopped, so stopping Gemma stays the default.
- model-trial.sh `ENGINE=mometal` and `DRAFT_REPO=`: builds github.com/tinjakr/mometal from source into
  `~/llm-trial/mometal-src` (removed afterwards) and serves GPU-only (`--ane-models off`; its Neural Engine mode
  needs SIP disabled plus an ACL on /Library/Caches/com.apple.aned, not done on this machine). `DRAFT_REPO` adds a
  DFlash drafter to either engine (mlx-serve `--drafter`, mometal `--dflash`), so one model can be compared on both
  engines with the same speculative decoding. Why: the mometal author asked for M5 numbers, and base
  Qwen3.8-27B is also the unedited comparison the VectorCut trial lacked. Result: tested with stand-ins (both
  engines, shared downloads with KEEP=1, full cleanup); not yet run on the M5.

## 2026-11-26
- `m5/bin/model-trial.sh owner/repo`: one-command trial of a candidate MLX model. Downloads into its own folder
  (`~/llm-trial/<name>`, not the shared Hugging Face cache, so removal frees the space), stops Gemma for memory
  headroom (Flash + Gemma peak 88-102 GB of the 112 GiB limit), serves the candidate on 127.0.0.1:11236 with
  `--mtp` and a 131K context, runs llm-bench, `grade` base once and hard 3x, `grade-diff` against Flash's baselines,
  then stops it, deletes the folder and restarts Gemma, also on Ctrl-C or failure. Why: comparing new builds
  (first: a VectorCut Swift-1.5-Qwen3.8-27B 4-bit) took many hand-typed steps. Result: tested in the workspace
  with stand-in hf, mlx-serve and up/down scripts, including an interrupted run; not yet run on the M5.

## 2026-11-25
- Hard-tier baseline, Flash on mlx-serve 26.11.2 (`grade --tier hard --runs 3`, 9.0 min): 31/36. Context 6/6
  (the ~100K two-hop lookup with its decoy included; first run 52 s with a cold cache, then 4-8 s from the prefix
  cache), tools 9/9, code 6/9 (DST elapsed hours 0/3), reasoning 10/12 (18-digit product 1/3: the other two hit
  the 8192-token cap). First `finish=length` seen since 26.11.2 changed how reasoning_effort caps thinking;
  recorded in the system profile.
- llm-compare.py `grade --tier hard`: 12 tasks meant to fail some of the time, since the base 20 scored 60/60 on
  Flash (mlx-serve 26.11.2, `--runs 3`, 3.6 min, median 2.2 s per task; sandbox-exec worked on the M5). Two generated
  operations logs (~28K and ~100K tokens, fixed seeds) hide a two-hop fact chain, the larger with a retired-code
  decoy; three multi-turn tool chains with scripted results (call only when cold, two conversions then a sum);
  harder code (LRU cache with expiry on an injected clock, CSV parser without the csv module, elapsed hours across
  DST); exact 18-digit product, date arithmetic, a unique-answer seating puzzle, a letter count. Base tier stays
  the default. Why: a check that every setup passes cannot rank Splash, oMLX or the next mlx-serve. Result: tested
  against stub servers (all 12 pass with correct answers, all fail with typical mistakes, generated prompts are
  identical run to run with one correct answer); not yet run on the M5.
- llm-compare.py `grade` and `grade-diff`, with `m5/tests/graded-tasks.json`: 20 self-grading tasks, 4 each of code
  (the answer's Python runs against hidden tests), tools (right tool and arguments, or no call; OpenAI `tool_calls`
  or Qwen `<tool_call>` text), JSON (parsed and compared, exact keys), answer (final `ANSWER:` line) and format
  (bullets, word limits, exact reply, lines). `--runs N` repeats each task because temperature 1.0 is noisy;
  `--only` takes ids or categories. Model code runs with `python3 -I`, an empty environment, CPU and file-size
  limits, a 20 s timeout and, on macOS, `sandbox-exec` with no network and writes only to its temp folder
  (`--no-code` skips it). Why: the 10-prompt blind report needs a person to judge every answer; graded tasks score
  engine or setting changes (Splash, oMLX, mlx-serve updates) unattended, after the approach in l8w8's M5 Ultra
  22-setup run. Result: tested in the workspace against stub servers (all 20 pass with correct answers and fail
  with typical mistakes, including an infinite loop stopped by the CPU limit). The sandbox profile and real
  model runs are not yet tested on the M5.

## 2026-11-23
- m5-max-https.md: restore the dollar sign in launchctl print gui/$(id -u)/sh.brew.caddy, dropped when the restart paragraph was written; the printed command would not run as pasted.
- m5-max-https.md: the Caddyfile restart instruction now states the domain. sh.brew.caddy is a gui-domain LaunchAgent at ~/Library/LaunchAgents/sh.brew.caddy.plist, verified with launchctl print gui/503/sh.brew.caddy showing active count 1, so a sudo restart addresses a system-domain job that does not exist and silently leaves the old config loaded. The command itself is unchanged; the domain and the prohibition are the fix.
- m5-operations.md and env examples: the inventory claim that DIFFER is expected for m5-secops.sh with tokens restored in the live copy is obsolete and would have hidden real drift. Measured: 34 regular, 28 symlinks, 1 directory, differs 0. New m5/config/m5-secops.env.example documents M5_CLONE_VOL and WIRED_LIMIT_MB, which no committed example carried; the root env.example documents macllm.env only.
- m5/bin/caddy-pki-attest.sh: drop the source line for /usr/local/etc/m5-pki-local, deleted when machine values consolidated onto ~/.config/m5-secops.env; the REAL_HOME block is now the sole supplier of PKI_AUDIT_CLONE. Measured: attest_clone=/Volumes/Studio M5 CCC, verdict clean, find_errors=0, with the file gone.
- m5-max-https.md: reconstruction paragraph corrected: it prescribed sourcing ~/.config/m5-secops.env plus sed of two tokens, one of which 9a0c3ab deleted; the scripts now source the env file themselves via REAL_HOME, install substitutes the clone path into the rendered root audit and aborts if the token survives. Measured: installed audit line 10 resolves the real volume, audit reports pki_scope=destination private_key_files=0 pki_scan_errors=0, attestation clean, gate correctly BLOCKED.
- m5-secops: CCC exclusion verdict now reads CCC's own decoded task settings instead of byte-searching the settings blob. The old sqlite3 `instr()` check could not distinguish an exclusion from any other mention of a path, and enumerated tasks by a volume-group UUID that `startupDiskUUID` repeats in every task created on this Mac, so it reported `named by 3 task rows` while one of those three cloned another volume. `ccc-exclusion-verdict.py` (run only as the root:wheel copy under /usr/local/sbin) decodes each TASK SETTINGS plist and reads `rsync_filter.customFilterRules[].expressionString` plus `hasExclusions` for every task whose `sourceDisk.apfsVolumeGroupUUID` is this Data volume; worst verdict wins. Destination clean is now a Terminal attestation, `caddy-pki-attest.sh`: the LaunchDaemon is denied the clone's Users and Homebrew Caddy directories while sudo in a Full Disk Access Terminal reads both, so a daemon keys=0 is not evidence. The gate accepts an attestation only when clean, zero find errors, naming this clone, under 14 days, and never over an exposure the audit found. Dead helpers `_ccc_query` and `SQLMODE` deleted. Machine values moved to /usr/local/etc/m5-pki-local, sourced by both scripts, so the repo keeps inert tokens and install.sh --apply is no longer destructive. Measured: verdict not_set naming the unexcluded task whose destination is absent, hardened task set 3/3, attestation keys=0 enc=0 find_errors=0, gate correctly BLOCKED; installed audit 166 lines, pki_clone resolving the real volume.

## 2026-11-17
- mac_monitor: Web graph power series + legend dot #ffd700 -> #e0e8e8 — gold saturated the plot (dense ~10.5s series spanning full width); off-white per file's contrast discipline (#555->#aaa delta precedent), distinct from GPU #b4b4bc and delta #aaaaaa; stats row and PWR constant deliberately stay gold (desktop row is gold; parity means the graph). Measured: py_compile OK; stray paren + inline-JS # comment caught by post-vi line read pre-restart; bootstrap error 5 on bootout removal race, clean retry after print confirmed unregistered; /api liveness 6.3s; all 7 series render power off-white at :9443.
- Correction to the 26.11.2 entry below: "thinking is still bounded" overstated the test. The 26.11.2 release
  notes say a `reasoning_effort` word no longer cuts thinking short (only a reasoning budget caps it); the
  10-prompt run never neared the 8192 cap, so it neither confirms nor rules that out. System profile's
  Reasoning effort section now says so. Why the upgrade was worth taking, per the same notes: the model stays
  resident between requests instead of macOS squeezing it out (which could freeze a Mac running near its memory
  size; this one runs 88-102 GB wired of 128), Flash-Next reuses its cached reply on the next agent turn, and
  Flash-Next no longer crashes when an image request shares the GPU (the Auto -> Gemma vision route with Flash
  busy). A rollback to 26.10.3 gives all three back. CONTEXT.md delivery rule now says git format-patch files.
- System profile metrics section re-checked on 26.11.2: all documented `/metrics.json` fields present, same
  shape; the extra `usage` section and undocumented counters and gauges are listed. m5-secops.sh: install.sh's
  "differs" is expected; the live copy carries the CCC task UUID and clone volume the repo copy holds as
  placeholders, and is otherwise identical to 1621bd5. Keep the live copy; do not link it.
- mlx-serve 26.10.3 -> 26.11.2 (MLX 0.32.3 -> 0.32.5) with `mlx-upgrade.sh`: about 50 s of downtime, new PIDs for
  both agents, re-pinned. Solo llm-bench against Nov 15: Flash decode 91.5 tok/s (92.6), TTFT 242 ms (263),
  prefill 2,587 tok/s (2,563); Gemma decode 141.8 (141.3), TTFT 48 ms (61), prefill 5,026 (5,134). llm-compare
  (10 prompts, effort medium, max_tokens 8192): all 10 finished on stop, longest 4,175 tokens, so thinking is
  still bounded and the router's 8192 cap stays. `--help` diff: no flag in use changed; five MLX_SERVE_* tuning
  variables were removed (none set here); new plugins, --no-warmup-eager, --llama-kv-quant are unused.
  README rows 15, 17, 20 (the wired-limit row was stale) and the system profile updated.
- mlx-upgrade.sh: the first `--check` on the M5 reported the 26.10.3 rollback source as a 404 and a source
  build. Both were script errors: the formula's url is `.../v#{version}/mlx-serve-bin-macos-arm64.tar.gz`, and
  the script tested it with Ruby's `#{version}` unexpanded, then called any formula without a bottle block a
  source build. It now fills in the formula's own `version` line and reports a prebuilt release tarball when
  the formula has no build step. Upstream tags v26.10.3 and v26.11.2 both exist.
- CONTEXT.md: repaired the two places 0a462e5 damaged. The model line had lost its name ("  Sonnet 4.6") and
  claimed one model for all commits; it now lists each model with the dates taken from `git log`. The
  attribution block was an empty code fence; it now shows the Co-Authored + Attribution pair.
- `m5/bin/mlx-upgrade.sh` (new): upgrades or rolls back the pinned Homebrew mlx-serve the way `owui-upgrade.sh`
  handles Open WebUI: `--check` reports the installed (pinned) and stable versions, the rollback anchor (newest
  tap commit whose formula is the installed version) with a reachability check of its download, the
  `MLX_SERVE_*` settings in the plists, `macllm.env`, `flash-up.sh` and the repo launchd templates, and both
  agents' PIDs; the default run stops Flash and Gemma (bootout, wait until `launchctl print` fails), unpins,
  installs with `HOMEBREW_NO_INSTALL_CLEANUP=1` (old keg kept), starts both with `OWUI_LABEL= flash-up.sh`,
  proves the restart by changed PIDs and re-pins from an EXIT trap; a version argument installs that version
  from its tap commit and restores the tap file. A failed install restarts the old binary; failed servers
  print the rollback command plus an unsupported instant fallback (relink the kept keg's binary). After each
  bootout it also waits for the old PID to exit, since a job can leave launchd before the process has released
  its port. `--check` says whether a rollback installs from a bottle or a source build, and how to recover an
  interrupted run; INT/TERM/HUP exit through the same cleanup. Saves `mlx-serve --help` (through the opt link,
  not PATH) before and after to `~/Library/Logs/mlx-upgrade/`. README row and commented overrides in
  `env.example` added; README's "restart Flash / Gemma only" row no longer recommends `kickstart -k`, which
  does not reload a plist (`m5-operations.md` §2). Why: 26.11.2 is out, the pin is the only
  rollback, and an ad hoc `brew upgrade` neither restarts nor proves anything. Result: tested in the workspace
  against stub brew, launchctl and flash-up with a real git tap (26.10.1 to 26.11.2 plus a 26.10.31 decoy):
  check, upgrade, already current, rollback to 26.10.3, install failure, servers not coming up, agent that
  will not stop, process that outlives its job, unknown version; each left the formula pinned and the tap
  clean. Reviewed in a second chat before use (stop proof, --help capture, tap override, signals). Not yet run on the M5;
  the real `brew reinstall` from an older tap commit is untested until the first rollback.

## 2026-11-15
- bench: add `m5/bin/llm-rate-probe.py`, which samples `mlx-serve /metrics.json` and buckets peak live
  tok/s by `requests_running` to attribute dashboard bursts to concurrency. Two concurrent `flash-next`
  requests at `max_tokens 800`: 53.5 tok/s per stream (3,200 tok / 59.8 s), 109 box aggregate, matching
  each server's own `timings` of 53.8 and 52.4. Finding: `gauges.generation_tokens_live` is cumulative
  but does not advance per token, it flushes ~220-token lumps every 2.0-2.55 s, so any poll interval
  below that divides a lump by too short a window; a 0.5 s poll reported 534 tok/s where the truth was
  109. Concurrency costs speed: two streams at 53.5 each against 93 solo.

## 2026-11-12
- harness: match the new orphan strings, add steps 1c (root-run program not owner-executable) and 1d
  (symlinked program judged by its target), and pin `DRIFT_BASELINE` to a scratch copy of the production
  baseline (09c0868). `--self-test` now breaks the checker eight ways; the sixth mutation had reported
  `NOT APPLIED` since 7b775ea, so it had not actually run. Studio run with the macOS `plutil`: `PASS=9
  QUIET=2 FAIL=0`, 8 CAUGHT, baseline untouched at 22 facts, `m5-drift.sh` silent. This supersedes the
  Nov 6 caveat that steps 1 and 4 had no live-`plutil` proof.
- drift: orphan check tests the exec bit matching the job's run user (7b775ea)
- drift: judge a symlinked program by its target (af7b748)
- secops: audit reads the mounted clone and all three protected paths (38462d6);
  WAL-safe CCC db read, gate reports audit scope and counts (d8796dd)
- quarantined com.crystalidea.macsfancontrol.smcwrite; drift baseline now 22 facts

## 2026-11-11
- `m5/docs/CONTEXT.md`: peak five-second SoC power 85.0 W -> 92.6 W, and the publishable quote that repeats it. Why: the System Monitor recorded `max_pwr_mw` 92615 at 2026-11-11T07:33:30, inside the 192K `llm-bench.py` sweep (07:30-07:37). Result: figure and source (`~/.local/share/macmonitor_peaks.json`) recorded; the benchmark step is not known. Documentation only.
- Flash context 128K -> 192K: `--ctx-size 131072` -> `196608` in `com.$USER.mlx-serve` (template, README, profile, router policy). New `m5/bin/flash-set-ctx.sh <N> [--apply]` backs up the plist, edits it, does bootout / wait / bootstrap, waits for `/health` and checks the running `--ctx-size` (plan-only without `--apply`; the old value is the rollback). Why: a chat sent 136,157 tokens and mlx-serve refused it against 131,072. Open WebUI needed no change (no Flash context setting; `FAST_CTX` 32768 is Gemma's). Result, `llm-bench.py --sweep 100000,130000,185000 --mem`, Flash alone, Gemma idle: prefill 2,462 / 2,464 / 2,432 tok/s and TTFT 41 / 53 / 77 s at 101K / 132K / 188K prompt tokens; decode 78 / 83 / 58 tok/s (two runs each; the first run of each depth was the slower one, cause not found; 93 tok/s on a short prompt). Memory: peak wired 89.8 / 90.1 / 96.9 GB, compressor 2.5 / 4.2 / 15.1 GB, swap +0.0 GB at every depth, page-ins 0.5 GB at 188K, pressure normal except warn at 188K. `vm_stat` Pageouts rose by 10 over the run and swap used stayed at 529.94 MB. Gap: one session only; two long sessions at once, or a long Flash session beside a busy Gemma, were not tested, and `iogpu.wired_limit_mb` was read after the run, not during it (114688, set by hand; it resets to 0 on reboot). Peak wired 96.9 GB is well under that limit, so the 188K pressure warn was not the wired cap; the cause was not established. 256K was not tried. 132K is the deepest prompt measured with pressure normal; 150K was not tested.

## 2026-11-10
- 2026-11-10 `docs`: `docs/m5-max-post-os-update-verification.md` records macOS 27.2.1 on the M5, the M5 baseline (63), the GPU limit resetting on every boot, and the System Settings search findings. Why: the doc still said the toggle was not installed on the M5 and kept a MobileAsset lead that the logs do not support. Result: the search fault is traced to CoreSpotlight failing to open its class-A index, which the MBP never queries. It is accepted as a limitation because the only difference found, FileVault, must stay off for auto-login. Documentation only.
- 2026-11-10 `gemma/hardening`: `macos-service-toggle-reassert.sh` waits for the GUI launchd domain and retries failed session entries. Why: after macOS 27.2.1 on the MBP the reassert ran before `gui/<uid>` existed and `launchctl disable` failed with error 125 for 44 of 52 session entries. Result: waits up to 120s for the domain, retries 6 times at 5s, logs `GAVE UP` if any remain. Confirmed on the M5 Max across a real reboot (domain ready after 1s, 52 of 52 session entries OK, no FAILED). Applies to every build that installs the script; deployed copies change only when re-copied. Gap: session entries are still skipped if no console user appears within 120s.

## 2026-11-09
- 2026-11-09 `docs`: record storage throughput and give the RAID0 a stated role. dd, 20 GB sequential, measured 2026-11-04: internal NVMe 14.0 GB/s read / 4.6 write; TB5 RAID0 10.2 read / 7.7 write. Why: the rule lived only in chat once `m5/docs/m5-max-raid-tiering.md` was deleted Nov 3, the Storage row in `m5/docs/M5_MAX_SYSTEM_PROFILE.md` carried no numbers, and a line under Still open said the RAID0 was unused by the stack while it in fact holds the flint GGUF library and write-heavy scratch. Result: the Storage row now carries the figures, the rule (internal is the only volume mlx-serve may mmap from) and the reason - no redundancy, a USB disconnect turns a serving process into a crash rather than a slowdown, and the volume mounts late at boot; the stale open line is removed; the role is GGUF library plus scratch, experiment cache via HF_HUB_CACHE only and never the shared ~/.cache/huggingface/hub. The 4,897 MB/s read and 747 MB/s write in the 2026-10 RAID entry are a different tool and queue depth; the dd figures are what the role rests on.
- 2026-11-09 `docs`: README stack table macOS 27.0.1 to 27.2, the value both the Studio and the MBP canary have run since the October update. Why: the table predates the update. Result: documentation only, no runtime change.
- 2026-11-09 `gemma/monitor`: add `run-powermetrics` wrapper script. Why: sudoers cannot pin a command whose `--samplers` argument contains commas — the parser treats each comma-separated token as a separate path and rejects them as not fully-qualified. The wrapper hard-codes `--samplers cpu_power,gpu_power,thermal -n 1 -i 5000 --hide-cpu-duty-cycle` so the sudoers rule pins `/usr/local/bin/run-powermetrics` with no arguments. A matching `NOPASSWD` rule in `/etc/sudoers.d/mac-monitor` allows `ewagner` to run it without a password, which is required because the monitor daemon runs as a non-root user under `com.user.macmonitor`. Result: `sudo -n /usr/local/bin/run-powermetrics` returns powermetrics output without a password prompt; the daemon's `PWR` row now reads live values (confirmed `1.1/85.0 W` at idle against a 85047 mW lifetime peak).
- 2026-11-09 `docs(context)`: record first real Wh/1k measurement for Flash decode. Why: table row had a floor estimate (≥0.09 Wh) marked publish: no; task #4 in the handoff required a measured value from a controlled single-request window. Result: 0.0408 Wh/1k, flash-next :11234, decode-only (histograms.output_tokens.sum), 8,000 tokens at 164.7 tok/s, 58.8 W median SoC, 41.2% powermetrics coverage (4 samples × 5s / 48.6s window), DRAM excluded, lower bound; Gemma :11235 token delta 0; all guards PASS.
## 2026-11-07
- New `m5/docs/m5-operations.md` (linked from the README docs table): what counts as a pass (a chat reply, not `/health`), launchd reload and verification rules, how to use the drift check and its fault harness, patch-landing signals (`git status --porcelain` for new files), how two chats are kept in step, and the Screen Sharing / ARD blanking of the physical monitor. Why: these lessons lived only in a local handoff that is never committed, so the repo did not carry them. No LAN address, host name or user path is in it.
- `m5-health.sh` `[display]`: prints the name of every display and adds `note: no physical display listed (...)` when only a `Screen Sharing Virtual Display` is present. Why: with a Screen Sharing / ARD session connected the physical monitor went dark after a full power-off and came back a few seconds after the session was disconnected, while the old output (resolution, `Online: Yes`, `HPD last 5m: 0`) described the virtual display and looked healthy. The note avoids the words the watcher treats as problems, so it does not log a PROBLEM each time you are connected remotely.
- Monitor daemon (`com.user.macmonitor`) logs moved from `/tmp/macmonitor.{log,err}` to `~/Library/Logs/macmonitor.{log,err}`; `m5/docs/CONTEXT.md` updated. Why: after the Nov 7 reboot both files held only that boot's lines, so earlier errors had been lost. Done on the Studio by `plutil -replace` on `/Library/LaunchDaemons/com.user.macmonitor.plist` (backup kept in `/usr/local/etc/launchd-backups`), then `bootout`, wait, `bootstrap`; the plist is not in the repo. The new paths were checked on the open files of the running process, and the drift baseline was re-snapshotted for the changed plist hash.
- `m5/docs/m5-max-https.md`: ChromeOS and Android rows for trusting the Caddy root, and the pass criterion (a chat reply, not `curl`). Why: confirmed on a Chromebook and a Samsung phone today (Gemma and Flash both answered); the ChromeOS route is the Trusted Certificates import, not the client-certificate import. Both devices passed after trusting the live root.

## 2026-11-06
- `m5-drift.sh` rejection check: a missing state file now prints `WARN: rejection state absent, rebaselined at N line(s)` instead of resetting silently, and a log that shrank (rotated or truncated) prints a `WARN` and counts the new file's lines as new (before, the lines already in the new file were lost). New `m5/bin/m5-drift-faults.sh`: makes each drift row fire once against a temp directory (temp rejection state, temp plists, a temp test cert) and prints PASS or FAIL per step, with the resolved values of the environment overrides when a step fails; it never touches the baseline, the real rejection counter or a live service. Why: `runs = 31` and exit 0 show the script does not crash, not that its rows detect anything, and a first hand-written test block had two defects (state overridden too late; `OWUI_ORIGINS` is overwritten by `~/.config/macllm.env`, so a preset never reached the script). Re-run it after every edit to `m5-drift.sh`. Result: tested in the workspace with a stub `plutil` that parses real XML plists (`plistlib`), stub `netstat` and `security` and real `openssl`: all 8 steps pass; breaking the checker on purpose (exclusion of the control origin, the interpreter-script test, the coverage row, shrink handling, the stale-root row) makes exactly the matching steps FAIL; Ctrl-C mid-run removes the temp directory. `m5-drift-faults.sh` prints the raw output of every step before its verdict, an identity line (the harness's and the checker's SHA-256 prefixes and the time, so a PASS names what it proved), labels silence-only steps QUIET instead of PASS, exits 1 on any FAIL, and `--self-test` breaks a copy of the checker six ways, requiring the matching step to FAIL and reporting a mutation that no longer applies (the checker's text changed) instead of passing. The identity line also names the repo head and any uncommitted file in `m5/bin`, the summary line counts PASS / QUIET / FAIL and the run exits 1 when no PASS fired, and `m5-drift.sh snapshot` now refuses while `DRIFT_PLIST_DIRS`, `CADDY_ROOT` or `DRIFT_KEYCHAIN` is overridden (`DRIFT_SNAPSHOT_FORCE=1` overrides the refusal), so a temporary path cannot become part of the baseline. Untested by design: the listener half of the baseline diff (injecting a port means opening a real listener). Not run on the Studio with the macOS `plutil` yet: steps 1 and 4 depend on it.
- New `m5/bin/m5-airplay-log.sh` and `m5/launchd/m5-airplay-log.plist.template` (`com.$USER.m5-airplay-log`, every 60 s): counts samples and logs a `CONNECTED` / `ENDED` line to `~/Library/Logs/m5-airplay.log` when another machine holds a TCP connection to port 5000 or 7000 (the AirPlay Receiver, held by `ControlCenter`); `m5-airplay-log.sh summary` prints since when it has sampled, the sample and hit counts and the log. Why: the owner does not use AirPlay but could not switch the receiver off cleanly on Nov 6, and wants to decide days from now from evidence. Limits: TCP only, and a connection shorter than 60 s can fall between two samples, so an empty log means no connection lasted long enough to be seen. Result: tested in the workspace with a stub `netstat` (no connection, a connection with loopback ignored, a persisting connection logged once, a second connection, both ending, counts); not run on the Studio, where the `ESTABLISHED` rows are assumed to use the same columns as the `LISTEN` rows `m5-health.sh` already parses. Install this agent by hand like the health watcher, not with `install.sh --launchd`.
- `m5-drift.sh`: two more checks. (1) Rejections: the number of `is not an accepted origin` lines in `serve.stderr.log`, excluding the control origin `example.invalid` that `m5-health.sh` is refused on every run, is compared with the count at the previous check; a rise prints a `DRIFT:` line naming the origins, a shorter log resets the count. Why: the handshake only tries the origins in `OWUI_ORIGINS`, so a real browser using an origin nobody listed was invisible. (2) Coverage: a `WARN:` for any origin in the plist's `CORS_ALLOW_ORIGIN` that `OWUI_ORIGINS` does not probe (the two lists stay independent; this only shows the gap). Result: tested in the workspace with stub `plutil` and a fake log (no rise silent, rise names the origin, control origin ignored, truncated log resets, unreadable log gives `WARN`). Not run on the Studio; the log line format is the one seen on Nov 5.
- New `m5/bin/m5-drift.sh`, run by `m5-health-watch.sh` when it is linked into `~/bin` (its `DRIFT:` and `WARN:` lines count as problems). Three checks: (1) orphan jobs: every `*.plist` in `/Library/LaunchDaemons`, `/Library/LaunchAgents` and `~/Library/LaunchAgents` whose program is missing or not executable, or whose interpreter (`sh`, `bash`, `zsh`, `python`...) points at a script that is gone (`-c` command strings are skipped); (2) the Caddy root file's SHA-256 against the System keychain: a trusted "Caddy Local Authority" root that is not the live one is reported as stale; (3) a baseline diff of non-loopback listener kinds and ports (ephemeral ports >= 49152 ignored; no addresses stored), a SHA-256 of every launchd plist, and the Caddy root hashes. `m5-drift.sh snapshot` saves the baseline to `~/.local/state/m5-drift/baseline` (never committed: plist paths name the user), `show` prints it, and the check prints nothing when clean. Why: the LM Studio autoload job failed at every boot for days and no listener check could see it; two same-named Caddy roots (`2DFBB4E3...` live, `39A8A2E3...` stale) sat in the System keychain until Nov 6; and "was `:9090` always wide?" took four rounds because there was no baseline to diff. Result: tested in the workspace with stub `plutil`, `netstat` and `security` and real `openssl` / `shasum` (clean run silent; orphan program; orphan script behind an interpreter; stale root; untrusted live root; edited plist; closed listener; missing tool gives `WARN`, never a false orphan; watcher logs one `PROBLEM`, then `OK (recovered)`). Studio calibration, Nov 6 17:22: `plutil -extract ProgramArguments.N raw` and the `netstat -an -p tcp -W` columns both work; no orphan jobs; the Caddy root and the System keychain both show `2DFBB4E3...`. It also showed that five Google Keystone plists with one identical hash and no program were reported as unreadable, fixed here: a plist that passes `plutil -lint` but names no program is skipped silently, and `WARN` is kept for a plist that does not parse. Baseline hashes skip `com.google.*` and `com.microsoft.*` plists (`DRIFT_HASH_SKIP`), because vendor updaters rewrite them and would trip the baseline; the orphan check still covers them. After any intended plist, listener or certificate change, run `m5-drift.sh snapshot`, or the next check reports the change as drift.
- New `m5-health-watch.sh` and `m5/launchd/m5-health-watch.plist.template` (`com.$USER.m5-health-watch`, every 15 min, first run 15 min after load): runs `m5-health.sh`, keeps only lines containing `DOWN`, `CHECK`, `REGRESSION`, `REJECTED`, `no response`, `allowlist is open`, `WARN:` or `not loaded`, and appends to `~/Library/Logs/m5-health-watch.log` only when that set changes (a `PROBLEM` entry, later `OK (recovered)`); `HEALTH_NOTIFY=1` in `~/.config/macllm.env` adds a notification. Why: on Nov 5 chat was dead for 15-20 minutes with every probe at 200 and nothing was watching the origin check. Result: tested in the workspace with a stub health script (healthy run writes nothing, a problem is logged once, a repeat is silent, a change is logged, recovery is logged, empty output is a problem). Install only this agent by hand (render the template, `launchctl bootstrap`): `./install.sh --apply --launchd` re-renders every template and restarts an mlx-serve agent whose plist differs from the installed one.
- `m5-health.sh`: a rejected `ws-origin` row now says why, from the plist's `EnvironmentVariables.CORS_ALLOW_ORIGIN`: `in plist but rejected: edited, not reloaded` (the Nov 5 trap) or `not in plist CORS_ALLOW_ORIGIN: add it, then reload`. Why: a bare REJECTED does not say whether to edit the plist or reload it. Result: the plist is read only for the hint, never to build the probe list (a list read from it would stop probing any origin the plist drops); `plutil -extract` checked on the Studio first (one line, both origins joined by `;`); tested in the workspace with stub `curl` and `plutil` for in-plist, not-in-plist and unreadable-plist cases.
- `m5-health.sh`: the Open WebUI probe URL is read from `OWUI_PROBE_URL` in `~/.config/macllm.env` (default `https://localhost:8443/`; `env.example` documents it) instead of a LAN address written into the script. Why: commit `5c66676` put the Studio's LAN IP into a public file, against the repo rule. Result: `zsh -n` clean; the address stays in history (private RFC 1918 range, no history rewrite). On the Studio, add `OWUI_PROBE_URL=` with the LAN URL to `~/.config/macllm.env`, or the probe fails the certificate name check and reports CHECK.
- M5 network posture checked: Caddy `*:8443` / `*:9443` are the only wide listeners; Open WebUI `:8080`, System Monitor `:9090`, mlx-serve `:11234` / `:11235` are `127.0.0.1`; `openwebui-start.sh` (`--host 0.0.0.0` to `127.0.0.1`, unused: the plist runs the venv binary) edited and the LM Studio launcher `lmstudio-load.sh` archived (binary gone since Nov 3, no callers); both live in the untracked `~/scripts`, not in this repo. launchd loads only `*.plist`, so `.bak-` / `.disabled` copies are inert; keep `CORS_ALLOW_ORIGIN` an explicit list with the `:8443` suffix.
- `m5-health.sh` `[web]`: websocket handshake against Open WebUI for each origin in `OWUI_ORIGINS` (set in `~/.config/macllm.env`, `env.example` documents it) plus an unlisted control origin. Why: on Nov 5 every probe returned 200 while chat was dead, because a missing `CORS_ALLOW_ORIGIN` entry only shows up in the websocket handshake; a log-count check would stay red from the old lines. Result: calibrated on the Studio first (listed origins `101`, unlisted `403`; the polling transport returns `Invalid transport` for every origin, so it cannot be used); the script prints REJECTED for a listed origin that is not accepted and a wildcard warning if the control origin gets `101`. Tested in the workspace with a stub `curl` for all-good, one-rejected, wildcard, unset and no-response cases.
- M5: archived a leftover LM Studio LaunchDaemon, `com.lmstudio.autoload` (`RunAtLoad`, failed to spawn at every boot with `EX_CONFIG`), with its two scripts from `/Library/LaunchDaemons` and `/usr/local/bin`, into `/usr/local/etc/launchd-backups/lmstudio-2026-11-06/`. Why: the Nov 3 removal missed it, and an Oct 4 copy of its script ran `lms server start --bind 0.0.0.0`, which would have reopened a LAN-wide listener the next time `lms` came back. Result: `launchctl print system/com.lmstudio.autoload` finds no service and no LM Studio file remains in either directory; `/usr/local/var/lmstudio` was already gone; stale `com.lmstudio.*` override records stay in `print-disabled` (harmless, no plist behind them).

## 2026-11-05
- Open WebUI on the M5 now binds `127.0.0.1:8080` only (`--host 127.0.0.1`, `ExitTimeOut` 30) and `CORS_ALLOW_ORIGIN` lists the Caddy origins joined by `;` (the LAN IP and the `.local` hostname, both on `:8443`). Why: close the plaintext LAN path so Caddy is the only way in. Result: `lan8080` refuses, Caddy 200, both models answer in Open WebUI. The first CORS value listed only the IP, so the `.local` origin was rejected (`<origin> is not an accepted origin` in `serve.stderr.log`), replies never arrived although `/health` stayed 200. Plist changes need `bootout`, a wait until the label unloads, then `bootstrap`; `kickstart -k` does not reload the plist. Still to do: bind System Monitor `:9090` to loopback and change `--host 0.0.0.0` in the stale `~/scripts/openwebui-start.sh`.

## 2026-11-04
- M5 Max Studio: `sudo bash gemma/hardening/block-telemetry.sh on` (same script as the M1). Why: block `radarsubmissions.apple.com` on the M5 too. Result: marked block in `/etc/hosts`, `dscacheutil` resolves the host to 0.0.0.0 and ::, AutoSubmit=0 ThirdPartyDataSubmit=0. The M5 has no `40-verify.sh` check for it: after a macOS update run `sudo bash ~/ZuulRulez/gemma/hardening/block-telemetry.sh status`, and `on` again if it reports `[NOT blocked]`.

## 2026-11-03
- System Monitor (branch `M-ProcessorSystemMonitor`, commit 606147f) now reads both models from mlx-serve: `g4 t/s` from `:11235/metrics.json`, `fls t/s` from `:11234`, the graph's TPS line from finished requests on both; the `lms log stream` reader and GGUF check removed. Why: LM Studio removal left the g4 row and TPS line dead. Result: on the M5 a 200-token request to each server showed G4 139.9 t/s and FLS 154.4 t/s in the monitor's `/api`. Nothing in the stack uses LM Studio any more.
- M5 reboot test after the LM Studio removal: the login agent ran the new `flash-up.sh` at 17:15:20 and finished at 17:15:35 (15 s): Gemma served at once, Flash after ~12 s, warm-ups 1 s and 0 s, both IDs verified, no LM Studio or RAID guard lines; Flash-General and Gemma-General answered in Open WebUI. LM Studio removal on the M5: `~/.lmstudio` (108 GB) and the app deleted, `com.lmstudio.autoload` agent and the `com.lmstudio.shutdown` root daemon (`/usr/local/bin/lmstudio-shutdown.sh`, a SIGTERM shutdown hook) removed, `.zshrc` PATH line and `lms` reboot alias replaced by `alias reboot="STOP_OWUI=0 ~/bin/flash-down.sh && sleep 3 && sudo reboot"`, `FLASH_BACKEND` dropped from `~/.config/macllm.env`; RAID content (`flint-GGUF`) untouched; free space 415 → 524 GiB; Open WebUI memories 1 and 2 synced with `owui-memories.py`. Why: close out the removal. Result: switch complete; the System Monitor's `lms log stream` reader needs moving to the two `/metrics.json` endpoints (monitor branch).
- LM Studio and the Flash GGUF rollback removed from the stack: `flash-up.sh` / `flash-down.sh` manage only the two mlx-serve agents (no `FLASH_BACKEND`, no `lms`, no RAID guard); deleted `gguf-set-template.py`, `gguf-template.py`, `llm-mem.py` (GGUF/LM Studio only), `m5/templates/`, `m5/scripts/raid-guard.sh` with its env example and `m5/docs/m5-max-raid-tiering.md` (the guard only linked the TB5 RAID into LM Studio's model folder, which also retires its "20 s wait gives up at once" open item); `llm-bench.py` / `llm-probe.py` default servers are `:11234` and `:11235`; README, system profile, switch plan (closed), router policy, env examples updated; Open WebUI memory 1 no longer mentions the GGUF. Why: the quality check found no consistent gap. Result: tested in the workspace against stub launchctl/curl (up from cold, down with Gemma kept); GGUF files, LM Studio app and data to be removed on the M5 right after this commit.
- Targeted rerun of prompts 2, 3, 7 (`llm-compare.py --only 2,3,7`): mlx-serve with MTP (`mtp2`, 83-89 tok/s), mlx-serve without MTP (`nomtp`, `--extra '{"enable_mtp": false}'`, 63-65 tok/s, confirming the request field works) and a second GGUF sample (`gguf2`, 46 tok/s). Best answer per prompt: Pi Wi-Fi MTP on (power-save fixes right, SDIO right; GGUF set `wifi.powersave 0` and a broken unit file, no-MTP invented brcmfmac options), I-bonds MTP off (fewest errors; MTP on claimed the 0% floor protects purchasing power, GGUF invented a 0.25% repricing penalty and no partial redemption), Martin Barre MTP on (Les Paul + Hiwatt; GGUF said '67 Strat + Rangemaster + AC30, no-MTP a '63 Strat neck pickup). Judged by Claude, labels visible this round. Why: separate an MTP effect (`spec_exact: false`) from sampling luck. Result: GGUF 0 of 3 after 3 of 3 in round 1, so the round-1 gap was sampling noise; MTP shows no measurable harm and stays on. All setups get Barre's gear wrong in some samples: a model knowledge limit, not the engine.
- `llm-compare.py run --extra '<JSON>'` merges fields into every request and records them in the saved run (e.g. `'{"enable_mtp": false}'`, which mlx-serve accepts per request). `m5/bin/hf-cache-orphans.py` (new): reports files in `~/.cache/huggingface/hub/blobs/` that no `models--*` link points to, `--delete` removes them, refuses when it finds no links at all; README gotcha added. Why: next quality test needs MTP off without restarting Flash; deleting the iQ pack's folder freed nothing because this huggingface_hub keeps files in a shared blobs folder (first hand-made cleanup script read only one folder level and reported 0 files in use; stopped before deleting). Result: on the M5 the corrected scan found 120 files / 123.9 GB in use (Flash + Gemma) and 538 orphaned files / 73.7 GB; after deleting them free space went 346 → 415 GiB, both packs intact (100 G and 15 G), both servers healthy. Script tested in the workspace on a fake shared-blobs cache (report, delete, refusal with no links); `--extra` tested against a stub server.
- Quality checks, `llm-compare.py`, 10 prompts, one sample each, judged by Claude from the blind pages (setups matched afterwards by answer text and length). Flash-Next on mlx-serve (mixed-4-8bit, MTP) vs the LM Studio GGUF (AD-4.27bpw): GGUF better on 3 (Pi Wi-Fi: mlx omitted Wi-Fi power-save and gave a destructive `sed`; I-bonds: mlx contradicted itself on the rate floor; Martin Barre: mlx invented a Strat and a Fuzz Face), mlx better on 1 (plain-language), same on 6 (both missed macOS Local Network permission on the Chrome prompt). The iQ-MLX-4.7bpw pack (`ddalcu/Qwen3.8-Flash-Next-MLX-Serve-iQ-MLX-4.7bpw`, 107 GB download, imatrix experts, KLD mean 0.126 vs 0.158) run the same way: speed unchanged (93.2 tok/s decode, 2,500 tok/s prefill @ 7.8K, TTFT 265 ms, peak wired 81 GB), vs GGUF again 3 GGUF / 1 iQ / 6 same on the same prompts, vs the current pack even. Why: the planned check before deleting the GGUF. Result: iQ not adopted and deleted; GGUF and LM Studio kept until a targeted test (prompts 2, 3, 7: MTP on, MTP off via `enable_mtp: false`, second GGUF sample) separates an MTP effect (`/v1/models` reports `spec_exact: false`) from sampling luck.
- `m5/bin/llm-compare.py` (new) and `m5/tests/quality-prompts.md` (10 prompts with judging notes: two-step price, Test 1, Treasuries vs I-bonds, duplicate-file finder, bash bugs, Chrome Local Network, Martin Barre tone, recipe scaling, mislabeled boxes, plain-language explanation). `run` sends each prompt to one server with Auto's Flash settings (thinking on, medium, temperature 1.0, cap 8192) and saves answers to `~/llm-compare/<label>.json` after each prompt; `report` builds a blind side-by-side page (random order per prompt, picks, judging notes on demand, Reveal shows setup, time and tokens). Why: the planned 10-prompt GGUF vs mlx-serve check before deleting the GGUF. Result: tested in the workspace against stub servers (think-tag stripping, partial runs, report rendered in Chromium at 1300 and 390 px with no horizontal scroll, picks and tally work, HTML in answers shown as text). Not yet run on the M5.
- `owui-prompt-lines.py --user`: applies the same rules file to your personal system prompt (`ui.system` in your user settings) instead of personas; report first, `--apply` backs up your settings to `~/owui-user-settings-backup-*.json` and writes them back with only `ui.system` changed. Backup names no longer collide within a second (as in `owui-memories.py`). Example rules: Scripts line says `owui-*.sh, owui-*.py`. Why: on the M5 the persona run found the LLM stack, API and Scripts lines in 0 personas; they live in the personal prompt (lines 3 and 8 still said Gemma on LM Studio at :1234 and listed old scripts), which needed hand edits in Settings. Result: tested in the workspace against a stub settings API (report, apply, no-op re-run, other settings such as theme and tools untouched, persona path unchanged). Not yet run on the M5.
- `owui-memories.py`: backup file names get a `-2`, `-3`... suffix instead of overwriting when two runs fall in the same second. Why: on the M5, `--apply` followed at once by `--delete` wrote the same `owui-memories-backup-20261103-144836.json`, so the pre-apply backup was replaced by the post-apply one (lost only the superseded engine and performance texts). Result: first real run otherwise as planned: engine and measured-performance memories replaced, effort memory added and the old "reasoning effort" copy deleted, re-run reports "All memories match the doc." Workspace test: three backups in one second got distinct names.
- `m5/bin/owui-memories.py` (new): syncs your Open WebUI memories with the numbered items under "Open WebUI memory text" in the system profile. Each item is keyed by the text before its first colon, ignoring parts in parentheses; a memory with the same key is replaced, otherwise the item is added; other memories are never touched. Report by default, `--apply` writes after backing up all memories to `~/owui-memories-backup-*.json`; `--list` and `--delete ID` for stale copies. Memory 2 text now says Auto Router v1.5.0. Why: the memories had to be pasted by hand in Settings after every stack change. Result: tested in the workspace against a stub of Open WebUI's memory API (replace, add, no-op re-run, list, delete, 401); the first test added a duplicate because memory 3's lead gained "Gemma Nov 3" in parentheses, fixed by ignoring parenthesised parts in the key. Not yet run against the real Open WebUI.
- Gemma-* personas (7) get the `chat_template_kwargs` custom parameter from Flash-General (`REF=muse-general BASE=gemma-4-26b-a4b-it-qat PARAM_KEYS=custom_params owui-sync-flash.sh`), so they think before answering; Auto's Gemma route, titles and tags stay thinking-off. README and system profile updated. Why: with thinking off (mlx-serve default) Gemma-Finance's I-bonds answer had factual errors ("Roth options", "+ $5,000/spouse" limit, formula missing its third term) and Gemma-Guitar Musician contradicted itself (HSS bridge pickup as "single-coil bite"). Result: Gemma log shows `thinking=true` for persona requests; the same I-bonds question came back better (owner's check). Not timed.
- Gemma 4 moved from LM Studio to a second mlx-serve: LaunchAgent `com.$USER.mlx-serve-gemma` (new template `m5/launchd/mlx-serve-gemma.plist.template`) on `127.0.0.1:11235`, `--ctx-size 32768 --max-concurrent 2 --metrics`, MLX pack `mlx-community/gemma-4-26B-A4B-it-qat-4bit` linked as `~/.mlx-serve/models/gemma-4-26b-a4b-it-qat` (same ID, so personas keep working). `flash-up.sh` starts, waits for and warms both agents and only uses LM Studio for `FLASH_BACKEND=gguf` (in mlx mode it unloads and stops LM Studio's server if it finds it up, and never runs `lms` otherwise); `flash-down.sh` stops both agents (`STOP_GEMMA=0` keeps Gemma) and LM Studio only if its server answers; the login agent no longer waits for LM Studio. Auto Router v1.5.0: `LMSTUDIO_URL` replaced by `FAST_URL` (default `:11235`, so a saved old valve needs no edit), `STRONG_URL` empty means `FAST_URL`, error hints name each server's health URL and log. README, system profile (new Gemma section, memory text), router policy, `env.example`, router env and prompt-lines examples updated. Why: one engine and one metrics format for both models, faster Gemma, and LM Studio retired except for the GGUF rollback. Result (`llm-bench.py --mem`, Nov 3, LM Studio's copy unloaded): Gemma decode 125.0 → 142.4 tok/s, prefill @ 7.8K 3,542 → 4,613 tok/s, TTFT 129 → 60 ms, 28K prompt 108.4 tok/s decode, 4,087 tok/s prefill, 6.9 s TTFT; Flash with Gemma busy on image requests 56.8 → 62.9 tok/s and Gemma 49.1 → 78.5 tok/s, peak wired 101.7 → 98.3 GB, pressure normal, no swap. Vision: a System Monitor screenshot described correctly with exact values (256 image tokens, ~1 s). mlx-serve runs Gemma with thinking off (LM Studio's thought by default); left off. Scripts tested in the workspace against stub launchctl/curl/lms (mlx, gguf rollback, stop); not yet run on the M5.

## 2026-11-01
- M1 result for `block-telemetry.sh`: `50-harden.sh telemetry` turned the hand-added entries into one marked block, `status` shows `[blocked] radarsubmissions.apple.com` and AutoSubmit=0 ThirdPartyDataSubmit=0, `40-verify.sh` all checks passed ("Apple feedback/diagnostics hosts blocked, analytics off"). Why: close out the telemetry block on the first generic host. Result: shipped with the M1 build; no code change.
- `gemma/hardening/block-telemetry.sh` (new): `on` / `status` / `off` for a marked block in `/etc/hosts` (`0.0.0.0` and `::` for each host in `BLOCK_HOSTS`, currently `radarsubmissions.apple.com`) plus AutoSubmit and ThirdPartyDataSubmit forced off; keeps a dated `/etc/hosts` copy on each change and absorbs hand-added lines for the same hosts. `50-harden.sh telemetry` applies it and `status` reports it; `40-verify.sh` passes when the block is intact, fails if the marker is there but a host resolves elsewhere (macOS updates can rewrite `/etc/hosts`), and reports INFO when never applied. Runbook phase H step 3, hardening README, README, handoff (sections 6 and 7) and field guide updated. Why: the owner saw the M1 sending to radarsubmissions.apple.com; analytics was already off (AutoSubmit 0, ThirdPartyDataSubmit 0, not enrolled in a beta) and `SubmitDiagInfo`'s log showed it honoured the opt-out ("success after 0 job(s)"), so another component made the call; a hosts entry blocks it whichever process it is, without disabling a system daemon. Result: on the M1 a hand-added entry resolves `radarsubmissions.apple.com` to 0.0.0.0 and ::; the script was tested in the workspace against a scratch hosts file (status flags a missing block, `on` turns the hand-added lines into one marked block and is idempotent, `off` removes it); not yet run on the M1.
- M1 result for `gemma/monitor/`: after `c2c95d1`, `40-verify.sh` Web monitor section all OK (both daemons loaded, page on the LAN at `http://M1-Studio.local:9090`, model server seen, llama.cpp metrics readable, powermetrics sampler fresh); page viewed from the MBP with stats updating during a chat. Why: close out the monitor install on the first generic host. Result: monitor shipped with the M1 build; no code change.
- `40-verify.sh`: `listen` uses `sudo -n lsof` when sudo is cached (falls back to plain lsof), and the monitor's `/api/stats` check retries for ~20 s. Why: on the M1, plain lsof as houdini listed no socket on :9090 while `sudo lsof` showed the monitor (Python, houdini, `*:9090`), and a verify started 5 s after `kickstart -k` gave up before the page answered. Result: monitor confirmed healthy on the M1 (`runs = 2`, last exit 0, `/health` ok, root sampler running); M1 re-check of verify pending.
- `gemma-monitor.py`: opens port 9090 before gathering host details (system_profiler runs in the background), and shows "Largest request" from `llamacpp:n_tokens_max` when llama.cpp doesn't publish `kv_cache_usage_ratio`. Why: first M1 run (installer step 7/9 loaded both daemons) had `40-verify.sh` fail "monitor not listening on :9090" while `/api/stats` answered a moment later, and llama.cpp 0.8.0 has no KV-cache ratio, so "Context in use" was blank. Result: M1 `/metrics` confirms the parser's names (`tokens_predicted_total` 3481 / `tokens_predicted_seconds_total` 58.8 s = 59 tok/s average incl. the 28K benchmark, `requests_processing`, `requests_deferred`, `n_tokens_max` 28365); monitor sees model server, metrics readable, powermetrics sampler fresh. Workspace test with a 6 s system_profiler stub: port answers within 1.5 s. M1 re-check pending.
- `gemma/monitor/` (new): read-only stats page for the LAN, built from the M1 monitor draft. `gemma-monitor.py` (standard library only, run by Homebrew Python 3.11) as LaunchDaemon `com.gemma.monitor` (houdini) on `0.0.0.0:9090` (`MON_PORT` in `gemma.env`): memory, wired, compressed, swap, pressure, CPU, GPU, CPU/GPU/ANE power, thermals, tok/s and prompt speed from llama-server `/metrics` counter deltas, busy/queued requests, context in use, Open WebUI and model-server health, 36-hour graph of 1-minute averages kept across restarts. `pm-sampler.sh` runs `powermetrics` as root LaunchDaemon `com.gemma.powermetrics` from a root-owned copy in `/usr/local/libexec` and leaves one sample every ~15 s in `/usr/local/var/gemma-monitor/powermetrics.txt`, so the web process never runs as root or uses sudo. Installer step 7/9 installs both; `40-verify.sh` gains a Web monitor section (daemons loaded, listening on the LAN, model server seen, metrics names recognised, sampler fresh); README, handoff, field guide (diagram, file tree, commands) and memory text updated. Changes from the draft: model server port 1234 (draft polled 8080, which is Open WebUI), llama-server's real counter names (`tokens_predicted_total` / `tokens_predicted_seconds_total`; the draft's `tokens_per_second` / `active_slots` don't exist), no `sudo` in a boot daemon, full 36 h history (draft returned the last 500 five-second samples, ~40 min), no hard-coded 32 GB / GPU cores / host, no Flask or psutil. Why: the new owner wants to see the server's state from any computer on the LAN. Result: tested in the workspace against stub macOS tools and a stub llama-server: /api/stats reports 68.0 tok/s decode, 390 tok/s prefill, 23% context, powermetrics parsed (87% GPU, 33.8 W), page renders at 390 px and 1200 px with no horizontal scroll; not yet run on the M1.
- `gemma/bin/gemma-env.sh` stored executable (100755) like the other `gemma/bin` scripts. Why: `install-gemma-stack.sh` runs `chmod +x gemma/bin/*.sh`, so every installer run left a mode change that blocked the next `git pull` on the M1 ("local changes would be overwritten"). Result: `git ls-files -s gemma/bin` shows 100755 for all five scripts.
- `gemma/docs/field-guide.html`: new "Optional tools" section: per-chat web search toggle (DuckDuckGo without a key, Brave with an API key; on only in the chat where it's turned on, until turned off; needed for anything newer than the model's training data) and local folders / GitHub as Open WebUI tools (one dedicated folder, read-only fine-grained token, per-user/per-model access). The two "Your call" first-day items now point to it. Why: owner wants the optional tools spelled out for the new owner. Result: no horizontal scroll at 390 px and 1200 px; documentation only.
- Generic builds: context 32768 on every supported size (installer `default_ctx`, `gemma-env.sh` default, `gemma.env.example`, README, memory text, runbook, handoff, field guide). Why: on 32 GB 16K was conservative; web search and tools add thousands of tokens, and the cache is shared by the two request slots. Result on the M1 Max 32 GB with `CTX=32768` (`llm-bench.py --long-ctx 28000 --mem`, label llamacpp-32k): decode 67.4 tok/s, TTFT 306 ms, prefill 386 tok/s @ 7.8K (20.2 s), long 28,110 tok: prefill 180 tok/s (TTFT 156 s), decode 47.7; peak wired 18.2 GB (was ~17 GB at 16K), compressor peak 5.6 GB, pressure normal, swap +0.0 GB; `40-verify.sh` all checks passed. GPU wired limit left at the default (~21 GB): not needed.
- M5 Max Studio: service toggles re-applied from `gemma/hardening/` (installed in `/usr/local/bin`, reassert LaunchDaemon added; the M5 had none) after finding its old state file still listed `com.apple.watchdogd` and its system-domain disables gone. watchdogd line removed from the state file, old copies in `~/Downloads` moved aside. Why: Golden Gate's boot reset had silently undone the system entries, and the old script would re-disable watchdogd. Result: `on` from the desktop session (ewagner, uid 503) disabled 63, verified; after a reboot with automatic login the reassert ran by itself and `status` shows 63 of 63 still disabled, no drift, watchdogd and rapportd protected, RemoveMacAI installed. M1 automatic login confirmed off (`autoLoginUser` not set).

## 2026-10-31
- `gemma/docs/handoff-chat.md` (new) and `gemma/docs/field-guide.html` (final guide, copy of the published page): handoff for the new owner covering layout, daily commands, Open WebUI settings, power and security, hardening, update order, backups, open decisions, and keeping notes without Git (`~/ZuulRulez` stays put, own material in `~/admin`, tar snapshots). Guide gains hardening and notes sections, llama.cpp as the engine, the reassert daemon and backups in the file tree. Thinking left at the template default (owner's decision). Why: the M1 goes to a new owner who doesn't use Git; the handoff becomes houdini's first chat on the M1. Result: handoff ~1,500 words (fits the 16K context with room); guide has no horizontal scroll at 390 px and 1200 px.
- `install-gemma-stack.sh`: Open WebUI daemon gets `BYPASS_MODEL_ACCESS_CONTROL=true`; README build table notes it. Why: on the M1 an approved test user saw no models (connection models are admin-only by default) and the per-model visibility control wasn't findable in Open WebUI 0.12.5. Result: pending M1 re-test after re-running the installer.
- `gemma/hardening/README.md`: headless note corrected: the console session seen on the M1 a minute after the reboot was a login over Screen Sharing, not automatic login (`autoLoginUser` not set; generic builds leave it off). Why: the previous entry blamed automatic login. Result: documentation only.
- `gemma/hardening/README.md`: Troubleshooting section (bootstrap error 5 means already loaded, so bootout first; EX_CONFIG 78 from an older plist that ran the script directly; no `reassert.log` means it never ran; the post-reboot check). Why: on the M1 an older plist from `~/Downloads` was loaded, never ran (exit 78), and blocked the repo plist with error 5, so the system-domain disables were lost at the first reboot. Result on the M1 (houdini, uid 501) after bootout/bootstrap of the repo plist and a reboot: reassert ran by itself about a minute after boot, `status` shows 63 of 63 entries still disabled, no drift, watchdogd only under Protected, `40-verify.sh` all checks passed. Before/after snapshots not comparable (before taken with the model unloaded and no desktop session), so no memory figure recorded.
- `gemma/hardening/`: `macos-service-toggle.sh` and `macos-service-toggle-reassert.sh` now versioned (copies from the MBP), plus a reassert LaunchDaemon plist and README (install, dry run, undo, headless behaviour, mobileassetd and updates). Fixed in the toggle script: `com.apple.watchdogd` removed from the service list (it is the system watchdog, not Apple Watch) and added with `com.apple.rapportd` to `PROTECTED_SERVICES`; the copy taken from the MBP still had watchdogd in the list. No UID change needed: both scripts already resolve the user from `SUDO_USER` / the console (houdini is uid 501 on the M1, ewagner 503 on the M5). Runbook phase H points at the repo copy. Why: the M1 needs the toggles and the only copies were outside the repo, one with the watchdogd bug. Result: `bash -n` clean, plist parses; not yet run on the M1.

## 2026-10-28
- `gemma/README.md` "Left for the new owner": second item, tools (Python tools in Workspace → Tools, or OpenAPI/MCP tool servers) for local folders and GitHub or other code hosts, with what to decide first: folder scope, token scope and storage, per-user/per-model access, prompt cost, checking tool calls work with Gemma on llama.cpp. Why: the owner wants the new owner to add folder and code-repo access himself. Result: documentation only.
- `gemma/README.md`: "Left for the new owner" section; first item: web search is off on generic builds (no search engine configured, so chats have no internet toggle), with how to enable it and its cost on a 32 GB M1 (~13 s extra wait per 5,000 tokens of results at ~390 tok/s prefill). Why: on the M1 the chat options had no internet-access toggle; the owner wants the new owner to choose and configure it. Result: documentation only.
- `40-verify.sh`: llama.cpp version shown in full. Why: on 0.8.0 the check printed "version: 0" (pattern stopped at the first dot). Result: pattern matches "version: 0.8.0" in a local test.
- Generic builds keep FileVault off (owner's decision); runbook step C5, the reboot test, troubleshooting, `gemma/README.md` ("After a power failure", with how to enable it later) and the Open WebUI memory text updated. Why: the Mac must come back unattended after power cuts, and Setup Assistant on the M1 had already left it off. Result: M1 reboot test: `uptime` 1 min, both daemons up and `40-verify.sh` all checks passed with nobody logged in.
- M1 Max Studio (32 GB, 24-core GPU) rebuilt as the first generic Gemma host: Tahoe 26.7.1 upgraded to macOS 27.2 (26B123) with `10-upgrade-os.sh`, Erase All Content and Settings, Setup Assistant at the machine (houdini, FileVault on), then `30-bootstrap.sh` and `install-gemma-stack.sh` over SSH; host name M1-Studio. Engine comparison with `llm-bench.py` (Gemma 4 26B-A4B QAT, 16K context): llama.cpp (Homebrew 0.7.0, Q4_0 GGUF) decode 68.5 tok/s, 61.5 @ 7.8K, prefill 387 tok/s @ 7.8K (TTFT 20.2 s), TTFT 0.32 s short; MLX (mlx-vlm 0.7.10, 4-bit QAT) decode 59.0, 50.0 @ 7.8K, prefill 512 tok/s (TTFT 15.2 s), TTFT 0.31 s. Kept llama.cpp: decode +16-23% matters most for chat, and llama.cpp's prompt cache limits prefill to each new message; MLX removed. Rerun after Homebrew moved llama.cpp to 0.8.0: decode 68.8, prefill 388, TTFT 0.31 s (within 1% of 0.7.0). `40-verify.sh`: all checks passed. On llama.cpp Gemma thinks by default (all 512 test tokens were reasoning); mlx-vlm defaults thinking off. Why: record the first build and pick the default engine for generic builds on measurements. Open: thinking default, reboot test, phase H.
- Optional `HF_TOKEN` in `~/.config/gemma.env` (commented in `gemma.env.example`): the installer exports it for model downloads (llama-server `-hf` and `hf download` both read it) and sets the file to mode 600; without it the installer says downloads are rate-limited. The model server still runs offline and never sees it. Why: the MLX download on the M1 warned "You are sending unauthenticated requests to the HF Hub", and the GGUF download crawled near the end. Result: `bash -n` clean; not yet run with a token.
- `install-gemma-stack.sh`: the downloaded-model check follows symlinks (`find -L`, `ls -lhL`). Why: llama.cpp now stores `-hf` downloads in Hugging Face cache layout (`models--org--repo/snapshots/<rev>/*.gguf` are symlinks into `blobs/`), so the old check saw tiny symlinks and stopped with "no *Q4_0*.gguf ... after download" although the model had downloaded and loaded. Result: on the M1 (llama.cpp 0.7.0) the cache held 15.3 GB and llama-server loaded the model and the BF16 vision projector from it; symlink test passes with `-L`, fails without.
- Generic Gemma builds now include hardening, as on the M5 and MBP: the RemoveMacAI profile and the macOS service toggles, applied after the build verifies (runbook phase H). New `gemma/rebuild/50-harden.sh` (before/after memory snapshots and compare, RemoveMacAI install-and-wait, status with watchdogd and rapportd checks); `10-upgrade-os.sh` offers to remove RemoveMacAI before an update and leaves a reminder that `40-verify.sh` reports as a failure until the profile is back; scope lines in `gemma/README.md`, the Open WebUI memory text and `docs/m5-max-post-os-update-verification.md` updated. Why: on the M1 rebuild, turning Siri and Apple Intelligence off by other means did not stick. Result: `bash -n` and shellcheck clean; not yet run on a Mac. Also: M1 (SmaxB) upgrade to macOS 27.2 started via `10-upgrade-os.sh` (download 22 min, restart 10:16).
- `05-inventory.sh`: skip PlistBuddy when an app has no `Contents/Info.plist`. Why: on the M1 an app without one got PlistBuddy's "File Doesn't Exist, Will Create" message as its version. Result: first real run, M1 (SmaxB, Tahoe 26.7.1) vs M5 (27.2): 60 vs 36 apps (37 only on the M1), 214,727 vs 171,892 home files only on each side; the compare script handled both snapshots.
- `gemma/rebuild/05-inventory.sh` and `06-inventory-diff.py`: read-only pre-wipe snapshot (system, the UID 503 account's details, apps with bundle id/version/App Store/size, Homebrew formulae and casks, launchd items, profiles, home-folder sizes, every home file as size/mtime/path with caches and rebuildable folders skipped, count of privacy-protected paths it couldn't read) and a stdlib-only comparison that writes report.md plus only-in-A, only-in-B and changed lists; runbook step A0; `.gitignore` gains `inventory-*/`. Why: see what the M1 holds compared with the M5 before Erase All Content and Settings, so nothing worth keeping is lost. Result: diff script tested on two synthetic snapshots (apps only on each side and version change, brew and launchd differences, file only-on-each-side lists with a `|` in a path, missing sections handled); inventory script passes `bash -n` and shellcheck, not yet run on a Mac.
- Generic Gemma builds drop LM Studio for a command-line model server. New LaunchDaemon `com.gemma.llm` runs `gemma/bin/gemma-serve.sh` as the build account at boot on 127.0.0.1:1234; `ENGINE` in `~/.config/gemma.env` picks `llamacpp` (default: Homebrew `llama-server -hf lmstudio-community/gemma-4-26B-A4B-it-QAT-GGUF:Q4_0 --offline`, vision projector included, `--alias gemma-4-26b-a4b-it-qat`, `-c CTX -np 2 --kv-unified`, cache `~/models/llama.cpp`) or `mlx` (`mlx_vlm.server` in `~/mlx-venv`, `mlx-community/gemma-4-26B-A4B-it-qat-4bit`, `--max-kv-size CTX --max-num-seqs 2`, `HF_HUB_OFFLINE=1`; model id = repo name). Both bind localhost only (mlx-vlm defaults to 0.0.0.0:8080, llama-server to 127.0.0.1). Shared `gemma-env.sh` (env file, command-line overrides, model id per engine); `gemma-up.sh`/`gemma-down.sh` manage both daemons (`RESTART=1` after env changes; MLX gets a 1-token warm-up); installer is SSH-only, re-runs reload a daemon only when its plist changed, installs Open WebUI only if missing (upgrades stay with `owui-upgrade.sh`), retires the old `com.$USER.gemma-up` login item, and `ENGINE=mlx` adds and switches engines; `40-verify.sh` checks the daemon, localhost binding, served id and one real chat completion; runbook, README (Linux-to-macOS command map, engine table) and Open WebUI memories updated. Why: the build's new owner knows Linux/Unix CLIs, not macOS; LM Studio's first-run screens needed Screen Sharing and its login item kept Gemma down after a reboot until someone logged in on the desktop. Result: stub test on Linux (fake brew, launchctl, sudo, llama-server, venvs): fresh llama.cpp install, re-run, switch to MLX (env updated, daemon restarted, MLX id served), `gemma-serve.sh` command lines for both engines, `RESTART=1`, stop, invalid engine rejected; plists parse; shellcheck clean. MLX vs llama.cpp speed on the M1 not measured yet.
- `gemma/`: generic Gemma 4 build folder for other M-series Studios (houdini account, friends-and-family hosting), replacing `m1/`. Scripts moved from `m1/` and generalized: `install-gemma-stack.sh` runs from the repo clone (no more `~/Downloads`), links `~/bin` into `gemma/bin` plus `owui-upgrade.sh` and `llm-bench.py` from `m5/bin`, reads `~/.config/gemma.env` (template `gemma/config/gemma.env.example`; context 16384 on 32 GB, 32768 on 48 GB and up), refuses under 32 GB, waits for LM Studio's first run instead of a Return keypress, downloads the Q4_0 quant by `@` qualifier; `gemma-up.sh` reads the same env file. New `gemma/rebuild/`: `00-preflight.sh` (read-only: memory, volume owners, RemoveMacAI, Find My, FileVault, SSH, Screen Sharing, Ethernet, Golden Gate update), `10-upgrade-os.sh` (softwareupdate as volume owner), `30-bootstrap.sh` (headless Command Line Tools and Homebrew, clone on MacLLM, Pdl_Pwr identity, pmset, zsh paste fix), `40-verify.sh` (read-only build check). Runbook `gemma/docs/rebuild-runbook.md` (upgrade to Golden Gate, then Erase All Content and Settings, so the only visit to the machine is Setup Assistant) and Open WebUI memory text `gemma/docs/owui-memories.md`. Why: rebuild the M1 Max Studio on macOS Golden Gate from the MBP and make the build repeatable on other Studios. Result: stub test on Linux (fake brew, launchctl, lms, sudo): installer runs all 9 steps, both plists parse, links and env file created, re-run reports everything ok; Golden Gate label pattern matches both upgrade and point-update labels; `bash -n` and shellcheck clean. Not yet run on the Mac.

## 2026-10-25
- Local HTTPS via Caddy 2.11.7 (`brew services`): `tls internal` CA, Open WebUI on :8443 and the System Monitor on :9443 (reverse proxy to 127.0.0.1:8080 / :9090), HTTP-to-HTTPS redirects off so nothing listens on port 80, HTTP ports unchanged. Template `m5/config/Caddyfile.example` (host name and LAN IP as placeholders), how-to `m5/docs/m5-max-https.md`, README rows. Studio Wi-Fi turned off. Why: Chrome with Google Advanced Protection warned on every visit to the HTTP pages. Result: CA trusted on the Studio (`security verify-cert` ok; trust had to be set in a Screen Sharing session, SSH and `caddy trust` were denied) and the MacBook Pro; from the MacBook Pro `curl` verified the certificate and got HTTP/2 200, the IP links load with a padlock. The MacBook Pro is on the Wi-Fi subnet, where Bonjour can't resolve the Studio's name; with the Studio's Wi-Fi on, the name pointed at its Wi-Fi address (not in the certificate), so Wi-Fi is off and Wi-Fi clients get a hosts entry for the Ethernet address (MacBook Pro done, ping resolves). Still to do: CA and hosts entry on the MacBook Air and Windows PC, DHCP reservation for the Studio.
- Correction to the `owui-prompt-lines.py` entry: the Persistent User Context is not in the personas. On the Mac the script found the three lines in 0 of 15 models; the only copy is the personal system prompt (user settings `ui.system`, Settings → General), which already held the new LLM stack, UI and Scripts lines. The old "- Scripts: ~/scripts/ and ~/bin/" quote came from a chat or tab opened before that edit: after a page reload a new Flash-General chat described the new line (`~/bin/` stack scripts, `~/scripts/` other). Script docstring and README row reworded; the script stays for persona-level lines. Why: the earlier entry stated a cause that turned out wrong. Result: documentation only.
- `owui-prompt-lines.py` (+ `m5/config/owui-prompt-lines.example.json`): replaces or deletes single lines in every persona's system prompt by prefix, from a rules file in `~/.config/` (kept out of the repo because the UI line holds a LAN address); report by default, `--apply` writes, `--only` filters by model ID, backup of all models first; later duplicates of a rule's line are removed. Why: the Persistent User Context block is copied into each persona's system prompt, so after the Open WebUI edit Flash-General still quoted the old "- Scripts: ~/scripts/ and ~/bin/ (flash-up.sh, flash-down.sh, flash-up.sh, flash-down.sh)" line and told users to run `~/scripts/flash-up.sh`. Result: mock Open WebUI test: only matching lines change, other params and meta kept, `user_id`/timestamps stripped from the update, second run reports nothing to change, duplicate line removed, bad token / missing or invalid rules file give clear errors; not yet run on the Mac.
- System profile: live tok/s formula corrected to Δ`generation_tokens_live` / Δt. Why: at idle `generation_tokens_live` equalled `generation_tokens_total` (519 / 519), so it is a per-token-updated cumulative count, not the in-flight request's tokens; adding the two double-counted. Result: documentation only; the System Monitor chat was given the same correction.
- `M5_MAX_SYSTEM_PROFILE.md` rewritten for Flash on mlx-serve (model files, server flags, effort, measured, memory, `/metrics.json` fields, still open) with replacement text for the three Flash-Next Open WebUI memories; switch plan marked switched with what remains. Switch plan step 8. Why: the profile and memories still described the GGUF on LM Studio, and local models answered from them (Flash warned that port 11234 was wrong). Result: documentation only; the memories change when pasted into Open WebUI.
- README brought up to date for Flash on mlx-serve (switch plan step 8): stack table (mlx-serve server row, rollback row), measured table now mlx-serve with the GGUF numbers kept as "GGUF era", effort control (request kwargs; template edit moved under "GGUF rollback only"), persona cap worst cases at ~90 tok/s, Auto Router v1.4.1 section, daily operations (Flash health, restart, logs, metrics, rollback), repo layout (both LaunchAgents, `m5/tests/`), gotchas (thinking default off, 0.0.0.0 default bind, `brew pin`, wired memory). Why: the README still described Flash on LM Studio. Result: documentation only.
- `llm-bench.py` / `llm-probe.py`: without `--url`, use the first local server whose `/models` lists `--model` (mlx-serve 127.0.0.1:11234, then LM Studio localhost:1234; `LLM_SERVERS` overrides the list); `llm-bench --load-model` finds its server the same way unless `--load-url` is given. Why: both defaulted to LM Studio, which no longer serves `flash-next`, so the README's `--model flash-next` commands failed. Result: mock test with two servers: `flash-next` resolved to the mlx-serve port and Gemma to LM Studio's, a Flash benchmark with Gemma load sent each model's requests only to its own server, explicit `--url` still wins, probe resolves the same way, an unlisted model falls back to LM Studio.
- Reboot check with the warm-up, and wiring behaviour corrected. Why: confirm the warm-up on a real boot. Result: login ran `flash-up.sh` (mlx), `Warming Flash weights ✓ (4 s)`, then 88 GB wired / 370 MB compressor (previous boot without warm-up: 20 GB wired, 41 GB compressor, first chat 4.3 s). About a minute later wired was back to 18 GB with the compressor still low: mlx-serve releases wiring when idle, so the earlier "~92-95 GB wired between requests" came from back-to-back benchmarks. Idle wired is ~18 GB; ~88-102 GB only while Flash is generating or just after. A long idle under memory pressure could compress the weights again (one ~3-4 s first request). `--metrics` fields recorded for the System Monitor: histograms `output_tokens`/`decode_time_seconds` (decode tok/s), `prompt_tokens`/`prefill_time_seconds`, `time_to_first_token_seconds`, `e2e_request_latency_seconds`; counters `generation_tokens_total`, `prefill_tokens_total`, prefix-cache hits/queries; gauges `generation_tokens_live`, `requests_running`, `gpu_utilization_pct`, `memory_mb`, `ngram_warm_bytes`. RAID guard retry missed the TB5 volume again (20 s).
- mlx-serve LaunchAgent gains `--metrics` (Prometheus `GET /metrics`, JSON `GET /metrics.json` on 127.0.0.1:11234; mlx-serve documents it as zero cost when off). Why: the System Monitor (`M-ProcessorSystemMonitor` branch) needs Flash tok/s, which LM Studio no longer has. Result: plist parses; field names to be recorded once `./install.sh --apply --launchd` restarts the agent on the Mac.
- `flash-up.sh` (mlx) sends a 1-token warm-up request once mlx-serve lists `flash-next`; a failure is reported but not fatal. Switch plan step 7: reboot check. Why: after a reboot macOS had compressed the idle Flash weights (PhysMem 18 GB wired, 41 GB compressor) and the first request took 4.3 s vs 0.96 s for the next; that request brought wired to 88 GB and the compressor to 0.36 GB. Result: reboot brought up Gemma in LM Studio and `flash-next` in mlx-serve with no manual step, `flash-up.log` ended `ok`; memory pressure 53% free, swap 4 MB. Warm-up untested until the next reboot (stub test passes). The raid guard retry still missed the TB5 volume ("unavailable after 20s", rc=1); Flash and Gemma do not use it.
- Test 1 prompt saved as `m5/tests/test1-pi-wifi.md` (prompt, API snippet, results table). Switch plan step 7: Test 1, `/flash` image, rollback. Why: the ~35 s baseline had no recorded prompt, and the first bare-API run on mlx-serve took ~60 s. Result: same bare prompt, medium, temperature 1.0: mlx-serve 65.5 s / 5,966 tokens and 59.1 s / 5,330 (90-91 tok/s); LM Studio GGUF 80.1 s / 3,755 and 129.0 s / 6,074 (47 tok/s). Answer length is the same on both backends and varies run to run; the ~35 s Open WebUI baseline is shorter because of the persona and memory context, so it is not comparable to a bare prompt. In Open WebUI via Auto (v1.4.1) the same prompt thought 29 s. `/flash describe this image` with a screenshot went to Flash-Next (medium) and described it correctly. `FLASH_BACKEND=gguf ~/bin/flash-up.sh` restored the GGUF backend and stopped mlx-serve, then `flash-up.sh` (mlx) switched back. Still open: reboot, three days, 10-prompt quality check.

## 2026-10-24
- Auto Router v1.4.1: leading `<attached_files>...</attached_files>` blocks are set aside before the prefix, length and keyword checks and kept in the forwarded message. Why: with an image attached, Open WebUI puts that block in front of the typed text (seen in `lms log stream`), so `/flash describe this image` routed to Gemma as "image attached". Result: offline test with the block as logged: `/flash` and `/deep` with an image go to Flash (medium / xhigh), no prefix goes to Gemma, `/gemma` and `/route` work, prefix removed and block kept; the 11 v1.4.0 cases unchanged. Prefix cache (`llm-probe.py --suite cache`, 11,989 tokens) on mlx-serve: TTFT 5.75 s cold, 0.11 s warm (GGUF: 12.9 s, 0.05 s).
- Switch plan step 7, benchmark gates on the mlx-serve LaunchAgent (`--mtp --no-pld --max-concurrent 2`). Why: confirm the service matches the Oct 24 test and fits beside Gemma. Result: `mlx-prod` decode 93.5 tok/s, prefill 2,506 tok/s, 88.3 tok/s @ 28K, TTFT 268 ms, peak wired 98.4 GB; `mlx-prod-load` (Gemma image requests on LM Studio via `--load-url`) Flash 56.8 tok/s, prefill 2,129, 44.9 @ 28K (TTFT ~15.6 s), Gemma 49.1 tok/s (GGUF era: Flash 28.7 / 26.8 @ 28K, Gemma 62.1), peak wired 101.7 GB; `mlx-prod-streams` 2 streams 51.5 tok/s each, 100.6 total, peak wired 95.0 GB. No swap growth and pressure normal in all three; all gates passed. mlx-serve keeps ~92-95 GB wired between requests (the GGUF returned to ~18 GB); 0.8 GB swap was already in use before the runs and did not grow. Still open: image via /flash, Test 1 end to end, prefix cache, reboot, three days, 10-prompt quality check.
- `llm-bench.py --load-url`: sends the `--load-model` background load to another server (default `--url`). Switch plan step 6. Why: with Flash on mlx-serve and Gemma on LM Studio, the combined-load test could not keep Gemma busy while measuring Flash. Result: mock test with two servers: every Flash request reached the Flash port and every Gemma request the Gemma port; `--load-url` without `--load-model` is rejected. README combined-load command updated.
- Switch plan steps 4-5 deployed: Auto Router v1.4.0 pasted into Open WebUI; second connection `http://127.0.0.1:11234/v1` (mlx-serve) added, `flash-next` listed once; `chat_template_kwargs` `{"enable_thinking": true, "reasoning_effort": "medium"}` set on Flash-General (`muse-general`, stored as `params.custom_params`) and copied to the 7 other Flash personas with `owui-sync-flash.sh` (`REF=muse-general PARAM_KEYS=custom_params`; backup `~/owui-models-backup-20261024-233435.json`); Flash-IT-Deep set to `xhigh` and its `[effort:xhigh]` line removed. Also on the Mac: `install.sh --apply --launchd` loaded `com.$USER.mlx-serve`, `flash-up.sh` (mlx) served Gemma from LM Studio and `flash-next` from mlx-serve, listener on 127.0.0.1:11234 only, `brew pin mlx-serve`. Why: personas and Auto must reach Flash on mlx-serve with thinking on. Result: `/route /deep` shows Flash-Next (xhigh), cap 24,576; `/flash`, Flash-General and Flash-Chef each answered the price question $75.00 with a thinking block (~1 s thinking, 5-6 s total). `owui-sync-flash.sh` signs in with a session token (`OWUI_EMAIL` + password via `/api/v1/auths/signin`); API keys are not enabled in this Open WebUI.
- Auto Router v1.4.0: Flash requests go to `STRONG_URL` (default mlx-serve `http://127.0.0.1:11234/v1`; empty = LM Studio) and, in `EFFORT_MODE` kwargs (default), carry `chat_template_kwargs` `{enable_thinking: STRONG_THINKING, reasoning_effort: STRONG_EFFORT medium / DEEP_EFFORT xhigh}` instead of the `[effort:xhigh]` marker; `marker` mode keeps v1.3.4 behaviour for the GGUF rollback. Gemma and the classifier stay on `LMSTUDIO_URL`. Status line and `/route` show the effort; connection failures return a message naming the server to check instead of an exception. Valve template and router policy doc updated. Switch plan step 5. Why: Flash moved to mlx-serve, which turns thinking off unless the request turns it on. Result: offline test against two mock servers (11 cases: quick to Gemma, /flash medium, /deep and deep phrase xhigh with no marker, /route dry run, marker-mode rollback to LM Studio with the marker, non-streaming, thinking off, invalid effort falls back to medium, Flash server down streaming and non-streaming) all as expected; not yet deployed in Open WebUI.
- `flash-up.sh` / `flash-down.sh`: `FLASH_BACKEND` (`mlx` default, `gguf` for rollback; read from `~/.config/macllm.env`, a command-line value wins). `mlx`: LM Studio loads Gemma only; the mlx-serve agent is bootstrapped or kickstarted and must list `flash-next` within `MLX_WAIT` (180 s); the check fails if LM Studio also serves `flash-next`. `gguf`: the mlx-serve agent is booted out before the GGUF loads. `flash-down.sh` boots out the agent too (`STOP_MLX=0` to keep it). `env.example` gains `FLASH_BACKEND=mlx`. Switch plan step 3. Why: the two Flash copies must never be resident together, and rollback should be one setting. Result: stub test (fake lms/launchctl/curl) passes mlx with the agent absent, gguf from the env file with the agent running, command line over file, double-serve detection, mlx-serve never ready (exit 1 after `MLX_WAIT`), and flash-down; not yet run on the Mac.
- mlx-serve LaunchAgent: `m5/launchd/mlx-serve.plist.template` (`com.$USER.mlx-serve`: `--model ~/.mlx-serve/models/flash-next --host 127.0.0.1 --port 11234 --ctx-size 131072 --mtp --no-pld --max-concurrent 2`, KeepAlive, log `~/Library/Logs/mlx-serve.log`); `install.sh --launchd` now renders every template in `m5/launchd/`. Switch plan steps 1-2. Why: Flash-Next on mlx-serve needs to start at login and restart if it exits. Result: `~/.mlx-serve/models/flash-next` links to the HF snapshot and mlx-serve lists it as `flash-next` (same id as the GGUF, so Flash-* personas keep working); install dry run renders both agents (zsh); plist parses. Not yet installed on the Mac.
- `m5/docs/M5_MAX_MLX_SWITCH_PLAN.md`: plan to move Flash-Next from LM Studio GGUF to mlx-serve (same `flash-next` id via a symlinked model folder, own LaunchAgent on 127.0.0.1:11234, `FLASH_BACKEND` switch in `flash-up.sh`, second Open WebUI connection, thinking turned on per request, Auto Router v1.4.0 with `STRONG_URL` and kwargs effort, `llm-bench.py --load-url`, verification gates and rollback). Why: the MLX test measured 1.9x decode and 2.7x prefill. Result: plan only, no behaviour change.
- MLX runtime test for Flash-Next: mlx-serve 26.10.3 (Homebrew tap `ddalcu/mlx-serve`) with the `ddalcu/Qwen3.8-Flash-Next-MLX-Serve-mixed-4-8bit` pack (94.7 GB download; 30 GB `ngram_table.bin` mmapped, MTP head inside the shards), run on 127.0.0.1:11234 at 131072 context with `--no-pld`, Gemma loaded in LM Studio and Flash GGUF unloaded. Why: another M5 Max 128 GB owner reported 90 tok/s with MLX and MTP against our 48. Result (`llm-bench.py --long-ctx 28000 --mem`): GGUF 48.4 tok/s decode / 934 prefill / 45.3 @ 28K / 31.0 s TTFT @ 28K / 75.8 GB peak wired; mlx-serve `--no-mtp` 67.2 / 2,522 / 64.2 / 11.2 s / 95.5 GB; mlx-serve `--mtp` 92.0 / 2,522 / 89.6 / 11.3 s / 100.2 GB; no swap, pressure normal. mlx-serve defaults to `enable_thinking: false`, and thinking-off answered a price question wrong ($83.33); `enable_thinking: true` got $75.00 in 2.2 s (127 tokens), `reasoning_effort: medium` 2.7 s (172 tokens). `iogpu.wired_limit_mb` stayed 0. Not adopted yet: Open WebUI connection, router model id and default `enable_thinking` still to do.
- Flash attention recorded, and Flash-Next found to have vision. `ps` on the llama-server processes shows Flash-Next started with `--flash-attn on` and `--mmproj mmproj-Qwen3.8-Flash-Next-F16.gguf` (862 MB), Gemma with `--flash-attn auto`. LM Studio exposes no flash-attention switch (CLI, Model Defaults, load settings), so the on/off comparison is closed. Why: the last open measurement, and the router assumed Flash was text-only. Result: Flash-Next described a desktop screenshot correctly; Auto Router v1.3.4 turns `STRONG_HAS_VISION` on by default, so `/flash` and `/deep` accept images and an image chat too big for Gemma goes to Flash instead of being trimmed. Images still default to Gemma.
- `llm-bench.py` v2: `--label` and a saved history (`~/llm-bench-history.jsonl`, `--history` lists it); each run is compared with the last one of the same model, label and machine, and drops over `--regress-pct` (default 7%) are flagged; `--vs LABEL` compares with another label for A/B tests. New `--sweep N,N` (prefill and decode at several depths), `--streams N` (simultaneous requests), and reasoning vs answer tokens on the gen test. Default run unchanged apart from the summary line now starting `llm-bench v2`. Why: compare runs across runtime, setting and model changes without copying numbers by hand; the sweep is what the flash-attention test needs. Result: tested against a mock server (sweep, streams, comparison, history, error path); not yet run on the Mac.

## 2026-10-23
- Auto Router v1.3.3 deployed in Open WebUI and verified. Why: confirm the context guard before relying on it. Result: with `FAST_CTX` set to 2000, `/route thanks, what about VLANs?` went to Flash (~1,659 estimated tokens over the 1,024 floor left after the 4,096 reserve); `FAST_CTX` restored to 32768. Open WebUI Flash-Next memory updated: Flash 128K, Gemma 32K, v1.3.3 guard.
- Auto Router v1.3.3: context guard. A Gemma route estimated over 28,672 tokens (`FAST_CTX` 32768 − `FAST_CTX_RESERVE` 4096; chars ÷ 3 + 1,100 per image) goes to Flash; image or `/gemma` requests drop the oldest messages to fit instead. Why: with Flash at 128K, a short follow-up in a long chat could score low and overflow Gemma's 32K. Result: offline test, 18-message ~213K-token chat routes to Flash; image and `/gemma` cases trimmed to ~27.8K; short chats unchanged.
- Flash context 32K -> 128K (`FLASH_CTX` default 131072; native max 262,144 for both models). Gemma stays at 32K: with both at 128K, LM Studio's load guardrail refused Flash (estimate 96.1 GB, counting all mmap'd weights as resident). Why: room for long documents and logs. Result: short decode 48.8 tok/s and prefill 942 tok/s unchanged; at a 100,926-token prompt decode 41.0 tok/s (-16%), prefill 867 tok/s, TTFT 116 s; peak wired 74.9 GB, Flash working memory 6.9 GB, no swap, pressure normal, page-ins 0.3 GB.
- Open WebUI memory: M5-only scope rule, Flash-Next model/engine facts and ZuulRulez repo workflow added as 3 memories (source text in m5/docs/M5_MAX_SYSTEM_PROFILE.md). Why: local chats lacked the current system details. Result: a new chat answers "which runtime does flash-next use?" with 2.63.0; memory text not in the repo.
- M5 Auto Router policy and `auto_router.m5.env.example` brought back in line with v1.3.2. Why: both still carried v1.2 values after the Oct 22 restore (`STRONG_REASONING_EFFORT`, which v1.3.2 has no valve for, and caps 16384 Flash / 2048 Gemma), and listed no `/deep` route. Result: docs and template only; caps now 8192 Flash, 24576 Flash xhigh, none for Gemma, matching the deployed router.
- `m5/docs/M5_MAX_SYSTEM_PROFILE.md`: Flash-Next model, engine, load settings, effort, measured speed and memory in one place, marked M5 Max only (not the generic Gemma builds). Why: the system spec lived only in chats and had gone stale (speculative decoding still listed as open, runtime 2.61.0, no probe results). Result: docs only; values taken from the Oct 15-23 CHANGELOG entries.
- `flash-up.sh` survives a failing raid guard and a non-interactive start; the guard now always returns 0 (result in `RAID_GUARD_RC`). Why: after a reboot Gemma loaded (LM Studio session restore) but Flash did not; the LaunchAgent exited 1 right after the guard reported the TB5 volume unavailable, and the script's `sudo launchctl` calls cannot prompt without a terminal. Result: next cold boot loaded both models at parallel 4 with Open WebUI healthy; log lines now carry timestamps.
- `flash-up.sh` retries the raid guard after the models load. Why: the TB5 volume mounts between 20 s and about 90 s after boot, later than `RAID_TIMEOUT`, so `raid-archive` was not linked. Result: not yet confirmed at a reboot.
- LM Studio llama.cpp runtime 2.61.0 -> 2.63.0 (`lms runtime update`; 2.61.0 stays installed for rollback). Why: a test model (Flint, 40B) failed with "unknown model architecture". Result: it loads and generates. Flash decode 48.1 tok/s (was 48.3), TTFT 257 ms, prefill 934 tok/s @ 7.8K (was 942); Gemma decode 123.3 (was 125.4), prefill 3,512 (was 3,618). No meaningful change to the working pair.
- Rewriting a GGUF chat template needs LM Studio's metadata caches cleared, and the `gguf-template.py` banner stripped before the template is written back. Why: Flint's template used a `\x00` escape that LM Studio's template parser rejects; the first rewrite loaded the old template from cache and the second leaked the `=====` banner into every prompt. Result: gotchas added to the README.
- External RAID0 (TB5) added as extra model storage and scratch on the M5 Max Studio only, via `m5/scripts/raid-guard.sh` (sourced by `flash-up.sh`; `RAID_ENABLED=0` by default, so generic builds skip it). Why: capacity for extra models and recreatable scratch without crowding the 1 TB internal drive. Flash-Next, Gemma, LM Studio config and the Open WebUI DB stay internal because Flash memory-maps 88 GB and the stripe has no redundancy and has unmounted once. Result: external sequential read 4,897 MB/s at 214 us, fsync'd write 747 MB/s; an internal-drive comparison under the same test is not yet measured. Details in `m5/docs/m5-max-raid-tiering.md`.
- README: repo layout table lists `m5/scripts/`, `m5/config/` and `m5/docs/`. Why: the RAID commit added the three folders. Result: documentation only, no behavior change.

## 2026-10-19
- Auto Router v1.3.2: per-route `max_tokens` valves (Flash medium 8192, Flash xhigh 24576, Gemma none); a request's own `max_tokens` still wins; `/route` and the status line show the cap; a reply cut off by the cap ends with a note. Why: Auto builds its own LM Studio request, so `/deep` and score-7 xhigh routes ran uncapped, and effort does not bound length (hard prompt ran ~10 min at every level). Result: mock LM Studio test passed (each route sends the right cap, chat setting overrides, cut-off note in streaming and non-streaming); on the Mac, `/route` shows 24,576 for `/deep` and no cap for Gemma, and with `STRONG_MAX_TOKENS` set to 64 a `/flash` request stopped at 64 tokens with the cut-off note (valve then restored to 8192).
- README: hard-prompt effort test at a 28K cap, corrected effort takeaway, suggested `max_tokens` per persona (not yet applied in Open WebUI). Why: the 8K-cap run clipped every level, so it couldn't show whether effort matters on hard tasks. Result (`llm-probe.py --suite effort --max-tokens 28000`, 1 run each): low 27,992 reasoning tokens → cap, default 25,489 + 2,129 answer → finished, xhigh 27,986 → cap, ~10 min each; effort does not predict length, so `max_tokens` is the real limit; decode held 45.8–46.3 tok/s to 28K.

## 2026-10-18
- `llm-probe.py` added (effort, context-per-request and prefix-cache probes; complements `llm-bench.py`), results in README. Why: confirm parallel 4 isn't splitting the 32K context, that `[effort:…]` markers reach the template, and what each effort level costs. Result: a 17.8K-token prompt passes, so slots share the full 32K; prefix cache cuts TTFT 12.9 s → 0.05 s on 11.9K tokens; markers switch the injected instruction (prompt +33 low, +45 xhigh), but reasoning tokens are nearly flat across levels on easy and medium prompts (medium prompt: low 436, default 445, xhigh 492), and on a hard prompt every level, low included, ran past 8,192 tokens, so `max_tokens` is the real limit; decode steady at 47.8–48.4 tok/s.
- Personas: the single Musician persona on each model replaced by Clarinet-Sax Musician and Guitar Musician (acoustic, classical and electric 6-string), four personas in all (Flash and Gemma). Why: clarinet/sax and guitar need different advice, and one combined prompt diluted both. Result: 15 personas (Flash 8, Gemma 7); clarinet-sax prompts unchanged from the old Musician ones, guitar prompt new. Prompt text is not in the repo because it names personal gear.
- Dropdown re-sorted (Auto first, then A-Z) after the persona change. Why: the manual order list still held the removed ids and left the new personas at the end.
- CHANGELOG: removed two duplicated 2026-10-16 lines (speculative decoding entry appeared three times).

## 2026-10-16
- Speculative decoding for Flash dropped from the plan. Why: `llm-mem.py` shows no MTP or draft tensors in the Flash-Next GGUF, and its hybrid linear-attention plus MoE design makes a separate draft model unlikely to help. Next speed option, if any: an MLX build (mlx-serve), measured end to end.
- `llm-bench.py`: `--load-image` checked before any test starts. Why: a missing image crashed the run after the setup step instead of stopping with a clear message. Result: fails fast with a `screencapture` hint.
- `llm-bench.py`: optional `--long-ctx N` (decode speed deep in a long context), `--mem` (peak wired, compressor, pressure, swap growth, page-ins per test) and `--load-model` / `--load-image` (second model kept busy, optionally with vision requests). Why: check whether Flash's hybrid attention holds decode flat at depth, and whether combined Gemma vision + Flash load causes swap or mmap page-in stutter. Default run and share line unchanged. Result: at 28K context Flash decode 48.1 → 44.9 tok/s (−7%), Gemma 124.0 → 90.7 (−27%); no swap, pressure normal, page-ins ≤ 0.3 GB; wired follows the active model (72.3 GB Flash, 20.7 GB Gemma, 18.3 GB idle baseline). Combined load (Gemma vision requests back to back while Flash is measured): Flash decode 28.7 tok/s (−40%), 26.8 at 28K, prefill 746 tok/s (−20%); Gemma 62.1 tok/s (−50%); peak wired 75.8 GB, no swap, pressure normal.
- Open WebUI upgraded 0.12.2 to 0.12.3 (backup in ~/owui-backups).
- Repo created: MacLLM branch with all M5 scripts, router, templates folder, M1 scripts, docs.
- Scripts sanitized for the repo: login email moved to `~/.config/macllm.env`; LaunchAgent is now a template rendered with `$USER`.

## 2026-10-15
- Benchmarks: Flash 48.3 tok/s, 942 tok/s prefill, 253 ms TTFT; Gemma 125.4 tok/s, 3,618 tok/s prefill, 112 ms TTFT.
- Memory: ~89 GB for both models (Flash 66.5, Gemma 22.5). Wired limit left at default.

## 2026-10-14
- Auto Router v1.2 installed and verified: scoring router, `/deep`, `/route`, no `reasoning_effort` sent.
- Auto Router v1.3 / v1.3.1: automatic xhigh on depth phrases or score ≥ 7; DEEP_PHRASES optional.
- Built-in tools turned off on all Gemma personas (`owui-sync-flash.sh REF=gemma-it`).
- Stale "Reasoning budget" block removed from Flash-General.

## 2026-10-12
- Rebuild of shard 1 from the original template proved byte-identical; original-shard backup deleted.

## 2026-10-11
- Flash-Next chat template rewritten in shard 1: default effort medium, `[effort:…]` markers. Test 1: ~4 min → ~35 s; speed unchanged (47.4 tok/s).
- Flash-IT-Deep persona (`[effort:xhigh]`).
- Built-in tools off on all Flash personas (`owui-sync-flash.sh`).
- Reasoning Budget filter tested at low/medium: ineffective, left off.
- `flash-up.sh` load retries and 30 s login delay (fixes "Engine protocol startup was aborted").
- `llm-mem.py`, `owui-sort-models.sh`, `gguf-template.py`, `gguf-set-template.py` added.

## 2026-10-10
- Open WebUI Task Model moved to Gemma; `/nothink`, tool list and stale context removed from prompts. Test 1: ~7.5 min → ~4 min.
- Auto Router v1.1; `llm-bench.py` baseline 47.3 tok/s / 932 tok/s prefill.

## 2026-10-09 (approx.)
- Muse removed; Flash-Next + Gemma stack built; personas cloned to Flash; startup/shutdown scripts; Open WebUI upgraded and DATA_DIR moved; M1 Max Gemma-only handoff.
2026-10-22 docs: earmark Auto Router M5 Max policy in MacLLM branch only. Why: keep 128 GB unified-memory routing and repo workflow out of generic Gemma builds. Result: docs only; no runtime or model change.
2026-10-22 config: add m5/config/auto_router.m5.env.example as M5-only valve template. Why: earmark 128 GB routing values without touching generic Gemma builds; real overrides go to ~/.config, not the repo. Result: docs/template only, no runtime change.
2026-10-22 router: auto_router v1.1 -> v1.2 scored route, /fast //strong aliases, small-code-block demotion, per-model max_tokens, non-stream effort fallback, retuned Valves 1800/0/3/medium. Why: stop over-routing the 88 GB mmap Flash-Next model on this 128 GB M5 Max. Result: source only; runtime unchanged until v1.2 is re-pasted into Open WebUI Pipes.
2026-10-22 chore: correct dates on the two prior CHANGELOG entries (were 2026-06-16 and 2026-06-17; work occurred 2026-10-22). Why: template dates supplied earlier were wrong. Result: CHANGELOG metadata only; no code or config change.
2026-10-22 router: restore auto_router.py to v1.3.2 (834ecb5) after verifying d01095e v1.2 was a downgrade. Why: v1.2 dropped DEEP_SCORE/DEEP_PHRASES/DEEP_MARKER/DEEP_MAX_TOKENS/STRONG_HAS_VISION and _keywords/_add_marker/_cap/_cap_note; changed caps FAST 0->2048 and STRONG 8192->16384; reintroduced reasoning_effort. Result: MacLLM source safe again; v1.2 remains in history as d01095e only; deploy v1.3.2 until v1.4 is built from v1.3.2.
2026-10-27 docs: add docs/m5-max-post-os-update-verification.md (macOS 27.2 MBP canary pass, M5 Max upgrade checklist, com.apple.watchdogd mislabel fix, volume-owner update gate). Why: record canary results and toggle-script lessons before upgrading the M5 Max; service tooling stays M5/canary-only, out of generic Gemma builds. Result: docs only; no runtime or model change.
2026-10-27 docs: update docs/m5-max-post-os-update-verification.md for the M5 Max macOS 27.2 (26B123) install. Why: RemoveMacAI's MobileAsset payload stalled the update at ~27.71% (remove the profile before macOS updates, reinstall after); record the volume owner (mach5), missing LinguisticData asset as the Settings search lead, MBP reboot fixing inbound AirDrop (stale key, -6727), GPU limit 114688. Result: docs only; no runtime or model change.
- 2026-11-28 — system profile: throughput era split. All prior decode figures (Flash 93.5/88.3@28K, Gemma 142.4) qualified as mlx-serve <=26.11.2 era. 26.11.3 (2026-11-25) solo llm-probe repro: prose 86.6-95.2, code/reasoning 122.3-134.1. fls peak 137.78 accepted as first-day 26.11.3; g4 peak 152.03 flagged unverified pending solo repro - November model testing contaminated endpoint-keyed peak attribution; schema 4 model-stamp recorded as open item.
