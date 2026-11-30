"""Synthetic historical-versus-prospective replay audit, not a live runtime."""
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from fractions import Fraction
import re
from .data import Candle, CandleSeries, validate_candles
from .engine import _decimal, Trade
from .strategies import NAMES, SEMANTICS_VERSION
from .backtest import Strategy, backtest, compare
from .evaluation import _validated, _hash, _decimal_text, _interval_us, dataset_digest

MAX_BARS = 256  # Full-prefix reference replay, deliberately bounded.

@dataclass(frozen=True)
class Plan:
    strategy: Strategy
    instrument: str
    source: str
    interval: timedelta
    start: datetime
    horizon: int
    initial_cash: Decimal
    fee_rate: Decimal
    historical_digest: str
    digest: str

def _plan_digest(p):
    payload={"schema":"aureon-synthetic-prospective-v1",
                  "strategy":[p.strategy.name,p.strategy.window],
                  "instrument":p.instrument,"source":p.source,
                  "interval_us":_interval_us(p.interval),"start":p.start.isoformat(),
                  "horizon":p.horizon,"cash":_decimal_text(p.initial_cash),
                  "fee":_decimal_text(p.fee_rate),"history":p.historical_digest,
                  "policy":"fresh_cash;next_close;modeled_arrival_at_close;no_compounding"}
    if p.strategy.name in NAMES:
        payload["strategy_semantics"]=SEMANTICS_VERSION
    return _hash(payload)

def freeze_plan(history: CandleSeries, strategy: Strategy, *,
                initial_cash="1000", fee_rate="0.001") -> Plan:
    """Bind the preceding reference period and one preselected strategy."""
    h=_validated(history)
    if type(strategy) is not Strategy:
        raise TypeError("built-in strategy required")
    n=len(h.candles)
    if not max(2,strategy.window+(2 if strategy.name=="vol_trend" else 1)) <= n <= MAX_BARS:
        raise ValueError("unsupported reference horizon")
    cash,rate=_decimal(initial_cash),_decimal(fee_rate)
    if cash <= 0 or not 0 <= rate < 1:
        raise ValueError("invalid cash or fee rate")
    p=Plan(strategy,h.instrument,h.source,h.interval,h.candles[-1].closed_at,
           n,cash,rate,dataset_digest(h),"")
    return replace(p,digest=_plan_digest(p))

def _is_digest(value):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{64}",value) is not None

def _utc_datetime(value):
    return type(value) is datetime and value.tzinfo is timezone.utc and value.fold == 0

def _check_plan(p, expected_digest):
    if type(p) is not Plan or not _is_digest(expected_digest):
        raise ValueError("plan and expected digest required")
    if type(p.strategy) is not Strategy or type(p.horizon) is not int:
        raise ValueError("invalid plan types")
    Strategy(p.strategy.name,p.strategy.window)
    if not max(2,p.strategy.window+(2 if p.strategy.name=="vol_trend" else 1)) <= p.horizon <= MAX_BARS:
        raise ValueError("invalid horizon")
    if not _utc_datetime(p.start) or type(p.interval) is not timedelta or p.interval <= timedelta(0):
        raise ValueError("invalid plan chronology")
    if (p.start-datetime(1970,1,1,tzinfo=timezone.utc)) % p.interval:
        raise ValueError("plan outside UTC grid")
    if type(p.instrument) is not str or not p.instrument.strip() or p.instrument != p.instrument.strip():
        raise ValueError("invalid instrument")
    if type(p.source) is not str or not p.source.startswith("synthetic:") or not p.source[10:].strip() or p.source!=p.source.strip():
        raise ValueError("synthetic source required")
    if type(p.initial_cash) is not Decimal or type(p.fee_rate) is not Decimal:
        raise ValueError("invalid plan finance types")
    if _decimal(p.initial_cash) <= 0 or not 0 <= _decimal(p.fee_rate) < 1:
        raise ValueError("invalid plan finance")
    if not _is_digest(p.historical_digest) or p.digest != expected_digest or _plan_digest(p) != expected_digest:
        raise ValueError("frozen plan mismatch")

@dataclass(frozen=True)
class Receipt:
    index: int
    observed_at: datetime
    candle: Candle
    target: bool
    order_pending: bool
    equity: Decimal
    cash: Decimal
    quantity: Decimal
    fees: Decimal
    fills: tuple
    previous_digest: str
    digest: str

def _receipt_digest(r):
    c=r.candle
    fills=[[t.signal_index,t.fill_index,t.side,*map(_decimal_text,(t.price,t.quantity,t.fee))]
           for t in r.fills]
    return _hash({"schema":"aureon-receipt-v1","index":r.index,
                  "observed_at":r.observed_at.isoformat(),
                  "candle":[c.opened_at.isoformat(),c.closed_at.isoformat(),
                            *map(_decimal_text,(c.open,c.high,c.low,c.close,c.volume))],
                  "target":r.target,"order_pending":r.order_pending,"equity":_decimal_text(r.equity),
                  "cash":_decimal_text(r.cash),"quantity":_decimal_text(r.quantity),
                  "fees":_decimal_text(r.fees),"fills":fills,"previous":r.previous_digest})

def _replay(plan, observations):
    candles=[]
    records=[]
    previous=plan.digest
    for i,(c,observed) in enumerate(observations):
        if i >= plan.horizon:
            raise ValueError("too many observations")
        s=validate_candles([c],instrument=plan.instrument,source=plan.source,
                           interval=plan.interval)
        c=s.candles[0]
        if c.opened_at != plan.start+i*plan.interval:
            raise ValueError("observation missing, overlapping or out of order")
        if not isinstance(observed,datetime) or observed.tzinfo is None or observed.utcoffset() is None:
            raise ValueError("timezone-aware modeled arrival required")
        observed=observed.astimezone(timezone.utc).replace(fold=0)
        if observed != c.closed_at:
            raise ValueError("reference requires modeled arrival exactly at close")
        candles.append(c)
        b=backtest(CandleSeries(plan.instrument,plan.source,plan.interval,tuple(candles)),
                   plan.strategy,initial_cash=plan.initial_cash,fee_rate=plan.fee_rate)
        f=b.financial
        receipt=Receipt(i,observed,c,b.final_target,b.order_pending,f.equity[-1],f.cash,f.quantity,
                        f.fees,tuple(t for t in f.trades if t.fill_index==i),previous,"")
        receipt=replace(receipt,digest=_receipt_digest(receipt))
        records.append(receipt)
        previous=receipt.digest
    return tuple(records)

def append_observation(plan: Plan, receipts: tuple[Receipt,...], candle: Candle,
                       observed_at: datetime, *, expected_plan_digest: str) -> tuple[Receipt,...]:
    """Append one modeled observation after verifying all existing receipts."""
    verify_receipts(plan,receipts,expected_plan_digest=expected_plan_digest)
    return _replay(plan,[(r.candle,r.observed_at) for r in receipts]+[(candle,observed_at)])

def verify_receipts(plan: Plan, receipts: tuple[Receipt,...], *,
                    expected_plan_digest: str, expected_head: str | None=None) -> str:
    """Rederive records from embedded candles; optional external head detects truncation."""
    _check_plan(plan,expected_plan_digest)
    if type(receipts) is not tuple or len(receipts)>plan.horizon:
        raise ValueError("invalid receipt collection")
    for r in receipts:
        if (type(r) is not Receipt or type(r.index) is not int
            or type(r.target) is not bool or type(r.order_pending) is not bool
            or not _utc_datetime(r.observed_at) or type(r.candle) is not Candle
            or not _utc_datetime(r.candle.opened_at) or not _utc_datetime(r.candle.closed_at)
            or not _is_digest(r.previous_digest) or not _is_digest(r.digest)
            or type(r.fills) is not tuple):
            raise ValueError("noncanonical receipt")
        values=(r.equity,r.cash,r.quantity,r.fees,r.candle.open,r.candle.high,
                r.candle.low,r.candle.close,r.candle.volume)
        if any(type(v) is not Decimal or not v.is_finite() for v in values):
            raise ValueError("noncanonical receipt numbers")
        for t in r.fills:
            if (type(t) is not Trade or type(t.signal_index) is not int
                or type(t.fill_index) is not int or type(t.side) is not str
                or t.side not in ("BUY","SELL")
                or any(type(v) is not Decimal or not v.is_finite()
                       for v in (t.price,t.quantity,t.fee))):
                raise ValueError("noncanonical fill")
    expected=_replay(plan,((r.candle,r.observed_at) for r in receipts))
    if expected != receipts:
        raise ValueError("receipt replay mismatch")
    if any(_receipt_digest(r)!=r.digest for r in receipts):
        raise ValueError("receipt digest mismatch")
    head=receipts[-1].digest if receipts else plan.digest
    if expected_head is not None and (not _is_digest(expected_head) or head!=expected_head):
        raise ValueError("receipt head mismatch")
    return head

@dataclass(frozen=True)
class Comparison:
    historical_return: Fraction
    prospective_return: Fraction
    return_gap: Fraction
    historical_excess_buy_hold: Fraction
    prospective_excess_buy_hold: Fraction
    historical_fees: Decimal
    prospective_fees: Decimal
    historical_fills: int
    prospective_fills: int
    same_input_replay_matches: bool
    head: str
    plan_digest: str
    prospective_digest: str

def audit(plan: Plan, history: CandleSeries, receipts: tuple[Receipt,...], *,
          expected_plan_digest: str, expected_head: str) -> Comparison:
    """Complete equal-horizon comparison; differences are descriptive, not causal."""
    if not _is_digest(expected_head):
        raise ValueError("complete audit requires expected head digest")
    head=verify_receipts(plan,receipts,expected_plan_digest=expected_plan_digest,
                         expected_head=expected_head)
    if len(receipts)!=plan.horizon:
        raise ValueError("incomplete prospective horizon")
    h=_validated(history)
    if dataset_digest(h)!=plan.historical_digest:
        raise ValueError("historical reference mismatch")
    if len(h.candles)!=plan.horizon or h.candles[-1].closed_at!=plan.start:
        raise ValueError("historical horizon mismatch")
    p=CandleSeries(plan.instrument,plan.source,plan.interval,tuple(r.candle for r in receipts))
    a=compare(h,plan.strategy,initial_cash=plan.initial_cash,fee_rate=plan.fee_rate)
    b=compare(p,plan.strategy,initial_cash=plan.initial_cash,fee_rate=plan.fee_rate)
    x,y=a["candidate"].financial,b["candidate"].financial
    if (tuple(r.equity for r in receipts)!=y.equity or
        tuple(r.target for r in receipts)!=b["candidate"].targets or
        receipts[-1].order_pending!=b["candidate"].order_pending or
        tuple(t for r in receipts for t in r.fills)!=y.trades or
        (receipts[-1].cash,receipts[-1].quantity,receipts[-1].fees)!=(y.cash,y.quantity,y.fees)):
        raise ValueError("batch-versus-prefix replay mismatch")
    cash=Fraction(plan.initial_cash)
    hr=Fraction(x.equity[-1])/cash-1
    pr=Fraction(y.equity[-1])/cash-1
    return Comparison(hr,pr,pr-hr,
                      (Fraction(x.equity[-1])-Fraction(a["buy_hold"].financial.equity[-1]))/cash,
                      (Fraction(y.equity[-1])-Fraction(b["buy_hold"].financial.equity[-1]))/cash,
                      x.fees,y.fees,len(x.trades),len(y.trades),True,head,plan.digest,dataset_digest(p))
