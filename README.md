# AUREON

A research toolkit intended for open-source publication for reproducible quantitative financial experiments.

## Status

Unreleased alpha 0.1.0-alpha.1. Early experimental prototype. No live trading, exchange credentials, real funds, or investment recommendations. The first implementation is a single-asset, long-or-cash reference simulator with explicit execution latency and proportional costs. It uses synthetic inputs only. A timestamped OHLCV validator and three built-in strategies (cash, buy-and-hold and SMA) now support controlled comparisons. The modeled candle close is not proof of actual market-data availability.

## Run locally

Requires Python 3.11 or newer. No third-party dependencies for the reference engine.

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 examples/synthetic_demo.py
PYTHONPATH=src python3 examples/compare_demo.py
PYTHONPATH=src python3 examples/walk_forward_demo.py
PYTHONPATH=src python3 examples/prospective_demo.py
PYTHONPATH=src python3 examples/metrics_demo.py
PYTHONPATH=src python3 examples/liquidity_demo.py
PYTHONPATH=src python3 examples/report_demo.py
```

See [backtest contract](docs/backtest-contract.md), [data contract](docs/data-contract.md) and [research protocol](docs/research-protocol.md) for scope and limitations. Licensed under the [MIT License](LICENSE).

The [evaluation contract](docs/evaluation-contract.md) specifies expanding walk-forward and frozen holdout selection for synthetic experiments. Folds reset to fresh cash and are not a continuous portfolio.

The [A06 prospective audit contract](docs/prospective-contract.md) documents a synthetic replay and matched historical comparison. It is not a real-time data capture service or trusted preregistration.

The [A07 metrics contract](docs/metrics-contract.md) specifies descriptive risk measures and paired block-bootstrap intervals. Synthetic intervals are not empirical investment evidence.

The [A08 liquidity contract](docs/liquidity-contract.md) specifies an alternative exact-rational synthetic execution model with partial fills and explicit costs; it is not integrated into A05–A07 yet.

The [A09 report contract](docs/report-contract.md) specifies a self-contained offline HTML report. The generated synthetic example lives in .local/reports/aureon-synthetic.html and is excluded from Git.

See [contribution guidelines](CONTRIBUTING.md), [security policy](SECURITY.md), [changelog](CHANGELOG.md) and [release checklist](docs/release-checklist.md). Hosted CI has been prepared but not executed.
