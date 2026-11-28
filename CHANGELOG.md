# Changelog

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
