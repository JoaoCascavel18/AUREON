"""Synthetic cost stress and paired block-resampling diagnostics."""
from dataclasses import dataclass
from .integrated import _series,_policy,_cash
from .backtest import Strategy
from .liquidity import execute
from .metrics import analyze_liquidity,paired_bootstrap_liquidity

@dataclass(frozen=True)
class StressCase:
    policy: object
    final_equity: object
    drawdown: float
    fees: object
    full: int
    partial: int
    no_fill: int
    paired: object

def stress_strategy(series,strategy,policies,*,initial_cash="1000",block_length=3,resamples=400,seed=20261129):
    if type(strategy) is not Strategy:raise TypeError("built-in Strategy required")
    strategy=Strategy(strategy.name,strategy.window)
    s=_series(series);cash=_cash(initial_cash)
    if type(policies) is not tuple or not 1<=len(policies)<=8:raise ValueError("one to eight policies required")
    cases=[]
    for policy in policies:
        p=_policy(policy)
        a=execute(s,strategy,p,initial_cash=cash)
        b=execute(s,Strategy("buy_hold"),p,initial_cash=cash)
        m=analyze_liquidity(a)
        interval=paired_bootstrap_liquidity(a,b,block_length=block_length,resamples=resamples,seed=seed)
        counts=[sum(x.status==status for x in a.attempts) for status in ("FULL","PARTIAL","NO_FILL")]
        cases.append(StressCase(p,a.equity[-1],m.max_drawdown,a.fees,*counts,interval))
    return tuple(cases)
