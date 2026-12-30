# Sample Eval Scoreboard

## Real Amazon Bedrock Run — December 30, 2026

- **Date:** December 30, 2026
- **Provider:** Amazon Bedrock Converse API (`us-east-1`)
- **Dataset:** First 15 stratified cases from `data/eval_golden_set.json` (covering clean matches, tolerance approvals, duplicates, missing receipts, quantity mismatches, price variances, unknown POs, vendor mismatches, high-value escalations, and disputes)
- **Total Bedrock API calls:** 94 calls across 3 YAML configs
- **Total estimated spend:** ~$0.16 USD
- **Gate thresholds (`configs/eval-thresholds.yaml`):** accuracy >= **90%**, rubric >= **85%**, p95 latency <= **8000 ms**, cost/1k <= **$5.00**

| Config | Provider | Cases | Accuracy | Rubric | Avg Latency | P95 Latency | Est. Cost / 1k | API Calls | Verdict | Notes |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `bedrock-routed-nova-haiku` | bedrock | 15 | 93.3% | 93.0% | 3251 ms | 3999 ms | $4.183 | 34 | **SHIP** | All gates passed |
| `bedrock-nova-lite` | bedrock | 15 | 93.3% | 84.8% | 2534 ms | 3074 ms | $0.249 | 30 | **DON'T SHIP** | rubric 84.8% < 85% |
| `bedrock-claude-haiku` | bedrock | 15 | 100.0% | 100.0% | 3513 ms | 4093 ms | $6.183 | 30 | **DON'T SHIP** | cost/1k $6.18 > $5.00 |

### Takeaway

This single run illustrates why a harness + eval gate matters:
- **`bedrock-nova-lite`** (`us.amazon.nova-lite-v1:0`) was fast and inexpensive ($0.25 per 1,000 invoices), but fell 0.2% shy of the explanation rubric gate.
- **`bedrock-claude-haiku`** (`us.anthropic.claude-haiku-4-5-20251001-v1:0`) scored 100% on both decision accuracy and explanation rubric, but exceeded the $5.00/1k cost ceiling on its own.
- **`bedrock-routed-nova-haiku`** (routing simple invoices to `us.amazon.nova-micro-v1:0` and complex exceptions to `us.anthropic.claude-haiku-4-5-20251001-v1:0`) cleared every quality, latency, and cost gate and earned **SHIP** — with zero Python changes between configs.

---

## Offline CI Scoreboard (36 Synthetic Cases, $0.00 AWS Spend)

Reproducible locally with `make eval`:

| Config | Provider | Cases | Accuracy | Rubric | Avg Latency | P95 Latency | Est. Cost / 1k | API Calls | Verdict | Notes |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `offline-routed` | offline | 36 | 100.0% | 100.0% | 853 ms | 1240 ms | $1.100 | 72 | **SHIP** | All gates passed |
| `offline-fast-only` | offline | 36 | 77.8% | 92.6% | 370 ms | 370 ms | $0.076 | 72 | **DON'T SHIP** | accuracy 77.8% < 90% |
| `offline-weak-candidate` | offline | 36 | 36.1% | 71.7% | 260 ms | 260 ms | $0.043 | 72 | **DON'T SHIP** | accuracy 36.1% < 90%; rubric 71.7% < 85% |
