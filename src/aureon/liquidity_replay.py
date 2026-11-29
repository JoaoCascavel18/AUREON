"""Bounded synthetic A08 receipt replay. No trusted clock or persistent journal."""
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from fractions import Fraction
from .strategies import NAMES, SEMANTICS_VERSION
from .backtest import Strategy
from .engine import _decimal
from .data import Candle, CandleSeries, validate_candles
from .evaluation import _hash, _decimal_text, _interval_us, dataset_digest
from .integrated import ENGINE_ID, _series, _policy, _cash, _policy_payload, _ratio, compare_liquidity
from .liquidity import Attempt, ExecutionPolicy, ExecutionResult, _ledger_steps
from .prospective import _is_digest, _utc_datetime

MAX_REPLAY_BARS=256

@dataclass(frozen=True)
class LiquidityPlan:
    engine: str
    strategy: Strategy
    policy: ExecutionPolicy
    initial_cash: Decimal
    instrument: str
    source: str
    interval: timedelta
    start: datetime
    horizon: int
    historical_digest: str
    digest: str

def _plan_hash(p):
    payload={"schema":"aureon-a08-plan-v1","engine":p.engine,
                  "strategy":[p.strategy.name,p.strategy.window],
                  "policy":_policy_payload(p.policy),"capital":_decimal_text(p.initial_cash),
                  "instrument":p.instrument,"source":p.source,"interval":_interval_us(p.interval),
                  "start":p.start.isoformat(),"horizon":p.horizon,"history":p.historical_digest,
                  "semantics":"fresh_cash;next_close;modeled_arrival_at_close;no_warmup"}
    if p.strategy.name in NAMES:
        payload["strategy_semantics"]=SEMANTICS_VERSION
    return _hash(payload)

def freeze_liquidity_plan(history,strategy,policy,*,initial_cash="1000"):
    h=_series(history)
    if type(strategy) is not Strategy:
        raise TypeError("Strategy required")
    st=Strategy(strategy.name,strategy.window)
    if not max(2,st.window+(2 if st.name=="vol_trend" else 1))<=len(h.candles)<=MAX_REPLAY_BARS:
        raise ValueError("unsupported replay horizon")
    p=LiquidityPlan(ENGINE_ID,st,_policy(policy),_cash(initial_cash),h.instrument,h.source,
                    h.interval,h.candles[-1].closed_at,len(h.candles),dataset_digest(h),"")
    return replace(p,digest=_plan_hash(p))

def _check(p,anchor):
    if type(p) is not LiquidityPlan or type(p.engine) is not str or p.engine!=ENGINE_ID or not _is_digest(anchor):
        raise ValueError("invalid plan or anchor")
    if type(p.strategy) is not Strategy or type(p.horizon) is not int:
        raise ValueError("invalid strategy or horizon")
    Strategy(p.strategy.name,p.strategy.window)
    if not max(2,p.strategy.window+(2 if p.strategy.name=="vol_trend" else 1))<=p.horizon<=MAX_REPLAY_BARS:
        raise ValueError("invalid horizon")
    if type(p.initial_cash) is not Decimal or _cash(p.initial_cash)!=p.initial_cash:
        raise ValueError("invalid capital")
    if type(p.policy) is not ExecutionPolicy or any(type(v) is not Decimal for v in vars(p.policy).values()):
        raise ValueError("noncanonical policy")
    _policy(p.policy)
    if not _utc_datetime(p.start) or type(p.interval) is not timedelta or p.interval<=timedelta(0):
        raise ValueError("invalid chronology")
    if (p.start-datetime(1970,1,1,tzinfo=timezone.utc))%p.interval:
        raise ValueError("invalid grid")
    if type(p.instrument) is not str or not p.instrument.strip() or p.instrument!=p.instrument.strip():
        raise ValueError("invalid instrument")
    if type(p.source) is not str or not p.source.startswith("synthetic:") or not p.source[10:].strip() or p.source!=p.source.strip():
        raise ValueError("synthetic source required")
    if not _is_digest(p.historical_digest) or p.digest!=anchor or _plan_hash(p)!=anchor:
        raise ValueError("plan anchor mismatch")

@dataclass(frozen=True)
class LiquidityReceipt:
    index: int
    candle: Candle
    observed_at: datetime
    target: bool
    equity: Fraction
    cash: Fraction
    quantity: Fraction
    fees: Fraction
    price_impact_cost: Fraction
    attempts: tuple[Attempt,...]
    previous_digest: str
    digest: str

def _attempt_payload(a):
    return [a.signal_at.isoformat(),a.fill_at.isoformat(),a.side,a.status,a.reason,
            *(_ratio(getattr(a,k)) for k in ("reference_price","execution_price",
              "requested_quantity","filled_quantity","volume_capacity","fee","price_impact_cost"))]

def _receipt_hash(r):
    c=r.candle
    return _hash({"schema":"aureon-a08-receipt-v1","index":r.index,
        "candle":[c.opened_at.isoformat(),c.closed_at.isoformat(),
                   *map(_decimal_text,(c.open,c.high,c.low,c.close,c.volume))],
        "arrival":r.observed_at.isoformat(),"target":r.target,
        "ledger":[_ratio(getattr(r,k)) for k in ("equity","cash","quantity","fees","price_impact_cost")],
        "attempts":[_attempt_payload(a) for a in r.attempts],"previous":r.previous_digest})

def _replay(p,observations):
    bars=[]; receipts=[]; prev=p.digest
    for i,(c,t) in enumerate(observations):
        if i>=p.horizon:
            raise ValueError("horizon exceeded")
        c=validate_candles([c],instrument=p.instrument,source=p.source,interval=p.interval).candles[0]
        if c.opened_at!=p.start+i*p.interval:
            raise ValueError("missing, duplicate or out-of-order observation")
        if not _utc_datetime(t) or t!=c.closed_at:
            raise ValueError("canonical UTC modeled arrival exactly at close required")
        bars.append(c)
    for i,(c,step) in enumerate(zip(bars,_ledger_steps(tuple(bars),p.strategy,p.policy,p.initial_cash),strict=True)):
        receipt=LiquidityReceipt(i,c,c.closed_at,step.target,step.equity,step.cash,step.quantity,
                                 step.fees,step.price_impact_cost,() if step.attempt is None else (step.attempt,),prev,"")
        receipt=replace(receipt,digest=_receipt_hash(receipt))
        receipts.append(receipt);prev=receipt.digest
    return tuple(receipts)

def _canonical(r):
    if (type(r) is not LiquidityReceipt or type(r.index) is not int or type(r.target) is not bool
        or type(r.candle) is not Candle or not _utc_datetime(r.observed_at)
        or not _utc_datetime(r.candle.opened_at) or not _utc_datetime(r.candle.closed_at)
        or not _is_digest(r.previous_digest) or not _is_digest(r.digest) or type(r.attempts) is not tuple
        or len(r.attempts)>1):
        raise ValueError("noncanonical receipt")
    if any(type(x) is not Decimal or not x.is_finite() for x in
           (r.candle.open,r.candle.high,r.candle.low,r.candle.close,r.candle.volume)):
        raise ValueError("noncanonical candle")
    for value in (r.candle.open,r.candle.high,r.candle.low,r.candle.close,r.candle.volume):
        _decimal(value)
    if any(type(x) is not Fraction or x<0 or max(x.numerator.bit_length(),x.denominator.bit_length())>8192
           for x in (r.equity,r.cash,r.quantity,r.fees,r.price_impact_cost)):
        raise ValueError("noncanonical ledger")
    for a in r.attempts:
        if (type(a) is not Attempt or not _utc_datetime(a.signal_at) or not _utc_datetime(a.fill_at)
            or any(type(getattr(a,k)) is not str for k in ("side","status","reason"))
            or any(type(getattr(a,k)) is not Fraction or getattr(a,k)<0
                   or max(getattr(a,k).numerator.bit_length(),getattr(a,k).denominator.bit_length())>8192
                   for k in ("reference_price","execution_price","requested_quantity","filled_quantity",
                             "volume_capacity","fee","price_impact_cost"))):
            raise ValueError("noncanonical attempt")

def _reconcile_ledger(plan,receipts):
    """Independent arithmetic reconciliation of the recorded fills, not an execution oracle."""
    cash,quantity=Fraction(plan.initial_cash),Fraction(0)
    fees=impact=Fraction(0)
    for i,r in enumerate(receipts):
        ref=Fraction(r.candle.close)
        for a in r.attempts:
            if (i==0 or a.signal_at!=receipts[i-1].candle.closed_at
                or a.fill_at!=r.candle.closed_at or a.reference_price!=ref
                or a.side not in ("BUY","SELL")):
                raise ValueError("invalid attempt chronology or side")
            if a.side!=("BUY" if receipts[i-1].target else "SELL"):
                raise ValueError("attempt contradicts previous target")
            q=a.filled_quantity
            if (q>min(a.requested_quantity,a.volume_capacity)
                or a.fee!=q*a.execution_price*Fraction(plan.policy.fee_rate)
                or a.price_impact_cost!=q*abs(a.execution_price-ref)):
                raise ValueError("attempt accounting mismatch")
            if a.side=="BUY":
                cash-=q*a.execution_price+a.fee
                quantity+=q
            else:
                cash+=q*a.execution_price-a.fee
                quantity-=q
            fees+=a.fee
            impact+=a.price_impact_cost
        if min(cash,quantity)<0 or (r.cash,r.quantity,r.fees,r.price_impact_cost,r.equity)!=(cash,quantity,fees,impact,cash+quantity*ref):
            raise ValueError("receipt ledger reconciliation mismatch")

def verify_liquidity_receipts(plan,receipts,*,expected_plan_digest,expected_head):
    """Require caller-held plan and head from outside the records being verified.

    Reusing anchors from the received records does not establish integrity against rollback.
    """
    _check(plan,expected_plan_digest)
    if not _is_digest(expected_head) or type(receipts) is not tuple or len(receipts)>plan.horizon:
        raise ValueError("invalid receipt collection or head")
    for r in receipts:
        _canonical(r)
    head=receipts[-1].digest if receipts else plan.digest
    if head!=expected_head:
        raise ValueError("receipt head mismatch")
    _reconcile_ledger(plan,receipts)
    expected=_replay(plan,((r.candle,r.observed_at) for r in receipts))
    if expected!=receipts or any(_receipt_hash(r)!=r.digest for r in receipts):
        raise ValueError("receipt replay mismatch")
    return head

def append_liquidity_observation(plan,receipts,candle,observed_at,*,expected_plan_digest,expected_head):
    verify_liquidity_receipts(plan,receipts,expected_plan_digest=expected_plan_digest,expected_head=expected_head)
    result=_replay(plan,[(r.candle,r.observed_at) for r in receipts]+[(candle,observed_at)])
    for r in result:
        _canonical(r)
    return result

@dataclass(frozen=True)
class LiquidityAudit:
    historical_return: Fraction
    prospective_return: Fraction
    return_gap: Fraction
    historical_excess_buy_hold: Fraction
    prospective_excess_buy_hold: Fraction
    historical: ExecutionResult
    prospective: ExecutionResult
    plan_digest: str
    head: str

def audit_liquidity(plan,history,receipts,*,expected_plan_digest,expected_head):
    head=verify_liquidity_receipts(plan,receipts,expected_plan_digest=expected_plan_digest,expected_head=expected_head)
    if len(receipts)!=plan.horizon:
        raise ValueError("incomplete horizon")
    if freeze_liquidity_plan(history,plan.strategy,plan.policy,initial_cash=plan.initial_cash)!=plan:
        raise ValueError("historical replay mismatch")
    h=compare_liquidity(history,plan.strategy,plan.policy,initial_cash=plan.initial_cash)
    future=CandleSeries(plan.instrument,plan.source,plan.interval,tuple(r.candle for r in receipts))
    p=compare_liquidity(future,plan.strategy,plan.policy,initial_cash=plan.initial_cash)
    a,b=h["candidate"],p["candidate"]
    last=receipts[-1]
    if (tuple(r.equity for r in receipts)!=b.equity or tuple(r.target for r in receipts)!=b.targets
        or tuple(x for r in receipts for x in r.attempts)!=b.attempts
        or (last.cash,last.quantity,last.fees,last.price_impact_cost)!=(b.cash,b.quantity,b.fees,b.price_impact_cost)):
        raise ValueError("batch/prefix mismatch")
    cash=Fraction(plan.initial_cash)
    ar=a.equity[-1]/cash-1;br=b.equity[-1]/cash-1
    return LiquidityAudit(ar,br,br-ar,(a.equity[-1]-h["buy_hold"].equity[-1])/cash,
                          (b.equity[-1]-p["buy_hold"].equity[-1])/cash,a,b,plan.digest,head)
