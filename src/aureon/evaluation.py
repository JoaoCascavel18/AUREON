"""Chronological synthetic-only evaluation with independent cash-reset folds."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from hashlib import sha256
import json
from .data import CandleSeries, validate_candles
from .engine import _decimal
from .backtest import Strategy, BacktestResult, backtest, compare

def _validated(series: CandleSeries) -> CandleSeries:
    if type(series) is not CandleSeries:
        raise TypeError("CandleSeries required")
    s = validate_candles(series.candles, instrument=series.instrument,
                         source=series.source, interval=series.interval)
    if not s.source.startswith("synthetic:") or not s.source[10:].strip():
        raise ValueError("explicit synthetic: provenance label required")
    return s

def _slice(s, start, end):
    return CandleSeries(s.instrument, s.source, s.interval, s.candles[start:end])

def _decimal_text(x: Decimal) -> str:
    # Fixed-point canonicalization without context-dependent normalize().
    text = format(x, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if x.is_zero() else text

def _hash(payload):
    return sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=True).encode("ascii")).hexdigest()

def _interval_us(dt):
    return dt.days * 86400000000 + dt.seconds * 1000000 + dt.microseconds

def dataset_digest(series: CandleSeries) -> str:
    s = _validated(series)
    return _hash({"schema":"aureon-candles-v1", "instrument":s.instrument,
                  "source":s.source, "interval_us":_interval_us(s.interval),
                  "rows":[[c.opened_at.isoformat(), c.closed_at.isoformat(),
                           *map(_decimal_text,(c.open,c.high,c.low,c.close,c.volume))]
                          for c in s.candles]})

@dataclass(frozen=True)
class TrainingScore:
    strategy: Strategy
    final_equity: Decimal

@dataclass(frozen=True)
class Selection:
    strategy: Strategy
    scores: tuple[TrainingScore, ...]
    training_digest: str
    training_count: int
    training_end: datetime
    instrument: str
    source: str
    interval: timedelta
    initial_cash: Decimal
    fee_rate: Decimal
    selection_digest: str

@dataclass(frozen=True)
class Evaluation:
    selection: Selection
    evaluation_digest: str
    candidate: BacktestResult
    cash: BacktestResult
    buy_hold: BacktestResult

def _windows(windows):
    if not isinstance(windows, (tuple,list)) or not windows:
        raise ValueError("nonempty list or tuple of SMA windows required")
    if any(type(w) is not int or w < 2 for w in windows):
        raise ValueError("integer SMA windows >= 2 required")
    if len(set(windows)) != len(windows):
        raise ValueError("duplicate candidates")
    return tuple(sorted(windows))

def _selection_digest(s):
    return _hash({"schema":"aureon-selection-v1",
                  "strategy":[s.strategy.name,s.strategy.window],
                  "scores":[[x.strategy.name,x.strategy.window,_decimal_text(x.final_equity)] for x in s.scores],
                  "training_digest":s.training_digest,"training_count":s.training_count,
                  "training_end":s.training_end.isoformat(),"instrument":s.instrument,
                  "source":s.source,"interval_us":_interval_us(s.interval),
                  "cash":_decimal_text(s.initial_cash),"fee":_decimal_text(s.fee_rate),
                  "criterion":"training_terminal_marked_equity;tie_smallest_window",
                  "evaluation_policy":"fresh_cash;no_training_warmup;next_close"})

def select_training(training: CandleSeries, windows, *,
                    initial_cash="1000", fee_rate="0.001") -> Selection:
    """Select solely from supplied training data; ties choose smallest window."""
    data = _validated(training)
    choices = _windows(windows)
    if len(data.candles) < max(choices)+1:
        raise ValueError("training requires max window plus at least one fill opportunity")
    cash,rate = _decimal(initial_cash),_decimal(fee_rate)
    if cash <= 0 or not 0 <= rate < 1:
        raise ValueError("invalid initial cash or fee rate")
    scores = tuple(TrainingScore(Strategy("sma",w),
                   backtest(data,Strategy("sma",w),initial_cash=cash,
                            fee_rate=rate).financial.equity[-1]) for w in choices)
    # Scores are ordered by window; max returns first in a tie.
    best = max(scores,key=lambda x:x.final_equity)
    provisional = Selection(best.strategy,scores,dataset_digest(data),
                             len(data.candles),data.candles[-1].closed_at,
                             data.instrument,data.source,data.interval,cash,rate,"")
    from dataclasses import replace
    return replace(provisional,selection_digest=_selection_digest(provisional))

def evaluate_holdout(selection: Selection, holdout: CandleSeries) -> Evaluation:
    """Apply a frozen selection, without reranking or changing parameters.

    A digest detects accidental changes, not malicious fabrication. This function
    cannot establish that the holdout was unseen or the plan externally sealed.
    """
    if type(selection) is not Selection or not isinstance(selection.scores, tuple) or not selection.scores:
        raise ValueError("invalid selection")
    if any(type(x) is not TrainingScore or type(x.strategy) is not Strategy
           or x.strategy.name != "sma" or not isinstance(x.final_equity, Decimal)
           or not x.final_equity.is_finite() or x.final_equity < 0
           for x in selection.scores):
        raise ValueError("invalid training scores")
    windows = tuple(x.strategy.window for x in selection.scores)
    if windows != _windows(windows):
        raise ValueError("training scores must be uniquely sorted")
    if selection.strategy != max(selection.scores,key=lambda x:x.final_equity).strategy:
        raise ValueError("selected strategy contradicts training scores")
    if type(selection.training_count) is not int or selection.training_count < max(windows)+1:
        raise ValueError("invalid training count")
    if _selection_digest(selection) != selection.selection_digest:
        raise ValueError("selection digest mismatch")
    data = _validated(holdout)
    if (data.instrument,data.source,data.interval) != (selection.instrument,selection.source,selection.interval):
        raise ValueError("holdout metadata mismatch")
    if data.candles[0].opened_at != selection.training_end:
        raise ValueError("holdout must start immediately after training")
    if len(data.candles) < selection.strategy.window+1:
        raise ValueError("holdout too short for selected window and fill opportunity")
    results = compare(data,selection.strategy,initial_cash=selection.initial_cash,
                      fee_rate=selection.fee_rate)
    return Evaluation(selection,dataset_digest(data),results["candidate"],
                      results["cash"],results["buy_hold"])

@dataclass(frozen=True)
class WalkForward:
    folds: tuple[Evaluation,...]
    unused_tail_count: int
    initial_training_count: int
    evaluation_count: int

def walk_forward(series: CandleSeries, windows, *, training_count: int,
                 evaluation_count: int, initial_cash="1000", fee_rate="0.001") -> WalkForward:
    """Expanding training, nonoverlapping test folds, no capital carryover."""
    data = _validated(series)
    choices = _windows(windows)
    if type(training_count) is not int or type(evaluation_count) is not int:
        raise TypeError("integer fold sizes required")
    if min(training_count,evaluation_count) < max(choices)+1:
        raise ValueError("folds must fit the largest candidate plus a fill opportunity")
    n = len(data.candles)
    if n < training_count+evaluation_count:
        raise ValueError("at least one full evaluation fold required")
    folds = []
    end = training_count
    while end+evaluation_count <= n:
        selection = select_training(_slice(data,0,end),choices,initial_cash=initial_cash,
                                    fee_rate=fee_rate)
        folds.append(evaluate_holdout(selection,_slice(data,end,end+evaluation_count)))
        end += evaluation_count
    return WalkForward(tuple(folds),n-end,training_count,evaluation_count)
