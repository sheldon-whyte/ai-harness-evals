# Contributing

Contributions, bug reports, and new model configs or eval cases are welcome.

## Local Setup

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
make test
make eval
```

## Guidelines

- **Keep data synthetic.** All sample purchase orders, receipts, and invoice cases belong to the fictional company **Northline Cargo**. Never submit real company names, customer data, or credentials.
- **No direct model calls outside providers.** Application code talks to the harness; providers implement `ModelProvider`.
- **Every PR must pass CI:** `make lint`, `make test`, and the offline eval gate (`make eval`).
- **Adding a model:** add a YAML file under `configs/` with pricing and Bedrock model/inference profile IDs—no Python changes required.
