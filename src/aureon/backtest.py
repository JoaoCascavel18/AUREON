"""Timestamped synthetic reference backtests; no external strategy execution."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from fractions import Fraction
from .data import CandleSeries, validate_candles
from .engine import Result, Trade, simulate
from .strategies import NAMES, MAX_NEW_WINDOW, targets as _extended_targets

@dataclass(frozen=True)
class Strategy:
    name: str
    window: int = 0

    def __post_init__(self):
        if type(self.name) is not str or self.name not in ("cash", "buy_hold", "sma", *NAMES):
            raise ValueError("unknown built-in strategy")
        if type(self.window) is not int:
            raise TypeError("integer window required")
        if self.name == "sma":
            if self.window < 2:
                raise ValueError("SMA window must be >= 2")
        elif self.name in NAMES:
            if not 2<=self.window<=MAX_NEW_WINDOW:
                raise ValueError("strategy window outside [2,512]")
        elif self.window != 0:
            raise ValueError("window only applies to windowed strategies")

def _signal(strategy: Strategy, prefix: tuple) -> bool:
    if strategy.name == "cash":
        return False
    if strategy.name == "buy_hold":
        return True
    if strategy.name in NAMES:
        return _extended_targets(strategy.name,strategy.window,prefix)[-1] if prefix else False
    if len(prefix) < strategy.window:
        return False
    recent = prefix[-strategy.window:]
    # Exact rational comparison avoids ambient decimal context or rounding.
    total = sum((Fraction(c.close) for c in recent), Fraction(0))
    return Fraction(recent[-1].close) * strategy.window > total

def _targets(strategy: Strategy, candles: tuple) -> tuple[bool,...]:
    """Exact rolling SMA; each target uses only the current and earlier closes.

    _signal remains the slow prefix reference for equivalence tests.
    """
    if strategy.name == "cash":
        return (False,)*len(candles)
    if strategy.name == "buy_hold":
        return (True,)*len(candles)
    if strategy.name in NAMES:
        return _extended_targets(strategy.name,strategy.window,candles)
    if strategy.name != "sma" or type(strategy.window) is not int or strategy.window < 2:
        raise ValueError("invalid built-in strategy")
    from collections import deque
    window=strategy.window
    if len(candles)<window:
        return (False,)*len(candles)
    recent=deque()
    total=Fraction(0)
    targets=[]
    for c in candles:
        close=Fraction(c.close)
        if len(recent)==window:
            total-=recent.popleft()
        recent.append(close)
        total+=close
        targets.append(len(recent)==window and close*window>total)
    return tuple(targets)

@dataclass(frozen=True)
class TimedTrade:
    signal_at: datetime
    fill_at: datetime
    trade: Trade

@dataclass(frozen=True)
class BacktestResult:
    strategy: Strategy
    timestamps: tuple[datetime, ...]
    targets: tuple[bool, ...]
    final_target: bool
    order_pending: bool
    instrument: str
    source: str
    interval: timedelta
    financial: Result
    trades: tuple[TimedTrade, ...]

def backtest(series: CandleSeries, strategy: Strategy, *,
             initial_cash="1000", fee_rate="0.001") -> BacktestResult:
    """Built-ins receive only candle prefixes. Fills at the next bar close.

    Candle closing time is modeled availability, not observed arrival.
    No callbacks, data fetching, final liquidation or live order execution.
    Revalidation protects against directly constructed invalid CandleSeries.
    """
    if type(strategy) is not Strategy:
        raise TypeError("built-in Strategy required")
    if type(series) is not CandleSeries:
        raise TypeError("CandleSeries required")
    data = validate_candles(series.candles, instrument=series.instrument,
                            source=series.source, interval=series.interval)
    if not data.source.startswith("synthetic:") or not data.source.removeprefix("synthetic:").strip():
        raise ValueError("explicit synthetic: provenance label required")
    candles = data.candles
    targets = _targets(strategy, candles)
    financial = simulate(tuple(c.close for c in candles), targets,
                         initial_cash=initial_cash, fee_rate=fee_rate)
    times = tuple(c.closed_at for c in candles)
    trades = tuple(TimedTrade(times[t.signal_index], times[t.fill_index], t)
                   for t in financial.trades)
    return BacktestResult(strategy, times, targets, targets[-1],
                          targets[-1] != (financial.quantity > 0),
                          data.instrument, data.source, data.interval, financial, trades)

def compare(series: CandleSeries, strategy: Strategy, *,
            initial_cash="1000", fee_rate="0.001") -> dict[str, BacktestResult]:
    """Cash and buy/hold use the same starting cash, fees, dates and latency."""
    return {name: backtest(series, s, initial_cash=initial_cash, fee_rate=fee_rate)
            for name, s in (("candidate", strategy), ("cash", Strategy("cash")),
                            ("buy_hold", Strategy("buy_hold")))}
