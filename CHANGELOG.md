# Changelog

## 0.2.0-alpha.1 — local release candidate (unpublished)

- Integrated exact-rational liquidity with chronological evaluation, statistics and receipt replay.
- Optimized rolling signals and single-pass receipt reconstruction; expanded bounded liquidity replay to 256 bars.
- Added canonical synthetic provenance, offline historical archives, four provider CSV profiles, bounded ZIP preservation and explicit session diagnostics. Historical financial admission remains blocked.
- Added EMA, simple rolling RSI, Donchian, momentum, mean reversion and volatility-filtered trend; frozen cross-family selection.
- Added separately funded multi-asset sleeves, descriptive regime labels, fixed cost stress and paired bootstrap, and an integrated offline dashboard.
- Expanded packaging checks and synthetic regression coverage.

Small real provider samples validated locally in quarantine (Binance Vision and Alpha Vantage demo); no third-party data distributed. No live runtime, authenticated market availability, broad redistribution rights verification, shared-cash rebalancing or empirical performance claims. Hosted CI and maintainer publication review remain pending.

## 0.1.0-alpha.1 — published 2026-11-28

- Single-asset long/cash reference accounting and next-close execution.
- Strict synthetic OHLCV validation; cash, buy-and-hold and SMA strategies.
- Chronological training selection, holdout and independent cash-reset walk-forward folds.
- Bounded synthetic historical versus prospective replay with chained receipts.
- Descriptive risk metrics and paired block-bootstrap intervals.
- Separate exact-rational spread, slippage, volume and partial-fill sensitivity model.
- Offline HTML/SVG research reports.
- Standard-library tests and examples.

Known limitations: no authenticated real-market inputs or timing; no real prospective runtime; no realistic order-book model; A08 not integrated into A05–A07; no empirical profitability claims. MIT license. The initial release is public and hosted CI passed on Python 3.11–3.14.
