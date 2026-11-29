# AUREON

**Reproducible quantitative research, from synthetic market data to auditable financial experiments.**

[![Synthetic regression](https://github.com/JoaoCascavel18/AUREON/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/JoaoCascavel18/AUREON/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.11–3.14](https://img.shields.io/badge/Python-3.11--3.14-blue.svg)](pyproject.toml)
[![Alpha release](https://img.shields.io/badge/release-v0.1.0--alpha.1-orange.svg)](https://github.com/JoaoCascavel18/AUREON/releases/tag/v0.1.0-alpha.1)

AUREON is an open-source Python toolkit for studying quantitative strategies under explicit, reproducible assumptions. It emphasizes causal signal construction, deterministic accounting, chronological evaluation, and transparent limitations.

> **Research alpha — synthetic financial experiments only.** This development candidate adds offline historical archive validation, but historical data is not admitted to financial engines. It does not submit real orders, connect to exchanges, or establish real-market profitability.

## Quick start

Python 3.11 or newer. The toolkit has no third-party runtime dependencies. The source-tree examples and tests require no package installation.

```sh
git clone https://github.com/JoaoCascavel18/AUREON.git
cd AUREON
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 examples/compare_demo.py
PYTHONPATH=src python3 examples/report_demo.py
```

Open `.local/reports/aureon-synthetic.html` in your browser to inspect the self-contained report. The generated file is not tracked by Git.

Optional installation in an isolated environment (requires Python packaging build tools):

```sh
python3 -m venv .venv
.venv/bin/python -m pip install .
```

## Minimal example

```python
from aureon import simulate

result = simulate(
    prices=[100, 105, 110, 108, 99],
    targets=[True, True, False, False, False],
    initial_cash="1000",
    fee_rate="0.001",
)
print([round(x, 2) for x in result.equity])
```

Signals are evaluated at a modeled observation close and can execute only at the next close. This low-level interface accepts externally computed targets; it cannot certify their causal provenance. Built-in strategy evaluation constrains signals to the available prefix.

## Architecture

```mermaid
flowchart TD
    D[Synthetic OHLCV] --> V[A02: Data validation]
    V --> B[A03/A04: Built-in strategies and backtest]
    B --> E[A01: Reference engine]
    E --> W[A05: Chronological evaluation]
    E --> P[A06: Synthetic receipt replay]
    E --> M[A07: Risk and statistics]
    V --> L[A08: Separate execution sensitivity]
    M --> R[A09: Offline HTML report]
    L --> R
```

The A08 execution model remains distinct from the reference simulator but is integrated with liquidity-aware chronological evaluation, receipt replay and statistics. The later research dashboard combines separate synthetic experiments with family selection, independent portfolio sleeves, regime labels and cost stress.

## Research modules

| Module | Prototype capability | Contract |
|---|---|---|
| A01 | Long/cash financial simulation | [Audit notes](docs/a01-audit.md) |
| A02 | UTC candle validation, OHLCV invariants | [Data](docs/data-contract.md) |
| A03–A04 | Causal built-ins, cash and buy-and-hold benchmarks | [Backtest](docs/backtest-contract.md) |
| A05 | Training selection, holdout and walk-forward | [Evaluation](docs/evaluation-contract.md) |
| A06 | Matched historical vs simulated prospective replay | [Prospective](docs/prospective-contract.md) |
| A07 | Drawdown, volatility, Sharpe, Sortino and paired bootstrap | [Metrics](docs/metrics-contract.md) |
| A08 | Spread, slippage, fees, lots and partial fills | [Liquidity](docs/liquidity-contract.md) |
| A09 | Offline research report | [Report](docs/report-contract.md) |
| A10 | Packaging, licensing and CI | [Release gate](docs/release-checklist.md) |
| A11 | Integrated liquidity evaluation, replay and reporting | [Integration](docs/integrated-contract.md) |
| A12 | Exact rolling signals and bounded replay optimization | [Performance](docs/performance-contract.md) |
| A13 | Canonical synthetic provenance bundles | [Provenance](docs/provenance-contract.md) |
| A14 | Quarantined offline historical archives, provider profiles and calendar diagnostics | [Historical](docs/historical-contract.md), [Providers](docs/provider-archive-contract.md), [Readiness](docs/archive-readiness-contract.md) |
| A15 | Fixed causal strategies and family selection | [Strategies](docs/strategies-contract.md), [Candidate](docs/research-candidate-contract.md) |
| A16–A19 | Independent portfolio sleeves, regime diagnostics, cost and bootstrap stress, offline dashboard | [Candidate](docs/research-candidate-contract.md) |
| A20 | Local alpha candidate and release validation | [Release gate](docs/release-checklist.md) |

## Reproduce the experiments

| Example | What it demonstrates |
|---|---|
| `synthetic_demo.py` | Basic deterministic accounting |
| `compare_demo.py` | Strategy and benchmark comparison |
| `walk_forward_demo.py` | Expanding training and out-of-sample blocks |
| `prospective_demo.py` | Prefix replay and matched historical comparison |
| `metrics_demo.py` | Risk metrics and paired block-bootstrap intervals |
| `liquidity_demo.py` | Alternative execution and sensitivity scenarios |
| `report_demo.py` | Offline visual research report |
| `integrated_demo.py` | Liquidity-aware chronological evaluation |
| `integrated_report_demo.py` | Integrated liquidity and receipt report |
| `provenance_demo.py` | Canonical synthetic provenance |
| `historical_demo.py` | Quarantined historical-format fixture |
| `provider_archive_demo.py` | Offline provider-format fixture |
| `strategies_demo.py` | Fixed causal strategy comparison |
| `research_dashboard_demo.py` | Family selection, independent sleeves, regimes and robustness dashboard |

Run any example with `PYTHONPATH=src python3 examples/<name>.py`.

The [initial release](https://github.com/JoaoCascavel18/AUREON/releases/tag/v0.1.0-alpha.1) passed 108 unit tests and seven synthetic examples on Python 3.11, 3.12, 3.13 and 3.14 ([CI evidence](https://github.com/JoaoCascavel18/AUREON/actions/runs/46197882009)). This verifies the tested software behavior, not an investment strategy's effectiveness.

## Scientific boundaries

- All current fixtures are synthetic. Historical-format archives are offline and quarantined. Small Binance Vision and Alpha Vantage demo files have passed local parser validation; no third-party records are included in this repository. Labels and hashes do not authenticate data origin or actual arrival times.
- Execution prices and volume constraints are modeled, not empirically calibrated.
- Walk-forward folds reset cash and strategy state independently.
- The prospective auditor replays synthetic observations; it is not a persistent real-time capture service.
- Bootstrap intervals depend on statistical assumptions and do not correct selection bias or multiple testing.
- Equity is marked at the modeled close, not net liquidation value.

The current local candidate is 0.2.0-alpha.1; the published release badge refers to the previous public alpha. Run `PYTHONPATH=src python3 examples/research_dashboard_demo.py` to generate `.local/reports/aureon-research.html`.

Read the [research protocol](docs/research-protocol.md) and [roadmap](ROADMAP.md) for the open technical work.

## Contributing

Independent numerical checks, adversarial tests, documentation improvements and minimal synthetic reproductions are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) and the [security policy](SECURITY.md). Use a separate branch and pull request; the default branch requires passing CI.

[Open an issue](https://github.com/JoaoCascavel18/AUREON/issues/new/choose) · [Roadmap](ROADMAP.md) · [Changelog](CHANGELOG.md)

## License

[MIT](LICENSE).
