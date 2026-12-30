.PHONY: install test lint demo eval eval-live cdk-synth clean

PYTHON ?= .venv/bin/python
MODEL_CONFIG ?= configs/offline-routed.yaml configs/offline-fast.yaml configs/offline-weak.yaml
THRESHOLDS ?= configs/eval-thresholds.yaml
LIMIT ?=

install:
	$(PYTHON) -m pip install -e ".[dev]"

lint:
	$(PYTHON) -m ruff check src evals tests infra

test:
	$(PYTHON) -m pytest

demo:
	$(PYTHON) -m harness.cli demo --config configs/offline-routed.yaml

eval:
	$(PYTHON) -m harness.cli eval $(foreach cfg,$(MODEL_CONFIG),--config $(cfg)) --thresholds $(THRESHOLDS) $(if $(LIMIT),--limit $(LIMIT),)

eval-live:
	$(PYTHON) -m harness.cli eval --config configs/bedrock-nova-lite.yaml --config configs/bedrock-haiku.yaml --thresholds $(THRESHOLDS) --limit 15

cdk-synth:
	cd infra && npx --yes aws-cdk synth --quiet

clean:
	rm -rf .pytest_cache .ruff_cache infra/cdk.out eval-results
