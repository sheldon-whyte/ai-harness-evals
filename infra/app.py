"""AWS CDK entrypoint for the Northline Cargo Model-Agnostic AI Harness."""

from __future__ import annotations

import os
from pathlib import Path

import aws_cdk as cdk
from stack import AiHarnessStack

app = cdk.App()

config_rel = app.node.try_get_context("harness_config") or os.environ.get(
    "HARNESS_CONFIG", "configs/bedrock-routed.yaml"
)
repo_root = Path(__file__).resolve().parent.parent

AiHarnessStack(
    app,
    "AiHarnessEvalsStack",
    repo_root=repo_root,
    harness_config_rel=config_rel,
    env=cdk.Environment(
        account=os.environ.get("CDK_DEFAULT_ACCOUNT"),
        region=os.environ.get("CDK_DEFAULT_REGION", "us-east-1"),
    ),
)

app.synth()
