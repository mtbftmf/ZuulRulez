#!/usr/bin/env python3
"""
Mac Studio System Monitor
Run: python3 mac_monitor.py
Requirements: pip3 install psutil Pillow flask --break-system-packages
Background image: MONITOR_BG_IMAGE in ~/.config/macmonitor.env (default ~/.local/bin/TxtSysMonBkgd.webp)
Web dashboard: https://<studio-hostname>.local:9443 (loopback bind; direct :9090 is closed)
"""

import tkinter as tk
import sys
import subprocess
import threading
import psutil
import re
import time
import os
import json
import signal
import statistics
import logging
import urllib.request
import urllib.error
from PIL import Image, ImageDraw, ImageTk
from flask import Flask, jsonify, render_template_string

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("mac_monitor")

# ── Config ───────────────────────────────────────────────────────────────────
# Machine-specific values come from the env file named by MONITOR_ENV_FILE (set in the
# LaunchDaemon plist) or ~/.config/macmonitor.env. Variables already set win.
def _load_env_file():
    path = os.environ.get("MONITOR_ENV_FILE") or os.path.expanduser("~/.config/macmonitor.env")
    try:
        with open(path) as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    except OSError:
        pass

def _env_path(name, default):
    return os.path.expanduser(os.environ.get(name) or default)

_load_env_file()

UPDATE_MS       = 5000
PM_INTERVAL     = 5
TPS_GRAPH_SCALE = 200.0     # 200 t/s = 100% of graph (q4 on Splash ~170; mlx-serve: g4 ~142, fls ~93, q4 ~143)
WIN_WIDTH       = 360
WIN_HEIGHT      = 455       # 12 stat rows + taller graph
STATS_HEIGHT    = 290
GRAPH_HEIGHT    = 160
STATS_WIDTH     = 160
MINI_WIDTH      = 130   # vertical mini strip width
MINI_ROW_H      = 22    # height per stat row in mini strip
FONT_FAMILY     = "Courier"
FONT_SIZE       = 11
TITLE_SIZE      = 9
BORDER_COLOR    = "#ff6eb4"
BG_COLOR        = "#08080f"
BG_IMAGE        = _env_path("MONITOR_BG_IMAGE", "~/.local/bin/TxtSysMonBkgd.webp")
IMG_CROP_LEFT   = 0.38
HISTORY_FILE    = _env_path("MONITOR_HISTORY_FILE", "~/.local/bin/mem_history.json")
PEAKS_FILE      = _env_path("MONITOR_PEAKS_FILE",   "~/.local/share/macmonitor_peaks.json")
PEAKS_SCHEMA    = 3  # bump when stored semantics change
STATE_FILE      = _env_path("MONITOR_STATE_FILE", "~/.local/bin/monitor_state.json")
MAX_HISTORY     = 25920
GRAPH_WINDOW    = 36000     # 10h desktop window (web JS uses its own WS=129600)
WEB_PORT        = 9090
EFF_GRAPH_SCALE = 10.0      # 10 tok/s/W = 100% of graph; at 141 t/s / 49W = 2.9 tok/s/W = 29%
# Model rows follow the MacLLM stack mode (~/.config/macllm-stack/mode, written by llm-stack.py):
#   classic: Gemma 4 on :11235 (💎) and Flash-Next on :11234 (🌩)
#   qwen4:   Qwen4-35B-A3B alone on :11234 (MONITOR_Q4_ICON, default 🌪); no Gemma row
# Rows are fixed at start-up; when the mode file changes, the monitor saves history and peaks and
# restarts itself (same PID, os.execv) with the new rows. Peaks are per row key, so Qwen4 ("q4")
# never overwrites Flash's ("fls").
STACK_MODE_FILE = _env_path("MONITOR_STACK_MODE_FILE", "~/.config/macllm-stack/mode")
# Which server runs Qwen4 in qwen4 mode (~/.config/macllm-stack/engine, written by llm-stack.py engine):
#   mlx-serve (default; GET /metrics.json) or splash (GET /status, see _splash_poll_one). A change of engine
#   restarts the monitor like a change of mode.
STACK_ENGINE_FILE = _env_path("MONITOR_STACK_ENGINE_FILE", "~/.config/macllm-stack/engine")
Q4_ICON         = os.environ.get("MONITOR_Q4_ICON", "🌪")


def stack_mode():
    try:
        with open(STACK_MODE_FILE) as f:
            return f.read().strip() or "classic"
    except OSError:
        return "classic"


def stack_engine():
    try:
        with open(STACK_ENGINE_FILE) as f:
            return f.read().strip() or "mlx-serve"
    except OSError:
        return "mlx-serve"


def model_rows(mode):
    """[(row key, mlx-serve base URL, icon, STAT_COLORS key)] for a stack mode; all localhost-only."""
    if mode == "qwen4":
        return [("q4", os.environ.get("MONITOR_Q4_URL", "http://127.0.0.1:11234"), Q4_ICON, "Q4")]
    return [("g4",  os.environ.get("MONITOR_G4_URL",  "http://127.0.0.1:11235"), "💎", "G4"),
            ("fls", os.environ.get("MONITOR_FLS_URL", "http://127.0.0.1:11234"), "🌩", "FLS")]


BOOT_MODE   = stack_mode()
BOOT_ENGINE = stack_engine()
MODEL_ROWS  = model_rows(BOOT_MODE)
MLX_SERVERS = {key: url for key, url, _icon, _ck in MODEL_ROWS}   # row key -> mlx-serve base URL
MINI_ROWS   = 4 + len(MODEL_ROWS)   # MEM + GPU + SWP + model rows + restore arrow
MLX_POLL_INTERVAL = 5       # seconds between mlx-serve metrics polls
MLX_PEAK_MIN_TOK  = 256     # a completion must emit at least this many tokens to set the
                            # lifetime peak. Warmup repeat_token runs hit ~165 tok/s on a
                            # tiny output off the n-gram table and pinned fls at 164.9
                            # against a lifetime mean of 83.5 (measured 2026-11-15).
MLX_LIVE_WINDOW   = 8       # min span (s) for a live t/s sample; must exceed the ~2.5 s
                            # flush period of gauges.generation_tokens_live or the reading
                            # is quantization, not throughput (measured 2026-11-15)

MEM_DELTA_SAMPLES = 6
SWP_DELTA_SAMPLES = 12

# ── Precompiled regex ─────────────────────────────────────────────────────────
SWP_USED_RE  = re.compile(r"used\s*=\s*([\d.]+)M")
SWP_TOTAL_RE = re.compile(r"total\s*=\s*([\d.]+)M")
GPU_RE       = re.compile(r"GPU HW active residency:\s*([\d.]+)%")
CPU_PWR_RE   = re.compile(r"^Combined Power \(CPU \+ GPU \+ ANE\):\s*([\d.]+)\s*mW", re.MULTILINE)
CPU_FREQ_RE  = re.compile(r"(?:CPU \d+ frequency):\s*([\d.]+)\s*MHz")
CPU_PFREQ_RE = re.compile(r"P0-Cluster HW active frequency:\s*([\d.]+)\s*MHz")
THERMAL_RE   = re.compile(r"Current pressure level:\s*(\w+)")

# ── 508-compliant label colors (all ≥4.5:1 on #08080f) ───────────────────────
# GPU: #006666 was 2.94:1 (FAIL) → #00b4b4 (7.78:1)
# SSD: #ff4500 was 5.23:1 → #ff6633 (6.84:1, warmer)
# delta grey: #555555 was 2.68:1 (FAIL) → #aaaaaa (8.59:1)
# grid labels: #444466 was 2.15:1 (FAIL) → #7777aa (4.76:1)
STAT_COLORS = {
    "USE": "#ff6eb4",   # 7.74:1
    "RAM": "#00bfff",   # 9.41:1
    "MEM": "#ffffff",   # 18.6:1
    "SSD": "#ff6633",   # 6.84:1
    "GHz": "#c084fc",   #  8.21:1  purple — distinct from GPU teal
    "GPU": "#b4b4bc",   # 7.4:1   light grey stat text (graph line is dark slate — intentional divergence)
    "PWR": "#ffd700",   # 14.23:1
    "SWP": "#ff8c00",   # 8.56:1
    "THM": "#00e676",   # 11.96:1
    "EFF": "#88aaff",   # 8.78:1
    "G4":  "#ffffff",   #  white — Gemma t/s (brightest on dark bg)
    "FLS": "#e57ce5",   #  light magenta — Flash t/s (matches graph TPS line)
    "Q4":  "#e57ce5",   #  light magenta — Qwen4 t/s, the one model in qwen4 mode (matches graph TPS line)
}

PRESSURE_COLORS = {"Green": "#00e676", "Yellow": "#ffd600", "Red": "#ff1744"}
THERMAL_COLORS  = {
    "Nominal": "#00e676", "Fair": "#ffd600",
    "Serious": "#ff8c00", "Critical": "#ff1744", "…": "#ffffff",
}

# ── Graph line colors as PIL-compatible RGB tuples (all ≥3:1 on #08080f) ─────
GRAPH_COLORS = {
    "mem_green":  (0,   230, 118),   # 11.96:1
    "mem_yellow": (255, 214,   0),   # 14.14:1
    "mem_red":    (255,  68,  68),   #  5.86:1
    "gpu":        (58, 68, 80),      #  dark slate — background band, no wash-out
    "swp":        (255, 100,   0),   #  7.08:1  distinct orange (was same red as mem_red)
    "delta":      (80,  80,  95),    #  3.2:1   dimmed — spike context only
    "eff":        (80,  100, 180),   #  3.42:1  muted blue-grey (context line, not primary)
    "tps":        (229, 124, 229),   #  light magenta — primary TPS trace
    "grid":       (26,   26,  42),   #  decorative — contrast not required
    "label":      (119, 119, 170),   #  4.76:1  (was 68,68,102 — FAIL 2.15:1)
}

# ── Shared state ─────────────────────────────────────────────────────────────
_state       = {}
_mem_min     = None
_mem_max     = None
_mem_history = []
_gpu_history = []
_swp_history = []
_eff_history = []
_tps_history = []
_pwr_history = []
_thm_history = []
_state_lock  = threading.Lock()
_max_tps     = {}          # lifetime peak decode t/s per model key since daemon start
_max_tps_ts  = {}          # when each per-model peak was set; key absent/null = predates schema 3
_tps_recent  = {}          # last 20 solo decode rates per key; feeds peak plausibility guard
_max_pwr_mw  = None
_max_pwr_ts  = None        # lifetime peak CPU power mW since daemon start


# ── History helpers ───────────────────────────────────────────────────────────

def _prune_history(history, now):
    cutoff = now - GRAPH_WINDOW
    while history and history[0][0] < cutoff:
        history.pop(0)
    if len(history) > MAX_HISTORY:
        del history[:-MAX_HISTORY]


def _recent_rate_median(key):
    """Median of the last 20 solo decode rates; None until 5 samples exist.

    Peak plausibility guard support: every recorded boundary tear ran 1.5-2x
    above its neighborhood; the median of recent solo rates is robust to the
    occasional tear that reaches the publication path."""
    recent = _tps_recent.get(key) or []
    return statistics.median(recent) if len(recent) >= 5 else None


def _load_history():
    global _mem_min, _mem_max
    try:
        if os.path.exists(HISTORY_FILE):
            with open(HISTORY_FILE, 'r') as f:
                data = json.load(f)
            cutoff = time.time() - GRAPH_WINDOW
            if isinstance(data, dict):
                _mem_history.extend((ts, v) for ts, v in data.get("history",     []) if ts > cutoff)
                _gpu_history.extend((ts, v) for ts, v in data.get("gpu_history", []) if ts > cutoff)
                _swp_history.extend((ts, v) for ts, v in data.get("swp_history", []) if ts > cutoff)
                _eff_history.extend((ts, v) for ts, v in data.get("eff_history", []) if ts > cutoff)
                _tps_history.extend((ts, v) for ts, v in data.get("tps_history", []) if ts > cutoff)
                _pwr_history.extend((ts, v) for ts, v in data.get("pwr_history", []) if ts > cutoff)
                _thm_history.extend((ts, v) for ts, v in data.get("thm_history", []) if ts > cutoff)
                _mem_min = data.get("min")
                _mem_max = data.get("max")
            else:
                _mem_history.extend((ts, v) for ts, v in data if ts > cutoff)
    except Exception as e:
        log.warning("_load_history error: %s", e)


def _save_history():
    try:
        with open(HISTORY_FILE, 'w') as f:
            json.dump({
                "history":     _mem_history, "min": _mem_min, "max": _mem_max,
                "gpu_history": _gpu_history, "swp_history": _swp_history,
                "eff_history": _eff_history, "tps_history": _tps_history, "pwr_history": _pwr_history,
                "thm_history": _thm_history,
            }, f)
    except Exception as e:
        log.warning("_save_history error: %s", e)


def _save_window_state(x, y, minimized):
    try:
        data = {}
        if os.path.exists(STATE_FILE):
            with open(STATE_FILE, 'r') as f:
                data = json.load(f)
        if minimized:
            data["mini_x"] = x; data["mini_y"] = y; data["minimized"] = True
        else:
            data["x"] = x; data["y"] = y; data["minimized"] = False
        with open(STATE_FILE, 'w') as f:
            json.dump(data, f)
    except Exception as e:
        log.warning("_save_window_state error: %s", e)


def _load_window_state():
    try:
        if os.path.exists(STATE_FILE):
            with open(STATE_FILE, 'r') as f:
                return json.load(f)
    except Exception as e:
        log.warning("_load_window_state error: %s", e)
    return {"x": None, "y": None, "mini_x": None, "mini_y": None, "minimized": False}


def _sigterm_handler(signum, frame):
    _save_history()
    raise SystemExit(0)


def _parse_vm_stat(vm_output):
    values = {}
    for line in vm_output.splitlines():
        parts = line.split(':')
        if len(parts) != 2:
            continue
        key = parts[0].strip()
        num = ''.join(ch for ch in parts[1] if ch.isdigit())
        if num:
            values[key] = int(num)
    return values


# ── mlx-serve metrics (Gemma and Flash, or Qwen4 alone) ───────────────────────
#
# Each model runs in its own mlx-serve (LM Studio was removed Nov 3, 2026); MODEL_ROWS lists them.
# Per server, from GET /metrics.json every MLX_POLL_INTERVAL seconds:
#   decode t/s = Δhistograms.output_tokens.sum / Δhistograms.decode_time_seconds.sum
#                (requests finished since the last poll)
#   live t/s   = Δgauges.generation_tokens_live over a rolling >=MLX_LIVE_WINDOW span,
#                while gauges.requests_running > 0. The gauge is cumulative but does NOT
#                advance per token: it flushes in lumps of ~220 tokens every 2.0-2.55 s
#                (llm-rate-probe.py, 2026-11-15), so a short-interval division is meaningless.
#                This value is BOX AGGREGATE across requests_running streams; decode t/s
#                above is per stream. Do NOT add counters.generation_tokens_total, that
#                double-counts, and do NOT feed _max_tps from this value.
# Each finished-request reading is also added to the graph's TPS line.

def _mlx_fetch_json(url):
    """GET a JSON document; return it parsed, or None on any error."""
    try:
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=3) as resp:
            return json.loads(resp.read().decode())
    except Exception:
        return None


def _record_solo_rate(key, st, tps, d_out, d_cnt, now):
    """A per-stream rate from one stream: shown as decode t/s, added to the graph, and offered as a
    lifetime peak (at least MLX_PEAK_MIN_TOK tokens, not torn across completions, not wild)."""
    st["decode_tps"], st["decode_ts"] = tps, now
    if d_out >= MLX_PEAK_MIN_TOK:
        med = _recent_rate_median(key)
        torn = d_cnt >= 2
        wild = med is not None and tps > 1.3 * med
        if torn or wild:
            log.warning("peak guard %s: rejected %.4f tok/s "
                     "(d_out=%d d_cnt=%s median=%s)",
                     key, tps, int(d_out), int(d_cnt), med)
        elif tps > _max_tps.get(key, 0):
            _max_tps[key] = tps
            # Stamp only when the float wins — same rule proven for
            # max_pwr_ts: a save-stamp is not a peak timestamp.
            _max_tps_ts[key] = time.strftime("%Y-%m-%dT%H:%M:%S")
        _save_peaks()
    with _state_lock:
        _tps_history.append((now, tps))
        _tps_recent.setdefault(key, []).append(tps)
        del _tps_recent[key][:-20]
        _prune_history(_tps_history, now)


SPLASH_MIN_SPAN_S = 2.0   # a finished request's observed decode span must be at least this long to count
SPLASH_POLL_INTERVAL = 1  # seconds; /status is one local JSON read, and a 9 s reply needs several sightings


def _splash_poll_one(key, base_url, prev, now):
    """One poll of a Splash server (GET /status). Splash has no /metrics.json; /status lists each active
    request with its phase, generated_tokens and age_ms. Rates are taken on the ENGINE's clock, Δgenerated_tokens
    over Δage_ms of the same request, never on the poll clock: the first version (Jan 1) divided by the time
    between polls and read 195 then 145 on one ~170 tok/s reply, and set a 235 peak.
      live t/s   = Σ Δgenerated/Δage over requests decoding at both polls (box aggregate); n= their count.
                   Shown while requests run, like mlx-serve's live rate.
      decode t/s = one request's whole observed decode span, published when it finishes: (last - first
                   generated) / (last - first age), only if it was the only request at every poll and the span
                   is at least SPLASH_MIN_SPAN_S. This is what feeds the graph and the peak guards.
    Without age_ms (an older Splash) the poll clock is used instead."""
    st = _state.setdefault("mlx", {}).setdefault(key, {})
    status = _mlx_fetch_json(f"{base_url}/status")
    if status is None:
        st["up"] = False
        st["running"] = 0
        return {}
    now = time.time()
    st["up"] = True
    active = status.get("active_requests") or []
    st["running"] = len(active)
    track = dict(prev.get("track") or {})   # id -> {gen0, t0, gen, t, solo}
    seen = set()
    live, streams = 0.0, 0
    for r in active:
        rid = r.get("id")
        if rid is None or r.get("phase") != "decode":
            continue
        seen.add(rid)
        gen = int(r.get("generated_tokens") or 0)
        t = float(r["age_ms"]) / 1000.0 if r.get("age_ms") is not None else now
        tr = track.get(rid)
        if tr is None:
            track[rid] = {"gen0": gen, "t0": t, "gen": gen, "t": t, "solo": len(active) == 1}
            continue
        dgen, dt = gen - tr["gen"], t - tr["t"]
        if dgen > 0 and dt > 0:
            live += dgen / dt
            streams += 1
        tr.update(gen=gen, t=t, solo=tr["solo"] and len(active) == 1)
    if streams:
        st["live_tps"], st["live_ts"], st["live_streams"] = live, now, streams
    for rid in [i for i in track if i not in seen]:   # finished (or left decode): publish its whole span
        tr = track.pop(rid)
        d_out, span = tr["gen"] - tr["gen0"], tr["t"] - tr["t0"]
        if tr["solo"] and d_out > 0 and span >= SPLASH_MIN_SPAN_S:
            _record_solo_rate(key, st, d_out / span, d_out, 0, now)
    return {"track": track, "ts": now}


def _mlx_poll_one(key, base_url, prev, now):
    """One poll of one server. Updates _state["mlx"][key]; returns the new prev dict."""
    st = _state.setdefault("mlx", {}).setdefault(key, {})
    metrics = _mlx_fetch_json(f"{base_url}/metrics.json")
    if metrics is None:
        st["up"] = False
        st["running"] = 0
        return {}                       # clean delta after a restart
    now = time.time()   # re-stamp AFTER the fetch: dt must span the gap between gauge
                        # reads, not between loop starts. A slow fetch here otherwise
                        # inflates live t/s by (true_gap / dt), up to 3s/5s = 1.6x.
    st["up"] = True
    histograms = metrics.get("histograms", {})
    gauges     = metrics.get("gauges", {})
    out_sum  = float(histograms.get("output_tokens", {}).get("sum", 0))
    out_cnt  = float(histograms.get("output_tokens", {}).get("count", 0))
    dec_sum  = float(histograms.get("decode_time_seconds", {}).get("sum", 0))
    gen_live = float(gauges.get("generation_tokens_live", 0))
    running  = float(gauges.get("requests_running", 0))
    st["running"] = running
    if prev:
        # Guard on Δdecode time > 0, not Δcount: some builds don't bump count reliably.
        d_out = out_sum - prev["out_sum"]
        d_dec = dec_sum - prev["dec_sum"]
        d_cnt = out_cnt - prev["out_cnt"] if "out_cnt" in prev else 0
        if d_out > 0 and d_dec > 0:
            tps = d_out / d_dec
            # d_out/d_dec is a weighted mean over every completion that landed in this
            # interval, and /metrics.json is rendered family-by-family rather than from a
            # snapshot: a poll between the output_tokens write and the decode_time_seconds
            # write sees two completions' tokens against one completion's decode time and
            # the ratio doubles. Recorded fls 111.64 (= 2 x 55.8, the measured two-up
            # per-stream rate) and the purged 164.86 (= 2 x 82.4, lifetime mean 83.5).
            # A per-stream rate is only defined for one stream, so only a solo interval
            # may publish it. Concurrency is visible as the live ~N n= readout instead.
            if max(running, float(prev.get("running") or 0)) <= 1:
                _record_solo_rate(key, st, tps, d_out, d_cnt, now)
        samples = list(prev.get("samples") or [])
        if running > 0:
            samples.append((now, gen_live, int(running)))
            base = 0
            for i, (ts, _g, _r) in enumerate(samples):
                if ts < now - MLX_LIVE_WINDOW:
                    base = i
            window = samples[base:]
            base_ts, base_gen = window[0][0], window[0][1]
            span = now - base_ts
            if span >= MLX_LIVE_WINDOW and gen_live >= base_gen:
                live = (gen_live - base_gen) / span
                if live > 0:
                    st["live_tps"], st["live_ts"] = live, now
                    # mean concurrency over the sampled span. An instantaneous label read
                    # "n=1" on a span that was mostly two-up (measured 2026-11-15).
                    st["live_streams"] = max(1, int(round(
                        sum(r for _t, _g, r in window) / len(window))))
            samples = window
        else:
            samples = []
    else:
        samples = []
    return {"out_sum": out_sum, "out_cnt": out_cnt, "dec_sum": dec_sum, "gen_live": gen_live,
            "ts": now, "running": running, "samples": samples}


def _mlx_metrics_loop():
    """Poll every server in MLX_SERVERS; a failure on one never stops the others."""
    prev = {key: {} for key in MLX_SERVERS}
    while True:
        now = time.time()
        for key, url in MLX_SERVERS.items():
            try:
                poll = _splash_poll_one if (BOOT_ENGINE == "splash" and key == "q4") else _mlx_poll_one
                prev[key] = poll(key, url, prev[key], now)
            except Exception as e:
                log.warning("mlx poll %s error: %s", key, e)
                prev[key] = {}
        time.sleep(SPLASH_POLL_INTERVAL if BOOT_ENGINE == "splash" else MLX_POLL_INTERVAL)


def get_model_display(key, compact=False):
    """t/s text for a model row: live rate with "~" while generating, else the last
    finished request's decode rate (kept 1 h), else "—". Appends lifetime-max.
    compact=True drops the peak and the decimals: the mini strip is MINI_WIDTH (130 px)
    and "~112.5n2/112" did not read at a glance. compact=False keeps everything.
    The peak is a SOLO-stream maximum; concurrency shows only in the live n= field."""
    st  = _state.get("mlx", {}).get(key, {})
    now = time.time()
    if not st.get("up"):
        return "—"
    mx = _max_tps.get(key)
    max_str = f"/{mx:.0f}" if mx else ""
    if st.get("running", 0) > 0 and st.get("live_tps") and now - st.get("live_ts", 0) < MLX_POLL_INTERVAL * 3:
        n = int(st.get("live_streams") or st.get("running") or 0)
        if compact:
            return f"~{st['live_tps']:.0f} n{n}"    # strip: peak omitted, no decimals
        return f"~{st['live_tps']:.1f} n={n}{max_str}"   # gauge flushes; never better than ~25%
    if st.get("decode_tps") and now - st.get("decode_ts", 0) < 3600:
        if compact:
            return f"{st['decode_tps']:.0f}"
        return f"{st['decode_tps']:.1f}{max_str}"
    return "—"


def get_model_color(key, stat_key):
    """Bright while generating or within an hour of the last request; grey when the
    server is up but idle; dark when the server is down."""
    st  = _state.get("mlx", {}).get(key, {})
    if not st.get("up"):
        return "#444455"
    if st.get("running", 0) > 0 or (st.get("decode_tps") and time.time() - st.get("decode_ts", 0) < 3600):
        return STAT_COLORS[stat_key]
    return "#777799"


def get_mem_pressure_color():
    """
    MEM row color from kernel memorystatus_vm_pressure_level:
    1=normal (green), 2=warn (yellow), 4=critical (red).
    Falls back to avail_pct threshold if sysctl fails.
    """
    try:
        out = subprocess.check_output(
            ["sysctl", "kern.memorystatus_vm_pressure_level"],
            text=True, timeout=2,
        )
        level = int(out.split(":")[-1].strip())
        if level >= 4:
            return PRESSURE_COLORS["Red"]
        if level >= 2:
            return PRESSURE_COLORS["Yellow"]
        return PRESSURE_COLORS["Green"]
    except Exception:
        # fallback: avail_pct threshold
        with _state_lock:
            a = _state.get("mem_avail_pct", 100)
        return PRESSURE_COLORS["Green"] if a > 20 else PRESSURE_COLORS["Yellow"] if a > 5 else PRESSURE_COLORS["Red"]


# ── Background data collection thread ────────────────────────────────────────

def _data_loop():
    global _mem_min, _mem_max
    pm_cmd = ["sudo", "/usr/local/bin/run-powermetrics"]
    while True:
        try:
            result = subprocess.run(pm_cmd, capture_output=True, text=True, timeout=PM_INTERVAL + 5)
            out = result.stdout
            if not out:
                log.warning("powermetrics returned empty output")
                time.sleep(PM_INTERVAL)
                continue

            m = GPU_RE.search(out)
            if m: _state["gpu_residency"] = float(m.group(1))
            m = CPU_PWR_RE.search(out)
            if m:
                _state["cpu_power_mw"] = float(m.group(1))
                global _max_pwr_mw
                new_pwr = max(_max_pwr_mw or 0, _state["cpu_power_mw"])
                if new_pwr > (_max_pwr_mw or 0):
                    _max_pwr_mw = new_pwr
                    global _max_pwr_ts
                    _max_pwr_ts = time.strftime("%Y-%m-%dT%H:%M:%S")
                    _save_peaks()
                _now_pwr = time.time()
                _pwr_history.append((_now_pwr, _state["cpu_power_mw"]))
                _prune_history(_pwr_history, _now_pwr)
            m = CPU_PFREQ_RE.search(out) or CPU_FREQ_RE.search(out)
            if m: _state["cpu_ghz"] = float(m.group(1)) / 1000
            m = THERMAL_RE.search(out)
            if m:
                _state["thermal"] = m.group(1)
                _now_thm = time.time()
                with _state_lock:
                    _thm_history.append((_now_thm, m.group(1)))
                    _prune_history(_thm_history, _now_thm)

            pct = _state.get("gpu_residency")
            if pct is not None:
                now = time.time()
                with _state_lock:
                    _gpu_history.append((now, pct))
                    _prune_history(_gpu_history, now)

            gpu = _state.get("gpu_residency")
            mw  = _state.get("cpu_power_mw")
            if mw is not None and mw >= 5000:
                now = time.time()
                with _state_lock:
                    _mlx = _state.get("mlx", {})
                    _combined = sum(
                        st["decode_tps"] for st in _mlx.values()
                        if st.get("decode_tps") and now - st.get("decode_ts", 0) <= 30
                    )
                    if _combined > 0:
                        _win = [w for t, w in _pwr_history if now - t <= 30][-6:]
                        _avg_w = sum(_win) / len(_win) / 1000 if _win else mw / 1000
                        _eff_history.append((now, _combined / _avg_w))
                    _prune_history(_eff_history, now)

        except Exception as e:
            log.warning("powermetrics error: %s", e)
            time.sleep(PM_INTERVAL)
            continue

        try:
            vals = _parse_vm_stat(subprocess.check_output(["vm_stat"], text=True))
            free = vals.get("Pages free", 0); inact = vals.get("Pages inactive", 0)
            spec = vals.get("Pages speculative", 0); wired = vals.get("Pages wired down", 0)
            act  = vals.get("Pages active", 0); comp = vals.get("Pages occupied by compressor", 0)
            total = free + inact + spec + wired + act + comp
            if total > 0:
                avail_pct = (free + inact + spec) / total * 100
                used_pct  = 100 - avail_pct
                now = time.time()
                with _state_lock:
                    if _mem_min is None or used_pct < _mem_min: _mem_min = used_pct
                    if _mem_max is None or used_pct > _mem_max: _mem_max = used_pct
                    _mem_history.append((now, used_pct))
                    _prune_history(_mem_history, now)
                    _state["mem_used_pct"]  = used_pct
                    _state["mem_avail_pct"] = avail_pct
        except Exception as e:
            log.warning("vm_stat error: %s", e)

        try:
            sw = subprocess.check_output(["sysctl", "vm.swapusage"], text=True)
            mu = SWP_USED_RE.search(sw); mt = SWP_TOTAL_RE.search(sw)
            if mu and mt:
                used = float(mu.group(1)); total = float(mt.group(1))
                _state["swp_used_mb"] = used; _state["swp_total_mb"] = total
                # total is 0 when macOS has no swap file: record 0%, not a gap
                now = time.time()
                with _state_lock:
                    _swp_history.append((now, used / total * 100 if total > 0 else 0.0))
                    _prune_history(_swp_history, now)
        except Exception as e:
            log.warning("sysctl error: %s", e)

        time.sleep(PM_INTERVAL)


# ── Data fetchers ─────────────────────────────────────────────────────────────

def _load_peaks():
    """Read persisted lifetime-peak values from PEAKS_FILE on startup."""
    global _max_tps, _max_tps_ts, _max_pwr_mw, _max_pwr_ts
    try:
        if os.path.exists(PEAKS_FILE):
            with open(PEAKS_FILE, 'r') as f:
                data = json.load(f)
            for k, v in data.get("max_tps", {}).items():
                _max_tps[k] = max(_max_tps.get(k, 0), float(v))
            stored_pwr = data.get("max_pwr_mw")
            if stored_pwr is not None:
                _max_pwr_mw = max(_max_pwr_mw or 0, float(stored_pwr))
            stored_schema = data.get("schema", 1)
            if stored_schema < 2:
                _max_pwr_ts = None   # pre-fb231ec: stamp written on any peak, not just power
                log.warning("_load_peaks: pre-schema-2 file; max_pwr_ts nulled (unreliable)")
            else:
                _max_pwr_ts = data.get("max_pwr_ts")
            if stored_schema < 3:
                log.warning("_load_peaks: pre-schema-3 file; max_tps_ts absent "
                            "(existing peaks predate stamping; null until each float is beaten)")
            else:
                # Load-time merge: startup _max_tps is empty, so stored floats always
                # win the max() above and their stored stamps are the correct ones.
                for k, v in (data.get("max_tps_ts") or {}).items():
                    _max_tps_ts[k] = v
    except Exception as e:
        log.warning("_load_peaks error: %s", e)

def _save_peaks():
    """Write current lifetime-peak values to PEAKS_FILE."""
    try:
        os.makedirs(os.path.dirname(PEAKS_FILE), exist_ok=True)
        with open(PEAKS_FILE, 'w') as f:
            json.dump({"schema": PEAKS_SCHEMA, "max_tps": dict(_max_tps),
                       "max_tps_ts": dict(_max_tps_ts),
                       "max_pwr_mw": _max_pwr_mw, "max_pwr_ts": _max_pwr_ts}, f)
    except Exception as e:
        log.warning("_save_peaks error: %s", e)

def get_cpu_usage():    return f"{psutil.cpu_percent(interval=None):.1f}%"
def get_ram_used_gb():
    m = psutil.virtual_memory()
    return f"{m.used/1024**3:.1f}/{m.total/1024**3:.0f} G"

def _mem_arrow():
    with _state_lock: snap = list(_mem_history)
    if len(snap) < MEM_DELTA_SAMPLES: return "→"
    d = snap[-1][1] - snap[-MEM_DELTA_SAMPLES][1]
    return "↑↑" if d>4 else "↑" if d>1 else "↓" if d<-1 else "→"

def _swp_arrow():
    with _state_lock: snap = list(_swp_history)
    if len(snap) < SWP_DELTA_SAMPLES: return ""
    total = _state.get("swp_total_mb", 1)
    if total == 0: return ""
    gb = (snap[-1][1] - snap[-SWP_DELTA_SAMPLES][1]) / 100 * total
    return " ↑↑" if gb>0.5 else " ↑" if gb>0.1 else " ↓" if gb<-0.1 else ""

def get_memory_pressure():
    with _state_lock:
        u = _state.get("mem_used_pct"); a = _state.get("mem_avail_pct")
        mn = _mem_min; mx = _mem_max
    if u is None: return "…", "#ffffff"
    c = get_mem_pressure_color()
    mn = mn if mn is not None else u; mx = mx if mx is not None else u
    return f"{mn:.0f}% {u:.0f}%{_mem_arrow()} {mx:.0f}%", c

def get_mem_pct():
    with _state_lock: pct = _state.get("mem_used_pct")
    return f"{pct:.0f}%" if pct is not None else "…"

def get_mem_color():
    return get_mem_pressure_color()

def get_ssd_usage():    return f"{psutil.disk_usage('/System/Volumes/Data').percent:.0f}%"

def get_cpu_freq_ghz():
    g = _state.get("cpu_ghz")
    if g: return f"{g:.2f} GHz"
    try:
        f = psutil.cpu_freq()
        return f"{f.current/1000:.2f} GHz" if f and f.current>0 else "N/A"
    except Exception:
        return "N/A"

def get_gpu_residency():
    p = _state.get("gpu_residency"); return f"{p:.1f}%" if p is not None else "…"

def get_cpu_power(compact=False):
    """CPU power text: "1.3/7.5 W" (current/max). compact arg kept for call-site compat."""
    m = _state.get("cpu_power_mw")
    if m is None: return "…"
    w = m / 1000
    mx = _max_pwr_mw
    if mx:
        return f"{w:.1f}/{mx/1000:.1f} W"
    return f"{w:.1f} W"

def get_swap_used():
    with _state_lock: u = _state.get("swp_used_mb"); t = _state.get("swp_total_mb")
    return "…" if u is None else f"{u:.0f}/{t:.0f} MB{_swp_arrow()}"

# Thermal level rank: lower index = better
_THM_RANK = {"Nominal": 0, "Fair": 1, "Serious": 2, "Critical": 3}
_THM_ABBR = {"Nominal": "N", "Fair": "F", "Serious": "S", "Critical": "C", "…": "…"}

def get_thermal():
    t = _state.get("thermal", "…")
    color = THERMAL_COLORS.get(t, "#ffffff")
    with _state_lock:
        hist = list(_thm_history)
    if len(hist) < 2:
        return t, color
    # Find how long current level has been continuous
    now = time.time()
    streak_start = hist[-1][0]
    for ts, level in reversed(hist[:-1]):
        if level == t:
            streak_start = ts
        else:
            break
    duration_s = now - streak_start
    if duration_s >= 3600:
        dur_str = f"{duration_s/3600:.0f}h"
    elif duration_s >= 60:
        dur_str = f"{duration_s/60:.0f}m"
    else:
        dur_str = f"{duration_s:.0f}s"
    # Trend: compare current level to the previous distinct level
    prev_level = None
    for ts, level in reversed(hist):
        if level != t:
            prev_level = level
            break
    if prev_level is None:
        arrow = ""
    else:
        cur_rank = _THM_RANK.get(t, 99)
        prv_rank = _THM_RANK.get(prev_level, 99)
        arrow = "↑" if cur_rank < prv_rank else "↓"
    abbr = _THM_ABBR.get(t, t)
    label = f"{abbr}{arrow} {dur_str}"
    return label, color

def get_efficiency():
    now = time.time()
    m = _state.get("cpu_power_mw") or 0
    if m < 5000: return "…"  # current power must be at load
    with _state_lock:
        window = [w for t, w in _pwr_history if now - t <= 30][-6:]
    watts = sum(window) / len(window) / 1000 if window else 0
    if watts < 5: return "…"
    mlx = _state.get("mlx", {})
    total_tps = sum(
        st["decode_tps"] for st in mlx.values()
        if st.get("decode_tps") and now - st.get("decode_ts", 0) <= 30
    )
    if total_tps == 0: return "…"
    return f"{total_tps/watts:.1f} tok/s/W"


# ── PIL graph renderer ────────────────────────────────────────────────────────

def _render_graph(gw, gh, pad=26):
    """
    Render all graph lines into a PIL image and return it.
    Single image object replaces thousands of Tk canvas items.
    Draw order: delta → gpu → eff → tps → swp → mem (MEM topmost).
    """
    img = Image.new("RGB", (gw, gh), (10, 10, 15))
    draw = ImageDraw.Draw(img)
    plot_w = gw - pad

    with _state_lock:
        mem_snap = list(_mem_history)
        gpu_snap = list(_gpu_history)
        swp_snap = list(_swp_history)
        eff_snap = list(_eff_history)
        tps_snap = list(_tps_history)

    now = time.time()

    def ts_to_x(ts):
        age = now - ts
        return plot_w - int(age / GRAPH_WINDOW * plot_w)

    # Y-axis zoom: collect all visible values to find actual range
    cutoff = now - GRAPH_WINDOW
    all_vals = []
    for ts, v in mem_snap:
        if ts >= cutoff: all_vals.append(v)
    for ts, v in gpu_snap:
        if ts >= cutoff: all_vals.append(v)
    for ts, v in swp_snap:
        if ts >= cutoff: all_vals.append(v)
    for ts, v in eff_snap:
        if ts >= cutoff: all_vals.append(min(100, v / EFF_GRAPH_SCALE * 100))
    for ts, v in tps_snap:
        if ts >= cutoff: all_vals.append(min(100, v / TPS_GRAPH_SCALE * 100))
    if all_vals:
        y_lo = max(0.0,   min(all_vals) - 5.0)
        y_hi = min(100.0, max(all_vals) + 5.0)
        if y_hi - y_lo < 10.0:
            y_hi = min(100.0, y_lo + 10.0)
    else:
        y_lo, y_hi = 0.0, 100.0

    def val_to_y(val):
        norm = (val - y_lo) / (y_hi - y_lo) if y_hi > y_lo else 0.5
        norm = max(0.0, min(1.0, norm))
        return gh - 1 - int(norm * (gh - 2))

    # Grid lines at lo+25%, 50%, 75% of visible range
    for frac in [0.25, 0.5, 0.75]:
        pct_val = y_lo + frac * (y_hi - y_lo)
        y = val_to_y(pct_val)
        draw.line([(0, y), (plot_w, y)], fill=GRAPH_COLORS["grid"])
        draw.text((plot_w + 2, y - 5), f"{pct_val:.0f}%",
                  fill=GRAPH_COLORS["label"])

    def plot_line(snap, color_fn, scale=None, max_gap=None):
        if len(snap) < 2:
            return
        prev = None
        prev_ts = None
        for ts, raw in snap:
            val = min(100, (raw / scale) * 100) if scale else raw
            val = max(0, min(100, val))
            x = ts_to_x(ts); y = val_to_y(val)
            x = max(0, min(plot_w - 1, x))
            y = max(0, min(gh - 1, y))
            pt = (x, y)
            if prev is not None:
                gap_ok = (max_gap is None) or (ts - prev_ts <= max_gap)
                if gap_ok:
                    c = color_fn(raw) if callable(color_fn) else color_fn
                    draw.line([prev, pt], fill=c)
            prev = pt
            prev_ts = ts

    # MEM delta (grey) — background context line
    if len(mem_snap) >= MEM_DELTA_SAMPLES + 1:
        dlt = []
        for i in range(MEM_DELTA_SAMPLES, len(mem_snap)):
            d = mem_snap[i][1] - mem_snap[i - MEM_DELTA_SAMPLES][1]
            dlt.append((mem_snap[i][0], min(100, max(0, 50 + min(10, max(-10, d)) * 2.5))))
        plot_line(dlt, GRAPH_COLORS["delta"])

    # GPU (teal) — draw before MEM so MEM line stays on top
    plot_line(gpu_snap, GRAPH_COLORS["gpu"])

    # EFF (light blue)
    plot_line(eff_snap, GRAPH_COLORS["eff"], scale=EFF_GRAPH_SCALE)

    # TPS (violet) — real workload throughput; break line between separate sessions
    plot_line(tps_snap, GRAPH_COLORS["tps"], scale=TPS_GRAPH_SCALE, max_gap=60)

    # SWP (orange-red) — draw before MEM
    plot_line(swp_snap, GRAPH_COLORS["swp"])

    # MEM (color by pressure) — topmost: most important line
    def mem_color(val):
        return GRAPH_COLORS["mem_red"] if val>95 else GRAPH_COLORS["mem_yellow"] if val>80 else GRAPH_COLORS["mem_green"]
    plot_line(mem_snap, mem_color)

    return img


# ── Flask web server ──────────────────────────────────────────────────────────

flask_app = Flask(__name__)

HTML_TEMPLATE = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Mac Studio Monitor</title>
<style>
* { margin:0;padding:0;box-sizing:border-box; }
body { background:#08080f;color:#fff;font-family:'Courier New',monospace;padding:20px; }
h1 { color:#ff6eb4;text-align:center;font-size:1.1em;margin-bottom:16px;letter-spacing:2px; }
.divider { border:none;border-top:1px solid #ff6eb4;margin:10px 0 16px; }
.stats { display:grid;grid-template-columns:80px 1fr;gap:6px 12px;max-width:340px;margin:0 auto 20px; }
.label,.value { font-size:.95em;font-weight:bold; }
.value { text-align:right; }
.graph-wrap { max-width:700px;margin:0 auto; }
.graph-title { color:#ff6eb4;font-size:.75em;margin-bottom:6px; }
canvas { background:#0a0a0f;border:1px solid #ff6eb4;width:100%;height:160px;display:block; }
.legend { display:flex;gap:16px;margin-top:8px;font-size:.75em;flex-wrap:wrap; }
.legend span { display:flex;align-items:center;gap:6px; }
.dot { width:10px;height:10px;border-radius:50%;display:inline-block; }
.updated { text-align:center;color:#444;font-size:.7em;margin-top:16px; }
</style></head><body>
<h1>◈ Mac Studio ◈</h1><hr class="divider">
<div class="stats">
  <span class="label" style="color:#ff6eb4">USE</span><span class="value" style="color:#ff6eb4" id="v-USE">…</span>
  <span class="label" style="color:#00bfff">RAM</span><span class="value" style="color:#00bfff" id="v-RAM">…</span>
  <span class="label" id="l-MEM" style="color:#fff">🧠</span><span class="value" id="v-MEM" style="color:#fff">…</span>
  <span class="label" style="color:#ff6633">SSD</span><span class="value" style="color:#ff6633" id="v-SSD">…</span>
  <span class="label" style="color:#c084fc">GHz</span><span class="value" style="color:#c084fc" id="v-GHz">…</span>
  <span class="label" style="color:#b4b4bc">GPU</span><span class="value" style="color:#b4b4bc" id="v-GPU">…</span>
  <span class="label" style="color:#ffd700">⚡</span><span class="value" style="color:#ffd700" id="v-PWR">…</span>
  <span class="label" style="color:#ff8c00">SWP</span><span class="value" style="color:#ff8c00" id="v-SWP">…</span>
  <span class="label" id="l-THM" style="color:#00e676">THM</span><span class="value" id="v-THM" style="color:#00e676">…</span>
  <span class="label" style="color:#88aaff">T/W</span><span class="value" style="color:#88aaff" id="v-EFF">…</span>
{% for m in models %}  <span class="label" id="l-{{ m.id }}" style="color:{{ m.color }}">{{ m.icon }}</span><span class="value" id="v-{{ m.id }}" style="color:{{ m.color }}">…</span>
{% endfor %}
</div>
<div class="graph-wrap">
  <div class="graph-title">MEM + GPU + SWP + MEM-Δ + T/W + TPS + PWR 10h</div>
  <canvas id="graph"></canvas>
  <div class="legend">
    <span><span class="dot" style="background:#00e676"></span>MEM</span>
    <span><span class="dot" style="background:#ff6400"></span>SWP</span>
    <span><span class="dot" style="background:#3a4450"></span>GPU</span>
    <span><span class="dot" style="background:#3a4450"></span>MEM Δ</span>
    <span><span class="dot" style="background:#5064b4"></span>T/W ÷10</span>
    <span><span class="dot" style="background:#e57ce5"></span>TPS ÷200</span>
    <span><span class="dot" style="background:#8a6d1f"></span>⚡ ÷100W</span>
  </div>
</div>
<div class="updated" id="updated">Updated: …</div>
<script>
const WS=36000,PAD=30,ES=10,TS=200,PS=100000,ROWS="{{ rows_sig }}";
function drawGraph(mem,gpu,swp,eff,tps,pwr){
  const cv=document.getElementById('graph'),ctx=cv.getContext('2d');
  cv.width=cv.offsetWidth;cv.height=160;
  const W=cv.width,H=cv.height,now=Date.now()/1000;
  ctx.clearRect(0,0,W,H);
  // Y-axis zoom: collect all visible values
  const allV=[];
  function collectV(data,sc){
    if(!data)return;
    data.forEach(([t,v])=>{if(now-t<=WS)allV.push(sc?Math.min(100,(v/sc)*100):v);});
  }
  collectV(mem);collectV(gpu);collectV(swp);collectV(eff,ES);collectV(tps,TS);collectV(pwr,PS);
  let yLo=0,yHi=100;
  if(allV.length){
    yLo=Math.max(0,Math.min(...allV)-5);
    yHi=Math.min(100,Math.max(...allV)+5);
    if(yHi-yLo<10)yHi=Math.min(100,yLo+10);
  }
  function vToY(sv){
    const norm=yHi>yLo?(sv-yLo)/(yHi-yLo):0.5;
    return H-(Math.max(0,Math.min(1,norm))*H);
  }
  [0.25,0.5,0.75].forEach(f=>{
    const pv=yLo+f*(yHi-yLo),y=vToY(pv);
    ctx.strokeStyle='#1a1a2a';ctx.setLineDash([2,4]);
    ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(W-PAD,y);ctx.stroke();
    ctx.setLineDash([]);ctx.fillStyle='#7777aa';ctx.font='10px Courier New';
    ctx.textAlign='right';ctx.fillText(pv.toFixed(0)+'%',W-2,y+4);
  });
  function pl(data,cf,sc,maxGap){
    if(!data||data.length<2)return;
    for(let i=1;i<data.length;i++){
      const[t0,v0]=data[i-1],[t1,v1]=data[i];
      if(maxGap&&(t1-t0)>maxGap)continue;
      const sv0=sc?Math.min(100,(v0/sc)*100):v0, sv1=sc?Math.min(100,(v1/sc)*100):v1;
      const x0=(W-PAD)-((now-t0)/WS)*(W-PAD),x1=(W-PAD)-((now-t1)/WS)*(W-PAD);
      const y0=vToY(sv0),y1=vToY(sv1);
      ctx.strokeStyle=typeof cf==='function'?cf(v1):cf;ctx.lineWidth=1;
      ctx.beginPath();ctx.moveTo(x0,y0);ctx.lineTo(x1,y1);ctx.stroke();
    }
  }
  if(mem&&mem.length>=7){
    const d=[];
    for(let i=6;i<mem.length;i++){const dd=mem[i][1]-mem[i-6][1],dc=Math.min(10,Math.max(-10,dd));d.push([mem[i][0],Math.min(100,Math.max(0,50+dc*2.5))]);}
  // drawn FIRST so it sits UNDER every other series - at 10h density (7k segments in ~1100px) overlapping strokes stack 6+ deep and rgba alpha composites to near-opaque anyway; draw order, not alpha, is what keeps GPU/TPS/T-W readable
  pl(mem,v=>v>95?'rgba(255,68,68,0.40)':v>80?'rgba(255,214,0,0.35)':'#00e676');  // panel GRAPH_COLORS hues at reduced alpha - full-brightness yellow floods the 10h canvas and hides every other series; panel hides it via mini-graph size alone
    pl(d,'#50505f');  // panel GRAPH_COLORS delta (80,80,95)
  }
  pl(gpu,'#3a4450');  // panel GRAPH_COLORS gpu (58,68,80) - dark slate by design, matches tkinter
  pl(eff,'#5064b4',ES);
  pl(tps,'#e57ce5',TS,60);
  pl(pwr,'rgba(138,109,31,0.10)',PS);  // dim gold — was off-white #e0e8e8; stats row stays gold
  pl(swp,'#ff6400');
}
function upd(d){
  ['USE','RAM','SSD','GHz','GPU','PWR','SWP','EFF'].forEach(k=>{
    const el=document.getElementById('v-'+k); if(el) el.textContent=d[k];
  });
  document.getElementById('v-MEM').textContent=d.MEM;
  document.getElementById('v-MEM').style.color=d.MEM_COLOR;
  document.getElementById('l-MEM').style.color=d.MEM_COLOR;
  document.getElementById('v-THM').textContent=d.THM;
  document.getElementById('v-THM').style.color=d.THM_COLOR;
  document.getElementById('l-THM').style.color=d.THM_COLOR;
  if((d.models||[]).map(m=>m.id).join(',')!==ROWS){location.reload();return;}  // stack mode changed: new rows
  (d.models||[]).forEach(m=>{
    const v=document.getElementById('v-'+m.id),l=document.getElementById('l-'+m.id);
    if(v){v.textContent=m.text&&m.text!=='—'?m.text+' t/s':m.text;v.style.color=m.color;}
    if(l)l.style.color=m.color;
  });
  document.getElementById('updated').textContent='Updated: '+d.updated;
  drawGraph(d.mem_history,d.gpu_history,d.swp_history,d.eff_history,d.tps_history,d.pwr_history);
}
async function poll(){
  try{const r=await fetch('/api');if(r.ok)upd(await r.json());}catch(e){}
  setTimeout(poll,5000);
}
poll();
window.addEventListener('resize',()=>fetch('/api').then(r=>r.json()).then(d=>
  drawGraph(d.mem_history,d.gpu_history,d.swp_history,d.eff_history,d.tps_history,d.pwr_history)));
</script></body></html>"""

def _models_json():
    """Model rows for the web page: id (STAT_COLORS key), icon, t/s text and colour."""
    return [{"id": ck, "icon": icon, "text": get_model_display(key), "color": get_model_color(key, ck)}
            for key, _url, icon, ck in MODEL_ROWS]


def _restart_for_mode():
    """The stack mode changed: keep history and peaks, then re-exec with the new rows (same PID)."""
    log.warning("stack mode/engine %s/%s -> %s/%s: restarting", BOOT_MODE, BOOT_ENGINE, stack_mode(), stack_engine())
    try:
        _save_history()
        _save_peaks()
    finally:
        os.execv(sys.executable, [sys.executable] + sys.argv)


@flask_app.route("/")
def dashboard():
    mt, mc = get_memory_pressure(); tt, tc = get_thermal()
    with _state_lock:
        ms=list(_mem_history); gs=list(_gpu_history); ss=list(_swp_history)
        es=list(_eff_history); ts=list(_tps_history); ps=list(_pwr_history)
    return render_template_string(HTML_TEMPLATE,
        stats={"USE":get_cpu_usage(),"RAM":get_ram_used_gb(),"MEM":mt,"MEM_COLOR":mc,
               "SSD":get_ssd_usage(),"GHz":get_cpu_freq_ghz(),"GPU":get_gpu_residency(),
               "PWR":get_cpu_power(),"SWP":get_swap_used(),"THM":tt,"THM_COLOR":tc,
               "EFF":get_efficiency()},
        models=_models_json(), rows_sig=",".join(ck for _k, _u, _i, ck in MODEL_ROWS),
        mem_history=ms,gpu_history=gs,swp_history=ss,eff_history=es,tps_history=ts,pwr_history=ps,
        updated=time.strftime("%Y-%m-%d %H:%M:%S"))

@flask_app.route("/api")
def api():
    mt, mc = get_memory_pressure(); tt, tc = get_thermal()
    with _state_lock:
        ms=list(_mem_history); gs=list(_gpu_history); ss=list(_swp_history)
        es=list(_eff_history); ts=list(_tps_history); ps=list(_pwr_history)
    return jsonify({
        "USE":get_cpu_usage(),"RAM":get_ram_used_gb(),"MEM":mt,"MEM_COLOR":mc,
        "SSD":get_ssd_usage(),"GHz":get_cpu_freq_ghz(),"GPU":get_gpu_residency(),
        "PWR":get_cpu_power(),"SWP":get_swap_used(),"THM":tt,"THM_COLOR":tc,
        "EFF":get_efficiency(),
        "models":_models_json(),
        "mem_history":ms,"gpu_history":gs,"swp_history":ss,
        "eff_history":es,"tps_history":ts,"pwr_history":ps,
        "updated":time.strftime("%Y-%m-%d %H:%M:%S"),
    })

def _web_server():
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    flask_app.run(host="127.0.0.1", port=WEB_PORT, threaded=True, use_reloader=False)


# ── GUI ───────────────────────────────────────────────────────────────────────

class MonitorApp:
    def __init__(self, root):
        self.root       = root
        self._minimized = False
        self._startup   = True
        root.title("System Monitor")

        # ── Restore window state ──
        _ws = _load_window_state()
        _x = _ws.get("x"); _y = _ws.get("y")
        _mini_x = _ws.get("mini_x"); _mini_y = _ws.get("mini_y")
        _was_minimized = _ws.get("minimized", False)

        _mini_h = MINI_ROW_H * MINI_ROWS   # MEM + GPU + SWP + model rows + restore arrow
        if _was_minimized and _mini_x is not None and _mini_y is not None:
            root.geometry(f"{MINI_WIDTH}x{_mini_h}+{_mini_x}+{_mini_y}")
        elif _x is not None and _y is not None:
            root.geometry(f"{WIN_WIDTH}x{WIN_HEIGHT}+{_x}+{_y}")
        else:
            root.geometry(f"{WIN_WIDTH}x{WIN_HEIGHT}")

        root.resizable(False, False)
        root.attributes("-topmost", True)
        root.attributes("-alpha", 0.70)
        root.configure(bg=BG_COLOR)
        root.bind("<Configure>", self._on_configure)
        root.bind("<m>", lambda e: self._toggle_minimize())

        self.canvas = tk.Canvas(root, width=WIN_WIDTH, height=WIN_HEIGHT,
                                highlightthickness=0, bd=0, bg=BG_COLOR)
        self.canvas.place(x=0, y=0)

        # Background image
        img_panel_w = WIN_WIDTH - STATS_WIDTH
        self.bg_photo = None
        try:
            img = Image.open(BG_IMAGE)
            crop_x = int(img.width * IMG_CROP_LEFT)
            img = img.crop((crop_x, 0, img.width, img.height))
            aspect = img.width / img.height
            sw = int(STATS_HEIGHT * aspect)
            img = img.resize((sw, STATS_HEIGHT), Image.LANCZOS)
            if sw > img_panel_w: img = img.crop((0, 0, img_panel_w, STATS_HEIGHT))
            self.bg_photo = ImageTk.PhotoImage(img)
            self.canvas.create_image(STATS_WIDTH, 0, anchor="nw", image=self.bg_photo)
        except Exception as e:
            log.warning("Background image error: %s", e)

        self.canvas.create_rectangle(0, 0, STATS_WIDTH, STATS_HEIGHT, fill=BG_COLOR, outline="")
        self.canvas.create_rectangle(4, 4, STATS_WIDTH-4, STATS_HEIGHT-4, fill="", outline=BORDER_COLOR, width=2)
        self.canvas.create_text(STATS_WIDTH//2, 18, text="◈ Mac Studio ◈",
            font=(FONT_FAMILY, TITLE_SIZE, "bold"), fill=BORDER_COLOR)
        self.canvas.create_line(10, 28, STATS_WIDTH-10, 28, fill=BORDER_COLOR, width=1)

        self._min_btn = tk.Label(root, text="▲", font=(FONT_FAMILY, 7, "bold"),
            fg=BORDER_COLOR, bg=BG_COLOR, cursor="hand2")
        self._min_btn.bind("<Button-1>", lambda e: self._toggle_minimize())
        self._min_btn.place(x=STATS_WIDTH-18, y=6)

        stats = [
            ("USE","USE"),("RAM","RAM"),("MEM","🧠"),("SSD","SSD"),
            ("GHz","GHz"),("GPU","GPU"),("PWR","⚡"),("SWP","SWP"),
            ("THM","THM"),("EFF","T/W"),
        ] + [(ck, icon) for _key, _url, icon, ck in MODEL_ROWS]
        self.value_items = {}
        row_start_y = 38
        row_h = (STATS_HEIGHT - row_start_y - 22) // len(stats)
        for i, (key, prefix) in enumerate(stats):
            y = row_start_y + i * row_h + row_h // 2
            color = STAT_COLORS[key]
            tags = {ck: (f"{k}_label",) for k, _u, _i, ck in MODEL_ROWS}.get(key, ())
            self.canvas.create_text(12, y, text=prefix,
                font=(FONT_FAMILY, FONT_SIZE-1, "bold"), fill=color, anchor="w",
                tags=tags)
            item = self.canvas.create_text(STATS_WIDTH-6, y, text="…",
                font=(FONT_FAMILY, FONT_SIZE, "bold"), fill=color, anchor="e")
            self.value_items[key] = item

        # Graph area
        gx, gy = 4, STATS_HEIGHT + 10
        gw = WIN_WIDTH - 8
        gh = GRAPH_HEIGHT - 8
        self.graph_x = gx; self.graph_y = gy
        self.graph_w = gw; self.graph_h = gh

        self.canvas.create_rectangle(gx, gy, gx+gw, gy+gh,
            fill=BG_COLOR, outline=BORDER_COLOR, width=1)
        self.canvas.create_text(gx+4, gy-9, text="MEM+GPU+SWP+Δ+T/W+TPS 10h",
            font=(FONT_FAMILY, 7, "bold"), fill=BORDER_COLOR, anchor="nw")

        # Single canvas image item for PIL graph
        self._graph_img    = None
        self._graph_photo  = None
        self._graph_img_id = self.canvas.create_image(gx+1, gy+1, anchor="nw")

        # Mini strip — vertical stack
        _mini_h = MINI_ROW_H * MINI_ROWS
        self._mini_frame = tk.Frame(root, bg=BG_COLOR, width=MINI_WIDTH)
        self._mini_mem = tk.Label(self._mini_frame, text="MEM:…",
            font=(FONT_FAMILY, 9, "bold"), fg=PRESSURE_COLORS["Green"], bg=BG_COLOR, anchor="w")
        self._mini_gpu = tk.Label(self._mini_frame, text="GPU:…",
            font=(FONT_FAMILY, 9, "bold"), fg=STAT_COLORS["GPU"], bg=BG_COLOR, anchor="w")
        self._mini_swp = tk.Label(self._mini_frame, text="SWP:…",
            font=(FONT_FAMILY, 9, "bold"), fg=STAT_COLORS["SWP"], bg=BG_COLOR, anchor="w")
        self._mini_models = [(key, icon, ck, tk.Label(self._mini_frame, text=f"{icon}:…",
                                  font=(FONT_FAMILY, 9, "bold"), fg=STAT_COLORS[ck], bg=BG_COLOR, anchor="w"))
                             for key, _url, icon, ck in MODEL_ROWS]
        self._mini_rst = tk.Label(self._mini_frame, text="▼ expand",
            font=(FONT_FAMILY, 7, "bold"), fg=BORDER_COLOR, bg=BG_COLOR, cursor="hand2", anchor="w")
        self._mini_rst.bind("<Button-1>", lambda e: self._toggle_minimize())
        self._mini_frame.bind("<Button-1>", lambda e: self._toggle_minimize())
        self._mini_frame.configure(cursor="hand2")
        for w in [self._mini_mem, self._mini_gpu, self._mini_swp] + [m[3] for m in self._mini_models] + [self._mini_rst]:
            w.pack(side="top", fill="x", padx=4)
            w.bind("<Button-1>", lambda e: self._toggle_minimize())

        self._save_counter = 0
        self._graph_counter = 0   # throttle PIL graph redraws

        if _was_minimized:
            self._minimized = True
            self._min_btn.place_forget()
            self.canvas.place_forget()
            _mini_h = MINI_ROW_H * MINI_ROWS
            self._mini_frame.place(x=0, y=0, width=MINI_WIDTH, height=_mini_h)

        root.after(3000, lambda: setattr(self, "_startup", False))
        self.update_stats()

    def _on_configure(self, event):
        if getattr(self, "_startup", True): return
        if event.widget == self.root and not self._minimized:
            if hasattr(self, '_save_pos_job'):
                self.root.after_cancel(self._save_pos_job)
            self._save_pos_job = self.root.after(1000, self._save_position)

    def _save_position(self):
        x = self.root.winfo_x(); y = self.root.winfo_y()
        if x > 0 or y > 0:
            _save_window_state(x, y, False)

    def _toggle_minimize(self):
        if self._minimized:
            self._mini_frame.place_forget()
            self.canvas.place(x=0, y=0)
            self._min_btn.place(x=STATS_WIDTH-18, y=6)
            self.root.geometry(f"{WIN_WIDTH}x{WIN_HEIGHT}")
            self._minimized = False
            self._graph_counter = 3   # force immediate graph draw on next update tick
            _save_window_state(self.root.winfo_x(), self.root.winfo_y(), False)
        else:
            self._min_btn.place_forget()
            self.canvas.place_forget()
            _mini_h = MINI_ROW_H * MINI_ROWS
            self._mini_frame.place(x=0, y=0, width=MINI_WIDTH, height=_mini_h)
            self.root.geometry(f"{MINI_WIDTH}x{_mini_h}")
            self._minimized = True
            self.root.update_idletasks()
            _save_window_state(self.root.winfo_x(), self.root.winfo_y(), True)

    def draw_graph(self):
        if self._minimized:
            return
        # Render to PIL image and blit as single PhotoImage — no canvas line accumulation
        img = _render_graph(self.graph_w - 2, self.graph_h - 2)
        self._graph_img   = img
        self._graph_photo = ImageTk.PhotoImage(img)
        self.canvas.itemconfig(self._graph_img_id, image=self._graph_photo)

    def update_stats(self):
        if stack_mode() != BOOT_MODE or stack_engine() != BOOT_ENGINE:
            _restart_for_mode()
        pressure, mem_color = get_memory_pressure()
        mem_pct             = get_mem_pct()
        gui_mem_color       = get_mem_color()
        gpu_txt             = get_gpu_residency()
        swp_txt             = get_swap_used()
        thm_txt, thm_color  = get_thermal()

        if not self._minimized:
            self.canvas.itemconfig(self.value_items["USE"], text=get_cpu_usage())
            self.canvas.itemconfig(self.value_items["RAM"], text=get_ram_used_gb())
            self.canvas.itemconfig(self.value_items["SSD"], text=get_ssd_usage())
            self.canvas.itemconfig(self.value_items["GHz"], text=get_cpu_freq_ghz())
            self.canvas.itemconfig(self.value_items["GPU"], text=gpu_txt)
            self.canvas.itemconfig(self.value_items["PWR"], text=get_cpu_power(compact=True))
            self.canvas.itemconfig(self.value_items["SWP"], text=swp_txt)
            self.canvas.itemconfig(self.value_items["MEM"], text=pressure, fill=mem_color)
            self.canvas.itemconfig(self.value_items["THM"], text=thm_txt, fill=thm_color)
            self.canvas.itemconfig(self.value_items["EFF"], text=get_efficiency())
            for key, _url, _icon, ck in MODEL_ROWS:
                color = get_model_color(key, ck)
                self.canvas.itemconfig(self.value_items[ck], text=get_model_display(key, compact=True), fill=color)
                for item_id in self.canvas.find_withtag(f"{key}_label"):
                    self.canvas.itemconfig(item_id, fill=color)
            self._graph_counter += 1
            if self._graph_counter >= 3:   # redraw every 15 s (3 × 5 s ticks)
                self.draw_graph()
                self._graph_counter = 0
        else:
            self._mini_mem.config(text=f"MEM:{mem_pct}", fg=gui_mem_color)
            self._mini_gpu.config(text=f"GPU:{gpu_txt}")
            self._mini_swp.config(text=f"SWP:{swp_txt}")
            for key, icon, ck, label in self._mini_models:
                label.config(text=f"{icon}:{get_model_display(key, compact=True)}", fg=get_model_color(key, ck))

        self._save_counter += 1
        if self._save_counter >= 24:
            _save_history()
            self._save_counter = 0

        self.root.after(UPDATE_MS, self.update_stats)


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    signal.signal(signal.SIGTERM, _sigterm_handler)
    _load_history()
    _load_peaks()
    try:
        import subprocess as _sp, os as _os
        _git_rev = _sp.check_output(
            ["git", "-C", _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__))),
             "rev-parse", "--short", "HEAD"],
            stderr=_sp.DEVNULL, text=True).strip()
    except Exception:
        _git_rev = "unknown"
    try:
        _git_dirty = _sp.check_output(
            ["git", "-C", _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__))),
             "status", "--porcelain"],
            stderr=_sp.DEVNULL, text=True).strip()
    except Exception:
        _git_dirty = "unknown"
    log.warning("mac_monitor boot — git rev %s dirty=%s", _git_rev, bool(_git_dirty))
    if _git_dirty:
        log.warning("mac_monitor boot — uncommitted changes:\n%s", _git_dirty)
    threading.Thread(target=_data_loop,   daemon=True).start()
    threading.Thread(target=_web_server,  daemon=True).start()
    threading.Thread(target=_mlx_metrics_loop,  daemon=True).start()
    psutil.cpu_percent(interval=0.1)
    root = tk.Tk()
    MonitorApp(root)
    root.mainloop()
