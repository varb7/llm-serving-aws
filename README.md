# llm-serving-aws

A small, reproducible setup for serving an open-weight LLM with **tool calling** on a free-plan AWS VM, plus the smoke test and benchmark that prove it works. It is the model backend for an agent regression harness (CI for LLM agents) built in the following weeks.

Everything here was run and measured on **2026-11-30**. Numbers in this README come from `results/`, not from estimates.

## What it does

| Item | Choice |
|---|---|
| Model | `Qwen3.5-4B`, 4-bit (`Q4_K_M` GGUF, ~3 GB) from `unsloth/Qwen3.5-4B-GGUF` |
| Server | `llama.cpp` `llama-server` in Docker, with `--jinja` so the model's own chat template handles tool calls |
| API | OpenAI-compatible `POST /v1/chat/completions` (works with the OpenAI SDK, LangGraph, LangChain) |
| Hardware | AWS EC2 `m7i-flex.large` (2 vCPU, 8 GiB, **no GPU**), Ubuntu 24.04, `eu-central-1` |
| Access control | Security group (SSH only from EC2 Instance Connect, port 8000 only from one IP) + API key |

## Architecture

```mermaid
flowchart LR
    subgraph Laptop
        C[client/smoke_test.py<br/>scripts/bench_throughput.py]
    end
    subgraph AWS["EC2 m7i-flex.large (eu-central-1)"]
        SG{{Security group<br/>8000: my IP only}}
        subgraph Docker
            S[llama-server<br/>--jinja, API key]
            M[(Qwen3.5-4B<br/>Q4_K_M GGUF)]
        end
    end
    HF[(Hugging Face)]
    C -- "HTTP :8000 + Bearer key" --> SG --> S
    S --- M
    HF -. "first start only: -hf downloads model" .-> M
```

## Module flow

```mermaid
flowchart TD
    A[scripts/start_server.sh] -->|"docker run, -hf downloads model on first start"| B[llama-server listening on :8080 in container, :8000 on VM]
    B --> C[client/smoke_test.py]
    B --> D[scripts/bench_throughput.py]
    C -->|"PASS/FAIL, exit code"| E{tool call correct?}
    D -->|"tok/s, written to results/*.json"| F[results/]
```

## Repository layout, with inputs and outputs

| Path | Input | Output |
|---|---|---|
| `scripts/start_server.sh` | env `LLM_API_KEY` (required); optional `MODEL`, `CTX`, `THREADS`, `HOST_PORT`, `CACHE_DIR` | Docker container `llm` serving the API; model cached under `CACHE_DIR` |
| `client/smoke_test.py` | env `LLM_API_KEY`, optional `BASE_URL`, `MODEL` | prints PASS/FAIL for 2 checks (plain chat, tool call); exit code 0 only if both pass |
| `scripts/bench_throughput.py` | env `LLM_API_KEY`; flags `--runs`, `--out` | prompt and generation tokens/second per run, mean, and a JSON file |
| `results/cpu_baseline_m7i-flex-large.json` | measured by hand with `curl` on 2026-11-30 | the baseline numbers below |
| `docs/aws-setup.md` | an AWS account | step-by-step console setup |

## How the smoke test works

1. **Plain chat.** Sends "Say hi in German" and requires a non-empty text reply.
2. **Tool call.** Sends "What is the weather in Munich?" with one declared function, `get_weather(city: string)`, and requires: `finish_reason == "tool_calls"`, function name `get_weather`, arguments that parse as JSON with `city == "Munich"`. The model never executes the function; it only states which function to call and with what arguments. This is the behaviour the agent harness will score.

Thinking mode is disabled (`chat_template_kwargs: {"enable_thinking": false}`) to keep CPU latency down.

## Measured baseline (CPU, single sample)

| Phase | Tokens | Time | Speed |
|---|---|---|---|
| Prompt processing | 270 | 7.66 s | 35.3 tok/s |
| Generation (one tool call) | 28 | 8.15 s | 3.3 tok/s |
| **Total** | | **15.8 s** | |

Notes: first request, cold prompt cache (`cache_n = 0`); one sample, so treat it as an order of magnitude, not a benchmark. Of the 270 prompt tokens, only about 10 are the question; the rest are the chat template and the tool definition, so prompt cost grows with every tool you declare.

## Design decisions

- **llama.cpp, not vLLM, on this box.** vLLM targets GPUs. This instance has none, and the 4B model at full precision (~8 GB) would not fit in 8 GiB of RAM. A 4-bit GGUF is ~3 GB and runs on the CPU.
- **Qwen3.5-4B.** Native tool-calling support and Apache-2.0 license. Small enough to iterate quickly.
- **`m7i-flex.large`.** It is on AWS's free-plan instance list, so no plan upgrade or GPU quota request is needed.
- **No EFS/FSx/S3 for now.** One instance, one disk. The model lives on the instance's EBS volume.
- **Security group over open ports.** SSH is limited to the EC2 Instance Connect prefix list; port 8000 to a single IP.

## Security notes

- Never commit the API key. Use `.env` (git-ignored); see `.env.example`.
- The endpoint is plain HTTP, acceptable only because the security group restricts it to one IP. Put a TLS reverse proxy (e.g. Caddy) in front before exposing it more widely.
- `docker run --api-key` places the key in the container's command line (visible via `docker inspect` to anyone with Docker access on the VM).

## Known limitations and next steps

- [ ] Re-run the benchmark with a warm prompt cache and record the effect on prompt time.
- [ ] Compare against a GPU instance (same tasks: latency, cost per task, tool-call accuracy).
- [ ] Add TLS.
- [ ] Add the agent regression harness (golden tasks, trace capture, scoring, CI gate) on top of this endpoint.
