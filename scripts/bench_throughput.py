#!/usr/bin/env python3
"""Measure prompt-processing and generation speed of a llama.cpp server.

Uses only the standard library. llama-server returns a "timings" object in every
chat-completion response; this script sends the same tool-call request N times and
reports those numbers, so nothing is estimated client-side.

Input  : env LLM_API_KEY (required); optional BASE_URL (default http://localhost:8000)
         flags: --runs N (default 3), --model NAME, --out FILE.json
Output : one line per run, a mean line, and (with --out) a JSON file with all runs
Flow   : build request -> POST /v1/chat/completions -> read response["timings"] -> aggregate
Note   : runs after the first reuse llama-server's prompt cache (cache_n > 0), so run 1
         is the cold-cache number and later runs show the warm-cache effect.
"""
import argparse
import json
import os
import statistics
import sys
import time
import urllib.request

BODY = {
    "messages": [{"role": "user", "content": "What is the weather in Munich?"}],
    "tools": [{
        "type": "function",
        "function": {
            "name": "get_weather",
            "parameters": {
                "type": "object",
                "properties": {"city": {"type": "string"}},
                "required": ["city"],
            },
        },
    }],
    "chat_template_kwargs": {"enable_thinking": False},
}


def one_run(base_url: str, key: str, model: str) -> dict:
    req = urllib.request.Request(
        f"{base_url}/v1/chat/completions",
        data=json.dumps({**BODY, "model": model}).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=300) as resp:
        data = json.load(resp)
    wall = time.time() - t0
    t = data["timings"]
    return {
        "wall_s": round(wall, 2),
        "prompt_tokens": t["prompt_n"],
        "cached_tokens": t.get("cache_n", 0),
        "prompt_ms": round(t["prompt_ms"], 1),
        "prompt_tok_per_s": round(t["prompt_per_second"], 2),
        "completion_tokens": t["predicted_n"],
        "completion_ms": round(t["predicted_ms"], 1),
        "gen_tok_per_s": round(t["predicted_per_second"], 2),
        "finish_reason": data["choices"][0]["finish_reason"],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--model", default=os.getenv("MODEL", "qwen3.5-4b"))
    ap.add_argument("--out")
    args = ap.parse_args()

    base_url = os.getenv("BASE_URL", "http://localhost:8000").rstrip("/")
    key = os.environ["LLM_API_KEY"]

    runs = []
    for i in range(1, args.runs + 1):
        r = one_run(base_url, key, args.model)
        runs.append(r)
        print(f"run {i}: wall {r['wall_s']}s | prompt {r['prompt_tokens']} tok "
              f"(cached {r['cached_tokens']}) {r['prompt_tok_per_s']} tok/s | "
              f"gen {r['completion_tokens']} tok {r['gen_tok_per_s']} tok/s | {r['finish_reason']}")

    summary = {
        "mean_wall_s": round(statistics.mean(r["wall_s"] for r in runs), 2),
        "mean_prompt_tok_per_s": round(statistics.mean(r["prompt_tok_per_s"] for r in runs), 2),
        "mean_gen_tok_per_s": round(statistics.mean(r["gen_tok_per_s"] for r in runs), 2),
    }
    print("mean:", summary)

    if args.out:
        with open(args.out, "w") as f:
            json.dump({"runs": runs, "summary": summary}, f, indent=2)
        print("wrote", args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
