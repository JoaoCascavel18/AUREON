"""Synthetic next-close execution with explicit costs and bounded participation."""
from dataclasses import dataclass
from datetime import datetime
from fractions import Fraction as F
from .backtest import Strategy, _targets
from .data import CandleSeries
from .evaluation import _validated, dataset_digest
from .engine import _decimal

MAX_BARS = 2048

def _f(x):
    return F(_decimal(x))

@dataclass(frozen=True)
class ExecutionPolicy:
    fee_rate: object = "0.001"
    spread_bps: object = "10"
    slippage_bps: object = "5"
    participation: object = "0.01"
    price_tick: object = "0.01"
    lot: object = "0.001"
    min_notional: object = "10"

    def __post_init__(self):
        for name in ("fee_rate","spread_bps","slippage_bps","participation",
                     "price_tick","lot","min_notional"):
            object.__setattr__(self,name,_decimal(getattr(self,name)))
        if not 0 <= self.fee_rate < 1:
            raise ValueError("fee rate outside [0,1)")
        if not 0 <= self.participation <= 1:
            raise ValueError("participation outside [0,1]")
        if min(self.spread_bps,self.slippage_bps,self.min_notional)<0:
            raise ValueError("negative execution parameter")
        if F(self.spread_bps)/2+F(self.slippage_bps)>=10000:
            raise ValueError("adverse price adjustment must be below 100%")
        if min(self.price_tick,self.lot)<=0:
            raise ValueError("positive tick and lot required")

@dataclass(frozen=True)
class Attempt:
    signal_at: datetime
    fill_at: datetime
    side: str
    status: str
    reason: str
    reference_price: F
    execution_price: F
    requested_quantity: F
    filled_quantity: F
    volume_capacity: F
    fee: F
    price_impact_cost: F

@dataclass(frozen=True)
class ExecutionResult:
    strategy: Strategy
    policy: ExecutionPolicy
    data_digest: str
    timestamps: tuple[datetime,...]
    targets: tuple[bool,...]
    equity: tuple[F,...]
    cash: F
    quantity: F
    fees: F
    price_impact_cost: F
    attempts: tuple[Attempt,...]

def _floor_multiple(value, step):
    return (value//step)*step

def _ceil_multiple(value,step):
    return -((-value)//step)*step

@dataclass(frozen=True)
class _LedgerStep:
    target: bool
    equity: F
    cash: F
    quantity: F
    fees: F
    price_impact_cost: F
    attempt: Attempt | None

def _ledger_steps(bars, strategy, policy, initial_cash):
    """Single exact pass over already validated bars and execution parameters."""
    cash=_f(initial_cash)
    if cash<=0:
        raise ValueError("positive capital required")
    fee,spread,slip,part,tick,lot,min_n=map(F,(
        policy.fee_rate,policy.spread_bps,policy.slippage_bps,policy.participation,
        policy.price_tick,policy.lot,policy.min_notional))
    adverse=(spread/2+slip)/10000
    qty=fees=impact=F(0)
    targets=_targets(strategy,bars)
    for i,c in enumerate(bars):
        attempt=None
        ref=F(c.close)
        if i:
            desired=targets[i-1]
            side="BUY" if desired else "SELL"
            # No sell when flat, and no buy when literally no cash remains.
            if (desired and cash>0) or (not desired and qty>0):
                px=(_ceil_multiple(ref*(1+adverse),tick) if desired
                    else _floor_multiple(ref*(1-adverse),tick))
                cap=_floor_multiple(F(c.volume)*part,lot)
                requested=(_floor_multiple(cash/(px*(1+fee)),lot) if desired
                           else qty)
                filled=F(0)
                reason="FILLED"
                if px<=0:
                    reason="PRICE_BELOW_TICK"
                elif requested==0:
                    reason="BELOW_LOT"
                elif cap==0:
                    reason="VOLUME_LIMIT"
                else:
                    filled=min(requested,cap)
                    if filled*px<min_n:
                        filled=F(0)
                        reason="BELOW_MIN_NOTIONAL"
                commission=filled*px*fee
                cost=filled*(abs(px-ref))
                if filled:
                    if desired:
                        cash-=filled*px+commission
                        qty+=filled
                    else:
                        cash+=filled*px-commission
                        qty-=filled
                    fees+=commission
                    impact+=cost
                    if cash<0 or qty<0:
                        raise ArithmeticError("invalid exact ledger")
                    status="FULL" if filled==requested else "PARTIAL"
                    reason="FILLED" if status=="FULL" else "VOLUME_LIMIT"
                else:
                    status="NO_FILL"
                attempt=Attempt(bars[i-1].closed_at,c.closed_at,side,status,reason,
                                ref,px,requested,filled,cap,commission,cost)
        yield _LedgerStep(targets[i],cash+qty*ref,cash,qty,fees,impact,attempt)

def execute(series, strategy: Strategy, policy: ExecutionPolicy, *,
            initial_cash="1000") -> ExecutionResult:
    """At each next close, resize the prior long/cash target; no resting orders.

    Volume is synthetic base-asset volume of the entire execution bar.
    Participation is a modeled upper bound, not a guarantee of liquidity.
    Prices may exceed observed OHLC because spread/slippage are modeled.
    All financial accounting is exact rational arithmetic.
    """
    if type(strategy) is not Strategy or type(policy) is not ExecutionPolicy:
        raise TypeError("built-in strategy and execution policy required")
    if type(series) is not CandleSeries or type(series.candles) is not tuple:
        raise TypeError("CandleSeries with tuple of bars required")
    if len(series.candles)>MAX_BARS:
        raise ValueError("reference execution horizon too large")
    data=_validated(series)
    Strategy(strategy.name,strategy.window)
    policy=ExecutionPolicy(**vars(policy))
    bars=data.candles
    equity=[]
    targets=[]
    attempts=[]
    for step in _ledger_steps(bars,strategy,policy,initial_cash):
        equity.append(step.equity)
        targets.append(step.target)
        if step.attempt is not None:
            attempts.append(step.attempt)
    cash,qty,fees,impact=step.cash,step.quantity,step.fees,step.price_impact_cost
    return ExecutionResult(strategy,policy,dataset_digest(data),
                           tuple(c.closed_at for c in bars),tuple(targets),
                           tuple(equity),cash,qty,fees,impact,tuple(attempts))

def sensitivity(series,strategy,policies,*,initial_cash="1000"):
    """Run fixed policy scenarios independently; no parameter selection."""
    if type(policies) not in (tuple,list) or not 1<=len(policies)<=16:
        raise ValueError("one to sixteen policies required")
    return tuple(execute(series,strategy,p,initial_cash=initial_cash) for p in policies)
