"""Fixed separately funded sleeves in one declared quote unit; no shared cash."""
from dataclasses import dataclass
from fractions import Fraction as F
from datetime import datetime
from .data import CandleSeries
from .backtest import Strategy
from .strategies import SEMANTICS_VERSION
from .integrated import ENGINE_ID
from .integrated import _series,_policy,_cash,_ratio,_policy_payload
from .evaluation import _hash,_decimal_text
from .liquidity import execute,ExecutionResult
from .provenance import _label

@dataclass(frozen=True)
class Sleeve:
    series: CandleSeries
    strategy: Strategy
    capital: object

@dataclass(frozen=True)
class Portfolio:
    quote_unit: str
    timestamps: tuple[datetime,...]
    instruments: tuple[str,...]
    runs: tuple[ExecutionResult,...]
    equity: tuple[F,...]
    cash: F
    fees: F
    impact: F
    digest: str

def simulate_portfolio(sleeves,policy,*,quote_unit):
    """No cross-asset orders, shared liquidity, rebalancing or currency conversion."""
    _label(quote_unit,"declared common quote unit")
    if type(sleeves) is not tuple or not 1<=len(sleeves)<=8:raise ValueError("one to eight sleeves required")
    p=_policy(policy);items=[]
    for sleeve in sleeves:
        if type(sleeve) is not Sleeve or type(sleeve.strategy) is not Strategy:raise TypeError("Sleeve and Strategy required")
        s=_series(sleeve.series);st=Strategy(sleeve.strategy.name,sleeve.strategy.window)
        items.append((s,st,_cash(sleeve.capital)))
    items.sort(key=lambda x:x[0].instrument)
    names=tuple(s.instrument for s,_,_ in items)
    if len(set(names))!=len(names):raise ValueError("duplicate instrument")
    grid=tuple((c.opened_at,c.closed_at) for c in items[0][0].candles)
    times=tuple(b for _,b in grid)
    if any(tuple((c.opened_at,c.closed_at) for c in s.candles)!=grid or s.interval!=items[0][0].interval for s,_,_ in items):
        raise ValueError("unaligned sleeves")
    runs=tuple(execute(s,st,p,initial_cash=cash) for s,st,cash in items)
    eq=tuple(sum(x,F(0)) for x in zip(*(r.equity for r in runs),strict=True))
    digest=_hash({"schema":"aureon-sleeves-v1","engine":ENGINE_ID,"semantics":SEMANTICS_VERSION,"quote":quote_unit,"policy":_policy_payload(p),
        "inputs":[[s.instrument,r.data_digest,st.name,st.window,_decimal_text(c)] for (s,st,c),r in zip(items,runs,strict=True)],
        "equity":[_ratio(x) for x in eq]})
    return Portfolio(quote_unit,times,names,runs,eq,sum((r.cash for r in runs),F(0)),
                     sum((r.fees for r in runs),F(0)),sum((r.price_impact_cost for r in runs),F(0)),digest)
