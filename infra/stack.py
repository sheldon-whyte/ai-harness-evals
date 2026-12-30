"""CDK stack: Lambda (Python 3.12) + HTTP API + CloudWatch Logs + least-privilege Bedrock IAM."""

from __future__ import annotations

import sys
from pathlib import Path

import aws_cdk as cdk
from aws_cdk import (
    Duration,
    RemovalPolicy,
)
from aws_cdk import aws_apigatewayv2 as apigwv2
from aws_cdk import aws_apigatewayv2_integrations as integrations
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as _lambda
from aws_cdk import aws_logs as logs
from constructs import Construct

# Allow importing harness.config at synth time to derive least-privilege model ARNs.
_SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from harness.config import load_harness_config  # noqa: E402


def _bedrock_resource_arns(model_ids: set[str], region: str, account: str) -> list[str]:
    """Build least-privilege ARNs for configured Bedrock foundation models & inference profiles."""
    arns: list[str] = []
    for model_id in sorted(model_ids):
        if model_id.startswith(("us.", "eu.", "apac.", "global.")):
            # Cross-region inference profile + underlying foundation model in participating regions
            arns.append(f"arn:aws:bedrock:{region}:{account}:inference-profile/{model_id}")
            base_model = model_id.split(".", 1)[1]
            arns.append(f"arn:aws:bedrock:*::foundation-model/{base_model}")
        else:
            arns.append(f"arn:aws:bedrock:{region}::foundation-model/{model_id}")
    return arns


class AiHarnessStack(cdk.Stack):
    """Deploys the Northline Cargo invoice-exceptions harness behind an HTTP API."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        repo_root: Path,
        harness_config_rel: str = "configs/bedrock-routed.yaml",
        **kwargs: object,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)  # type: ignore[arg-type]

        cfg = load_harness_config(repo_root / harness_config_rel)
        configured_models = {cfg.fast_model.model_id, cfg.strong_model.model_id}

        log_group = logs.LogGroup(
            self,
            "HarnessLogs",
            retention=logs.RetentionDays.TWO_WEEKS,
            removal_policy=RemovalPolicy.DESTROY,
        )

        # Package src/, configs/, and data/ for Lambda execution.
        # In production, attach a Lambda Layer or bundling step for PyYAML if not pre-bundled.
        fn = _lambda.Function(
            self,
            "InvoiceHarnessFunction",
            runtime=_lambda.Runtime.PYTHON_3_12,
            handler="harness.lambda_handler.handler",
            code=_lambda.Code.from_asset(
                str(repo_root),
                exclude=[
                    ".git",
                    ".venv",
                    "infra",
                    "tests",
                    "docs",
                    "evals",
                    ".github",
                    ".pytest_cache",
                    ".ruff_cache",
                    "eval-results",
                    "**/__pycache__",
                ],
            ),
            timeout=Duration.seconds(max(30, cfg.retries.timeout_seconds + 15)),
            memory_size=512,
            log_group=log_group,
            environment={
                "PYTHONPATH": "/var/task/src",
                "HARNESS_CONFIG": harness_config_rel,
                "HARNESS_DATA_DIR": "/var/task/data",
                "LOG_LEVEL": "INFO",
            },
        )

        # Least-privilege IAM: bedrock:Converse scoped only to the models in HARNESS_CONFIG.
        fn.add_to_role_policy(
            iam.PolicyStatement(
                sid="AllowConfiguredBedrockConverse",
                effect=iam.Effect.ALLOW,
                actions=["bedrock:Converse"],
                resources=_bedrock_resource_arns(
                    configured_models,
                    region=self.region,
                    account=self.account,
                ),
            )
        )

        if cfg.guardrails.enabled and cfg.guardrails.guardrail_id:
            fn.add_to_role_policy(
                iam.PolicyStatement(
                    sid="AllowConfiguredBedrockGuardrail",
                    effect=iam.Effect.ALLOW,
                    actions=["bedrock:ApplyGuardrail"],
                    resources=[
                        f"arn:aws:bedrock:{self.region}:{self.account}:guardrail/"
                        f"{cfg.guardrails.guardrail_id}"
                    ],
                )
            )

        http_api = apigwv2.HttpApi(
            self,
            "InvoiceHarnessApi",
            api_name="northline-ai-harness-api",
            description="Model-agnostic AI harness for Northline Cargo invoice exceptions.",
        )

        lambda_integration = integrations.HttpLambdaIntegration(
            "HarnessLambdaIntegration", fn
        )

        http_api.add_routes(
            path="/triage",
            methods=[apigwv2.HttpMethod.POST],
            integration=lambda_integration,
        )
        http_api.add_routes(
            path="/health",
            methods=[apigwv2.HttpMethod.GET],
            integration=lambda_integration,
        )

        cdk.CfnOutput(
            self,
            "ApiEndpoint",
            value=http_api.api_endpoint,
            description="Base URL for POST /triage and GET /health",
        )
        cdk.CfnOutput(
            self,
            "ConfiguredModels",
            value=", ".join(sorted(configured_models)),
            description="Bedrock model IDs authorized for this harness deployment",
        )
