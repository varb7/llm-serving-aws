# AWS setup (console only, no CLI)

Tested on 2026-11-30 with a free-plan AWS account. No account IDs, instance IDs, IP addresses or keys appear in this file.

## 1. Launch the instance (EC2 -> Launch instance)

| Setting | Value |
|---|---|
| Region | Europe (Frankfurt) `eu-central-1` |
| AMI | Ubuntu Server 24.04 LTS (marked "Free tier eligible") |
| Instance type | `m7i-flex.large` (2 vCPU, 8 GiB; on the free-plan instance list) |
| Key pair | create one (ED25519) and keep the file private |
| Storage | 30 GiB gp3 (the default EBS root volume). Leave "File systems" (EFS/FSx) empty |
| Security group | create `llm-sg` with the two rules below |

Security group, inbound rules:

| Type | Port | Source | Why |
|---|---|---|---|
| SSH | 22 | Custom: prefix list `com.amazonaws.eu-central-1.ec2-instance-connect` | lets the browser terminal log in |
| Custom TCP | 8000 | My IP | the model API, reachable only from your current IP |

If the prefix list is hard to find, leave SSH on the default "Anywhere" rule for a short-lived box and tighten it later (EC2 -> Security Groups -> `llm-sg` -> Edit inbound rules).

## 2. Connect and install Docker

EC2 -> Instances -> select the instance -> Connect -> EC2 Instance Connect -> Connect (user `ubuntu`). If the browser blocks functional cookies you get a host-key confirmation prompt; it is safe to continue for an instance you just launched.

```bash
sudo apt-get update && sudo apt-get install -y docker.io
sudo systemctl enable --now docker
sudo docker --version
```

## 3. Start the model server

```bash
git clone <this repo> && cd llm-serving-aws
export LLM_API_KEY=$(openssl rand -hex 24); echo "$LLM_API_KEY"   # save it; it only lives in this shell
bash scripts/start_server.sh
sudo docker logs -f llm        # wait for "server is listening", then Ctrl+C
```

On first start the server downloads the model (~3 GB) from Hugging Face. It happens inside `docker run`; there is no separate download step. The files are stored under `/opt/models` (mounted into the container at `/root/.cache/huggingface`), so recreating the container does not download them again.

## 4. Test

On the VM:

```bash
curl -s localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer $LLM_API_KEY" -H "Content-Type: application/json" \
  -d '{"model":"qwen3.5-4b",
       "messages":[{"role":"user","content":"What is the weather in Munich?"}],
       "tools":[{"type":"function","function":{"name":"get_weather",
         "parameters":{"type":"object","properties":{"city":{"type":"string"}},"required":["city"]}}}],
       "chat_template_kwargs":{"enable_thinking":false}}' | python3 -m json.tool
```

Pass condition: `"finish_reason": "tool_calls"` and `"arguments": "{\"city\":\"Munich\"}"`.

From your laptop (after `pip install -r requirements.txt`):

```bash
export BASE_URL=http://<PUBLIC_IP>:8000/v1
export LLM_API_KEY=<your key>
python client/smoke_test.py
python scripts/bench_throughput.py --runs 3 --out results/cpu_run.local.json
```

## 5. Housekeeping

- Stop the instance when you are done for the day (Instance state -> Stop). The public IP changes on every start unless you attach an Elastic IP.
- If calls from your laptop time out, your public IP probably changed: edit the port 8000 rule and choose My IP again.
- Set a monthly cost budget (Billing -> Budgets) as a safety net.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Browser terminal cannot connect | port 22 rule wrong | allow the `ec2-instance-connect` prefix list, or temporarily "Anywhere" |
| `401` from the API | wrong or missing key | re-export `LLM_API_KEY` and send it as `Authorization: Bearer ...` |
| Laptop request hangs | port 8000 rule does not match your IP | re-select My IP on the rule |
| Plain text instead of `tool_calls` | server started without `--jinja`, or the model failed the task | check `docker logs llm`; this is also a valid test failure |
| Very slow first token on long prompts | CPU prompt processing is ~35 tok/s | shorten the prompt, rely on the prompt cache, or move to a GPU instance |
