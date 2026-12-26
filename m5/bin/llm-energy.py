#!/usr/bin/env python3
"""
llm-energy.py — energy per 1K tokens on the live model, from powermetrics. Python 3 stdlib only, macOS.

  ~/bin/llm-energy.py                         # idle 30 s, 3 decode runs, one ~30K-token prefill
  ~/bin/llm-energy.py --runs 5 --prefill 0    # decode only
  ~/bin/llm-energy.py --json                  # also print the raw result as JSON

How it measures
  A sampler thread calls `sudo -n /usr/local/bin/run-powermetrics` back to back (the System Monitor's
  no-password grant; one sample per call, each call timed) and reads "Combined Power (CPU + GPU + ANE)".
  The run has three phases, each timed on the same clock as the samples:
    idle     the model loaded and nothing asked of it (--idle seconds)
    decode   --runs requests with a short prompt and up to --tokens output tokens each, thinking off,
             one after another; tokens counted from the server's usage.completion_tokens
    prefill  --prefill-runs prompts of about --prefill tokens, max_tokens 1; tokens from usage.prompt_tokens.
             At ~5,900 tok/s a 30K prompt takes ~5 s, about one powermetrics sample, so the prefill
             figure is rougher than the decode one; more runs narrow it
  Each phase's energy is the sum over samples of power x the part of the sample inside the phase,
  so a sample that straddles a phase boundary is split, not dropped. Coverage (sampled seconds over
  phase seconds) is printed; below ~90% the figures are rough.
  Two figures per phase: total (everything the SoC drew) and above idle (total minus idle power x
  duration, the part the work itself added). Wh per 1K tokens = phase Wh / tokens x 1000.

What it does not see
  powermetrics' Combined Power is CPU + GPU + ANE on the SoC. It leaves out DRAM, the SSD, fans and
  power-supply losses, so the wall socket reads more. Treat the totals as a floor for the machine.

Run it with nothing else using the model (no open Open WebUI chat generating), as one would a benchmark.
Each prompt starts with a random tag, so no run reuses another's prompt cache.
Env: none. Options: --url --model --idle --runs --tokens --prefill --prefill-runs --json
"""
import argparse, json, os, random, re, statistics, subprocess, sys, threading, time, urllib.request

PM = ["sudo", "-n", "/usr/local/bin/run-powermetrics"]
PWR_RE = re.compile(r"^Combined Power \(CPU \+ GPU \+ ANE\):\s*([\d.]+)\s*mW", re.MULTILINE)
clock = time.monotonic


class Sampler(threading.Thread):
    """Back-to-back powermetrics samples: list of (t0, t1, watts)."""
    def __init__(self, cmd=PM):
        super().__init__(daemon=True)
        self.cmd, self.samples, self.errors, self._halt = cmd, [], [], threading.Event()

    def run(self):
        while not self._halt.is_set():
            t0 = clock()
            try:
                out = subprocess.run(self.cmd, capture_output=True, text=True, timeout=30).stdout
            except (subprocess.TimeoutExpired, OSError) as e:
                self.errors.append(str(e)); time.sleep(1); continue
            t1 = clock()
            m = PWR_RE.search(out or "")
            if m:
                self.samples.append((t0, t1, float(m.group(1)) / 1000.0))
            else:
                self.errors.append("no Combined Power line")

    def stop(self):
        self._halt.set()


def phase_energy(samples, a, b):
    """Joules and covered seconds of the samples inside [a, b]. A sample's power is spread evenly over
    its own interval (powermetrics reports the average over the window it measured)."""
    joules = covered = 0.0
    for t0, t1, w in samples:
        lo, hi = max(a, t0), min(b, t1)
        if hi > lo:
            joules += w * (hi - lo); covered += hi - lo
    return joules, covered


def post(url, body, timeout=900):
    req = urllib.request.Request(url.rstrip("/") + "/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def tag():
    return f"[run {random.randrange(16**8):08x}] "


TOPICS = ["how a city water system works", "the history of the printing press", "how CPUs predict branches",
          "how bread rises", "how tides work", "the design of a suspension bridge", "how vaccines are tested"]


def decode_body(model, tokens):
    return {"model": model, "max_tokens": tokens, "temperature": 0.7, "stream": False,
            "chat_template_kwargs": {"enable_thinking": False},
            "messages": [{"role": "user", "content": tag() + "Write a long, detailed article explaining "
                          f"{random.choice(TOPICS)}. Use many sections and keep going; do not summarize early."}]}


def prefill_body(model, approx_tokens):
    words = ("alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima mike november oscar "
             "papa quebec romeo sierra tango uniform victor whiskey xray yankee zulu").split()
    rnd = random.Random()
    n = int(approx_tokens * 0.75)          # ~1.3 tokens per word for this kind of text
    text = " ".join(rnd.choice(words) for _ in range(n))
    return {"model": model, "max_tokens": 1, "temperature": 0, "stream": False,
            "chat_template_kwargs": {"enable_thinking": False},
            "messages": [{"role": "user", "content": tag() + "Read this and reply OK.\n\n" + text}]}


def summarize(name, samples, a, b, tokens, idle_w):
    j, cov = phase_energy(samples, a, b)
    dur = b - a
    if cov <= 0 or tokens <= 0:
        return {"phase": name, "error": "no samples or no tokens"}
    j_full = j * dur / cov                      # scale to the whole phase if a sliver was not sampled
    above = j_full - idle_w * dur
    wh = lambda x: x / 3600.0
    return {"phase": name, "seconds": round(dur, 1), "tokens": tokens, "tok_s": round(tokens / dur, 1),
            "coverage_pct": round(100 * cov / dur, 1), "avg_w": round(j_full / dur, 1),
            "wh_per_1k_total": round(wh(j_full) / tokens * 1000, 4),
            "wh_per_1k_above_idle": round(wh(above) / tokens * 1000, 4)}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--url", default="http://127.0.0.1:11234/v1")
    ap.add_argument("--model", default="qwen4-35b-a3b")
    ap.add_argument("--idle", type=float, default=30, help="idle seconds measured first (default 30)")
    ap.add_argument("--runs", type=int, default=3, help="decode requests (default 3)")
    ap.add_argument("--tokens", type=int, default=3000, help="max output tokens per decode request (default 3000)")
    ap.add_argument("--prefill", type=int, default=30000, help="approx prompt tokens for the prefill phase, 0 = skip")
    ap.add_argument("--prefill-runs", type=int, default=3, help="prefill prompts, back to back (default 3)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    if subprocess.run(["sudo", "-n", "-l", PM[-1]], capture_output=True).returncode != 0:
        sys.exit("error: sudo -n cannot run /usr/local/bin/run-powermetrics (the System Monitor's sudoers grant)")
    s = Sampler(); s.start()
    try:
        print(f"→ idle {a.idle:.0f} s (model loaded, no requests)")
        i0 = clock(); time.sleep(a.idle); i1 = clock()
        j, cov = phase_energy(s.samples, i0, i1)
        if cov <= 0:
            sys.exit("error: no power samples during idle: " + "; ".join(s.errors[-3:]))
        idle_w = j / cov
        print(f"  {idle_w:.1f} W over {len(s.samples)} samples")

        res = {"idle_w": round(idle_w, 1), "model": a.model, "phases": []}
        windows = []
        print(f"→ decode: {a.runs} x up to {a.tokens} tokens, thinking off")
        d0 = clock(); toks = 0
        for n in range(a.runs):
            r = post(a.url, decode_body(a.model, a.tokens))
            t = (r.get("usage") or {}).get("completion_tokens") or 0
            toks += t; print(f"  run {n + 1}: {t} tokens")
        windows.append(("decode", d0, clock(), toks))

        if a.prefill:
            print(f"→ prefill: {a.prefill_runs} x ~{a.prefill}-token prompt, 1 output token each")
            p0 = clock(); pt = 0
            for n in range(a.prefill_runs):
                r = post(a.url, prefill_body(a.model, a.prefill))
                t = (r.get("usage") or {}).get("prompt_tokens") or 0
                pt += t; print(f"  run {n + 1}: {t} prompt tokens")
            windows.append(("prefill", p0, clock(), pt))
        # the sample in flight at the end of the last phase must finish before the phases are summed
        longest = max((t1 - t0 for t0, t1, _ in s.samples), default=5.0)
        time.sleep(longest + 1.5)
    finally:
        s.stop()
    for name, w0, w1, n in windows:
        res["phases"].append(summarize(name, s.samples, w0, w1, n, idle_w))
    for p in res["phases"]:
        if "error" in p:
            print(f"{p['phase']}: {p['error']}"); continue
        print(f"{p['phase']:8} {p['tokens']:6} tok in {p['seconds']:6.1f} s ({p['tok_s']} tok/s), "
              f"{p['avg_w']} W avg, coverage {p['coverage_pct']}%  ->  "
              f"{p['wh_per_1k_total']} Wh/1K tok total, {p['wh_per_1k_above_idle']} above idle")
    print("SoC only (CPU + GPU + ANE from powermetrics): DRAM, SSD, fans and PSU losses are not included.")
    if s.errors:
        print(f"({len(s.errors)} sampler errors, last: {s.errors[-1]})")
    if a.json:
        print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
