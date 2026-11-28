"""A11: bounded chronological evaluation of the A08 liquidity engine.

Legacy A01/A05 interfaces remain unchanged. No live data or external orders.
"""
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from datetime import datetime
from .backtest import Strategy
from .data import CandleSeries
from .engine import _decimal
from .evaluation import _validated, _windows, _slice, _hash, _decimal_text, dataset_digest
from .liquidity import ExecutionPolicy, ExecutionResult, execute

ENGINE_ID = "a08-exact-rational-v1"
MAX_BARS = 512
MAX_WINDOWS = 16
MAX_FOLDS = 16
MAX_WORK_UNITS = 32_000_000  # Conservative prefix-work estimate, not a time guarantee.

def _series(series):
    if type(series) is not CandleSeries or type(series.candles) is not tuple:
        raise TypeError("CandleSeries with tuple of bars required")
    if len(series.candles) > MAX_BARS:
        raise ValueError("A11 horizon exceeds reference limit")
    return _validated(series)

def _policy(policy):
    if type(policy) is not ExecutionPolicy:
        raise TypeError("ExecutionPolicy required")
    return ExecutionPolicy(**vars(policy))

def _choices(windows):
    if type(windows) not in (tuple,list) or not 1 <= len(windows) <= MAX_WINDOWS:
        raise ValueError("one to sixteen candidate windows required")
    return _windows(windows)

def _cash(initial_cash):
    c = _decimal(initial_cash)
    if c <= 0:
        raise ValueError("positive initial cash required")
    return c

def _ratio(x):
    return [x.numerator, x.denominator]

def _policy_payload(policy):
    return {k:_decimal_text(v) for k,v in vars(policy).items()}

@dataclass(frozen=True)
class LiquidityScore:
    strategy: Strategy
    final_equity: Fraction

@dataclass(frozen=True)
class LiquiditySelection:
    engine: str
    policy: ExecutionPolicy
    initial_cash: Decimal
    scores: tuple[LiquidityScore,...]
    strategy: Strategy
    training_digest: str
    training_end: datetime
    digest: str

def select_liquidity(training, windows, policy, *, initial_cash="1000"):
    """Rank candidates only on training, exact marked equity, smallest-window ties."""
    s = _series(training)
    choices = _choices(windows)
    p = _policy(policy)
    cash = _cash(initial_cash)
    if len(s.candles) < max(choices)+1:
        raise ValueError("training too short for all candidates")
    scores = tuple(LiquidityScore(Strategy("sma",w),
                  execute(s,Strategy("sma",w),p,initial_cash=cash).equity[-1])
                  for w in choices)
    winner = max(scores,key=lambda score:(score.final_equity,-score.strategy.window)).strategy
    d = dataset_digest(s)
    end = s.candles[-1].closed_at
    digest = _hash({"schema":"aureon-liquidity-selection-v1","engine":ENGINE_ID,
                    "policy":_policy_payload(p),"cash":_decimal_text(cash),
                    "training":d,"end":end.isoformat(),
                    "scores":[[x.strategy.window,_ratio(x.final_equity)] for x in scores],
                    "winner":winner.window,
                    "criterion":"terminal_marked_equity;smallest_window_tie",
                    "evaluation":"fresh_cash;no_warmup;next_close"})
    return LiquiditySelection(ENGINE_ID,p,cash,scores,winner,d,end,digest)

@dataclass(frozen=True)
class LiquidityEvaluation:
    selection: LiquiditySelection
    holdout_digest: str
    candidate: ExecutionResult
    cash: ExecutionResult
    buy_hold: ExecutionResult

def compare_liquidity(series, strategy, policy, *, initial_cash="1000"):
    """Candidate and baselines use identical data, capital and A08 policy."""
    if type(strategy) is not Strategy:
        raise TypeError("built-in Strategy required")
    strategy=Strategy(strategy.name,strategy.window)
    s = _series(series)
    p = _policy(policy)
    cash = _cash(initial_cash)
    return {name:execute(s,st,p,initial_cash=cash)
            for name,st in (("candidate",strategy),("cash",Strategy("cash")),
                            ("buy_hold",Strategy("buy_hold")))}

def evaluate_liquidity(selection, training, holdout, *, expected_digest):
    """Rederive the frozen selection against the original training before evaluation.

    The expected digest must be independently preserved for meaningful integrity.
    This does not establish that the holdout was unseen.
    """
    if type(selection) is not LiquiditySelection or selection.engine != ENGINE_ID:
        raise ValueError("invalid liquidity selection")
    if type(expected_digest) is not str or len(expected_digest)!=64 or expected_digest!=selection.digest:
        raise ValueError("selection anchor mismatch")
    if type(selection.scores) is not tuple or not 1<=len(selection.scores)<=MAX_WINDOWS:
        raise ValueError("invalid score count")
    for x in selection.scores:
        if (type(x) is not LiquidityScore or type(x.strategy) is not Strategy
            or x.strategy.name!="sma" or type(x.strategy.window) is not int
            or x.strategy.window<2 or type(x.final_equity) is not Fraction
            or x.final_equity<=0):
            raise ValueError("noncanonical training score")
    if type(selection.strategy) is not Strategy or type(selection.initial_cash) is not Decimal:
        raise ValueError("invalid selection types")
    t = _series(training)
    frozen = select_liquidity(t,[x.strategy.window for x in selection.scores],
                             selection.policy,initial_cash=selection.initial_cash)
    if frozen != selection or frozen.digest!=expected_digest:
        raise ValueError("training replay mismatch")
    h = _series(holdout)
    if (t.instrument,t.source,t.interval)!=(h.instrument,h.source,h.interval):
        raise ValueError("holdout metadata mismatch")
    if h.candles[0].opened_at!=frozen.training_end:
        raise ValueError("holdout must immediately follow training")
    if len(h.candles)<max(x.strategy.window for x in frozen.scores)+1:
        raise ValueError("holdout too short for candidate domain")
    results=compare_liquidity(h,frozen.strategy,frozen.policy,initial_cash=frozen.initial_cash)
    return LiquidityEvaluation(frozen,dataset_digest(h),results["candidate"],
                               results["cash"],results["buy_hold"])

@dataclass(frozen=True)
class LiquidityWalkForward:
    folds: tuple[LiquidityEvaluation,...]
    unused_tail_count: int

def walk_forward_liquidity(series, windows, policy, *, training_count,
                           evaluation_count, initial_cash="1000"):
    """Expanding training with independent, non-overlapping cash-reset evaluations."""
    s=_series(series)
    choices=_choices(windows)
    if type(training_count) is not int or type(evaluation_count) is not int:
        raise TypeError("integer fold sizes required")
    if min(training_count,evaluation_count)<max(choices)+1:
        raise ValueError("fold too short")
    count=(len(s.candles)-training_count)//evaluation_count
    if not 1<=count<=MAX_FOLDS:
        raise ValueError("one to sixteen complete folds required")
    work=sum(2*len(choices)*(training_count+i*evaluation_count)**2
             +3*evaluation_count**2 for i in range(count))
    if work>MAX_WORK_UNITS:
        raise ValueError("estimated walk-forward work exceeds reference limit")
    p=_policy(policy)
    cash=_cash(initial_cash)
    folds=[]
    end=training_count
    for _ in range(count):
        t=_slice(s,0,end)
        h=_slice(s,end,end+evaluation_count)
        frozen=select_liquidity(t,choices,p,initial_cash=cash)
        folds.append(evaluate_liquidity(frozen,t,h,expected_digest=frozen.digest))
        end+=evaluation_count
    return LiquidityWalkForward(tuple(folds),len(s.candles)-end)
