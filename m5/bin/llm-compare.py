#!/usr/bin/env python3
"""
llm-compare.py — answer-quality comparison of two setups of the same model (engine, quant, settings),
judged blind. Python 3 stdlib only.

  run     send every prompt to one server and save the answers as ~/llm-compare/<label>.json
  report  build a blind side-by-side page from two saved runs: per prompt you pick the better
          answer (or "same") without knowing which setup wrote it, then press Reveal
  grade   run the self-grading tasks (m5/tests/graded-tasks.json) and score them pass/fail with no
          judging: code runs against hidden tests, tool calls and JSON are compared to the expected
          value, answers and formats are checked by rule. Saves ~/llm-compare/<label>.graded.json, with
          each reply's reasoning tail and a loop flag ([LOOP xN]: the same passage 4+ times in the reasoning,
          or the same line 6+ times in the answer)
  grade-diff  compare two graded runs task by task and per category

  ~/bin/llm-compare.py run --label mlx  --url http://127.0.0.1:11234/v1
  ~/bin/llm-compare.py run --label other --url http://127.0.0.1:11236/v1 --model flash-next-test
  ~/bin/llm-compare.py report mlx gguf          # writes ~/llm-compare/mlx-vs-gguf.html; open it
  ~/bin/llm-compare.py run --label nomtp --url http://127.0.0.1:11234/v1 --only 2,3,7 --extra '{"enable_mtp": false}'
  ~/bin/llm-compare.py grade --label mlx-26.11.2 --url http://127.0.0.1:11234/v1 --runs 3
  ~/bin/llm-compare.py grade --label gemma --url http://127.0.0.1:11235/v1 --model gemma-4-26b-a4b-it-qat
  ~/bin/llm-compare.py grade --label mlx-26.11.2-hard --url http://127.0.0.1:11234/v1 --tier hard --runs 3
  ~/bin/llm-compare.py grade --label gemma-vision --url http://127.0.0.1:11235/v1 --model gemma-4-26b-a4b-it-qat --tier vision --runs 3
  ~/bin/llm-compare.py grade-diff mlx-26.11.2 splash-1.7.1

Graded code runs the model's Python in a child process: on macOS inside sandbox-exec (no network,
writes only to its own temp folder), with CPU, file-size and wall-clock limits, isolated Python (-I),
and an empty environment. Skip code tasks with --no-code.

Prompts: m5/tests/quality-prompts.md (each "### " heading starts a prompt; "> Check:" lines are
judging notes, not sent). Settings match Auto's Flash route: thinking on, medium effort,
temperature 1.0, top_p 0.95, top_k 20, max_tokens 8192. The kwargs are ignored by LM Studio, whose
rewritten GGUF template defaults to medium, so both setups think at medium. Reasoning is not shown
in the report, only the answers; speed and token counts stay hidden until Reveal.
Results stay in ~/llm-compare (never commit them: answers may contain personal context).
"""
import argparse, base64, html, json, os, random, re, shutil, statistics, subprocess, sys, tempfile, time, urllib.error, urllib.request

HERE = os.path.dirname(os.path.realpath(__file__))
DEFAULT_PROMPTS = os.path.join(HERE, "..", "tests", "quality-prompts.md")
DEFAULT_TASKS = os.path.join(HERE, "..", "tests", "graded-tasks.json")
OUT_DIR = os.path.expanduser("~/llm-compare")
THINK_RE = re.compile(r"<think>.*?</think>\s*", re.S)


def load_prompts(path):
    try:
        text = open(os.path.expanduser(path), encoding="utf-8").read()
    except FileNotFoundError:
        sys.exit(f"prompts file not found: {path}")
    prompts, cur = [], None
    for line in text.splitlines():
        if line.startswith("### "):
            cur = {"title": line[4:].strip(), "lines": [], "check": []}
            prompts.append(cur)
        elif cur is not None:
            if line.startswith("> Check:"):
                cur["check"].append(line[len("> Check:"):].strip())
            else:
                cur["lines"].append(line)
    out = []
    for p in prompts:
        body = "\n".join(p["lines"]).strip()
        if body:
            out.append({"title": p["title"], "prompt": body, "check": " ".join(p["check"])})
    if not out:
        sys.exit(f"no prompts ('### ' headings) in {path}")
    return out


def cmd_run(a):
    prompts = load_prompts(a.prompts)
    try:
        extra = json.loads(a.extra) if a.extra else {}
    except json.JSONDecodeError as e:
        sys.exit(f"--extra is not valid JSON: {e}")
    if not isinstance(extra, dict):
        sys.exit("--extra must be a JSON object, e.g. '{\"enable_mtp\": false}'")
    if a.only:
        keep = {int(x) for x in a.only.split(",")}
        prompts = [p for i, p in enumerate(prompts, 1) if i in keep]
    os.makedirs(OUT_DIR, exist_ok=True)
    out_path = os.path.join(OUT_DIR, f"{a.label}.json")
    url = a.url.rstrip("/") + "/chat/completions"
    results = []
    print(f"{len(prompts)} prompts → {url} (model {a.model}), saving to {out_path}")
    for i, p in enumerate(prompts, 1):
        body = {"model": a.model, "max_tokens": a.max_tokens, "temperature": 1.0, "top_p": 0.95, "top_k": 20,
                "chat_template_kwargs": {"enable_thinking": True, "reasoning_effort": a.effort},
                "messages": [{"role": "user", "content": p["prompt"]}], **extra}
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=a.timeout) as r:
                m = json.load(r)
        except urllib.error.HTTPError as e:
            sys.exit(f"prompt {i}: HTTP {e.code} {e.read().decode('utf-8', 'ignore')[:300]}")
        except (urllib.error.URLError, TimeoutError) as e:
            sys.exit(f"prompt {i}: cannot reach {url}: {getattr(e, 'reason', e)}")
        dt = time.time() - t0
        ch = (m.get("choices") or [{}])[0]
        msg = ch.get("message") or {}
        content = msg.get("content") or ""
        reasoning = msg.get("reasoning_content") or msg.get("reasoning") or ""
        inline = re.findall(r"<think>(.*?)</think>", content, re.S)
        if inline:
            reasoning += "".join(inline)
            content = THINK_RE.sub("", content)
        u = m.get("usage") or {}
        rec = {"title": p["title"], "prompt": p["prompt"], "check": p["check"], "answer": content.strip(),
               "reasoning_chars": len(reasoning), "completion_tokens": u.get("completion_tokens"),
               "seconds": round(dt, 1), "finish": ch.get("finish_reason")}
        results.append(rec)
        tok = rec["completion_tokens"] or 0
        print(f"  {p['title'][:44]:44} {dt:6.1f} s  {tok:6} tok  {tok / dt if dt else 0:5.1f} tok/s  "
              f"answer {len(rec['answer']):6,} chars  {rec['finish']}")
        with open(out_path, "w") as f:      # save after each prompt so an interrupted run keeps its answers
            json.dump({"label": a.label, "url": a.url, "model": a.model, "effort": a.effort,
                       "max_tokens": a.max_tokens, "extra": extra, "date": time.strftime("%Y-%m-%d %H:%M"),
                       "results": results}, f, indent=1)
    capped = sum(1 for r in results if r["finish"] == "length")
    print(f"Saved {out_path}" + (f"  ({capped} answer(s) hit the {a.max_tokens}-token cap)" if capped else ""))


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Blind Answer Comparison</title>
<style>
:root{--bg:#fafaf9;--fg:#1c1917;--muted:#78716c;--card:#fff;--line:#e7e5e4;--acc:#2563eb;--pick:#dbeafe;--code:#f5f5f4}
@media (prefers-color-scheme:dark){:root{--bg:#171717;--fg:#e7e5e4;--muted:#a8a29e;--card:#1f1f1f;--line:#333;--acc:#60a5fa;--pick:#1e3a5f;--code:#262626}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.55 -apple-system,system-ui,sans-serif}
main{max-width:1400px;margin:0 auto;padding:16px}h1{font-size:22px;margin:8px 0}
.meta{color:var(--muted);font-size:13px}.q{border:1px solid var(--line);border-radius:10px;margin:22px 0;background:var(--card)}
.qh{padding:12px 16px;border-bottom:1px solid var(--line)}.qh h2{font-size:17px;margin:0 0 6px}
.prompt{white-space:pre-wrap;font-size:14px}.check{display:none;margin-top:8px;font-size:13px;color:var(--muted)}
.show-checks .check{display:block}.cols{display:grid;grid-template-columns:1fr 1fr}
@media (max-width:800px){.cols{grid-template-columns:1fr}}
.ans{padding:12px 16px;border-right:1px solid var(--line);min-width:0;overflow-x:auto}.ans:last-child{border-right:0}
.ans h3{font-size:14px;margin:0 0 8px;color:var(--muted)}.ans.picked{background:var(--pick)}
.who{display:none;font-weight:600;color:var(--acc)}.revealed .who{display:inline}
.stats{display:none;font-size:12px;color:var(--muted);margin-top:8px}.revealed .stats{display:block}
.pick{padding:10px 16px;border-top:1px solid var(--line);display:flex;gap:14px;flex-wrap:wrap}
button{font:inherit;padding:6px 12px;border-radius:8px;border:1px solid var(--line);background:var(--card);color:var(--fg);cursor:pointer}
button.on{border-color:var(--acc);color:var(--acc);font-weight:600}
.bar{position:sticky;top:0;background:var(--bg);padding:10px 0;border-bottom:1px solid var(--line);display:flex;gap:10px;flex-wrap:wrap;align-items:center;z-index:2}
#tally{font-weight:600}table{border-collapse:collapse;margin:8px 0}td,th{border:1px solid var(--line);padding:4px 8px;vertical-align:top}
pre{background:var(--code);padding:8px;border-radius:6px;overflow-x:auto}code{background:var(--code);padding:0 3px;border-radius:3px}
.ans p{margin:6px 0}.ans ul,.ans ol{padding-left:22px;margin:6px 0}
</style></head><body><main>
<h1>Blind answer comparison</h1>
<p class="meta">__META__</p>
<div class="bar"><button id="checks">Show judging notes</button><button id="reveal">Reveal</button><span id="tally"></span></div>
<div id="qs"></div></main>
<script>
const DATA = __DATA__;
function esc(s){return s.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;")}
function inline(s){return esc(s).replace(/`([^`]+)`/g,"<code>$1</code>").replace(/\\*\\*([^*]+)\\*\\*/g,"<b>$1</b>").replace(/(^|[^*])\\*([^*\\n]+)\\*/g,"$1<i>$2</i>")}
function md(src){
  const lines=src.split("\\n"); let out=[], i=0;
  while(i<lines.length){
    let l=lines[i];
    if(/^```/.test(l)){let b=[];i++;while(i<lines.length&&!/^```/.test(lines[i]))b.push(lines[i++]);i++;out.push("<pre>"+esc(b.join("\\n"))+"</pre>");continue}
    if(/^\\s*\\|.*\\|\\s*$/.test(l)&&i+1<lines.length&&/^\\s*\\|[\\s:|-]+\\|\\s*$/.test(lines[i+1])){
      const row=r=>r.trim().replace(/^\\||\\|$/g,"").split("|").map(c=>inline(c.trim()));
      let h=row(l);i+=2;let t="<table><tr>"+h.map(c=>"<th>"+c+"</th>").join("")+"</tr>";
      while(i<lines.length&&/^\\s*\\|.*\\|\\s*$/.test(lines[i]))t+="<tr>"+row(lines[i++]).map(c=>"<td>"+c+"</td>").join("")+"</tr>";
      out.push(t+"</table>");continue}
    let m=l.match(/^(#{1,6})\\s+(.*)/);if(m){out.push("<p><b>"+inline(m[2])+"</b></p>");i++;continue}
    if(/^\\s*([-*+]|\\d+[.)])\\s+/.test(l)){let ol=/^\\s*\\d/.test(l),items=[];
      while(i<lines.length&&/^\\s*([-*+]|\\d+[.)])\\s+/.test(lines[i]))items.push("<li>"+inline(lines[i++].replace(/^\\s*([-*+]|\\d+[.)])\\s+/,""))+"</li>");
      out.push((ol?"<ol>":"<ul>")+items.join("")+(ol?"</ol>":"</ul>"));continue}
    if(l.trim()===""){i++;continue}
    let p=[];while(i<lines.length&&lines[i].trim()!==""&&!/^(```|#{1,6}\\s|\\s*([-*+]|\\d+[.)])\\s)/.test(lines[i])&&!/^\\s*\\|.*\\|\\s*$/.test(lines[i]))p.push(lines[i++]);
    if(p.length)out.push("<p>"+inline(p.join(" "))+"</p>");else{out.push("<p>"+inline(l)+"</p>");i++}
  }
  return out.join("\\n")}
const picks={};
function stat(r){const tok=r.completion_tokens||0;return `${r.seconds} s · ${tok} tokens · ${r.seconds?(tok/r.seconds).toFixed(1):"?"} tok/s · reasoning ${r.reasoning_chars.toLocaleString()} chars · ${r.finish}`}
function render(){
  const qs=document.getElementById("qs");
  DATA.items.forEach((it,n)=>{
    const d=document.createElement("div");d.className="q";
    const sides=it.order.map((k,j)=>`<div class="ans" data-side="${k}"><h3>Answer ${j+1} <span class="who">— ${esc(DATA.labels[k])}</span></h3>${md(it[k].answer||"(empty)")}<div class="stats">${esc(stat(it[k]))}</div></div>`).join("");
    d.innerHTML=`<div class="qh"><h2>${esc(it.title)}</h2><div class="prompt">${esc(it.prompt)}</div>${it.check?`<div class="check">Judging note: ${esc(it.check)}</div>`:""}</div>
      <div class="cols">${sides}</div>
      <div class="pick"><button data-v="${it.order[0]}">Answer 1 better</button><button data-v="same">About the same</button><button data-v="${it.order[1]}">Answer 2 better</button></div>`;
    d.querySelectorAll(".pick button").forEach(b=>b.onclick=()=>{picks[n]=b.dataset.v;
      d.querySelectorAll(".pick button").forEach(x=>x.classList.toggle("on",x===b));
      d.querySelectorAll(".ans").forEach(x=>x.classList.toggle("picked",x.dataset.side===b.dataset.v));tally()});
    qs.appendChild(d)})}
function tally(){const n=Object.keys(picks).length;let s=`${n} of ${DATA.items.length} judged`;
  if(document.body.classList.contains("revealed")){const c={a:0,b:0,same:0};Object.values(picks).forEach(v=>c[v]++);
    s+=` — ${DATA.labels.a}: ${c.a} · ${DATA.labels.b}: ${c.b} · same: ${c.same}`}
  document.getElementById("tally").textContent=s}
document.getElementById("checks").onclick=()=>document.body.classList.toggle("show-checks");
document.getElementById("reveal").onclick=()=>{document.body.classList.add("revealed");tally()};
render();tally();
</script></body></html>"""


def cmd_report(a):
    runs = []
    for lab in (a.a, a.b):
        path = lab if lab.endswith(".json") else os.path.join(OUT_DIR, f"{lab}.json")
        try:
            runs.append(json.load(open(path)))
        except FileNotFoundError:
            sys.exit(f"no saved run: {path} (run it first)")
    ra, rb = runs
    by_title = {r["title"]: r for r in rb["results"]}
    items = []
    for r in ra["results"]:
        other = by_title.get(r["title"])
        if not other:
            print(f"skipped (only in {ra['label']}): {r['title']}")
            continue
        order = ["a", "b"]
        random.shuffle(order)
        items.append({"title": r["title"], "prompt": r["prompt"], "check": r.get("check", ""),
                      "a": r, "b": other, "order": order})
    if not items:
        sys.exit("the two runs have no prompts in common")
    data = {"labels": {"a": ra["label"], "b": rb["label"]}, "items": items}
    meta = (f"{len(items)} prompts · setups: {ra['label']} ({ra['date']}) and {rb['label']} ({rb['date']}), "
            f"shown in random order per prompt · effort {ra.get('effort')} / {rb.get('effort')}, "
            f"cap {ra.get('max_tokens')} tokens")
    page = PAGE.replace("__META__", html.escape(meta)).replace("__DATA__", json.dumps(data).replace("</", "<\\/"))
    os.makedirs(OUT_DIR, exist_ok=True)
    out = os.path.expanduser(a.out) if a.out else os.path.join(OUT_DIR, f"{ra['label']}-vs-{rb['label']}.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(page)
    print(f"Wrote {out}\nOpen it: open '{out}'")


# ---------------------------------------------------------------- grade: self-scoring tasks

LAST_USAGE = {}


def chat(url, body, timeout):
    """POST one chat completion; return (message, finish_reason, completion_tokens, seconds) or raise.
    The reply's usage (prompt_tokens included) is kept in LAST_USAGE for the run record."""
    global LAST_USAGE
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        m = json.load(r)
    LAST_USAGE = m.get("usage") or {}
    ch = (m.get("choices") or [{}])[0]
    return ch.get("message") or {}, ch.get("finish_reason"), (m.get("usage") or {}).get("completion_tokens"), time.time() - t0


def visible(msg):
    """Answer text with any inline <think> block removed (an unclosed one, cut off at the cap, too)."""
    return re.sub(r"<think>.*\Z", "", THINK_RE.sub("", msg.get("content") or ""), flags=re.S).strip()


def reasoning(msg):
    """The reply's reasoning: reasoning_content (mlx-serve), reasoning, or inline <think> text."""
    r = msg.get("reasoning_content") or msg.get("reasoning") or ""
    if not r:
        r = "\n".join(re.findall(r"<think>(.*?)(?:</think>|\Z)", msg.get("content") or "", re.S))
    return r


def loop_check(text, min_len=40, repeats=4):
    """A thinking loop shows as the same passage over and over. Returns None or {"repeats", "text"}: the
    most-repeated line or sentence of at least min_len characters seen at least `repeats` times, or, failing
    that, the reasoning's last 200 characters if they occur `repeats`+ times in its last 20,000. Code is left
    out (fenced blocks and code-like lines): drafting a function repeats its lines without looping. Three
    repeats flagged a re-quoted log line and a redrafted `raise` on Dec 6, so it takes four."""
    if not text:
        return None
    text = re.sub(r"```.*?(?:```|\Z)", " ", text, flags=re.S)
    text = "\n".join(l for l in text.splitlines()
                     if not re.match(r"\s*(def |class |return\b|raise\b|if |elif |else:|for |while |import |from |\S+\s*[-+*/]?=[^=])", l))
    parts = [re.sub(r"\s+", " ", x).strip().lower() for x in re.split(r"(?<=[.!?])\s+|\n+", text)]
    counts = {}
    for x in parts:
        if len(x) >= min_len:
            counts[x] = counts.get(x, 0) + 1
    if counts:
        top, n = max(counts.items(), key=lambda kv: kv[1])
        if n >= repeats:
            return {"repeats": n, "text": top[:120]}
    tail = text[-20000:]
    probe = tail[-200:]
    if len(probe) == 200 and probe.strip() and tail.count(probe) >= repeats:
        return {"repeats": tail.count(probe), "text": probe[:120]}
    return None


def answer_loop_check(text, repeats=6, min_len=30):
    """A loop while writing shows in the answer, often inside code: the same non-trivial line `repeats`+ times,
    or the answer's last 200 characters 4+ times in its last 20,000."""
    if not text:
        return None
    counts = {}
    for l in text.splitlines():
        l = l.strip()
        if len(l) >= min_len and re.search(r"[A-Za-z0-9]", l):   # not divider lines such as "# -----"
            counts[l] = counts.get(l, 0) + 1
    if counts:
        top, n = max(counts.items(), key=lambda kv: kv[1])
        if n >= repeats:
            return {"repeats": n, "text": "answer: " + top[:110]}
    tail = text[-20000:]
    probe = tail[-200:]
    if len(probe) == 200 and probe.strip() and tail.count(probe) >= 4:
        return {"repeats": tail.count(probe), "text": "answer: " + probe[:110]}
    return None


def run_record(msg, verdict, why, dt, tok, finish):
    """One graded run as saved: verdict, timing, the visible answer, the reasoning's tail and a loop flag."""
    r = reasoning(msg)
    return {"verdict": verdict, "why": why, "seconds": round(dt, 1), "tokens": tok, "finish": finish,
            "answer": visible(msg)[:4000], "tool_calls": [[nm, ag] for nm, ag in tool_calls(msg)],
            "reasoning_chars": len(r), "reasoning_tail": r[-1500:], "loop": loop_check(r) or answer_loop_check(visible(msg)),
            "answer_chars": len(visible(msg)),
            "prompt_tokens": LAST_USAGE.get("prompt_tokens")}


def flag(run):
    """Text added to a printed result line: a loop, or a cap hit while still reasoning."""
    if run.get("loop"):
        return f"  [LOOP x{run['loop']['repeats']}: {run['loop']['text'][:50]!r}]"
    if run.get("finish") == "length" and not run.get("answer"):
        return "  [cap hit while reasoning, no loop found]"
    return ""


def match(expect, got, tol=1e-6):
    """True if got matches expect. Dicts match key by key, lists in order; {"ci": s} is a case-insensitive,
    whitespace-trimmed string; numbers compare with tolerance; booleans must be booleans."""
    if isinstance(expect, dict) and set(expect) == {"ci"}:
        return isinstance(got, str) and got.strip().lower() == expect["ci"].lower()
    if isinstance(expect, bool) or isinstance(got, bool):
        return expect is got
    if isinstance(expect, (int, float)):
        if isinstance(got, str):
            m = re.search(r"-?\d[\d,]*(?:\.\d+)?", got)
            if not m:
                return False
            got = float(m.group(0).replace(",", ""))
        return isinstance(got, (int, float)) and abs(got - expect) <= tol
    if isinstance(expect, str):
        return isinstance(got, str) and got.strip() == expect
    if isinstance(expect, list):
        return isinstance(got, list) and len(got) == len(expect) and all(match(e, g, tol) for e, g in zip(expect, got))
    if isinstance(expect, dict):
        return isinstance(got, dict) and all(k in got and match(v, got[k], tol) for k, v in expect.items())
    return expect == got


def exact_keys(expect, got):
    """Every dict in got has exactly the keys of the matching dict in expect."""
    if isinstance(expect, dict) and set(expect) != {"ci"}:
        return isinstance(got, dict) and set(got) == set(expect) and all(exact_keys(v, got[k]) for k, v in expect.items())
    if isinstance(expect, list):
        return isinstance(got, list) and all(exact_keys(e, g) for e, g in zip(expect, got))
    return True


def strip_fence(text):
    m = re.search(r"```(?:json)?\s*\n(.*?)```", text, re.S)
    return (m.group(1) if m else text).strip()


SANDBOX_PROFILE = """(version 1)
(allow default)
(deny network*)
(deny file-write*)
(allow file-write* (subpath "{tmp}") (literal "/dev/null") (literal "/dev/stdout") (literal "/dev/stderr"))
"""


def run_python(code, tests, timeout=20):
    """Run code + tests in an isolated child Python. Returns (passed, detail)."""
    tmp = os.path.realpath(tempfile.mkdtemp(prefix="llmgrade-"))
    try:
        path = os.path.join(tmp, "t.py")
        with open(path, "w") as f:
            f.write(code + "\n\n# --- hidden tests ---\n" + tests + "\nprint('ALL TESTS PASSED')\n")
        cmd = [sys.executable, "-I", path]
        if shutil.which("sandbox-exec"):
            prof = os.path.join(tmp, "p.sb")
            with open(prof, "w") as f:
                f.write(SANDBOX_PROFILE.format(tmp=tmp))
            cmd = ["sandbox-exec", "-f", prof] + cmd

        def limits():
            import resource
            for lim, val in ((resource.RLIMIT_CPU, 15), (resource.RLIMIT_FSIZE, 10 << 20)):
                try:
                    resource.setrlimit(lim, (val, val))
                except (ValueError, OSError):
                    pass
        try:
            p = subprocess.run(cmd, cwd=tmp, env={"PATH": "/usr/bin:/bin", "HOME": tmp, "TMPDIR": tmp},
                               capture_output=True, text=True, timeout=timeout, preexec_fn=limits)
        except subprocess.TimeoutExpired:
            return False, f"timed out after {timeout}s"
        if p.returncode == 0 and "ALL TESTS PASSED" in p.stdout:
            return True, "tests passed"
        if p.returncode < 0:
            return False, "killed (CPU limit or signal %d)" % -p.returncode
        err = (p.stderr.strip().splitlines() or ["exit %d" % p.returncode])[-1]
        return False, err[:160]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def tool_calls(msg):
    """[(name, args_dict)] from OpenAI tool_calls, or from Qwen-style <tool_call>{json}</tool_call> in content."""
    out = []
    for tc in msg.get("tool_calls") or []:
        fn = tc.get("function") or {}
        args = fn.get("arguments") or {}
        if isinstance(args, str):
            try:
                args = json.loads(args) if args.strip() else {}
            except json.JSONDecodeError:
                args = {"__unparsed__": args}
        out.append((fn.get("name"), args))
    if not out:
        for blob in re.findall(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", msg.get("content") or "", re.S):
            try:
                j = json.loads(blob)
                out.append((j.get("name"), j.get("arguments") or j.get("parameters") or {}))
            except json.JSONDecodeError:
                pass
    return out


def words(s):
    return re.findall(r"[\w'’-]+", s)


def grade_one(task, msg, no_code):
    """(verdict, detail): verdict is 'pass', 'fail' or 'skip'."""
    g, text = task["grade"], visible(msg)
    t = g["type"]
    if t == "python":
        if no_code:
            return "skip", "--no-code"
        blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, re.S)
        if not blocks:
            return "fail", "no code block"
        code = max(blocks, key=len)
        if g.get("forbid_regex") and re.search(g["forbid_regex"], code):
            return "fail", "used a forbidden import or call"
        ok, why = run_python((g["prelude"] + "\n\n# --- answer ---\n" if g.get("prelude") else "") + code, g["tests"])
        return ("pass" if ok else "fail"), why
    if t == "tool":
        calls = tool_calls(msg)
        if not calls:
            return "fail", "no tool call"
        name, args = calls[0]
        if name != g["name"]:
            return "fail", f"called {name}"
        bad = [k for k, v in g["args"].items() if k not in args or not match(v, args[k])]
        return ("fail", "wrong " + ", ".join(f"{k}={args.get(k)!r}" for k in bad)) if bad else ("pass", f"{name} ok")
    if t == "no_tool":
        if tool_calls(msg):
            return "fail", f"called {tool_calls(msg)[0][0]}"
        missing = [c for c in g.get("contains", []) if c not in text]
        return ("fail", "missing " + ", ".join(missing)) if missing else ("pass", "answered directly")
    if t == "json":
        raw = strip_fence(text)
        try:
            got = json.loads(raw)
        except json.JSONDecodeError as e:
            return "fail", f"not JSON ({e.msg})"
        if not match(g["expect"], got, g.get("tol", 1e-6)):
            return "fail", "values differ: " + raw[:120].replace("\n", " ")
        if g.get("exact_keys") and not exact_keys(g["expect"], got):
            return "fail", "extra or missing keys"
        return "pass", "matches"
    if t == "answer":
        lines = [m.strip() for m in re.findall(r"(?im)^\s*\**\s*ANSWER\s*\**\s*:\s*\**(.+?)\**\s*$", text)]
        if not lines:
            return "fail", "no 'ANSWER:' line"
        got = lines[-1].rstrip(".").strip("`'\" ")
        if g.get("digits"):
            got = re.sub(r"[^\d]", "", got)
        ok = any(match(e, got, g.get("tol", 1e-6)) for e in g.get("any", [g.get("expect")]))
        return ("pass" if ok else "fail", f"ANSWER: {got[:60]}")
    if t == "format":
        body = text.strip()
        lines = [l for l in body.splitlines() if l.strip()]
        if "exact" in g and body.strip().rstrip(".").lower() != g["exact"]:
            return "fail", f"got {body[:40]!r}"
        if "lines" in g and len(lines) != g["lines"]:
            return "fail", f"{len(lines)} lines"
        if "bullets" in g:
            bl = [l for l in lines if re.match(r"\s*[-*•]\s+", l)]
            if len(bl) != g["bullets"]:
                return "fail", f"{len(bl)} bullets"
            if g.get("only_bullets") and len(bl) != len(lines):
                return "fail", "text besides the bullets"
            long = [len(words(re.sub(r"^\s*[-*•]\s+", "", l))) for l in bl if len(words(re.sub(r"^\s*[-*•]\s+", "", l))) > g.get("max_words_per_bullet", 10 ** 6)]
            if long:
                return "fail", f"bullet of {long[0]} words"
        if "max_words" in g and len(words(body)) > g["max_words"]:
            return "fail", f"{len(words(body))} words"
        if "not_regex" in g and re.search(g["not_regex"], body):
            return "fail", "banned text present"
        if "regex" in g and not re.search(g["regex"], body):
            return "fail", "expected text missing"
        for rx in g.get("all_regex", []):
            if not re.search(rx, body):
                return "fail", f"missing /{rx}/"
        return "pass", "format ok"
    return "fail", f"unknown grade type {t}"


# ---------------------------------------------------------------- hard tier: generated prompts and tool chains

FIRST = ("Ada Bram Cato Dina Emil Fara Gus Hana Ivo Juna Kai Lena Milo Nora Otto Pia Quin Rosa Sven Tara "
         "Uli Vera Wim Xena Yara Zeno Alba Bodo Cira Dario Elin Femi Gita Hugo Iris Jori Kira Luca Maja Nils").split()
LAST = ("Lind Moreau Okafor Sato Brandt Costa Novak Haas Rossi Vidal Kerr Holm Petrov Dahl Ferreira Lucas Weber "
        "Marsh Quist Romero Silva Toft Ueda Varga Wolfe Young Zamora Ibsen Jansen Kowal").split()
CITIES = ("Oslo Bergen Lyon Porto Graz Ghent Turku Cork Brno Pisa Malmo Leeds Basel Split Riga Tartu Lille Bonn "
          "Gdansk Aarhus Bilbao Seville Utrecht Krakow Vilnius Tallinn Zagreb Bremen Toulouse Coimbra Salzburg "
          "Lugano Galway Bruges Uppsala Trondheim Nantes Verona Leipzig Valencia").split()


def gen_haystack(spec):
    """Deterministic operations log of about approx_tokens tokens with a two-hop fact chain buried at the
    given depths. Returns (prompt, expected_answer)."""
    rnd = random.Random(spec["seed"])
    people = [f"{f} {l}" for f in FIRST for l in LAST]
    rnd.shuffle(people)
    target_city = rnd.choice(CITIES)
    target, people = people[0], people[1:]
    code = f"{rnd.randint(1000, 9999)}"
    old = f"{rnd.randint(1000, 9999)}"
    while old == code:
        old = f"{rnd.randint(1000, 9999)}"
    plant = [f"Staffing note: the {target_city} office is managed by {target}.",
             f"Facilities: {target}'s locker code is {code}."]
    if spec.get("decoy"):
        plant.insert(1, f"Facilities: locker code {old}, formerly {target}'s, was retired in March and must not be used.")
    other_cities = [c for c in CITIES if c != target_city]
    filler, want = [], spec["approx_tokens"] * 4          # ~4 characters per token
    size = 0
    while size < want:
        k = rnd.random()
        who = rnd.choice(people)
        if k < 0.3:
            line = f"Staffing note: the {rnd.choice(other_cities)} office is managed by {who}."
        elif k < 0.6:
            line = f"Facilities: {who}'s locker code is {rnd.randint(1000, 9999)}."
        elif k < 0.8:
            line = f"Quarterly review for {rnd.choice(CITIES)} recorded {rnd.randint(3, 90)} open tickets and {rnd.randint(0, 9)} escalations."
        else:
            line = f"Maintenance: badge reader {rnd.randint(10, 99)} at the {rnd.choice(CITIES)} office was serviced on day {rnd.randint(1, 28)}."
        filler.append(line)
        size += len(line) + 1
    for frac, line in zip(spec["depths"], plant):
        filler.insert(int(len(filler) * frac), line)
    q = (f"Question: what is the current locker code of the person who manages the {target_city} office? "
         "End with a final line 'ANSWER: <code>'.")
    prompt = ("Below is an operations log, one entry per line. Read it, then answer the question after it.\n\n"
              + "\n".join(filler) + "\n\n" + q)
    return prompt, code, target_city


# ---------------------------------------------------------------- long tier: a generated ~110K-token codebase

VERBS = "collect filter merge rank group score index trim split tally batch sync audit export import normalize".split()
NOUNS = ("ticket order invoice refund shipment customer account ledger payout voucher coupon carrier parcel "
         "warehouse supplier quote credit statement").split()
AREAS = "ops finance support logistics sales reporting compliance partner".split()
FIELDS = "amount qty weight age priority attempts retries score".split()


def _filler_module(rnd, i):
    """One plausible, importable module: a constants table and two or three small functions."""
    area, noun = rnd.choice(AREAS), rnd.choice(NOUNS)
    path = f"{area}/{noun}_{rnd.choice(VERBS)}_{i}.py"
    out = [f"# === file: {path} ===", f'"""{area.title()} helpers for {noun} records (module {i})."""', ""]
    const = f"{area.upper()}_{noun.upper()}_LIMITS_{i}"
    out.append(f"{const} = {{" + ", ".join(f'"{rnd.choice(FIELDS)}_{k}": {rnd.randint(1, 500)}' for k in range(4)) + "}")
    out.append("")
    for j in range(rnd.randint(2, 3)):
        v, f, k = rnd.choice(VERBS), rnd.choice(FIELDS), rnd.randint(1, 90)
        name = f"{v}_{noun}_{f}_{i}_{j}"
        kind = rnd.random()
        if kind < 0.4:
            out += [f"def {name}(items, limit={rnd.randint(5, 200)}):",
                    f'    """{v.title()} {noun} records whose {f} exceeds {k}, for the {area} report; at most limit."""',
                    "    out = []", "    for it in items:", f'        if it.get("{f}", 0) > {k}:', "            out.append(it)",
                    "        if len(out) >= limit:", "            break", "    return out", ""]
        elif kind < 0.7:
            out += [f"def {name}(rows):",
                    f'    """Sum {f} per key for {noun} rows; rows are (key, {f}) pairs. Used by the nightly {area} job."""',
                    "    totals = {}", "    for key, val in rows:", "        totals[key] = totals.get(key, 0) + val",
                    f"    return {{k: v for k, v in totals.items() if v >= {const}.get('{f}_0', {k})}}", ""]
        else:
            out += [f"def {name}(record, default={k}):",
                    f'    """Return the {f} of a {noun} record clamped to [0, {k * 10}], or default when missing."""',
                    f'    val = record.get("{f}")', "    if val is None:", "        return default",
                    f"    return max(0, min({k * 10}, val))", ""]
    return "\n".join(out)


BILLING = {
    "legacy": '''# === file: billing/tax_legacy.py ===
"""Tax rates used before 2026-03. RETIRED: kept only so old exports can be re-rendered.
Do not use in new code; current rates live in billing/tax_rates.py (TAX_TABLE)."""

LEGACY_TAX_TABLE = {"DE": 0.16, "FR": 0.196, "NL": 0.19, "SE": 0.25, "IT": 0.21, "ES": 0.18}


def legacy_tax(amount, region):
    """Tax at the retired rates (old export rendering only)."""
    return amount * LEGACY_TAX_TABLE[region]
''',
    "rates": '''# === file: billing/tax_rates.py ===
"""Current VAT rates by region, effective 2026-03-01."""

TAX_TABLE = {"DE": 0.19, "FR": 0.20, "NL": 0.21, "SE": 0.25, "IT": 0.22, "ES": 0.21}


def tax_rate(region):
    """The current rate for a region; KeyError for an unknown region."""
    return TAX_TABLE[region]
''',
    "loyalty": '''# === file: billing/loyalty.py ===
"""Loyalty tiers. History: v3 applied the discount after tax; v4 (2026-01) applies it to the
merchandise subtotal before tax, and billing/policy.py caps it."""

LOYALTY_RATES = {"none": 0.0, "silver": 0.05, "gold": 0.10, "platinum": 0.15}


def loyalty_discount(tier, subtotal):
    """Uncapped loyalty discount on the merchandise subtotal."""
    return subtotal * LOYALTY_RATES[tier]
''',
    "refund": '''# === file: billing/refunds.py ===
"""Refunds for returned lines."""


def refund_amount(line_total, region):
    """Money returned for a returned line: its price plus the tax that was charged on it."""
    return round_cents(line_total + legacy_tax(line_total, region))


def restocking_fee(line_total):
    """Flat 5% restocking fee, at least 2.00."""
    return max(2.0, round_cents(line_total * 0.05))
''',
    "money": '''# === file: billing/money.py ===
"""Money helpers. Every stored or invoiced amount goes through bank_round."""
from decimal import Decimal, ROUND_HALF_EVEN


def bank_round(x):
    """Round to cents, half to even (0.125 -> 0.12, 0.135 -> 0.14). The only rounding for invoice amounts."""
    return float(Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN))


def round_cents(x):
    """Display rounding for dashboards (half up). Not for invoices."""
    return float(Decimal(str(x)).quantize(Decimal("0.01"), rounding="ROUND_HALF_UP"))
''',
    "shipping": '''# === file: billing/shipping.py ===
"""Shipping fees by region."""

SHIPPING_BASE = {"DE": 4.90, "FR": 6.50, "NL": 5.25, "SE": 8.10, "IT": 7.00, "ES": 6.95}
PER_KG = 1.20


def shipping_fee(weight_kg, region):
    """Base fee for the region plus PER_KG per kilogram. Free shipping is decided in billing/policy.py."""
    return SHIPPING_BASE[region] + PER_KG * weight_kg
''',
    "policy": '''# === file: billing/policy.py ===
"""Invoice policy, v4.2 (2026-11). Where this file and an older docstring disagree, this file wins.

1. The loyalty discount is taken off the merchandise subtotal before tax and never exceeds DISCOUNT_CAP.
2. Shipping is free when the subtotal after the discount is at least FREE_SHIPPING_OVER.
3. Tax (current TAX_TABLE) is charged on the subtotal after the discount plus shipping.
4. Round each amount with bank_round as soon as it is computed, and compute later amounts from the rounded ones.
"""

DISCOUNT_CAP = 50.00
FREE_SHIPPING_OVER = 150.00
''',
    "settle": '''# === file: billing/settle.py ===
"""Invoice settlement."""


def settle_invoice(order):
    """Settle one order.

    order = {"region": "DE", "tier": "gold", "weight_kg": 2.5,
             "lines": [{"sku": "A-1", "qty": 2, "unit_price": 19.99}, ...]}
    Returns {"subtotal": ..., "discount": ..., "shipping": ..., "tax": ..., "total": ...}, following the
    repository's current billing rules.
    """
    raise NotImplementedError  # TODO
''',
}


def _settle_reference(order):
    from decimal import Decimal, ROUND_HALF_EVEN
    br = lambda x: float(Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN))
    tax = {"DE": 0.19, "FR": 0.20, "NL": 0.21, "SE": 0.25, "IT": 0.22, "ES": 0.21}
    base = {"DE": 4.90, "FR": 6.50, "NL": 5.25, "SE": 8.10, "IT": 7.00, "ES": 6.95}
    rate = {"none": 0.0, "silver": 0.05, "gold": 0.10, "platinum": 0.15}
    sub = br(sum(l["qty"] * l["unit_price"] for l in order["lines"]))
    disc = br(min(sub * rate[order["tier"]], 50.0))
    ship = 0.0 if br(sub - disc) >= 150.0 else br(base[order["region"]] + 1.20 * order["weight_kg"])
    t = br((sub - disc + ship) * tax[order["region"]])
    return {"subtotal": sub, "discount": disc, "shipping": ship, "tax": t, "total": br(sub - disc + ship + t)}


SETTLE_CASES = [
    {"region": "DE", "tier": "gold", "weight_kg": 2.5, "lines": [{"sku": "A-1", "qty": 2, "unit_price": 19.99}, {"sku": "B-7", "qty": 1, "unit_price": 45.00}]},
    {"region": "FR", "tier": "platinum", "weight_kg": 9.0, "lines": [{"sku": "C-3", "qty": 4, "unit_price": 120.00}]},      # cap and free shipping
    {"region": "NL", "tier": "silver", "weight_kg": 1.0, "lines": [{"sku": "D-2", "qty": 3, "unit_price": 52.63}]},        # 157.89 - 7.89 = 150.00: free
    {"region": "SE", "tier": "none", "weight_kg": 0.5, "lines": [{"sku": "E-9", "qty": 1, "unit_price": 10.00}]},
    {"region": "IT", "tier": "gold", "weight_kg": 3.0, "lines": [{"sku": "F-4", "qty": 5, "unit_price": 12.25}]},
    {"region": "ES", "tier": "silver", "weight_kg": 4.2, "lines": [{"sku": "G-1", "qty": 2, "unit_price": 74.99}, {"sku": "H-8", "qty": 3, "unit_price": 0.35}]},
]


def gen_codebase(spec):
    """Deterministic billing-service source of about approx_tokens tokens (all files in one namespace), with
    the billing modules planted at fixed depths. Returns (source, settle_tests)."""
    rnd = random.Random(spec["seed"])
    want = spec["approx_tokens"] * 3.3                    # code tokenizes denser than prose
    mods, size, i = [], 0, 0
    while size < want:
        m = _filler_module(rnd, i)
        mods.append(m)
        size += len(m) + 1
        i += 1
    plants = [(0.10, "legacy"), (0.31, "rates"), (0.47, "refund"), (0.52, "loyalty"), (0.66, "money"),
              (0.79, "shipping"), (0.91, "policy")]
    for frac, key in sorted(plants, reverse=True):
        mods.insert(int(len(mods) * frac), BILLING[key])
    mods.append(BILLING["settle"])
    header = ("# ledgerline billing service, single-file build: every module below is loaded into one namespace,\n"
              "# so helpers are called by name without imports. Files are separated by '# === file: <path> ===' lines.\n")
    src = header + "\n\n".join(mods) + "\n"
    cases = [(o, _settle_reference(o)) for o in SETTLE_CASES]
    tests = ("CASES = " + json.dumps(cases) + "\n"
             "for order, want in CASES:\n"
             "    got = settle_invoice(order)\n"
             "    assert isinstance(got, dict) and set(got) == set(want), ('keys', sorted(got))\n"
             "    bad = {k: (got[k], want[k]) for k in want if abs(float(got[k]) - want[k]) > 0.0005}\n"
             "    assert not bad, (order['region'], order['tier'], bad)\n")
    return src, {"settle": tests, "write": _write_tests(cases)}


def _br(x):
    from decimal import Decimal, ROUND_HALF_EVEN
    return float(Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN))


def _write_tests(cases):
    """Hidden tests for long-write: the five functions of billing/invoice_tools.py, expected values computed
    here from the planted rules."""
    tax = {"DE": 0.19, "FR": 0.20, "NL": 0.21, "SE": 0.25, "IT": 0.22, "ES": 0.21}
    orders = [o for o, _ in cases]
    render = []
    for o, w in cases:
        rows = [f"{l['sku']} x{l['qty']} @ {l['unit_price']:.2f} = {_br(l['qty'] * l['unit_price']):.2f}" for l in o["lines"]]
        rows += [f"Subtotal: {w['subtotal']:.2f}", f"Discount: -{w['discount']:.2f}", f"Shipping: {w['shipping']:.2f}",
                 f"Tax: {w['tax']:.2f}", f"Total: {w['total']:.2f}"]
        render.append("\n".join(rows))
    refunds = []
    for o in orders:
        for l in o["lines"]:
            amt = _br(l["qty"] * l["unit_price"])
            refunds.append([l, o["region"], _br(amt + _br(amt * tax[o["region"]]))])
    stmt = {}
    for o, w in cases:
        e = stmt.setdefault(o["region"], {"orders": 0, "total": 0.0})
        e["orders"] += 1
        e["total"] = _br(e["total"] + w["total"])
    bad = [dict(orders[0], region="XX"), dict(orders[0], tier="diamond"), dict(orders[0], lines=[]),
           dict(orders[0], lines=[{"sku": "Z", "qty": 0, "unit_price": 1.0}]),
           dict(orders[0], lines=[{"sku": "Z", "qty": 1.5, "unit_price": 1.0}]),
           dict(orders[0], lines=[{"sku": "Z", "qty": 1, "unit_price": -1.0}]), dict(orders[0], weight_kg=-0.1)]
    return ("CASES = " + json.dumps(cases) + "\nRENDER = " + json.dumps(render) + "\nREFUNDS = " + json.dumps(refunds)
            + "\nSTATEMENT = " + json.dumps(stmt) + "\nBAD = " + json.dumps(bad) + "\n"
            "for (order, want), text in zip(CASES, RENDER):\n"
            "    got = settle_invoice(order)\n"
            "    bad = {k: (got.get(k), want[k]) for k in want if abs(float(got.get(k, 1e9)) - want[k]) > 0.0005}\n"
            "    assert not bad and set(got) == set(want), ('settle_invoice', order['region'], bad or sorted(got))\n"
            "    assert validate_order(order) is None, ('validate_order rejected a good order', order['region'])\n"
            "    r = render_invoice(order)\n"
            "    assert r == text, ('render_invoice', order['region'], r[:200])\n"
            "for line, region, want in REFUNDS:\n"
            "    got = refund_line(line, region)\n"
            "    assert abs(got - want) <= 0.0005, ('refund_line', line['sku'], region, got, want)\n"
            "got = statement([o for o, _ in CASES] + [CASES[0][0]])\n"
            "want = dict(STATEMENT)\n"
            "want['DE'] = {'orders': 2, 'total': round(STATEMENT['DE']['total'] * 2, 2)}\n"
            "assert set(got) == set(want), ('statement regions', sorted(got))\n"
            "for k in want:\n"
            "    assert got[k]['orders'] == want[k]['orders'] and abs(got[k]['total'] - want[k]['total']) <= 0.0005, ('statement', k, got[k], want[k])\n"
            "for i, b in enumerate(BAD):\n"
            "    try:\n"
            "        validate_order(b)\n"
            "    except ValueError:\n"
            "        continue\n"
            "    raise AssertionError(('validate_order accepted bad order', i))\n")


def prepare(task):
    """Fill in generated prompts; returns a task dict ready to send."""
    if "generate" not in task:
        return task
    t = dict(task)
    if task["generate"].get("kind") == "codebase":
        src, tests = gen_codebase(task["generate"])
        t["prompt"] = (task["intro"] + "\n\n```python\n" + src + "```\n\n" + task["prompt"])
        if task["grade"]["type"] == "python":
            t["grade"] = dict(task["grade"], tests=tests[task["grade"].get("tests_key", "settle")], prelude=src)
        return t
    prompt, answer, _ = gen_haystack(task["generate"])
    t["prompt"] = prompt
    t["grade"] = dict(task["grade"], expect=answer)
    return t


def raw_calls(msg):
    """[(id, name, args)] from a reply, with ids made up for text-style calls."""
    out = []
    for i, tc in enumerate(msg.get("tool_calls") or []):
        fn = tc.get("function") or {}
        args = fn.get("arguments") or {}
        if isinstance(args, str):
            try:
                args = json.loads(args) if args.strip() else {}
            except json.JSONDecodeError:
                args = {"__unparsed__": args}
        out.append((tc.get("id") or f"call_{i}", fn.get("name"), args))
    if not out:
        out = [(f"call_{i}", n, a) for i, (n, a) in enumerate(tool_calls(msg))]
    return out


def run_chain(url, base, task, timeout, no_code):
    """Multi-turn tool use against scripted tool results. Returns (verdict, why, seconds, tokens, finish, last_msg)."""
    g = task["grade"]
    steps = [dict(st, done=False) for st in g["steps"]]
    messages = list(base["messages"])
    secs, toks, n = 0.0, 0, 0
    for turn in range(len(steps) + 3):
        msg, finish, tok, dt = chat(url, dict(base, messages=messages), timeout)
        secs += dt
        toks += tok or 0
        calls = raw_calls(msg)
        if not calls:
            left = [st["name"] for st in steps if not st["done"]]
            if left:
                return "fail", f"stopped before calling {left[0]}", secs, toks, finish, msg
            if g.get("final"):
                v, why = grade_one({"grade": g["final"]}, msg, no_code)
                return v, why, secs, toks, finish, msg
            return "pass", f"{len(steps)} call(s) ok", secs, toks, finish, msg
        assistant = {"role": "assistant", "content": "", "tool_calls": []}
        results = []
        for cid, name, args in calls:
            st = next((st for st in steps if not st["done"] and st["name"] == name and
                       all(k in args and match(v, args[k]) for k, v in st["args"].items())), None)
            if st is None:
                return "fail", f"unexpected call {name} {json.dumps(args)[:80]}", secs, toks, finish, msg
            st["done"] = True
            n += 1
            assistant["tool_calls"].append({"id": cid, "type": "function",
                                            "function": {"name": name, "arguments": json.dumps(args)}})
            results.append({"role": "tool", "tool_call_id": cid, "content": json.dumps(st["result"])})
        messages += [assistant] + results
    return "fail", "too many turns", secs, toks, "turns", msg


def fill(obj, vals):
    """Replace {code}-style placeholders in every string of a grade spec."""
    if isinstance(obj, str):
        for k, v in vals.items():
            obj = obj.replace("{" + k + "}", v)
        return obj
    if isinstance(obj, list):
        return [fill(x, vals) for x in obj]
    if isinstance(obj, dict):
        return {k: fill(v, vals) for k, v in obj.items()}
    return obj


def run_chat(url, base, task, tasks_path, timeout, no_code):
    """A long conversation: each turn is sent with the whole history (answers only, no reasoning, as Open WebUI
    sends it) and graded on its own. Returns (verdict, why, seconds, tokens, finish, last_msg, turns)."""
    vals, messages, turns = {}, [], []
    secs, toks, finish, msg = 0.0, 0, None, {}
    for i, turn in enumerate(task["turns"], 1):
        turn = dict(turn)
        if "generate" in turn:
            turn["prompt"], vals["code"], vals["city"] = gen_haystack(turn["generate"])
            turn["prompt"] = turn["prompt"].rsplit("\n\nQuestion:", 1)[0] + "\n\n" + turn["question"]
        turn["prompt"] = fill(turn["prompt"], vals)
        turn["grade"] = fill(turn["grade"], vals)
        messages.append({"role": "user", "content": user_content(turn, tasks_path)})
        msg, finish, tok, dt = chat(url, dict(base, messages=messages), timeout)
        secs += dt
        toks += tok or 0
        v, why = grade_one(turn, msg, no_code)
        rec = run_record(msg, v, why, dt, tok, finish)
        rec["turn"] = i
        turns.append(rec)
        print(f"      turn {i:2} {turn.get('title', '')[:22]:22} {v.upper():4}  {dt:6.1f} s  {tok or 0:6} tok  {why}{flag(rec)}")
        messages.append({"role": "assistant", "content": visible(msg)})
    bad = [t for t in turns if t["verdict"] == "fail"]
    loops = [t for t in turns if t["loop"]]
    why = f"{len(turns) - len(bad)}/{len(turns)} turns" + (f", first miss turn {bad[0]['turn']}: {bad[0]['why']}" if bad else "")
    if loops:
        why += f", loops in turn(s) {','.join(str(t['turn']) for t in loops)}"
    return ("fail" if bad else "pass"), why, secs, toks, finish, msg, turns


def user_content(task, tasks_path):
    """The user message: plain text, or text plus the task's image as a data URI (OpenAI image_url part)."""
    if not task.get("image"):
        return task["prompt"]
    img = os.path.join(os.path.dirname(os.path.realpath(os.path.expanduser(tasks_path))), task["image"])
    try:
        data = base64.b64encode(open(img, "rb").read()).decode()
    except FileNotFoundError:
        sys.exit(f"{task['id']}: image not found: {img}")
    return [{"type": "text", "text": task["prompt"]},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{data}"}}]


def load_tasks(path):
    try:
        d = json.load(open(os.path.expanduser(path), encoding="utf-8"))
    except FileNotFoundError:
        sys.exit(f"tasks file not found: {path}")
    except json.JSONDecodeError as e:
        sys.exit(f"tasks file is not valid JSON: {e}")
    return d.get("tools", []), d["tasks"]


def cmd_grade(a):
    tools, tasks = load_tasks(a.tasks)
    if not a.only:
        tasks = [t for t in tasks if a.tier == "all" or t.get("tier", "base") == a.tier]
    try:
        extra = json.loads(a.extra) if a.extra else {}
    except json.JSONDecodeError as e:
        sys.exit(f"--extra is not valid JSON: {e}")
    if a.only:
        keep = {x.strip() for x in a.only.split(",")}
        tasks = [t for t in tasks if t["id"] in keep or t["cat"] in keep or t.get("tier", "base") in keep]
        if not tasks:
            sys.exit(f"--only {a.only}: no task id or category matched")
    os.makedirs(OUT_DIR, exist_ok=True)
    out_path = os.path.join(OUT_DIR, f"{a.label}.graded.json")
    url = a.url.rstrip("/") + "/chat/completions"
    sandbox = "sandbox-exec" if shutil.which("sandbox-exec") else "NOT sandboxed (no sandbox-exec)"
    print(f"{len(tasks)} tasks x {a.runs} run(s) → {url} (model {a.model}); code: "
          f"{'skipped' if a.no_code else sandbox}; saving to {out_path}")
    results = []
    for t in tasks:
        t = prepare(t)
        rec = {"id": t["id"], "cat": t["cat"], "title": t["title"], "runs": []}
        for n in range(a.runs):
            body = {"model": a.model, "max_tokens": a.max_tokens, "temperature": 1.0, "top_p": 0.95, "top_k": 20,
                    "chat_template_kwargs": {"enable_thinking": True, "reasoning_effort": a.effort},
                    "messages": [] if t.get("turns") else [{"role": "user", "content": user_content(t, a.tasks)}], **extra}
            if t["cat"] in ("tools", "hard-tools"):
                body["tools"] = tools
            turns = None
            try:
                if t.get("turns"):
                    verdict, why, dt, tok, finish, msg, turns = run_chat(url, body, t, a.tasks, a.timeout, a.no_code)
                elif t["grade"]["type"] == "tool_chain":
                    verdict, why, dt, tok, finish, msg = run_chain(url, body, t, a.timeout, a.no_code)
                else:
                    msg, finish, tok, dt = chat(url, body, a.timeout)
                    verdict, why = grade_one(t, msg, a.no_code)
            except urllib.error.HTTPError as e:
                msg, finish, tok, dt = {}, "error", None, 0.0
                verdict, why = "fail", f"HTTP {e.code} {e.read().decode('utf-8', 'ignore')[:120]}"
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                sys.exit(f"{t['id']}: cannot reach {url}: {getattr(e, 'reason', e)}")
            if finish == "length" and verdict == "fail":
                why += f" (hit the {a.max_tokens}-token cap)"
            run = run_record(msg, verdict, why, dt, tok, finish)
            if turns is not None:
                run["turns"] = turns
                run["loop"] = next((u["loop"] for u in turns if u["loop"]), None)
            rec["runs"].append(run)
            mark = {"pass": "PASS", "fail": "FAIL", "skip": "skip"}[verdict]
            pt = run.get("prompt_tokens") or 0
            size = f"  [{pt / 1000:.0f}K in]" if pt >= 20000 else ""
            print(f"  {t['id']:13} {t['title'][:26]:26} {mark}  {dt:6.1f} s  {tok or 0:6} tok  {why}{flag(run) if turns is None else ''}{size}")
        results.append(rec)
        with open(out_path, "w") as f:
            json.dump({"label": a.label, "url": a.url, "model": a.model, "effort": a.effort, "runs": a.runs,
                       "max_tokens": a.max_tokens, "extra": extra, "code": "skipped" if a.no_code else sandbox,
                       "date": time.strftime("%Y-%m-%d %H:%M"), "results": results}, f, indent=1)
    print_summary(a.label, results)
    print(f"Saved {out_path}")


def units(run):
    """Graded units of one run: the run itself, or each turn of a chat (one missed turn of 12 is not 0/1)."""
    return [u for u in (run.get("turns") or [run]) if u["verdict"] != "skip"]


def tally(results):
    cats, secs = {}, []
    for r in results:
        c = cats.setdefault(r["cat"], [0, 0])
        for run in r["runs"]:
            if run["verdict"] == "skip":
                continue
            us = units(run)
            c[0] += sum(u["verdict"] == "pass" for u in us)
            c[1] += len(us)
            secs.append(run["seconds"])
    return cats, secs


def print_summary(label, results):
    cats, secs = tally(results)
    p, n = sum(v[0] for v in cats.values()), sum(v[1] for v in cats.values())
    parts = "  ".join(f"{c} {v[0]}/{v[1]}" for c, v in cats.items() if v[1])
    med = statistics.median(secs) if secs else 0
    runs = [u for r in results for u in r["runs"]]
    runs = [x for u in runs for x in (u.get("turns") or [u])]        # a chat counts per turn
    loops = sum(1 for u in runs if u.get("loop"))
    capped = sum(1 for u in runs if u.get("finish") == "length")
    extra = f"  |  loops {loops}, cap hits {capped}" if any("loop" in u for u in runs) else ""
    if any(u.get("turns") for r in results for u in r["runs"]):
        extra += "  (chat counted per turn)"
    print(f"{label}: {p}/{n} passed ({100 * p / n if n else 0:.0f}%)  |  {parts}  |  "
          f"total {sum(secs) / 60:.1f} min, median {med:.1f} s per task{extra}")


def load_graded(lab):
    path = lab if lab.endswith(".json") else os.path.join(OUT_DIR, f"{lab}.graded.json")
    try:
        return json.load(open(path))
    except FileNotFoundError:
        sys.exit(f"no graded run: {path} (run grade first)")


def cmd_grade_diff(a):
    ra, rb = load_graded(a.a), load_graded(a.b)
    by = {r["id"]: r for r in rb["results"]}
    print(f"{'task':13} {'':26} {ra['label'][:14]:>14} {rb['label'][:14]:>14}")
    for r in ra["results"]:
        o = by.get(r["id"])
        if not o:
            continue
        def frac(x):
            us = [u for run in x["runs"] if run["verdict"] != "skip" for u in units(run)]
            return sum(u["verdict"] == "pass" for u in us), len(us)
        pa, pb = frac(r), frac(o)
        if not pa[1] or not pb[1]:
            print(f"{r['id']:13} {r['title'][:26]:26} {'skipped on one side':>29}")
            continue
        flag = "" if pa[0] * max(pb[1], 1) == pb[0] * max(pa[1], 1) else ("  <- " + (ra["label"] if pa[0] / max(pa[1], 1) > pb[0] / max(pb[1], 1) else rb["label"]) + " better")
        print(f"{r['id']:13} {r['title'][:26]:26} {pa[0]:>10}/{pa[1]:<3} {pb[0]:>10}/{pb[1]:<3}{flag}")
    ids = set(by) & {r["id"] for r in ra["results"]}
    print_summary(ra["label"], [r for r in ra["results"] if r["id"] in ids])
    print_summary(rb["label"], [r for r in rb["results"] if r["id"] in ids])
    if ra.get("runs", 1) == 1 or rb.get("runs", 1) == 1:
        print("Note: temperature 1.0 makes single runs noisy; a 1-task difference is not a finding. Use --runs 3.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="send the prompts to one server and save the answers")
    r.add_argument("--label", required=True, help="name for this setup, e.g. mlx or gguf")
    r.add_argument("--url", required=True, help="OpenAI-compatible base URL, e.g. http://127.0.0.1:11234/v1")
    r.add_argument("--model", default="flash-next")
    r.add_argument("--prompts", default=DEFAULT_PROMPTS)
    r.add_argument("--effort", default="medium", help="reasoning_effort sent in chat_template_kwargs")
    r.add_argument("--max-tokens", type=int, default=8192)
    r.add_argument("--timeout", type=int, default=900, help="seconds per prompt")
    r.add_argument("--only", default="", help="comma-separated prompt numbers, e.g. 1,3")
    r.add_argument("--extra", default="", help='JSON merged into each request, e.g. \'{"enable_mtp": false}\'')
    r.set_defaults(func=cmd_run)
    p = sub.add_parser("report", help="blind side-by-side page from two saved runs")
    p.add_argument("a"); p.add_argument("b")
    p.add_argument("--out", default="")
    p.set_defaults(func=cmd_report)
    g = sub.add_parser("grade", help="run the self-grading tasks against one server and score them")
    g.add_argument("--label", required=True)
    g.add_argument("--url", required=True)
    g.add_argument("--model", default="flash-next")
    g.add_argument("--tasks", default=DEFAULT_TASKS)
    g.add_argument("--effort", default="medium")
    g.add_argument("--max-tokens", type=int, default=8192)
    g.add_argument("--timeout", type=int, default=900, help="seconds per request")
    g.add_argument("--runs", type=int, default=1, help="repeat each task N times (temperature 1.0 is noisy)")
    g.add_argument("--tier", default="base", choices=["base", "hard", "vision", "chat", "long", "all"],
                   help="base: 20 quick tasks (default); hard: 12 tasks meant to fail sometimes, incl. ~28K and ~100K-token "
                        "prompts; vision: 13 image tasks (charts, documents, screenshots, counting), needs a vision model; "
                        "chat: one 12-turn conversation (~19K-token log, three images), each turn graded; "
                        "long: three tasks on one generated ~110K-token codebase (implement a function from rules spread "
                        "through it, find a function still using a retired table, write a five-function module)")
    g.add_argument("--only", default="", help="task ids, categories or a tier, e.g. code or tools-2,json (any tier)")
    g.add_argument("--no-code", action="store_true", help="skip the code tasks (no model code is run)")
    g.add_argument("--extra", default="", help="JSON merged into each request")
    g.set_defaults(func=cmd_grade)
    d = sub.add_parser("grade-diff", help="compare two graded runs")
    d.add_argument("a"); d.add_argument("b")
    d.set_defaults(func=cmd_grade_diff)
    a = ap.parse_args()
    a.func(a)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
