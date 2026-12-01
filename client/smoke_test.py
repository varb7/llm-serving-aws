"""Smoke test for an OpenAI-compatible LLM endpoint with tool calling.

Input  : env LLM_API_KEY (required); optional BASE_URL (default http://localhost:8000/v1),
         MODEL (default qwen3.5-4b)
Output : prints PASS/FAIL (+ latency) for each check; exit code 0 only if all pass
Flow   : 1) plain chat      -> reply must be non-empty text
         2) tool call       -> must call get_weather with city == "Munich"
"""
import json
import os
import sys
import time

from openai import OpenAI

BASE_URL = os.getenv("BASE_URL", "http://localhost:8000/v1")
MODEL = os.getenv("MODEL", "qwen3.5-4b")
NO_THINK = {"chat_template_kwargs": {"enable_thinking": False}}

WEATHER_TOOL = {
    "type": "function",
    "function": {
        "name": "get_weather",
        "description": "Get the current weather for a city.",
        "parameters": {
            "type": "object",
            "properties": {"city": {"type": "string"}},
            "required": ["city"],
        },
    },
}


def check_plain_chat(client: OpenAI) -> str:
    r = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": "Say hi in German"}],
        extra_body=NO_THINK,
    )
    text = (r.choices[0].message.content or "").strip()
    if not text:
        raise AssertionError("empty reply")
    return text


def check_tool_call(client: OpenAI) -> str:
    r = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": "What is the weather in Munich?"}],
        tools=[WEATHER_TOOL],
        extra_body=NO_THINK,
    )
    choice = r.choices[0]
    if choice.finish_reason != "tool_calls":
        raise AssertionError(f"finish_reason={choice.finish_reason!r}, expected 'tool_calls'")
    calls = choice.message.tool_calls or []
    if len(calls) != 1:
        raise AssertionError(f"expected 1 tool call, got {len(calls)}")
    fn = calls[0].function
    if fn.name != "get_weather":
        raise AssertionError(f"wrong tool: {fn.name!r}")
    args = json.loads(fn.arguments)
    if str(args.get("city", "")).strip().lower() != "munich":
        raise AssertionError(f"wrong arguments: {args}")
    return f"{fn.name}({fn.arguments})"


def main() -> int:
    client = OpenAI(base_url=BASE_URL, api_key=os.environ["LLM_API_KEY"], timeout=180)
    failures = 0
    for name, fn in [("plain_chat", check_plain_chat), ("tool_call", check_tool_call)]:
        t0 = time.time()
        try:
            detail = fn(client)
            print(f"PASS {name} ({time.time() - t0:.1f}s): {detail}")
        except Exception as e:  # report every failure, keep going
            failures += 1
            print(f"FAIL {name} ({time.time() - t0:.1f}s): {type(e).__name__}: {e}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
