# M5 Max System Profile (Qwen4-35B-A3B alone since Dec 6; Flash-Next + Gemma classic mode)

Applies ONLY to the M5 Max Studio 128 GB host. Generic M-series Studios running the
Gemma 4 build for friends-and-family hosting (houdini account, `gemma/` folder) do not
use any of this: no Flash-Next, no mlx-serve, no 128 GB memory budget.

Current as of 2026-12-24 (qwen4 mode, engine 26.12.6; short current-state summary: `HANDOFF.md`; classic-mode sections last revised 2026-11-03). Dated history is in `CHANGELOG.md`; the switch from the
LM Studio GGUF to mlx-serve is planned and tracked in `M5_MAX_MLX_SWITCH_PLAN.md`.
Gemma moved from LM Studio to a second mlx-serve on Nov 3 (see Gemma below); the GGUF and
LM Studio were removed the same day after the blind quality check.

## Current mode: Qwen4-35B-A3B alone (since 2026-12-06 12:21)

`~/bin/llm-stack.py status` shows the mode (`~/.config/macllm-stack/mode`); `llm-stack.py classic`
brings back Flash-Next + Gemma (the sections below Current mode) in about a minute.

| Item | Setting |
| --- | --- |
| Model | Qwen4-35B-A3B, MLX pack `ddalcu/Qwen4-35B-A3B-MLX-Serve-8bit` (57 GB, 8-bit throughout, 8-bit MTP head, vision included), identifier `qwen4-35b-a3b` |
| Files | `~/.mlx-serve/packs/Qwen4-35B-A3B-MLX-Serve-8bit`, linked as `~/.mlx-serve/models/qwen4-35b-a3b`. The 4-bit fallback pack (`unsloth/Qwen4-35B-A3B-MLX-4bit`) was deleted Dec 10; Flash and Gemma weights stay in the Hugging Face cache for classic mode |
| MTP head | `model-mtp.safetensors` (8-bit g64): Qwen's Dec 7 update via ddalcu `9b3ef1d4`, live since Dec 10. Depth adaptive (no `--mtp-max-depth`). Acceptance is only in the log's `[spec-stats] mode=mtp` lines (`drafted`, `accepts`, `attempts`; `depth=` is the planner's ceiling); `/metrics.json` has no acceptance counters |
| Engine | Splash 1.9.3 since Jan 1 (Homebrew `incoai/tap/splash`, `brew pin`ned; engine file `~/.config/macllm-stack/engine`). mlx-serve 26.12.6 (MLX 0.33.0, Dec 22 to Jan 1; 26.12.2 before) stays installed and pinned as the fallback: `llm-stack.py engine mlx-serve` |
| Server | `127.0.0.1:11234`, LaunchAgent `com.$USER.splash-qwen4` (template `m5/launchd/qwen4/splash-qwen4.plist.template`): `local/qwen4-35b-a3b` served as `qwen4-35b-a3b` (`--served-model-name`, `--announce-served-name`), draft `~/.splash/drafts/Qwen4-35B-A3B-DFlash2` (`incoai/Qwen4-35B-A3B-DFlash2`), `--max-context 192K --max-concurrent-requests 2 --idle-release off --default-reasoning-effort none`. Splash drafts with the DFlash2 draft given by `--draft-model`. `com.$USER.mlx-serve-qwen4` (`--ctx-size 196608 --mtp --max-concurrent 2 --metrics`), Flash and Gemma agents `launchctl disable`d |
| Logs | `~/Library/Logs/splash-qwen4.log`; mlx-serve: `~/.mlx-serve/logs/mlx-serve-11234.log`, `~/Library/Logs/mlx-serve-qwen4.log` |
| Measured on Splash 1.9.3 (Jan 1 full trial; live spot check the same day) | real replies with thinking off 150-160 tok/s (Splash's own `timings`, the figure to quote); `llm-bench.py` decode 160-175 tok/s on 512 tokens (best case), prefill 9,009 tok/s at 7.8K, TTFT 48 ms; graded 126/140 (base 20, hard 31, vision 35, chat 33, long 7), same total as mlx-serve 26.12.6, in 9.4 against 13.8 min; 43.6 GB wired with the model loaded. Live after the switch: llm-compat 11 pass 0 fail; base 20/20 in 0.4 min, vision 12/13 in 0.6 min; idle 41.8 GB (`/status` `memory_actual`), 45G wired in `top`, pressure normal, no swap |
| Auto Router | v1.7.0 (tools pass through, Function Calling Native): quick route thinking off (`FAST_KWARGS {"enable_thinking": false}`), strong `high` cap 16384, deep `xhigh` cap 32768; task model `qwen4-35b-a3b` (thinking off) |
| Personas | Qwen4-* (8, cloned from Flash-*, effort medium -> high, IT-Deep xhigh); Flash-* and Gemma-* hidden |
| Measured (Dec 6, effort high) | decode 135 tok/s on 512 tokens, TTFT 134 ms, prefill 5,910 tok/s @ 7.8K; wired ~40 GB idle |
| Measured (Dec 15, `llm-bench.py` label `qwen4-ref`) | decode 132.8 tok/s, TTFT 134 ms; prefill 5,905 / 5,674 / 5,513 / 5,310 tok/s at 7.8K / 32K / 64K / 121K; decode 160 / 142 / 124 at 32K / 64K / 121K; 2 requests at once 83.8 each, 164.4 total; wired ~45 GB idle, 51.4 GB peak at 121K, no swap |
| Memory (Dec 26, mlx-serve 26.12.6, idle after reboot) | whole pack resident: `weights_live_bytes` 60.1 GB, KV 0, caches ~0.1 GB; `top` 56G for mlx-serve, 60G wired system-wide, no swap. Idle was ~40 GB Dec 6-8 and ~45 GB Dec 10-21 on 26.12.2 (see HANDOFF.md section 2) |
| Measured (Dec 22, 26.12.6, `llm-bench.py` label `default`, two runs) | decode 143.9 / 142.7 tok/s on 512 tokens, TTFT 116 / 123 ms, prefill 5,923 / 5,882 tok/s at 7.8K. Other options than `qwen4-ref`, so not a clean before and after |
| MTP on vs off (Dec 15, same prompt, `enable_mtp` per request) | 1.18x on a short prompt (125.9 vs 107.0 tok/s), about 1.1-1.36x at 123.5K tokens; old vs new head the same day 136.1 vs 134.5 tok/s. Temperature-0 output with MTP on differs from MTP off (float order in batched verification) |
| Graded (140 items: base 20, hard 36, vision 39, 12-turn chat 36, ~110K code 9) | 127 and 129 in two runs. Same set: unsloth MLX 4-bit 120; unsloth UD-Q8_K_XL GGUF on Splash 1.7.7 132 / 127, on Splash 1.9.3 124 (Jan 1, with two ~116K loops; decode 118.6 vs 160-175 tok/s for the MLX pack, so not adopted). Misses: the ~116K lookup among near-identical lines 3 of 6, the clock image deep in the chat, and the serial number every run (reads "Q0O8" as "Q008" even with slashed zeros and at 2x size) |
| Backups | classic router valves, task model and replaced router code in `~/.config/macllm-stack/`; Open WebUI DB before the switch: `~/open-webui-data/webui-pre-qwen4-20261206-1220.db` |

Not used: Qwen4 GGUFs on mlx-serve. Dec 15, unsloth's UD-Q8_K_XL on 26.12.2 and 26.12.4: the embedded
llama.cpp stops at `unknown pre-tokenizer type: 'qwen4'`; the experimental MLX path (`--mlx-gguf`) reads the mixed
quant as uniform 4-bit and stops at `MISSING WEIGHT: language_model.model.layers.3.self_attn.k_proj.scales`. Splash's loop adapter cost 27-42% decode for small
gains on hard reasoning (Dec 6).

## Model and engine (classic mode)

| Item | Setting |
| --- | --- |
| Model | Qwen3.8-Flash-Next, MLX pack `ddalcu/Qwen3.8-Flash-Next-MLX-Serve-mixed-4-8bit`, identifier `flash-next` |
| Files | Hugging Face cache snapshot, linked as `~/.mlx-serve/models/flash-next` (the link name is the model id). 94.7 GB: ~100 weight shards (~65 GB), `ngram_table.bin` (30 GB), `model-vision.safetensors` (856 MB); MTP head inside the shards |
| Quant | 4-bit affine (mixed 4/8-bit); arch `qwen4_exp` (48 layers: Gated DeltaNet 3:1 with Qwen Sparse Attention, 512-expert MoE, 10 routed + 1 shared) |
| Engine | mlx-serve 26.12.6 (shared with qwen4 mode; 26.11.2 with MLX 0.32.5 from Nov 17), Homebrew tap `ddalcu/mlx-serve`, `brew pin`ned |
| Server | `127.0.0.1:11234` only (the mlx-serve default is `0.0.0.0`), OpenAI-compatible `/v1`, `/health`, `/metrics.json` |
| Process | LaunchAgent `com.$USER.mlx-serve` (KeepAlive, ThrottleInterval 30), template `m5/launchd/mlx-serve.plist.template` |
| Logs | `~/.mlx-serve/logs/mlx-serve-11234.log` (rotates at 32 MB), `~/Library/Logs/mlx-serve.log` |
| Storage | Internal drive for anything memory-mapped. dd 20 GB (2026-11-04): internal 14.0 GB/s read / 4.6 write; TB5 RAID0 10.2 read / 7.7 write (single-stream dd; the write figures do not reflect queue-depth throughput). fio 1 MiB direct, 2026-11-10, two runs, Flash idle: sequential read QD1 internal 11.0-11.4 GB/s at 90-93 us vs stripe 4.5-4.8 GB/s at 217-231 us; QD8 14.1 vs 12.6 GB/s; random 4K read QD1 67-68 vs 61-62 MB/s. fio sequential write, 1 MiB direct QD8, 32 GB file, 60 s, alternating volumes, two runs each, 2026-12-02: internal 11.3 and 11.4 GB/s, stripe 10.9 GB/s both runs (about 4% apart, runs within 1%). The Nov 10 fio write runs and the fsync'd write (macOS fsync does not flush the drive cache; stripe moved 17% between runs; 747 MB/s on the stripe, 2026-10-22, no internal counterpart) are not trusted. The stripe has no redundancy, a USB disconnect turns a serving process into a crash rather than a slowdown, and the volume mounts late at boot. The RAID0 is for capacity, not speed: it holds the flint GGUF library plus scratch (conversions, experiment cache via HF_HUB_CACHE); never the shared ~/.cache/huggingface/hub |
| Rollback | None. The AtomicChat GGUF and LM Studio were removed Nov 3 after the 10-prompt check found no consistent quality gap (GGUF better on 3 of 10 in round 1, best on 0 of those 3 when rerun; differences were sampling noise). Recovery: mlx-serve stays pinned; the pack re-downloads with `hf download` |

## Server flags (`mlx-serve.plist.template`)

| Flag | Value | Why |
| --- | --- | --- |
| `--host` | `127.0.0.1` | The default binds the whole LAN |
| `--ctx-size` | 196608 | 192K since Nov 11 (128K before: a 136K-token chat was refused); native max 256K, not used: at a 188K prompt the compressor already held 15 GB and pressure read warn |
| `--mtp` | on | Native MTP head: 67 → 92 tok/s for ~4.7 GB wired |
| `--no-pld` | off | Prompt-lookup drafting not measured; MTP outranks it anyway |
| `--max-concurrent` | 2 | A second Flash chat starts at once (each ~51 tok/s, 100.6 total) instead of queueing |
| `--metrics` | on | `/metrics.json` for the System Monitor |
| `--ple-gpu` | not set | Keeps the n-gram table mmapped (CPU gather) instead of 30 GB resident |
| `--prefix-cache-disk` | not set | SSD prefix tier off; hot cache ~5.2 GB (one 128K session, measured before the Nov 11 change) |

mlx-serve picks its own prefill chunk from free memory (2048 tokens at load on Oct 24) and
plans against a 110 GB wired budget internally; `iogpu.wired_limit_mb` is 114688 (112 GiB), set at boot by the LaunchDaemon `com.user.m5-wired-limit` because it resets to 0 on reboot (see `docs/m5-max-post-os-update-verification.md`); read 114688 on Nov 11 after the 192K benchmark.

## Gemma (classic mode: router, vision, task model)

| Item | Setting |
| --- | --- |
| Model | Gemma 4 26B-A4B QAT, MLX pack `mlx-community/gemma-4-26B-A4B-it-qat-4bit`, identifier `gemma-4-26b-a4b-it-qat` (same ID LM Studio used, so personas and the router are unchanged) |
| Files | Hugging Face cache snapshot, linked as `~/.mlx-serve/models/gemma-4-26b-a4b-it-qat`; weights ~14.5 GB, vision encoder included (27 layers; every image scaled to 768×768 = 256 tokens) |
| Server | Second mlx-serve on `127.0.0.1:11235`, LaunchAgent `com.$USER.mlx-serve-gemma` (template `m5/launchd/mlx-serve-gemma.plist.template`): `--ctx-size 32768 --max-concurrent 2 --metrics`; PLD left at its default (on, but it switches itself off when drafts aren't accepted, which was every bench request) |
| Logs | `~/.mlx-serve/logs/mlx-serve-11235.log`, `~/Library/Logs/mlx-serve-gemma.log` |
| Thinking | Off unless a request sends `chat_template_kwargs` `{"enable_thinking": true}` (LM Studio's Gemma thought by default: 509 of 512 bench tokens were reasoning). Every Gemma-* persona sends it (custom parameter copied from Flash-General, Nov 3); Auto's Gemma route, titles and tags don't (add it to `FAST_PARAMS` to change Auto). Thinking-off persona answers had factual slips (I-bonds "Roth options", a "$5,000/spouse" limit, a self-contradictory pickup tip); with thinking on the same I-bonds question came back better |
| Concurrency | Gemma 4 has no batched decode in mlx-serve: two requests interleave (take turns) |
| Prompt cache | Hot prefix cache capped at 2 GB (a 28K prompt keeps ~9.5K tokens) |
| LM Studio | Uninstalled Nov 3 |

Measured Nov 3 (`llm-bench.py --mem`, LM Studio's Gemma unloaded; pressure normal, no swap):

| | LM Studio GGUF (thinking on) | mlx-serve (thinking off) |
| --- | --- | --- |
| Decode | 125.0 tok/s | 142.4 tok/s |
| Prefill @ 7.8K | 3,542 tok/s | 4,613 tok/s |
| TTFT | 129 ms | 60 ms |
| @ 28K | 90.7 tok/s, 10 s TTFT (Oct 16) | 108.4 tok/s, prefill 4,087 tok/s, 6.9 s TTFT |
| Flash + Gemma both busy (Gemma with an image) | Flash 56.8, Gemma 49.1 tok/s | Flash 62.9, Gemma 78.5 tok/s |
| Peak wired, both busy | 101.7 GB | 98.3 GB |

Vision check: a 392×348 screenshot of the System Monitor widget was described correctly with every
value quoted exactly, 286 prompt tokens, ~1 s. A run with both Gemma copies loaded next to Flash
(12 GB swap, pressure warn) had the 28K prompt refused by mlx-serve's admission check (~8.6 GB GPU
memory free for a 10.3 GB prompt); it passed once LM Studio's copy was unloaded.

## Reasoning effort

- mlx-serve turns thinking **off** unless the request turns it on. With thinking off Flash
  answered a two-step price question wrong ($83.33 instead of $75.00, Oct 24).
- Every path sends `chat_template_kwargs` `{"enable_thinking": true, "reasoning_effort": "medium"}`
  (`xhigh` for deep work): Auto Router v1.4.1 (valves `STRONG_THINKING`, `STRONG_EFFORT`,
  `DEEP_EFFORT`) and every Flash-* persona (custom parameter `params.custom_params`; Flash-IT-Deep
  `xhigh`). Copy to new personas with `REF=muse-general PARAM_KEYS=custom_params owui-sync-flash.sh`.
- The template is the stock Qwen one in the pack (`chat_template.jinja`): default xhigh when
  `enable_thinking` is undefined, `low`/`medium`/`xhigh` accepted. `[effort:...]` markers do nothing here.
- Effort is a nudge, not a budget (Oct 18-19 probes on the GGUF; Oct 24 on MLX medium used more
  tokens than xhigh on a short question). `max_tokens` is the real time limit: Auto caps Flash
  medium 8192, Flash xhigh 24576, Gemma none.
- mlx-serve 26.11.2 release notes: a `reasoning_effort` word (low, medium) no longer cuts thinking short; it
  reaches the chat template as in other engines, and only a reasoning budget caps it. Requests at medium may
  think longer than on 26.10.3. Not observed on Nov 17: llm-compare at medium, all 10 prompts finished `stop`,
  longest 4,175 tokens, so none came near the 8192 cap either way. Watch for `finish=length` in later runs.
- First observed Nov 25 on mlx-serve 26.11.3 (`llm-compare.py grade --tier hard --runs 3`, medium): exact 9-digit × 9-digit
  multiplication hit the 8192 cap in 2 of 3 runs with no answer; the third finished in 2,374 tokens. All other
  hard tasks stayed under 3,700 tokens. Auto's 8192 Flash cap would cut such a request off the same way.

## Measured (Oct 24-25)

| | Value |
| --- | --- |
| Decode | 93.5 tok/s (no MTP: 67.2) |
| Decode @ 28K context | 88.3 tok/s |
| Prefill @ 7.8K | 2,506 tok/s |
| Time to first token | 268 ms; 11.3 s @ 28K |
| Prefix cache, 11,989-token prompt repeated | TTFT 5.75 s → 0.11 s |
| Gemma busy with image requests at the same time | Flash 56.8 tok/s (44.9 @ 28K), Gemma 49.1 tok/s |
| Two Flash requests at once | 51.5 tok/s each, 100.6 total |
| Test 1, bare API prompt, medium | ~62 s for ~5.6K tokens (GGUF ~105 s, same length) |
| First request after reboot without warm-up | 4.3 s (next 0.96 s); `flash-up.sh` warm-up takes it at login (4 s) |

GGUF on LM Studio for comparison: 48.4 tok/s decode, 934 tok/s prefill, 45.3 @ 28K, 31 s TTFT @ 28K.

## Memory

| State | Wired (whole system) |
| --- | --- |
| Idle, both models loaded | ~18 GB (mlx-serve releases wiring when idle) |
| Flash generating | ~88-98 GB |
| Flash, one 188K-token prompt | peak 96.9 GB, compressor 15.1 GB, pressure warn, swap +0.0 GB (Nov 11, Gemma idle) |
| Flash + Gemma both busy | peak 98.3 GB (Gemma on mlx-serve, Nov 3); 101.7 GB with Gemma on LM Studio |

No swap growth and pressure normal in every test. The n-gram table (`ngram_warm_bytes`, ~32 GB)
lives in the page cache, not wired memory, so `top`'s "used" sits near 126 GB. Flash process
memory: `memory_mb` ~75 GB in `/metrics.json`. After a reboot, before any request, macOS
compressed the idle weights (41 GB compressor); a long idle under memory pressure can do it again,
costing one ~3-4 s request.

## Metrics (`GET http://127.0.0.1:11234/metrics.json`, documented on mlx-serve 26.10.3; re-checked on 26.11.2 Nov 17)

Sections: `counters`, `gauges`, `decode_serial`, `histograms`, `sessions`, `usage`. On Nov 17 (26.11.2) every field in
the table below was present with the same shape. Also present and not used here: counters `requests_success_total`,
`requests_failed_total`, `requests_rejected_total`, `requests_cancelled_total`, `prompt_tokens_total`,
`prefill_tokens_total`, `prefix_cache_tokens_total`; gauges `prefill_tokens_live`, `prefill_tokens_expected`
(prefill progress), `process_start_time_seconds` (restart detection), `batched_group_size`, `ane_layers`,
`ane_int8_bytes`. Whether these were new in 26.11 is unknown (no 26.10.3 field list was saved).

| Want | Fields |
| --- | --- |
| Decode tok/s per completed request | Δ`histograms.output_tokens.sum` / Δ`histograms.decode_time_seconds.sum` |
| Prefill tok/s | Δ`histograms.prompt_tokens.sum` / Δ`histograms.prefill_time_seconds.sum` |
| Live throughput | Δ`gauges.generation_tokens_live` / Δt while `gauges.requests_running` > 0. `generation_tokens_live` is the cumulative count updated per token (completed + in-flight); `counters.generation_tokens_total` catches up when a request finishes (both 519 at idle on Oct 25). Do not add them |
| TTFT, end to end | `histograms.time_to_first_token_seconds`, `histograms.e2e_request_latency_seconds` (Δsum / Δcount) |
| Load | `gauges.requests_running`, `requests_waiting`, `requests_prefilling`, `gpu_utilization_pct` |
| Memory | `gauges.memory_mb`, `mlx_active_bytes`, `mlx_cache_bytes`, `ngram_warm_bytes` |
| Prefix cache | `counters.prefix_cache_hits_total` / `prefix_cache_queries_total` |

Histograms have `count`, `sum`, `bounds`, `bucket_counts`.

## Open WebUI memory text

Source text for the Open WebUI memories about this host (Settings → Personalization → Memory).
`owui-memories.py` reads this section: each numbered item is one memory, keyed by the text before
its first colon (parts in parentheses ignored); `--apply` replaces the memory with the same key or adds it. Keep the keys stable.

1. M5 Max LLM engine (Jan 1): one model, Qwen4-35B-A3B (qwen4-35b-a3b, MLX 8-bit pack
   ddalcu/Qwen4-35B-A3B-MLX-Serve-8bit, vision included), runs on Splash 1.9.3 at
   127.0.0.1:11234, LaunchAgent com.$USER.splash-qwen4, DFlash2 draft, 192K context, 2 concurrent
   requests, metrics at /status and /metrics. mlx-serve 26.12.6 is installed but stopped, as the
   fallback: llm-stack.py engine mlx-serve switches to it, engine splash switches back.
   Flash-Next and Gemma 4 are stopped, hidden and their packs deleted; llm-stack.py status shows
   the mode and engine. flash-up.sh starts whatever the mode and engine say.
2. M5 Max LLM effort (Jan 1): on Splash a request with no thinking setting does not think
   (--default-reasoning-effort none; mlx-serve thought at high), but every caller still sets it: chat_template_kwargs
   {"enable_thinking": false} or {"enable_thinking": true, "reasoning_effort": "high"}
   (low, high or xhigh; Qwen4 has no medium). Auto Router v1.7.0 sends quick replies with
   thinking off, strong ones at high (cap 16384 tokens) and deep ones at xhigh (cap 32768).
   Qwen4-* personas send high (Qwen4-IT-Deep xhigh). Titles, tags and query checks use the
   task model qwen4-tasks: thinking off, 2048-token cap. max_tokens is the real time limit.
3. M5 Max measured performance (Jan 1): Qwen4-35B-A3B 8-bit on Splash 1.9.3 writes about
   150-160 tok/s in real replies (160-175 on a 512-token benchmark), about 9,000 tok/s prefill at 7.8K, about 50 ms TTFT, 43.6 GB wired with the
   model loaded (mlx-serve 26.12.6: 143 tok/s, 5,900, 120 ms, ~60 GB). Graded 126 of 140 on both
   engines, Splash about 30% faster through the set. Weak spots: an exact lookup among near-identical lines
   at ~116K tokens, and fiddly images late in a long chat, where it can spend its whole token cap
   thinking.

Retired keys: M5 Max Flash-Next engine; M5 Max Flash-Next effort

The repo-workflow and M5-scope memories from Oct 23 are unchanged.

## Still open

- A later mlx-serve whose llama.cpp loads Qwen4 GGUFs: UD-Q8_K_XL could then run without Splash.
- `max_tokens` on personas used outside Auto.
- Classic mode only: Gemma drafter (`--drafter`) never tried. The Oct 27 swap watch closed without swap growth.

## Throughput era split (2026-11-28)

All decode figures above (Flash 93.5, 88.3 @ 28K; Gemma 142.4; concurrency
figures) were measured on mlx-serve 26.11.2 or earlier - engine era 1.

Engine era 2 (mlx-serve 26.11.3, upgraded 2026-11-25 05:44): solo
llm-probe 2026-11-28 on flash-next - short prose 86.6-95.2, code and
reasoning 122.3-134.1 tok/s. Monitor fls lifetime peak 137.78
(2026-11-25T16:27) consistent with first-day 26.11.3 use; accepted.
Monitor g4 peak 152.03 (2026-11-20T16:39, era 1) UNVERIFIED - test
models were held on the monitor endpoints during November model
evaluation; pending solo repro on :11235. Peak keys fls/g4 bind to the
monitor endpoints (MONITOR_FLS_URL/MONITOR_G4_URL), not the model;
model identity is not recorded in the peaks file (schema 4 candidate).
Power high-water 121.5 W (2026-11-27T06:51) unattributed - no solo gate
on power writes; 92.7 W stands as the known-solo-workload ceiling.

Engine era 3: mlx-serve 26.12.x, Qwen4 alone since 2026-12-06; 26.12.6 since 2026-12-22. The monitor's peak guard could
not reject anything from Nov 16 to Dec 22, so every peak stamped in that window is unverified, including the accepted
fls 137.78 above. On Dec 22 the guard was fixed, a peak now needs a 256-token reply, `q4` (234.9) and `fls` (140.2) were
cleared, and `q4` came back at 143.1 on the benchmark.
