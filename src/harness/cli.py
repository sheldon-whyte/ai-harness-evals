"""Command-line interface for running demos, single-invoice triage, and eval gates."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from evals.report import format_scoreboard_json, format_scoreboard_markdown
from evals.runner import load_golden_set, run_eval_suite
from harness.config import load_harness_config
from harness.invoice_agent import InvoiceExceptionAgent
from harness.models import Invoice


def _cmd_demo(args: argparse.Namespace) -> int:
    cfg = load_harness_config(args.config)
    agent = InvoiceExceptionAgent(cfg)
    cases = load_golden_set(limit=args.count)

    print(f"Running Northline Cargo offline demo with config '{cfg.name}' ({cfg.provider})\n")
    for case in cases:
        invoice = Invoice.from_dict(case["invoice"])
        result = agent.triage(invoice, emit_log=False)
        print(
            f"[{case['case_id']}] {invoice.invoice_id} ({invoice.po_number}, "
            f"${invoice.total_amount:,.2f})"
        )
        print(
            f"  Route:    {result.trace.tier} ({result.trace.model_id}) — "
            f"{result.trace.route_reason}"
        )
        print(f"  Tools:    {', '.join(result.trace.tool_calls)}")
        print(
            f"  Decision: {result.decision.decision.upper()} "
            f"(expected: {case['expected_decision'].upper()})"
        )
        print(f"  Why:      {result.decision.explanation}")
        print(
            f"  Trace:    {result.trace.latency_ms:.0f} ms | "
            f"{result.trace.input_tokens}+{result.trace.output_tokens} tok | "
            f"${result.trace.estimated_cost_usd:.6f}\n"
        )
    return 0


def _cmd_triage(args: argparse.Namespace) -> int:
    cfg = load_harness_config(args.config)
    agent = InvoiceExceptionAgent(cfg)
    payload = json.loads(Path(args.invoice_json).read_text(encoding="utf-8"))
    invoice = Invoice.from_dict(payload)
    result = agent.triage(invoice)
    print(json.dumps(result.to_dict(), indent=2))
    return 0


def _cmd_eval(args: argparse.Namespace) -> int:
    output = run_eval_suite(
        args.config,
        thresholds_path=args.thresholds,
        golden_path=args.golden,
        limit=args.limit,
    )
    md = format_scoreboard_markdown(output, title="Model Eval Scoreboard")
    print(md)

    if args.markdown_out:
        out_md = Path(args.markdown_out)
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text(md, encoding="utf-8")

    if args.json_out:
        out_json = Path(args.json_out)
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(format_scoreboard_json(output), encoding="utf-8")

    if args.fail_on_dont_ship and any(r.verdict != "SHIP" for r in output.rows):
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai-harness",
        description="Model-agnostic AI harness & eval gate for Amazon Bedrock Converse.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    demo_p = sub.add_parser("demo", help="Run a quick sample of Northline Cargo invoice triage.")
    demo_p.add_argument("--config", default="configs/offline-routed.yaml")
    demo_p.add_argument("--count", type=int, default=5)
    demo_p.set_defaults(func=_cmd_demo)

    triage_p = sub.add_parser("triage", help="Triage a single invoice JSON file.")
    triage_p.add_argument("--config", required=True)
    triage_p.add_argument("--invoice-json", required=True)
    triage_p.set_defaults(func=_cmd_triage)

    eval_p = sub.add_parser("eval", help="Compare one or more model configs on the golden set.")
    eval_p.add_argument(
        "--config",
        action="append",
        required=True,
        help="Path to a model harness YAML config (repeat to compare multiple).",
    )
    eval_p.add_argument("--thresholds", default="configs/eval-thresholds.yaml")
    eval_p.add_argument("--golden", default=None)
    eval_p.add_argument("--limit", type=int, default=None)
    eval_p.add_argument("--json-out", default=None)
    eval_p.add_argument("--markdown-out", default=None)
    eval_p.add_argument(
        "--fail-on-dont-ship",
        action="store_true",
        help="Exit non-zero if any evaluated config receives a DON'T SHIP verdict.",
    )
    eval_p.set_defaults(func=_cmd_eval)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
