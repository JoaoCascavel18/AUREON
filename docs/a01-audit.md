# A01 audit — 2026-11-28

Claude Sonnet performed a read-only review of the initial A01 source, tests, and protocol. It reported 11 findings. Independent execution reproduced the rounding affordability exception using price 533143804768311.621, cash 217757823587225.269 and fee rate 0.683690931472. This is a deliberately extreme synthetic case, not a market assumption.

Addressed in this revision:
- Round the unit-cost denominator upward; reduce the rounded purchase quantity if the separately rounded total would exceed cash.
- Strict plain decimal strings, reject a string passed as the price sequence, explicit numeric domain (28 significant digits, exponent within ±28, nonzero adjusted magnitude within ±24).
- Explicit decimal context including traps and exponent bounds, independent of DefaultContext.
- Add a reproducer and 20,000 seeded fractional price/fee stress cases, plus context and validation regressions.
- A02 prototype validates contiguous UTC OHLCV bars, but is not yet integrated.

Open findings: timestamped fills and actual data availability; prefix-only strategy interface; exchange tick/lot and liquidity models; liquidation-equity metric and explicit terminal pending signal; accounting identities and broader prefix tests; dataset provenance hashes, manifests, baselines, holdout and prospective controls. A02 normalizes aware offsets to UTC rather than rejecting them; alignment anchor, strict serialized schema and provenance evidence remain future work.

The audit is not certification, and the corrected engine has not yet been independently re-reviewed. No empirical performance claim or live use.
