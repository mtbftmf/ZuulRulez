#!/usr/bin/env python3
"""
llm-compat.py — does a model server behave the way this stack relies on? Read-only, Python 3 stdlib only.

  ~/bin/llm-compat.py                                        # the live server (:11234, qwen4-35b-a3b)
  ~/bin/llm-compat.py --url http://127.0.0.1:11236/v1 --model local/Qwen4-35B-A3B-MLX-Serve-8bit
  TRIAL_TESTS=compat model-trial.sh ...                      # runs it against a trial server

Each check prints PASS, FAIL or INFO with what it saw. What the stack depends on:
  model id      the router, task model and personas call the model "qwen4-35b-a3b" (--alias); does the
                server answer to that name, or only to its own id?
  thinking      off with chat_template_kwargs {"enable_thinking": false} (Auto's quick route, qwen4-tasks),
                on with {"enable_thinking": true, "reasoning_effort": "high"} (strong route, personas), and
                what a request with no setting does (Open WebUI tasks before Jan 1)
  effort        low vs xhigh should differ in thinking length (the router's deep route uses xhigh)
  tools         a tool call parsed into OpenAI tool_calls, non-streamed and streamed, and the follow-up after
                a tool result (Auto passes Open WebUI's tools through since router v1.7.0)
  images        an image_url data URI is read (vision through Open WebUI)
  streaming     SSE deltas, reasoning in a separate field, usage with stream_options.include_usage
  max_tokens    honoured (the router's caps)
  parallel      two requests at once both finish (--max-concurrent 2 in production)
  endpoints     /health, /metrics.json (mlx-serve) and /status (Splash), which m5-report.sh and the System Monitor read
Exit code 1 if any check FAILs.
"""
import argparse, base64, json, struct, sys, threading, time, urllib.error, urllib.request, zlib

R = []


def out(status, name, detail):
    R.append(status)
    print(f"  {status:4}  {name:34} {detail}")


def post(url, body, timeout=300, stream=False):
    req = urllib.request.Request(url + "/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json"})
    r = urllib.request.urlopen(req, timeout=timeout)
    if not stream:
        with r:
            return json.load(r)
    return r


def msg(resp):
    c = (resp.get("choices") or [{}])[0]
    return c.get("message") or {}, c.get("finish_reason")


def reasoning(m):
    for k in ("reasoning_content", "reasoning"):
        if m.get(k):
            return k, m[k]
    return None, ""


def png_square(rgb=(220, 30, 30), n=64):
    raw = b"".join(b"\x00" + bytes(rgb) * n for _ in range(n))
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


TOOLS = [{"type": "function", "function": {
    "name": "get_weather", "description": "Current weather for a city",
    "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}}]
OFF = {"enable_thinking": False}
HIGH = {"enable_thinking": True, "reasoning_effort": "high"}


def body(model, content, kwargs=None, **kw):
    b = {"model": model, "messages": [{"role": "user", "content": content}], "max_tokens": kw.pop("max_tokens", 1500),
         "temperature": kw.pop("temperature", 0.7), "top_p": 0.8, "top_k": 20}
    if kwargs is not None:
        b["chat_template_kwargs"] = kwargs
    b.update(kw)
    return b


def check(name, fn):
    try:
        fn()
    except urllib.error.HTTPError as e:
        out("FAIL", name, f"HTTP {e.code}: {e.read().decode('utf-8', 'ignore')[:120]}")
    except Exception as e:
        out("FAIL", name, f"{type(e).__name__}: {str(e)[:120]}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--url", default="http://127.0.0.1:11234/v1")
    ap.add_argument("--model", default="qwen4-35b-a3b", help="the server's own model id")
    ap.add_argument("--alias", default="qwen4-35b-a3b", help="the id the router, task model and personas use")
    a = ap.parse_args()
    url, model = a.url.rstrip("/"), a.model
    base = url[:-3] if url.endswith("/v1") else url
    print(f"llm-compat → {url} (model {model}, alias {a.alias})")

    def models():
        with urllib.request.urlopen(url + "/models", timeout=10) as r:
            ids = [m.get("id") for m in json.load(r).get("data", [])]
        out("PASS" if model in ids else "FAIL", "model list", f"{ids}")
    check("model list", models)

    def alias():
        if a.alias == model:
            out("INFO", "alias", "same as the model id"); return
        m, _ = msg(post(url, body(a.alias, "Reply with one word: ok", OFF, max_tokens=20)))
        out("PASS", f"answers to '{a.alias}'", repr((m.get("content") or "")[:30]))
    check(f"answers to '{a.alias}'", alias)

    def think_default():
        m, _ = msg(post(url, body(model, "Reply with one word: hello", None, max_tokens=600)))
        k, r = reasoning(m)
        out("INFO", "no thinking setting", f"{'thinks' if r else 'no thinking'} ({len(r)} chars in {k or '-'})")
    check("no thinking setting", think_default)

    def think_off():
        m, _ = msg(post(url, body(model, "Reply with one word: hello", OFF, max_tokens=200)))
        _, r = reasoning(m)
        out("PASS" if not r else "FAIL", "enable_thinking false", f"{len(r)} reasoning chars, answer {(m.get('content') or '')[:30]!r}")
    check("enable_thinking false", think_off)

    q = "A train leaves at 09:47 and arrives at 13:22. How many minutes is the trip? End with ANSWER: <n>."
    lens = {}

    def think_on():
        for eff in ("low", "high", "xhigh"):
            m, _ = msg(post(url, body(model, q, {"enable_thinking": True, "reasoning_effort": eff},
                                      max_tokens=6000, temperature=1.0)))
            k, r = reasoning(m)
            lens[eff] = len(r)
        ok = lens["high"] > 0
        out("PASS" if ok else "FAIL", "enable_thinking true + effort",
            f"reasoning chars low {lens['low']}, high {lens['high']}, xhigh {lens['xhigh']}")
        out("INFO", "effort changes thinking length",
            "yes" if lens["low"] < lens["high"] <= lens["xhigh"] * 1.5 and lens["low"] < lens["xhigh"] else
            "not clearly (one sample each; low/high/xhigh above)")
    check("enable_thinking true + effort", think_on)

    def cap():
        resp = post(url, body(model, "Count from 1 to 500, comma separated.", OFF, max_tokens=60))
        m, fin = msg(resp)
        n = (resp.get("usage") or {}).get("completion_tokens")
        out("PASS" if (n or 0) <= 64 and fin == "length" else "FAIL", "max_tokens honoured",
            f"completion_tokens {n}, finish {fin}")
    check("max_tokens honoured", cap)

    def tools_nonstream():
        b = body(model, "What's the weather in Riga? Use the tool.", OFF, tools=TOOLS)
        m, fin = msg(post(url, b))
        calls = m.get("tool_calls") or []
        ok = calls and calls[0].get("function", {}).get("name") == "get_weather" and \
            "riga" in json.loads(calls[0]["function"].get("arguments") or "{}").get("city", "").lower()
        out("PASS" if ok else "FAIL", "tool call (non-stream)",
            f"finish {fin}, calls {[c.get('function', {}).get('name') for c in calls]}, text {(m.get('content') or '')[:40]!r}")
        if ok:
            b["messages"] += [{"role": "assistant", "content": m.get("content") or "", "tool_calls": calls},
                              {"role": "tool", "tool_call_id": calls[0].get("id", "call_0"),
                               "content": json.dumps({"city": "Riga", "temp_c": -3, "sky": "snow"})}]
            m2, fin2 = msg(post(url, b))
            t = m2.get("content") or ""
            out("PASS" if ("-3" in t or "snow" in t.lower()) else "FAIL", "tool result follow-up",
                f"finish {fin2}, {t[:60]!r}")
    check("tool call (non-stream)", tools_nonstream)

    def stream_common(b, want_tools=False):
        r = post(url, dict(b, stream=True, stream_options={"include_usage": True}), stream=True)
        text, reas, names, usage, fin, n = "", "", [], None, None, 0
        with r:
            for line in r:
                line = line.decode("utf-8", "ignore").strip()
                if not line.startswith("data:") or line == "data: [DONE]":
                    continue
                d = json.loads(line[5:])
                if d.get("usage"):
                    usage = d["usage"]
                for c in d.get("choices") or []:
                    n += 1
                    de = c.get("delta") or {}
                    text += de.get("content") or ""
                    reas += de.get("reasoning_content") or de.get("reasoning") or ""
                    for tc in de.get("tool_calls") or []:
                        if (tc.get("function") or {}).get("name"):
                            names.append(tc["function"]["name"])
                    fin = c.get("finish_reason") or fin
        return text, reas, names, usage, fin, n

    def streaming():
        t, reas, _, usage, fin, n = stream_common(body(model, q, HIGH, max_tokens=6000, temperature=1.0))
        out("PASS" if n > 3 and reas and "ANSWER" in t else "FAIL", "streaming with thinking",
            f"{n} deltas, reasoning {len(reas)} chars, answer {t.strip()[-20:]!r}, finish {fin}")
        out("PASS" if usage else "FAIL", "usage in stream", f"{usage}")
    check("streaming with thinking", streaming)

    def tools_stream():
        t, _, names, _, fin, _ = stream_common(body(model, "What's the weather in Riga? Use the tool.", OFF, tools=TOOLS))
        out("PASS" if "get_weather" in names else "FAIL", "tool call (stream)", f"finish {fin}, calls {names}, text {t[:40]!r}")
    check("tool call (stream)", tools_stream)

    def image():
        uri = "data:image/png;base64," + base64.b64encode(png_square()).decode()
        b = {"model": model, "max_tokens": 200, "temperature": 0.7, "chat_template_kwargs": OFF,
             "messages": [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": uri}},
                                                        {"type": "text", "text": "What colour is this square? One word."}]}]}
        m, _ = msg(post(url, b))
        t = (m.get("content") or "").lower()
        out("PASS" if "red" in t else "FAIL", "image input", repr(t[:40]))
    check("image input", image)

    def parallel():
        res, t0 = [], time.time()
        def one():
            try:
                m, fin = msg(post(url, body(model, "Write two sentences about rivers.", OFF, max_tokens=120)))
                res.append(bool(m.get("content")))
            except Exception:
                res.append(False)
        th = [threading.Thread(target=one) for _ in range(2)]
        [x.start() for x in th]; [x.join() for x in th]
        out("PASS" if all(res) and len(res) == 2 else "FAIL", "two requests at once", f"{res} in {time.time() - t0:.1f} s")
    check("two requests at once", parallel)

    for path in ("/health", "/metrics.json", "/metrics", "/status"):
        try:
            with urllib.request.urlopen(base + path, timeout=5) as r:
                out("INFO", f"GET {path}", f"{r.status} {r.headers.get('Content-Type', '')[:30]}")
        except urllib.error.HTTPError as e:
            out("INFO", f"GET {path}", f"{e.code}")
        except Exception as e:
            out("INFO", f"GET {path}", f"{type(e).__name__}")

    fails = R.count("FAIL")
    print(f"llm-compat: {R.count('PASS')} pass, {fails} fail, {R.count('INFO')} info")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
