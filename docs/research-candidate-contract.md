# A15.2–A19 — bounded synthetic research candidate

A15.2: vol_trend enters long only when the trailing w close-to-close returns have RMS <= 2% per observation and the current close exceeds the close w bars earlier. Exact squared comparison; not annualized volatility targeting, leverage, or fractional risk sizing. Fixed experimental threshold, no calibration. Family selection ranks exact terminal return minus maximum drawdown (coefficient one), with lexicographic name/window tie-breaking. One to sixteen distinct candidates, window at most 128, at most 512 bars, eight folds. Rederive training against the expected digest; holdout must be immediately contiguous with matching metadata. Cash reset and no training warm-up. No protection from prior access to holdout or multiple testing.

A16: independently funded long/cash sleeves (maximum eight distinct instruments) with explicitly declared common quote unit, identical UTC grid and one execution policy. Each sleeve has its own capital and ledger. Aggregate exact marked equity, cash, fees and impact are sums; no shared cash, rebalancing, correlation optimization, FX, or common order book. The unit is a caller declaration. No true cross-asset market execution.

A17: descriptive causal regimes: warmup, high_volatility (RMS > 2%), uptrend, downtrend, flat. Computed on current/prior closes. No fitted hidden states, forecasting, or calibrated labels. Last-bar regime cannot execute until next close.

A18: fixed execution-policy sensitivity (up to eight) and seeded paired circular-block bootstrap on arithmetic per-period return differences against buy-and-hold under the same policy. This is Monte Carlo resampling of paired differences, not a model of future prices or a probability of profit. Existing A07 bounds and assumptions apply. No multiplicity correction.

A19: deterministic offline HTML rederives walk-forward, sleeve aggregation, regime counts and last-fold frozen-winner stress. Separate experiments, no joint strategy/portfolio optimization. HTML uses escaped table values and a CSS-hash CSP; not a security sandbox. No server, real-time feed, scripts or external requests. The final fold needs at least 21 observations for the paired bootstrap. Synthetic only. A14 provider archives remain quarantined.

A20 candidate: public main and original alpha unchanged; release only after maintainer review and hosted CI. No authentic historical data, provider permission validation, durable real-time journal, outside scientific review or profitability evidence.

The full-candidate read-only model review was attempted but timed out without a verdict. Local adversarial regressions and report structure checks are not a substitute for independent review. Family walk-forward additionally applies the conservative 32-million prefix-work estimate; portfolio digest binds engine and strategy semantics.
