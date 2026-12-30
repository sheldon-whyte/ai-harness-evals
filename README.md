# Model-Agnostic AI Harness & Eval Gate

> **Swap models behind the harness — but prove it with your evals first.**

An open-source Python 3.12 reference implementation on the **Amazon Bedrock Converse API** showing how to decouple your application from any single foundation model, route between fast and strong models, and gate every model swap behind an automated **SHIP / DON'T SHIP** eval scoreboard.

Built to accompany **The Whyte Paper** — Episode 2: [Watch on YouTube](https://youtu.be/yWVE4Z9HfZY) · [Channel (@TheWhytePaper)](https://www.youtube.com/@TheWhytePaper) · [sheldon-whyte.com](https://sheldon-whyte.com).

---

## The Problem

Most enterprise AI prototypes wire model IDs, prompts, tool schemas, and retry logic directly into application code. When a faster, cheaper, or stronger model lands two months later, teams either:

1. Rewrite half the app to swap vendors, or
2. Swap the model ID on Friday afternoon and discover on Monday that subtle edge cases quietly regressed.

## What's a Harness? (Plain English)

A **harness** is the thin control layer between your application and the LLMs. Your app asks the harness to solve a business task; the harness owns everything model-specific:

- **One interface for every model** — Amazon Bedrock's Converse API speaks one schema across Amazon Nova, Anthropic Claude, Meta Llama, and others. Models come from YAML config, never hardcoded in Python.
- **Routing** — simple requests go to a fast, inexpensive model; high-value or complex exceptions route to a stronger model.
- **Prompts, tools, and guardrails in one place** — tool definitions, optional Bedrock Guardrails, retries, and timeouts live inside the harness.
- **Structured telemetry** — every call logs tokens, latency, model tier, and estimated USD cost.
- **An eval gate** — before any model config ships, it runs against a golden set of test cases and earns a clear **SHIP** or **DON'T SHIP** verdict.

---

## Architecture

![Model-Agnostic AI Harness & Eval Gate Architecture](docs/architecture.svg)

<details>
<summary>View Mermaid source (docs/architecture.mmd)</summary>

```mermaid
flowchart LR
    App["Northline Cargo App<br/>(Invoice Exceptions Agent)"] --> Harness

    subgraph Harness["Model-Agnostic AI Harness (YAML-Configured)"]
        direction TB
        Router["Complexity Router<br/>(Simple -> Fast | Complex -> Strong)"]
        PromptTools["Prompt & Tool Registry<br/>(lookup_purchase_order, lookup_receipt,<br/>lookup_invoice_history)"]
        Guardrails["Optional Bedrock Guardrails<br/>(Off by default)"]
        Telemetry["Retries, Timeouts & Telemetry<br/>(Tokens, Latency, Est. Cost -> JSON Logs)"]
        Router --> PromptTools --> Guardrails --> Telemetry
    end

    Harness --> Provider{"Pluggable Provider<br/>Interface"}
    Provider -->|"AWS (Bedrock Converse API)"| Bedrock["Amazon Bedrock<br/>• Amazon Nova Micro / Lite<br/>• Claude Haiku 4.5<br/>(Swap via YAML only)"]
    Provider -->|"Local / CI"| Offline["Offline Provider<br/>(Zero AWS Cost)"]

    Golden["Golden Set<br/>(36 Synthetic Cases)"] --> Eval["Eval Gate & Scoreboard<br/>Accuracy · Rubric · P95 Latency · Cost/1k"]
    Harness --> Eval
    Eval --> Verdict{"Threshold Gate"}
    Verdict -->|"All pass"| Ship["SHIP"]
    Verdict -->|"Any fail"| DontShip["DON'T SHIP"]
```

</details>

---

## Reference Use Case: Northline Cargo Invoice Exceptions

All data in this repository is 100% synthetic and belongs to the fictional freight company **Northline Cargo**.

Incoming vendor invoices are triaged against three local JSON-backed tools:
- `lookup_purchase_order(po_number)`
- `lookup_receipt(po_number)`
- `lookup_invoice_history(invoice_id, po_number)`

The agent checks for **price variances**, **quantity mismatches**, **missing receipts**, **duplicate invoices**, **vendor mismatches**, and **open disputes**, then returns `approve`, `hold`, or `route_to_human` with a concise policy explanation.

---

## Quickstart (Offline Demo in Under 2 Minutes)

No AWS account or credentials required. The `offline` provider executes the exact same two-turn Converse tool-use loop locally.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# 1. Run unit tests
make test

# 2. Watch the harness route, call tools, and log traces on 5 sample invoices
make demo

# 3. Run the 36-case eval gate across 3 model configs (SHIP vs DON'T SHIP)
make eval
```

---

## How to Swap a Model (Zero Code Changes)

Every model lives in `configs/*.yaml`. To test a new Bedrock model or routing pair, copy a YAML file and change `model_id` and per-1M token pricing:

```yaml
# configs/bedrock-routed.yaml
name: bedrock-routed-nova-haiku
provider: bedrock
region: us-east-1
routing:
  enabled: true
  complex_amount_threshold: 10000.0
models:
  fast:
    model_id: us.amazon.nova-micro-v1:0
    input_cost_per_1m_usd: 0.035
    output_cost_per_1m_usd: 0.14
  strong:
    model_id: us.anthropic.claude-haiku-4-5-20251001-v1:0
    input_cost_per_1m_usd: 1.00
    output_cost_per_1m_usd: 5.00
```

Then prove it with the eval gate:

```bash
make eval MODEL_CONFIG="configs/bedrock-nova-lite.yaml configs/bedrock-haiku.yaml" LIMIT=15
```

---

## How the Eval Gate Works

`evals/` runs each YAML config against `data/eval_golden_set.json` (36 synthetic cases) and checks four thresholds defined in `configs/eval-thresholds.yaml`:

| Metric | Default Gate | Why It Matters |
| --- | --- | --- |
| Decision Accuracy | `>= 90%` | Wrong approve/hold decisions cost real money |
| Explanation Rubric | `>= 85%` | Explanations must cite the PO, key numbers, and policy rule |
| P95 Latency | `<= 8000 ms` | Keeps interactive AP triage queues responsive |
| Est. Cost / 1k Invoices | `<= $5.00` | Prevents silent spend blowups when swapping models |

If **every** threshold passes, the config earns **SHIP**. If **any** fails, it earns **DON'T SHIP** (and `--fail-on-dont-ship` exits non-zero in CI).

See [docs/sample-scoreboard.md](docs/sample-scoreboard.md) for a real Amazon Bedrock eval run and the offline comparison table.

---

## Deploy to AWS (One Command)

The `infra/` directory contains an AWS CDK (Python) app that deploys:
- **AWS Lambda (Python 3.12)** running `harness.lambda_handler.handler`
- **API Gateway HTTP API** with `POST /triage` and `GET /health`
- **Least-privilege IAM** granting `bedrock:Converse` *only* on the model IDs in your YAML config
- **CloudWatch LogGroup** with 14-day retention for structured JSON traces

```bash
pip install -e ".[infra]"
cd infra
npx aws-cdk synth   # Inspect the CloudFormation template first
npx aws-cdk deploy  # Deploy Lambda + HTTP API + least-privilege IAM
```

To deploy a different model config, pass CDK context:

```bash
npx aws-cdk deploy -c harness_config=configs/bedrock-nova-lite.yaml
```

---

## Cost Note

- **Offline demo, unit tests, and PR CI:** **$0.00** (uses `OfflineProvider`).
- **Live Bedrock eval (15 cases × 2 models):** typically **< $0.05 total** with Amazon Nova Lite and Claude Haiku 4.5 in `us-east-1`.
- **AWS CDK deployment:** Lambda + HTTP API v2 + CloudWatch Logs stay near $0 at low volume (pay-per-request), plus Bedrock token charges per invoice triaged. Run `npx aws-cdk destroy` when finished testing.

---

## Project Structure

```text
ai-harness-evals/
├── configs/        # YAML model configs, routing rules, and SHIP thresholds
├── data/           # Synthetic Northline Cargo POs, receipts, history & 36-case golden set
├── docs/           # Architecture diagram (Mermaid + SVG) and sample eval scoreboard
├── evals/          # Golden-set runner, rubric scorer, SHIP/DON'T SHIP gate & reporters
├── infra/          # AWS CDK Python stack (Lambda + HTTP API + least-privilege IAM)
├── src/harness/    # Model-agnostic harness, router, Bedrock & offline providers, tools, CLI
└── tests/          # Pytest unit suite
```

---

## Links

- **YouTube Show:** [The Whyte Paper](https://www.youtube.com/@TheWhytePaper)
- **Episode 2 (Harness & Evals):** [Watch Episode 2](https://youtu.be/yWVE4Z9HfZY)
- **Portfolio & Writing:** [sheldon-whyte.com](https://sheldon-whyte.com)
- **License:** [MIT](LICENSE) — Copyright (c) 2026 Sheldon Whyte
