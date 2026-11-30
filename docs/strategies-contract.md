# A15 — Fixed causal strategy library, increment 1

All strategies are long/cash targets, with no leverage, short sales or custom callbacks. The existing next-close fill semantics, fees and liquidity constraints are unchanged. Legacy SMA, cash and buy-and-hold signals and receipt schemas remain unchanged. The five added strategies use integer windows 2–512 and a maximum 2,048 input bars. Values and comparisons are exact fractions. The moving EMA's denominator can grow with the number of bars; the horizon is deliberately bounded. Donchian uses a bounded window scan, not an O(n) monotone deque implementation.

- EMA: seed at the arithmetic mean of the first w closes; update with alpha=2/(w+1). Long strictly above EMA, otherwise cash.
- RSI: simple rolling RSI of w close-to-close changes (not Wilder smoothing). Long strictly below RSI 30; cash otherwise, including an all-flat window. No hysteresis or separate exit threshold. This is one experimental contrarian rule, not a generic RSI convention.
- Donchian: close strictly above the previous w highs enters long; close strictly below the previous w lows exits; equality and interior values preserve prior target. The current bar is excluded from the channel.
- Momentum: long when close exceeds the close w observations earlier; otherwise cash.
- Mean reversion: close strictly below the arithmetic mean of the latest w closes (including current) is long; otherwise cash.

Warm-up is cash; EMA and mean reversion first have a signal after w bars, RSI, momentum and Donchian after w+1. A final-bar target need not have an execution opportunity. A05/A11 training selection remains SMA-only; cross-family selection is not introduced here. The existing prospective APIs support frozen individual strategies with a new explicit strategy semantics version bound into the plan hash for extended strategies only. Legacy plan hashes remain unchanged. Tests check replay and fixed legacy hash vectors. No real data or empirical performance claim.

The executable example uses one invented independent random-price/volume fixture, fixed parameters and identical costs. It is not a market model and its results must not be used to choose a strategy. Volatility-adjusted trend and multi-family evaluation are later increments.

Local reference measurement: EMA512 / 2,048 invented bars with the liquidity engine took approximately 0.102 seconds in one run on the development VM; not a worst-case guarantee. The read-only model review found no active causal defect and prompted version binding and stronger warm-up tests.
