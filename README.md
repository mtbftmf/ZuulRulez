# MacLLM: local LLM stack on a Mac Studio M5 Max

**New here, or a new chat? Read [`m5/docs/HANDOFF.md`](m5/docs/HANDOFF.md) first:** what is running now, current versions, and which older notes are wrong.

Generic single-model Gemma 4 builds for other Studios live in [`gemma/`](gemma/README.md); everything else in this README is the M5 Max.

Local LLM setup behind Open WebUI, with a scoring router that picks a route (and reasoning effort) per message. Two modes, switched with one command (`llm-stack.py`, see [Single-model mode](#single-model-mode-qwen4-35b-a3b)):

- **qwen4** (live since Dec 6, 2026): Qwen4-35B-A3B alone in one mlx-serve; the router sends quick replies with thinking off and the rest at high or xhigh effort.
- **classic** (Oct-Dec 2026): Flash-Next and Gemma 4 side by side, each in its own mlx-serve.

Everything runs on the Mac; the model servers are localhost-only. The Stack and Measured tables below describe classic mode unless a row says qwen4.

![Environment](docs/images/llm-environment.png)

## Stack

| Component | Setting |
| --- | --- |
| Hardware | Mac Studio M5 Max (18 CPU / 40 GPU), 128 GB, 1 TB, macOS 27.3 |
| Mode | `~/.config/macllm-stack/mode`: `qwen4` since Dec 6 (`~/bin/llm-stack.py status`) |
| qwen4: model and server | `qwen4-35b-a3b` = MLX pack `ddalcu/Qwen4-35B-A3B-MLX-Serve-8bit` (57 GB, vision and MTP included) in `~/.mlx-serve/packs/`, linked as `~/.mlx-serve/models/qwen4-35b-a3b`; Splash 1.9.3 (`incoai/tap/splash`, pinned) on `127.0.0.1:11234` since Jan 1, LaunchAgent `com.$USER.splash-qwen4`: Inco DFlash2 draft, `--max-context 192K --max-concurrent-requests 2 --idle-release off --default-reasoning-effort none`, served as `qwen4-35b-a3b`. mlx-serve 26.12.6 stays installed as the fallback (`com.$USER.mlx-serve-qwen4`, disabled) |
| classic: workhorse | `flash-next` = MLX pack `ddalcu/Qwen3.8-Flash-Next-MLX-Serve-mixed-4-8bit` (4-bit affine, ~65 GB weights + 30 GB n-gram table mmapped), via `~/.mlx-serve/models/flash-next`. Vision and MTP included |
| classic: Flash server | [mlx-serve](https://github.com/ddalcu/mlx-serve) (26.12.6 now, `brew pin`ned; 26.11.2 when measured) on `127.0.0.1:11234`, LaunchAgent `com.$USER.mlx-serve`: `--ctx-size 196608 --mtp --no-pld --max-concurrent 2 --metrics` |
| classic: router / vision / tasks | `gemma-4-26b-a4b-it-qat` = MLX pack `mlx-community/gemma-4-26B-A4B-it-qat-4bit` (~15 GB) via `~/.mlx-serve/models/gemma-4-26b-a4b-it-qat`, in a second mlx-serve on `127.0.0.1:11235`, LaunchAgent `com.$USER.mlx-serve-gemma`: `--ctx-size 32768 --max-concurrent 2 --metrics`. Thinking off unless a request turns it on (Gemma-* personas do). Moved from LM Studio Nov 3 |
| Rollback | qwen4 → classic: `~/bin/llm-stack.py classic`. The Flash and Gemma packs were deleted Dec 26, so it first prints the two `hf download` commands (~110 GB) and leaves Qwen4 running; once they are back the switch takes about a minute. Splash → mlx-serve: `llm-stack.py engine mlx-serve` (about a minute, Open WebUI untouched). 8-bit → 4-bit Qwen4 pack: `llm-stack.py pack 4bit`. The Flash GGUF and LM Studio were removed Nov 3 after the blind quality check (`llm-compare.py`). Recovery from a broken mlx-serve or pack: the pin keeps mlx-serve at 26.12.6, `~/bin/mlx-upgrade.sh <version>` goes back to an earlier release (a prebuilt download, about a minute), and the packs re-download with `hf download` into the Hugging Face cache |
| Front end | Open WebUI 0.14.3, launchd daemon on `127.0.0.1:8080`, data in `~/open-webui-data` |
| HTTPS | Caddy (`brew services`) with its own local CA: Open WebUI on `:8443`, System Monitor on `:9443`; the HTTP ports are loopback only. Setup, per-device CA trust and the two-network name issue: `m5/docs/m5-max-https.md` |
| GPU wired limit | `iogpu.wired_limit_mb` = 114688 (112 GiB), set at boot by the LaunchDaemon `com.user.m5-wired-limit` (it resets to 0 on reboot; see `m5/docs/m5-operations.md`) |

## Measured, qwen4 mode (Dec 6, 2026)

Qwen4-35B-A3B 8-bit on mlx-serve 26.12.2, effort high: decode 135 tok/s (512 tokens), TTFT 134 ms, prefill 5,910 tok/s @ 7.8K; wired ~40 GB idle. Graded with `llm-compare.py` (140 items: base 20, hard 36, vision 39, 12-turn chat with images 36, ~110K-token codebase 9): 127 and 129 in two runs. Same set: unsloth MLX 4-bit 120; unsloth UD-Q8_K_XL GGUF on Splash 132 and 127; loop adapter (Splash) 126-128 at 27-42% lower decode. Details per tier in `CHANGELOG.md` (Dec 6).

Dec 22, mlx-serve 26.12.6, `llm-bench.py --model qwen4-35b-a3b`, two runs: decode 143.9 / 142.7 tok/s (512 tokens), TTFT 116 / 123 ms, prefill 5,923 / 5,882 tok/s at 7.8K. Label `default`, so not a clean comparison with the `qwen4-ref` run below. The graded set has not been rerun on 26.12.6.

Since Dec 10 the pack runs Qwen's updated MTP head (ddalcu `9b3ef1d4`); same-day A/B 136.1 vs 134.5 tok/s, so neutral on speed. Dec 15, `llm-bench.py ... --label qwen4-ref --mem --sweep 32000,64000,120000 --streams 2` (the cross-engine reference; other engines run the same command with their URL): decode 132.8 tok/s, TTFT 134 ms, prefill 5,905 / 5,674 / 5,513 / 5,310 tok/s at 7.8K / 32K / 64K / 121K (TTFT 22.9 s at 121K), decode 160 / 142 / 124 at 32K / 64K / 121K (the sweep document is a repetitive log, which suits speculative decoding), two requests at once 83.8 tok/s each and 164.4 total, peak wired 51.4 GB, no swap. MTP on vs off on the same prompt: 1.18x short (125.9 vs 107.0 tok/s), about 1.1-1.36x at 123.5K tokens. With MTP on, temperature-0 output is repeatable but not identical to MTP off (same distribution, different float order), so single-run score changes include that noise.

## Measured, classic mode (Flash Oct 24-25, Gemma Nov 3, 2026: both on mlx-serve)

| | Flash-Next (mlx-serve + MTP) | Gemma 4 26B (mlx-serve) |
| --- | --- | --- |
| Generation | 93.5 tok/s | 142.4 tok/s |
| Prefill (~7.8K tokens) | 2,506 tok/s | 4,613 tok/s |
| Time to first token | 268 ms | 60 ms |
| Generation @ 28K context | 88.3 tok/s | 108.4 tok/s |
| TTFT @ 28K context | 11.3 s | 6.9 s |
| Both busy (Gemma image requests + Flash) | 62.9 tok/s, prefill 2,205 @ 7.8K | 78.5 tok/s |
| Two Flash requests at once | 51.5 tok/s each, 100.6 total | |
| Prefix cache, ~12K-token prompt repeated | TTFT 5.75 s → 0.11 s | |

Wired memory: ~18 GB idle; ~88-102 GB while Flash is generating or just after (mlx-serve releases its wiring when idle). Peak 98.3 GB with both models busy (101.7 GB when Gemma was on LM Studio), no swap, pressure normal. Gemma on LM Studio (Nov 3, thinking on): 125 tok/s, prefill 3,542 tok/s, TTFT 129 ms; both busy 56.8 (Flash) / 49.1 (Gemma) tok/s. After a reboot macOS compresses the idle Flash weights; `flash-up.sh` sends a 1-token warm-up so the ~4 s first-request cost is paid at login.

Test 1 ([Raspberry Pi Wi-Fi troubleshooting prompt](m5/tests/test1-pi-wifi.md)), end to end in Open WebUI: ~7.5 min out of the box → ~4 min after prompt cleanup → **~35 s** at medium effort (GGUF, Oct 11). Bare API prompt, same settings: mlx-serve ~62 s vs GGUF ~105 s for the same answer length.

![Efficiency](docs/images/flash-next-tuning.png)

### GGUF era (Oct 15-16, LM Studio; removed Nov 3)

| | Flash-Next GGUF | Gemma 4 26B |
| --- | --- | --- |
| Generation | 48.3 tok/s | 125.4 tok/s |
| Prefill (~7.8K tokens) | 942 tok/s | 3,618 tok/s |
| Generation @ 28K context | 44.9 tok/s | 90.7 tok/s |
| Prefill @ 28K context | 909 tok/s, 31 s TTFT | 2,805 tok/s, 10 s TTFT |
| Both busy (Gemma vision + Flash) | 28.7 tok/s, 26.8 @ 28K | 62.1 tok/s |
| Peak wired, both generating | 75.8 GB | |

### MLX vs GGUF (Oct 24 test)

Pack and runtime as above, Gemma loaded in LM Studio, `llm-bench.py --long-ctx 28000 --mem`:

| | LM Studio GGUF | mlx-serve | mlx-serve + MTP |
| --- | --- | --- | --- |
| Decode | 48.4 tok/s | 67.2 tok/s | 92.0 tok/s |
| Decode @ 28K | 45.3 tok/s | 64.2 tok/s | 89.6 tok/s |
| Prefill @ 7.8K | 934 tok/s | 2,522 tok/s | 2,522 tok/s |
| TTFT @ 28K | 31.0 s | 11.2 s | 11.3 s |
| Peak wired (incl. ~18 GB idle) | 75.8 GB | 95.5 GB | 100.2 GB |

No swap, pressure normal in all three. The runtime alone gives 1.4x decode and 2.7x prefill; MTP adds another 1.37x decode for ~4.7 GB wired. mlx-serve sends `enable_thinking: false` unless the request says otherwise, and with thinking off Flash answered a two-step price question wrong ($83.33 instead of $75.00); with `chat_template_kwargs: {"enable_thinking": true}` it was right in 2.2 s. Effort (`reasoning_effort` low/medium/xhigh) is a request field there, but medium used more tokens than xhigh on that question.

### Behavior probes (Oct 18, `llm-probe.py`, GGUF)

| Check | Result |
| --- | --- |
| Context per request (parallel 4, 32K) | A 17.8K-token prompt passed; the limit is the full 32,768 shared by all slots, not 8K per slot |
| Prefix cache (11.9K-token prompt sent twice) | TTFT 12.9 s → 0.05 s |
| Decode across code, prose and reasoning prompts | 47.8–48.4 tok/s |
| Effort, easy prompt (reasoning tokens, median) | low 170 · default 281 · xhigh 257 |
| Effort, medium prompt (probability question) | low 436 · default 445 · xhigh 492; ~14–18 s for every level |
| Effort, hard prompt (integer search) | every level, low included, hit the 8,192-token cap while still reasoning |
| Effort, same hard prompt, 28K cap (Oct 19, 1 run each) | low 27,992 reasoning → cap · default 25,489 + 2,129 answer → finished · xhigh 27,986 → cap; ~10 min each |
| Decode while generating to 28K | 45.8–46.3 tok/s |

Takeaway: effort level does not predict reasoning length. On easy and medium prompts the model sets its own depth; on a hard one every level ran ~10 min, and low ran longest. Medium stays the default, `[effort:low]` buys no speed, and `[effort:xhigh]` is a nudge, not a guarantee (Test 1's gain was specific to that task). `max_tokens` per persona is the only real time limit: at ~46 tok/s each 1K tokens is ~22 s. A capped run that is still reasoning returns little or no answer, so caps on deep personas should be generous. Flash attention on vs. off is not settled yet: the quick suite's short prompts can't show a prefill difference; compare `--suite ctx` runs instead.

## Effort control

On mlx-serve, thinking and effort are request fields: `chat_template_kwargs: {"enable_thinking": true, "reasoning_effort": "medium"}` (`low`, `medium` or `xhigh`). mlx-serve turns thinking **off** when a request omits it, and Flash then answers worse (Oct 24: a two-step price question came back wrong), so every path to Flash sends it: Auto (valves `STRONG_THINKING`, `STRONG_EFFORT`, `DEEP_EFFORT`) and every Flash-* persona (custom parameter, see Open WebUI setup). Any new client that calls `127.0.0.1:11234` directly must send it too.

Ways to get xhigh: the Flash-IT-Deep persona; `/deep` in Auto; or automatically in Auto (depth phrases such as "think carefully" / "deep dive", or a routing score of 7+).

### GGUF era (history, removed Nov 3)

Flash-Next's stock chat template forces `xhigh` reasoning, LM Studio ignores `reasoning_effort` in requests, and its Chat Template box blocks paste. The template inside GGUF shard 1 was rewritten instead (`m5/bin/gguf-set-template.py`): default `medium`; `[effort:xhigh]` or `[effort:low]` in the first system message overrides it. Auto Router in `EFFORT_MODE` marker sends `[effort:xhigh]` for deep routes.

The template tools (`gguf-set-template.py`, `gguf-template.py`) and templates (`m5/templates/`) were removed with the GGUF; they are in git history before Nov 3.

Or check token counts: `llm-probe.py --suite effort` shows the prompt growing by the injected instruction (low +33, xhigh +45 tokens over default). Effort is a tendency, not a budget: set `max_tokens` on personas that must stay fast.

Suggested `max_tokens` (Open WebUI → persona → Advanced Params):

| Personas | max_tokens | Worst case at ~90 tok/s (mlx-serve) |
| --- | --- | --- |
| Flash-Chef, Finance, General, IT, Scripting, both Musicians | 8192 | ~1.5 min |
| Flash-IT-Deep | 16384–24576 | ~3–4.5 min |

Persona caps are not set yet. Auto ignores persona settings and uses its own valves (see Auto Router).

## Auto Router (`m5/openwebui/auto_router.py`, v1.7.0)

Paste into Open WebUI → Admin → Functions (`pbcopy < ~/ZuulRulez/m5/openwebui/auto_router.py`, then Cmd-A, Cmd-V, Save; copy nothing else in between). Gemma requests go to `FAST_URL` (mlx-serve `:11235`; was `LMSTUDIO_URL` before v1.5.0), Flash requests to `STRONG_URL` (mlx-serve `:11234`). Routing, first match wins:

1. Prefix: `/flash` `/strong` → Flash (medium); `/deep` → Flash (xhigh); `/gemma` `/fast` → Gemma; `/route` → dry run that reports the route. Prefixes work on messages with attachments (v1.4.1: Open WebUI's leading `<attached_files>` block is skipped).
2. Image attached → Gemma (faster). Flash-Next has vision too: `/flash` or `/deep` with an image goes to Flash (`STRONG_HAS_VISION`, on by default; MTP is off for image turns).
3. Short continuation ("continue", "yes") → Flash if the previous answer was long, else Gemma.
4. Depth phrase or score ≥ 7 → Flash (xhigh); score ≥ 3 → Flash (medium). Scoring: +3 code task, +3 task phrase (troubleshoot, root cause, audit, WACC…), +2 over 1,800 chars, +2 more over 5,400.
5. Otherwise → Gemma.

Context guard (v1.3.3): Gemma is loaded at 32K, Flash at 192K (196,608; 128K until Nov 11). A Gemma route whose whole request (system prompt, history, images) is estimated over `FAST_CTX` − `FAST_CTX_RESERVE` (32,768 − 4,096) goes to Flash instead. An image chat that is too big goes to Flash as well (v1.3.4). Only with `/gemma` (or `STRONG_HAS_VISION` off) are the oldest messages dropped until it fits and the status line says so. Estimate: characters ÷ 3 + 1,100 per image. Set `FAST_CTX` to Gemma's `--ctx-size`; 0 turns the guard off.

Effort (v1.4.0): with `EFFORT_MODE` kwargs (default) every Flash request carries `chat_template_kwargs` `{enable_thinking: true, reasoning_effort: medium}`, `xhigh` for deep routes; `EFFORT_MODE` marker was for the GGUF (template default, `[effort:xhigh]` marker) and is unused since Nov 3. Thresholds and phrase lists are valves.

v1.6.0 lets both routes use one model (single-model mode, below): efforts `high` and `off` are accepted, `FAST_KWARGS` sends `chat_template_kwargs` on the quick route and the classifier, and `FAST_LABEL` / `STRONG_LABEL` name the routes. Defaults keep v1.5.0 behaviour. `llm-stack.py qwen4` installs this version through the API if Open WebUI has an older one.

v1.7.0 passes tools through (Dec 27). With **Function Calling: Native** on the Auto model in Open WebUI (Admin → Settings → Models → Auto (Qwen4) → Advanced Params), Open WebUI sends `tools` (built-in tools such as memory recall, plus any tools enabled for the model or chat) and the router forwards them with `tool_choice` and `parallel_tool_calls`; mlx-serve turns the model's call into OpenAI `tool_calls`, which go back to Open WebUI as stream chunks, Open WebUI runs the tool and calls the router again with the result (that turn takes the same route). Before v1.7.0 the router dropped `tools` and non-text deltas, so a tool call showed up as raw `<tool_call>` XML and the reply ended there. With Function Calling left at Default, Open WebUI picks tools itself and sends none. Known limit (mlx-serve 26.12.6, ddalcu/mlx-serve#2136): with tools in the request, a reply that mentions Qwen's `<tool_call>` tag without making a call is cut off at that point (the tag is a special token; the parser drops the rest instead of returning it as text). It only shows up in answers about tool-call syntax; it is not the router. Checked Dec 27: the live router path works (Auto (Qwen4) ran `recall_memories` and answered on the follow-up).

Token caps (v1.3.2): Auto builds its own request to the model server, so persona `max_tokens` settings never reach it. Valves set the cap per route: `STRONG_MAX_TOKENS` 8192 (Flash, medium), `DEEP_MAX_TOKENS` 24576 (Flash, xhigh), `FAST_MAX_TOKENS` 0 (Gemma, no cap). A `max_tokens` already in the request wins. `/route` and the status line show the cap; a reply cut off by it ends with a note.

## Open WebUI setup

- Connections: OpenAI API `http://127.0.0.1:11235/v1` (mlx-serve, Gemma) and `http://127.0.0.1:11234/v1` (mlx-serve, `flash-next`), no key, no prefix; Ollama and Direct Connections off. `flash-next` must appear once in the model list.
- Flash-* personas carry the custom parameter `chat_template_kwargs` = `{"enable_thinking": true, "reasoning_effort": "medium"}` (`xhigh` on Flash-IT-Deep). Without it mlx-serve answers with thinking off. Copy to new personas with `REF=muse-general PARAM_KEYS=custom_params owui-sync-flash.sh`.
- Task Model: Gemma (titles, tags, follow-ups never hit Flash).
- Gemma-* personas carry the same `chat_template_kwargs` custom parameter as the Flash ones, so they think before answering (copied with `REF=muse-general BASE=gemma-4-26b-a4b-it-qat PARAM_KEYS=custom_params owui-sync-flash.sh`). Auto's Gemma route, titles and tags call the base model and stay thinking-off (fast). New Gemma personas need the parameter too.
- Personas: Flash-* (Chef, Clarinet-Sax Musician, Finance, General, Guitar Musician, IT, IT-Deep, Scripting) and Gemma-* (same set minus IT-Deep), plus Auto. Built-in tools off on all of them.
- Dropdown order: Auto first, then A–Z (`owui-sort-models.sh`).
- Scripts authenticate with a login token; put `OWUI_EMAIL` in `~/.config/macllm.env` (see `env.example`).

## Single-model mode (Qwen4-35B-A3B)

`~/bin/llm-stack.py qwen4` runs Qwen4-35B-A3B alone on `127.0.0.1:11234` in place of Flash and Gemma; `~/bin/llm-stack.py classic` switches back. Both are one command, safe to repeat, and change nothing with `--dry-run`. Flash and Gemma packs, plists and personas stay on disk and in Open WebUI, hidden, so classic comes back in about a minute.

| | classic | qwen4 |
| --- | --- | --- |
| Servers | Flash `:11234` + Gemma `:11235` | Qwen4 `:11234` on Splash (`com.$USER.splash-qwen4`) or, after `llm-stack.py engine mlx-serve`, mlx-serve (`com.$USER.mlx-serve-qwen4`); templates in `m5/launchd/qwen4/` |
| Auto quick route | Gemma, thinking off | Qwen4, thinking off (`FAST_KWARGS {"enable_thinking": false}`), Qwen's non-thinking sampling: temperature 0.7, top_p 0.8, top_k 20 (Dec 28) |
| Auto strong / deep | Flash medium, cap 8192 / xhigh, 24576 | Qwen4 high, cap 16384 / xhigh, 32768 |
| Task model (titles, tags) | Gemma | Qwen4 (thinking off: Open WebUI sends no kwargs) |
| Personas shown | Flash-*, Gemma-* | Qwen4-* (cloned from Flash-*, effort medium -> high, IT-Deep stays xhigh) |

- Pack: `~/bin/llm-stack.py pack 8bit` (default: `ddalcu/Qwen4-35B-A3B-MLX-Serve-8bit`, 57 GB, 8-bit everywhere with an 8-bit MTP head) or `pack 4bit` (`unsloth/Qwen4-35B-A3B-MLX-4bit`, 33 GB, experts 4/5-bit, the rest 8-bit; deleted from the Studio Dec 10, so switching to it means downloading it again). Both link as `~/.mlx-serve/models/qwen4-35b-a3b`, so the model ID, router and personas stay the same; a running Qwen4 restarts on the new pack. Dec 6, same evals, 8bit vs 4bit: decode 135 vs 115 tok/s (the 4-bit repo had no MTP head yet, so 115 is plain decode), base 20/20 vs 19/20, hard 33/36 vs 31/36, 12-turn chat 31/36 vs 27/36, 110K code 8/9 vs 7/9, vision 35/39 vs 36/39; ~11 GB more wired.
- The mode is in `~/.config/macllm-stack/mode`; `flash-up.sh` (also at login), `flash-down.sh`, `mlx-upgrade.sh`, `m5-health.sh` and `install.sh --launchd` follow it. The other mode's agents are `launchctl disable`d, so a reboot keeps the mode.
- Engine: `~/bin/llm-stack.py engine splash` or `engine mlx-serve` picks the server that runs Qwen4 (`~/.config/macllm-stack/engine`, default mlx-serve). Splash (`brew install incoai/tap/splash`, pinned) runs as `com.$USER.splash-qwen4` from `m5/launchd/qwen4/splash-qwen4.plist.template`: the same pack, `:11234` and model ID (`--served-model-name qwen4-35b-a3b --announce-served-name`), Inco's DFlash2 draft in `~/.splash/drafts/`, 192K, 2 at once, `--default-reasoning-effort none` (a request with no thinking setting does not think). Open WebUI needs no change. The switch stops one agent, starts the other, runs the thinking check and goes back by itself if the new one fails; the idle engine stays installed and disabled. Then run `llm-compat.py` (0 FAIL expected). `flash-up.sh`, `flash-down.sh`, `m5-health.sh`, `m5-report.sh`, `log-trim.sh` and the System Monitor follow the engine. Upgrade Splash with `splash-upgrade.sh` (the `mlx-upgrade.sh` steps, then `llm-compat.py`); each upgrade script refuses to stop the engine that is not its own.
- Open WebUI changes need `OWUI_TOKEN`, an API key from an admin account: turn on API Keys in Settings → Authentication, create one in Settings → Profile, copy it, then in Terminal `export OWUI_TOKEN="$(pbpaste)" && pbcopy </dev/null`. The older `copy(localStorage.token)` no longer works: Open WebUI 0.14 deletes that entry at sign-in. `--no-owui` switches the servers only.
- Saved classic values (router valves, task model) and the replaced router code live in `~/.config/macllm-stack/`.
- First run: the pack is moved from `~/llm-trial` (left by `model-trial.sh` with `KEEP=1`) to `~/.mlx-serve/packs/` and linked as `~/.mlx-serve/models/qwen4-35b-a3b`, or downloaded there if it is gone.
- Known limits (Dec 6 tests): Qwen4 can spend the whole token cap reasoning on a fiddly image late in a long chat (clock turn passed 2 of 6 runs), and the 8-bit on mlx-serve missed a ~116K lookup among near-identical lines 3 of 6 times (UD-Q8_K_XL GGUF on Splash: 5 of 6). The System Monitor (monitor branch) and `m5-report.sh` follow the mode: one Qwen4 row, no Gemma.

## Daily operations

| Task | Command |
| --- | --- |
| Which mode, which servers | `~/bin/llm-stack.py status` |
| Switch mode / Qwen4 pack / engine | `~/bin/llm-stack.py qwen4` or `classic` (needs `OWUI_TOKEN`; `--dry-run` first); `llm-stack.py pack 8bit` or `4bit`; `llm-stack.py engine splash` or `mlx-serve` (no token needed) |
| Start / reload the models | `~/bin/flash-up.sh` (the current mode's mlx-serve agents, warm-up, checks) |
| Stop everything | `~/bin/flash-down.sh` (`STOP_MLX=0` keeps Flash, `STOP_GEMMA=0` keeps Gemma) |
| Is the model up? | `curl -s http://127.0.0.1:11234/health` (Qwen4 or Flash); classic Gemma `:11235/health` |
| Restart Flash only | `STOP_GEMMA=0 STOP_OWUI=0 ~/bin/flash-down.sh && OWUI_LABEL= ~/bin/flash-up.sh` (not `kickstart -k`: it does not reload a plist, `m5-operations.md` §2) |
| Restart Gemma only | `STOP_MLX=0 STOP_OWUI=0 ~/bin/flash-down.sh && OWUI_LABEL= ~/bin/flash-up.sh` |
| Logs | Qwen4 on Splash: `~/Library/Logs/splash-qwen4.log` (one `Started` line per request, with its effort and thinking). mlx-serve: `~/.mlx-serve/logs/mlx-serve-11234.log` (Qwen4 or Flash), `mlx-serve-11235.log` (Gemma); launchd output in `~/Library/Logs/mlx-serve-qwen4.log`, `mlx-serve.log`, `mlx-serve-gemma.log` |
| Metrics (tok/s, memory, TTFT) | Splash: `curl -s http://127.0.0.1:11234/status` (JSON) or `/metrics` (Prometheus). mlx-serve: `/metrics.json` on `:11234` (Flash) and `:11235` (Gemma) |
| Upgrade Open WebUI (with backup and rollback) | `~/bin/owui-upgrade.sh` |
| Upgrade mlx-serve (stop, upgrade, restart, re-pin; rollback by version) | `~/bin/mlx-upgrade.sh --check`, then `~/bin/mlx-upgrade.sh`; roll back by version, e.g. `~/bin/mlx-upgrade.sh 26.10.3` |
| Upgrade Splash (same steps, then `llm-compat.py`) | `~/bin/splash-upgrade.sh --check`, then `~/bin/splash-upgrade.sh`; roll back by version, e.g. `~/bin/splash-upgrade.sh 1.9.3`. Only while Qwen4 runs on Splash |
| Check every component for updates (read-only, installs nothing) | `~/bin/llm-updates.py`; `--install-weekly` runs it Mondays 09:00 with a notification |
| Upgrade Caddy (HTTPS test before and after, firewall entry) | `~/bin/caddy-upgrade.sh` |
| Benchmark (finds the server that serves the model) | `python3 ~/bin/llm-bench.py --model qwen4-35b-a3b` (classic: `flash-next`). `--model` is the model ID, not a version: an unknown ID falls back to `:11235` and fails |
| Benchmark at depth, with memory | `python3 ~/bin/llm-bench.py --model flash-next --long-ctx 28000 --mem` |
| Context sweep, labeled for A/B (v2) | `python3 ~/bin/llm-bench.py --model flash-next --sweep 16000,24000,30000 --label fa-on` |
| 1 vs 2 simultaneous requests (v2) | `python3 ~/bin/llm-bench.py --model flash-next --streams 2` |
| Saved runs (v2; each run is compared with the last one of the same model and label) | `python3 ~/bin/llm-bench.py --history` |
| Benchmark under combined load | add `--load-model gemma-4-26b-a4b-it-qat --load-image ~/Pictures/test.png` (each model is sent to its own server; pass `--url` / `--load-url` when two servers list the same ID) |
| Blind answer-quality comparison of two setups | `llm-compare.py run --label A --url …` per setup, then `llm-compare.py report A B` and open the page (prompts in `m5/tests/quality-prompts.md`; results stay in `~/llm-compare`) |
| Scored quality check, no judging (20 tasks: code, tools, JSON, answers, format) | `llm-compare.py grade --label A --url http://127.0.0.1:11234/v1 --runs 3` per setup, then `llm-compare.py grade-diff A B` (tasks in `m5/tests/graded-tasks.json`; model code runs in a sandbox, `--no-code` skips it). `--tier hard` runs 12 harder tasks meant to rank setups: ~28K and ~100K-token two-hop lookups, multi-step tool chains, harder code, exact arithmetic and puzzles (the ~100K task needs a context above Gemma's 32K). `--tier vision` sends 13 image tasks (bar and line charts, an invoice to total, a receipt to JSON, terminal, settings and process-list screenshots, code to run in your head, an exact serial number, counting, a grid, an analog clock, a flowchart); the PNGs are in `m5/tests/vision/`, drawn by `m5/tests/make-vision-images.py`. `--tier chat` runs one 12-turn conversation (~19K-token log, three images, recall across turns), graded per turn. `--tier long` runs two tasks on one generated ~100K-token codebase (implement a function whose rules are spread through it, with hidden tests; find a function still using a retired table). Every graded run saves each reply's reasoning tail and flags thinking loops (`[LOOP xN]`: the same passage 4+ times), and shows the prompt size for prompts over 20K tokens |
| Probe context, cache and effort | `python3 ~/bin/llm-probe.py --suite all` |
| Try a candidate MLX model, then remove it | `~/bin/model-trial.sh owner/repo`: downloads to `~/llm-trial/`, stops Gemma for headroom, serves the candidate on :11236, runs llm-bench and `grade` (base once, hard 3x), compares with Flash, then deletes the download and restarts Gemma (`KEEP=1` keeps it). About 30-45 min; Flash stays up. `ENGINE=mometal` builds and uses mometal (GPU-only) instead, `ENGINE=dankattn` builds DankAttn and serves its own pack format, `ENGINE=splash` installs Splash with Homebrew for the trial (needs `DRAFT_REPO`, its DFlash2 draft); `DRAFT_REPO=owner/repo` adds a DFlash drafter (mlx-serve, mometal). `TRIAL_TESTS=vision` runs only the vision tier (3 runs) and compares it with `gemma-vision`, `TRIAL_TESTS=chat` only the 12-turn chat against `mlx-26.12-chat`, `TRIAL_TESTS=long` only the ~100K codebase tasks against `mlx-26.12-long`; `TRIAL_TESTS=full` adds all three to bench, base and hard. GGUF repos run on Splash (mlx-serve takes them too, through its embedded llama.cpp or, with `TRIAL_MLX_GGUF=1`, its experimental MLX path, but neither loads Qwen4's UD-Q8_K_XL on 26.12.2 or 26.12.4: llama.cpp stops at `unknown pre-tokenizer type: 'qwen4'`, the MLX path at `MISSING WEIGHT: ...self_attn.k_proj.scales`): `TRIAL_INCLUDE="*Q8_0* *mmproj*"` downloads just those files, and the trial passes the GGUF with `--model-dir` and its BF16/F16/F32 projector with `--mmproj`. `TRIAL_LOOP_REPO=sliderforthewin/Looped-Qwen4-35B-A3B` adds Splash's `--loop-adapter` (middle layers run 2 or 3 times a token; `TRIAL_LOOP_MATCH` picks among several adapter folders) |
| Free the live model's memory for a big trial | `STOP_OWUI=0 ~/bin/flash-down.sh && ( ...model-trial.sh... ) ; ~/bin/flash-up.sh`: `STOP_OWUI=0` keeps Open WebUI running (chats fail until the model is back, but nothing needs sudo afterwards). Without it, `flash-up.sh` must restart Open WebUI with sudo; after a long run the cached password has expired and, if nobody types it, Open WebUI stays down and Caddy answers 502 (Dec 23). `flash-up.sh` now says so and exits 1 |
| Free space left by a deleted Hugging Face model | `hf-cache-orphans.py` (report), then `--delete` |
| Compare probe runs | `python3 ~/bin/llm-probe.py --summary llm-probe-history.csv` |
| Memory per model | `memory_mb` in each server's `/metrics.json` |
| Watch Gemma requests | `tail -f ~/.mlx-serve/logs/mlx-serve-11235.log` |
| Copy a persona setting to sibling personas | `owui-sync-flash.sh` (report → dry run → `DRY_RUN=0`) |
| Fix one line in every persona's system prompt | `owui-prompt-lines.py` (report), then `--apply`; rules in `~/.config/owui-prompt-lines.json` (example in `m5/config/`) |
| Same for your personal system prompt (Settings → General, `ui.system`) | `owui-prompt-lines.py --user`, then `--user --apply`; reload every open Open WebUI tab right after, or a stale tab can save the old prompt back |
| Open WebUI model connections and tool servers | `llm-stack.py connections` (needs `OWUI_TOKEN`): disables the Gemma `:11235` connection in qwen4 mode (enables it in classic; mode switches do this too) and lists every connection and tool server (Integrations -> Machines, read from Open WebUI's database) with whether it answers. An enabled connection to a stopped server shows as `Cannot connect to host` in `serve.stdout.log` on every model-list refresh |
| Does a server behave as the stack expects? | `llm-compat.py [--url … --model …]` (read-only, ~2 min): model id and the `qwen4-35b-a3b` alias, thinking off/on and effort, tool calls (streamed and not, plus the follow-up), images, streaming usage, `max_tokens`, two requests at once, `/health` and `/metrics.json`. `TRIAL_TESTS=compat model-trial.sh …` runs it against a trial server |
| Energy per 1K tokens | `llm-energy.py` (about 3 min, nothing else using the model): idle power, then decode (3 x up to 3,000 tokens) and prefill (3 x ~30K-token prompts), sampled back to back through the monitor's `run-powermetrics` grant. Prints Wh per 1K tokens total and above idle. CPU + GPU + ANE only: no DRAM, SSD, fans or PSU losses |
| Trim logs that never rotate | `log-trim.sh` (daily 03:17 from `com.$USER.log-trim`): Open WebUI `serve.stdout.log` / `serve.stderr.log`, Caddy, `macmonitor.err` and the mlx-serve launchd outputs; over 20 MB each is copied to `.1.gz` (4 kept) and emptied in place. `--dry-run` first; output in `~/Library/Logs/log-trim.log` |
| Sync Open WebUI memories with the system profile | `owui-memories.py` (report), then `--apply` (also deletes memories under the doc's "Retired keys"); `--list`, `--delete ID`. Source: "Open WebUI memory text" in `m5/docs/M5_MAX_SYSTEM_PROFILE.md` |
| Re-sort dropdown | `~/bin/owui-sort-models.sh` |
| See where Auto would send a message | `/route <message>` in a throwaway Auto chat |
| Restart HTTPS front end after editing `/opt/homebrew/etc/Caddyfile` | `brew services restart caddy` |
| CA root to install on a new device | `/opt/homebrew/var/lib/caddy/pki/authorities/local/root.crt` |

## Repo layout

| Path | Contents |
| --- | --- |
| `m5/bin/` | Scripts linked into `~/bin` by `install.sh` |
| `m5/launchd/qwen4/` | Qwen4 server templates (mlx-serve and Splash), rendered and loaded only by `llm-stack.py qwen4` and `engine` (a subfolder, so `install.sh --launchd` never loads them beside Flash) |
| `m5/launchd/` | LaunchAgent templates rendered by `install.sh --launchd`: `com.$USER.flash-up` (login script), `com.$USER.mlx-serve` (Flash server), `com.$USER.mlx-serve-gemma` (Gemma server), `com.$USER.m5-health-watch` (runs `m5-health-watch.sh` every 15 min, which also runs `m5-drift.sh`; logs only when a problem appears or clears), `com.$USER.m5-airplay-log` (runs `m5-airplay-log.sh` every minute; logs connections to the AirPlay Receiver ports) |
| `m5/openwebui/` | Open WebUI functions (router, filter) |
| `m5/config/` | Env templates; copy to `~/.config/` and fill in (never commit the filled-in file) |
| `m5/docs/` | Host-specific notes, M5 Max only: `HANDOFF.md` (start here), system profile, Auto Router policy, mlx-serve switch plan, local HTTPS, operations notes (pass criteria, launchd rules, drift harness, patch and two-chat discipline) |
| `m5/tests/` | Fixed prompts for end-to-end comparisons (Test 1), the 10-prompt quality set and the graded tasks for `llm-compare.py`, and the vision tier's images (`vision/`, drawn by `make-vision-images.py`) |
| `gemma/` | Generic Gemma 4 builds for other M-series Studios (houdini account, friends-and-family hosting): installer, up/down scripts, rebuild scripts (preflight, Golden Gate upgrade, bootstrap, verify), runbook, Open WebUI memory text. See `gemma/README.md`; none of the M5 stack applies there |
| `docs/images/` | Diagram and efficiency chart |
| `CHANGELOG.md` | Dated history of changes and measured results |

Install or update on the Mac: `./install.sh` (dry run), then `./install.sh --apply` (add `--launchd` to install or update the LaunchAgents; a changed mlx-serve agent restarts its model).

## Never commit

Model weights, `~/open-webui-data`, Open WebUI exports or backups (they contain chats, memories and personal prompts), tokens, API keys, AWS credentials. `.gitignore` covers the common cases.

## Gotchas

- HTTPS: `ERR_SSL_PROTOCOL_ERROR` means HTTPS went to a plain HTTP port (8080 / 9090); use 8443 / 9443. A `.local` name that fails while the IP works means the client is on the other subnet (see `m5/docs/m5-max-https.md`).

- zsh: `#` is not a comment in pasted commands, `<placeholder>` text is read as a redirect, and `echo` turns `\n` inside JSON into real newlines; read JSON files with `jq` directly.
- Thinking default: mlx-serve up to 26.12.2 thought only when a request sent `chat_template_kwargs` `{"enable_thinking": true}`; on 26.12.6 with Qwen4 a request without a setting thinks (the template's default, high effort). Every caller should say which it wants: the router and personas do, and Open WebUI's tasks use the `qwen4-tasks` model (thinking off, 2048-token cap; `llm-stack.py valves`).
- mlx-serve binds to `0.0.0.0` (the whole LAN) by default; both LaunchAgents pass `--host 127.0.0.1`. Check with `lsof -nP -iTCP:11234-11235 -sTCP:LISTEN`.
- Hugging Face cache: model files live in the shared `~/.cache/huggingface/hub/blobs/`, and each `models--*` folder only links into it. Deleting a model's folder frees nothing; run `hf-cache-orphans.py` afterwards (Nov 3: 73.7 GB left behind by the iQ pack).
- mlx-serve is pinned (`brew pin mlx-serve`). Upgrade on purpose: unpin, upgrade, `llm-bench.py --label mlx-prod` (flags drops over 7%), pin again.
- A newer mlx-serve can be tried before upgrading: unpack the release's `mlx-serve-bin-macos-arm64.tar.gz` into `~/llm-trial/` (keep the binary beside its files) and run `model-trial.sh` with `SERVE_BIN=<that mlx-serve>`; production stays on the pinned build. Skip 26.12.3: it read wrong KV-cache values for Qwen4 on long prompts reusing a cached prefix (fixed in 26.12.4).
- Gemma 4 on mlx-serve can't batch two requests (they take turns), and every image becomes 256 tokens (scaled to 768×768). `top`'s "used" includes file cache (the 30 GB n-gram table); wired is ~18 GB idle and ~88-102 GB while Flash is working.
- Open WebUI valves: click "Custom" to flip a valve back to Default; saved valve values survive a function code update.
- launchctl: wait ~5 s after `bootout` before `bootstrap`.
- Folders: `~/ZuulRulez` stays on MacLLM (`~/bin` links point into it; never `git checkout` there). Monitor work goes in `~/ZuulRulez-monitor` (git worktree).
