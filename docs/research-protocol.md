# Research protocol v0.1

- Separate historical development, untouched holdout and prospective evaluation.
- Freeze strategy rules, costs, input schema and metrics before any prospective experiment.
- Signals must use only observations available at decision time; reference execution occurs at the next observed close, not the decision close.
- Report cash, exposure, equity, fees and trade records. No automatic liquidation at the end.
- Include cash and buy-and-hold comparisons under the same execution and fee rules in subsequent experiments.
- Synthetic data tests verify software behavior, not profitability.
- The reference simulator accepts ordered positive prices and already-computed boolean targets. It cannot certify the causal provenance of externally supplied targets.
- No exchange integration, credentials, leveraged trading or real funds. No claims of performance until independently audited empirical results exist.
- Public contributions must be reviewed before local execution. Use only independently obtained data with documented provenance and redistribution rights.

Limitations: one asset, close-price execution approximation, proportional fees, no spread, slippage, liquidity, timestamps or missing-data modeling yet. These must be addressed before interpreting historical or prospective results.
