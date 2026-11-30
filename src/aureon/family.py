"""Frozen multi-family selection under exact liquidity and drawdown assumptions."""
from dataclasses import dataclass
from fractions import Fraction as F
from decimal import Decimal
from datetime import datetime
from .backtest import Strategy
from .strategies import NAMES,SEMANTICS_VERSION
from .integrated import _series,_policy,_cash,_policy_payload,_ratio,compare_liquidity,ENGINE_ID
from .evaluation import _hash,_decimal_text,dataset_digest,_slice
from .liquidity import execute,ExecutionPolicy,ExecutionResult
from .prospective import _is_digest,_utc_datetime

def drawdown(equity):
    if type(equity) is not tuple or not equity or any(type(x) is not F or x<=0 for x in equity):
        raise ValueError("positive rational equity tuple required")
    peak=equity[0]; dd=F(0)
    for x in equity:
        peak=max(peak,x);dd=max(dd,1-x/peak)
    return dd

def _candidates(candidates):
    if type(candidates) is not tuple or not 1<=len(candidates)<=16:
        raise ValueError("one to sixteen candidates required")
    result=[]
    for st in candidates:
        if type(st) is not Strategy:
            raise TypeError("Strategy required")
        st=Strategy(st.name,st.window)
        if st.name not in ("cash","buy_hold","sma",*NAMES) or st.window>128:
            raise ValueError("unsupported candidate")
        result.append(st)
    if len(set(result))!=len(result):raise ValueError("duplicate candidates")
    return tuple(sorted(result,key=lambda x:(x.name,x.window)))

def _minimum(st):
    return st.window+(2 if st.name in ("rsi","donchian","momentum","vol_trend") else 1)

@dataclass(frozen=True)
class FamilyScore:
    strategy: Strategy
    final_equity: F
    max_drawdown: F
    objective: F

@dataclass(frozen=True)
class FamilySelection:
    policy: ExecutionPolicy
    capital: Decimal
    scores: tuple[FamilyScore,...]
    winner: Strategy
    training_digest: str
    training_end: datetime
    digest: str

def select_family(training,candidates,policy,*,initial_cash="1000"):
    s=_series(training);cs=_candidates(candidates);p=_policy(policy);cash=_cash(initial_cash)
    if len(s.candles)<max(2,max(map(_minimum,cs))):raise ValueError("training too short")
    scores=[]
    for st in cs:
        r=execute(s,st,p,initial_cash=cash);dd=drawdown(r.equity)
        scores.append(FamilyScore(st,r.equity[-1],dd,r.equity[-1]/F(cash)-1-dd))
    winner=max(scores,key=lambda x:x.objective).strategy
    d=dataset_digest(s);end=s.candles[-1].closed_at
    h=_hash({"schema":"aureon-family-v1","engine":ENGINE_ID,"semantics":SEMANTICS_VERSION,
             "policy":_policy_payload(p),"cash":_decimal_text(cash),"training":d,"end":end.isoformat(),
             "scores":[[x.strategy.name,x.strategy.window,_ratio(x.final_equity),_ratio(x.max_drawdown),_ratio(x.objective)] for x in scores],
             "winner":[winner.name,winner.window],"criterion":"return-minus-drawdown;lexical-tie;cash-reset"})
    return FamilySelection(p,cash,tuple(scores),winner,d,end,h)

@dataclass(frozen=True)
class FamilyFold:
    selection: FamilySelection
    holdout_digest: str
    candidate: ExecutionResult
    cash: ExecutionResult
    buy_hold: ExecutionResult

def evaluate_family(selection,training,holdout,*,expected_digest):
    if type(selection) is not FamilySelection or type(selection.scores) is not tuple or not 1<=len(selection.scores)<=16:
        raise ValueError("invalid selection")
    if not _is_digest(expected_digest) or not _is_digest(selection.digest) or selection.digest!=expected_digest:
        raise ValueError("anchor mismatch")
    for score in selection.scores:
        if (type(score) is not FamilyScore or type(score.strategy) is not Strategy
            or any(type(x) is not F or max(x.numerator.bit_length(),x.denominator.bit_length())>8192 for x in (score.final_equity,score.max_drawdown,score.objective))):
            raise ValueError("noncanonical score")
    if type(selection.capital) is not Decimal or type(selection.winner) is not Strategy:
        raise ValueError("noncanonical selection")
    _candidates((selection.winner,))
    if not _utc_datetime(selection.training_end) or not _is_digest(selection.training_digest):
        raise ValueError("noncanonical training metadata")
    if type(selection.policy) is not ExecutionPolicy or any(type(v) is not Decimal for v in vars(selection.policy).values()):
        raise ValueError("noncanonical policy")
    t=_series(training);h=_series(holdout)
    frozen=select_family(t,tuple(x.strategy for x in selection.scores),selection.policy,initial_cash=selection.capital)
    if frozen!=selection or frozen.digest!=expected_digest:raise ValueError("selection replay mismatch")
    if (t.instrument,t.source,t.interval)!=(h.instrument,h.source,h.interval) or h.candles[0].opened_at!=frozen.training_end:
        raise ValueError("holdout chronology or metadata mismatch")
    if len(h.candles)<max(2,max(_minimum(x.strategy) for x in frozen.scores)):raise ValueError("holdout too short")
    r=compare_liquidity(h,frozen.winner,frozen.policy,initial_cash=frozen.capital)
    return FamilyFold(frozen,dataset_digest(h),r["candidate"],r["cash"],r["buy_hold"])

def walk_forward_family(series,candidates,policy,*,training_count,evaluation_count,initial_cash="1000"):
    s=_series(series);cs=_candidates(candidates)
    if type(training_count) is not int or type(evaluation_count) is not int or min(training_count,evaluation_count)<max(2,max(map(_minimum,cs))):
        raise ValueError("invalid fold sizes")
    n=(len(s.candles)-training_count)//evaluation_count
    if not 1<=n<=8:raise ValueError("one to eight complete folds required")
    if sum(2*len(cs)*(training_count+i*evaluation_count)**2+3*evaluation_count**2 for i in range(n))>32_000_000:
        raise ValueError("family fold work exceeds reference limit")
    folds=[]
    end=training_count
    for _ in range(n):
        t=_slice(s,0,end);h=_slice(s,end,end+evaluation_count)
        f=select_family(t,cs,policy,initial_cash=initial_cash)
        folds.append(evaluate_family(f,t,h,expected_digest=f.digest))
        end+=evaluation_count
    return tuple(folds),len(s.candles)-end
