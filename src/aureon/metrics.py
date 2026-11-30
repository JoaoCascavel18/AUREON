"""Descriptive risk metrics and paired circular-block bootstrap for synthetic runs."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from fractions import Fraction
from math import isfinite, sqrt, hypot
from random import Random
from platform import python_version
from statistics import fmean, stdev
from .backtest import BacktestResult

MAX_POINTS = 10_001
MAX_ABS_RETURN = 1e100
MAX_BOOTSTRAP_DRAWS = 2_000_000

def _finite(x):
    try:
        v=float(x)
    except OverflowError as e:
        raise ValueError("metric outside floating point range") from e
    if not isfinite(v) or (v==0 and x!=0):
        raise ValueError("metric outside floating point range")
    return v

def _equity(result):
    if type(result) is not BacktestResult:
        raise TypeError("BacktestResult required")
    if not isinstance(result.source,str) or not result.source.startswith("synthetic:") or not result.source[10:].strip():
        raise ValueError("synthetic source label required")
    eq=result.financial.equity
    ts=result.timestamps
    if type(eq) is not tuple or type(ts) is not tuple or not 1<=len(eq)<=MAX_POINTS or len(eq)!=len(ts):
        raise ValueError("invalid aligned equity and timestamp length")
    if type(result.interval) is not timedelta or result.interval<=timedelta(0):
        raise ValueError("invalid interval")
    if any(type(t) is not datetime or t.tzinfo is not timezone.utc or t.fold!=0 for t in ts):
        raise ValueError("canonical UTC timestamps required")
    if any(b-a!=result.interval for a,b in zip(ts,ts[1:])):
        raise ValueError("noncontiguous timestamps")
    if any(type(x) is not Decimal or not x.is_finite() or x<=0
           or len(x.as_tuple().digits)>100 or abs(x.as_tuple().exponent)>1000
           or abs(x.adjusted())>1000 for x in eq):
        raise ValueError("positive bounded finite Decimal equity required")
    return tuple(map(Fraction,eq))

def _returns(eq):
    # Ratios are formed exactly one at a time; no sums of unrelated denominators.
    values=tuple(_finite(b/a-1) for a,b in zip(eq,eq[1:]))
    if any(abs(v)>MAX_ABS_RETURN for v in values):
        raise ValueError("period return exceeds reference domain")
    return values

@dataclass(frozen=True)
class RiskMetrics:
    observations: int
    total_return: float
    max_drawdown: float
    mean_period_return: float | None
    sample_period_volatility: float | None
    sharpe_period: float | None
    sortino_period: float | None
    annualization_periods: int | None
    annualized_volatility: float | None
    annualized_sharpe: float | None
    annualized_sortino: float | None

def analyze(result: BacktestResult, *, periods_per_year: int | None=None) -> RiskMetrics:
    """Zero benchmark/target per period, sample volatility, downside RMS over all returns.

    Annualization is optional square-root scaling, not an empirical annual forecast.
    Undefined ratios are None, never zero or infinity.
    """
    if periods_per_year is not None and (type(periods_per_year) is not int or not 1<=periods_per_year<=10**7):
        raise ValueError("periods_per_year must be a positive bounded integer")
    return _analyze_equity(_equity(result),periods_per_year)

def _analyze_equity(eq,periods_per_year):
    rs=_returns(eq)
    peak=eq[0]
    dd=Fraction(0)
    for x in eq:
        peak=max(peak,x)
        dd=max(dd,1-x/peak)
    n=len(rs)
    mean=_finite(fmean(rs)) if n else None
    vol=sharpe=sortino=None
    if n>=2:
        vol=_finite(stdev(rs))
        if vol>0:
            sharpe=_finite(mean/vol)
    if n:
        # hypot is scaled internally, avoiding direct squaring underflow.
        denom=_finite(hypot(*(min(v,0.0) for v in rs))/sqrt(n))
        if denom>0:
            sortino=_finite(mean/denom)
    factor=sqrt(periods_per_year) if periods_per_year is not None else None
    def annual(x):
        return _finite(x*factor) if x is not None and factor is not None else None
    return RiskMetrics(n,_finite(eq[-1]/eq[0]-1),_finite(dd),mean,vol,sharpe,sortino,
                       periods_per_year,annual(vol),annual(sharpe),annual(sortino))

@dataclass(frozen=True)
class PairedInterval:
    observations: int
    mean_difference: float
    lower: float
    upper: float
    confidence: float
    block_length: int
    resamples: int
    seed: int
    python_version: str
    method: str = "paired_circular_block_percentile"

def paired_bootstrap(candidate: BacktestResult, benchmark: BacktestResult, *,
                     block_length: int, resamples: int=1000,
                     confidence: float=0.95, seed: int=20261128) -> PairedInterval:
    """Percentile interval for mean paired arithmetic return difference, not total return.

    Circular moving blocks preserve within-block dependence. Assumes approximately
    stationary paired differences; no guarantee of coverage, no multiplicity correction.
    Identical timestamps and starting equity required; fee policy is not authenticated.
    """
    if type(candidate) is not BacktestResult or type(benchmark) is not BacktestResult:
        raise TypeError("BacktestResult required")
    if type(candidate.timestamps) is not tuple or type(benchmark.timestamps) is not tuple:
        raise ValueError("invalid timestamps")
    n=len(candidate.timestamps)-1
    if n<20 or n>=MAX_POINTS or len(benchmark.timestamps)!=n+1:
        raise ValueError("invalid paired sample size")
    if type(block_length) is not int or not 2<=block_length<=n//2:
        raise ValueError("block length must be between 2 and half the sample")
    if type(resamples) is not int or not 200<=resamples<=10000 or n*resamples>MAX_BOOTSTRAP_DRAWS:
        raise ValueError("bootstrap work outside reference limits")
    if type(confidence) is not float or not 0.5<=confidence<1:
        raise ValueError("confidence must be a float in [0.5, 1)")
    if resamples*(1-confidence)/2 + 1e-12 < 10:
        raise ValueError("insufficient bootstrap tail resolution")
    if type(seed) is not int or not 0<=seed<2**64:
        raise ValueError("unsigned 64-bit seed required")
    a,b=_equity(candidate),_equity(benchmark)
    if (candidate.timestamps!=benchmark.timestamps or candidate.instrument!=benchmark.instrument
        or candidate.source!=benchmark.source or candidate.interval!=benchmark.interval or a[0]!=b[0]):
        raise ValueError("paired runs must share metadata, timestamps and starting equity")
    _returns(a)
    _returns(b)
    # Subtract exact ratios per observation before converting; no cross-period rational sum.
    d=tuple(_finite(a1/a0-b1/b0) for a0,a1,b0,b1 in zip(a,a[1:],b,b[1:]))
    return _bootstrap_differences(d,block_length,resamples,confidence,seed)

def _bootstrap_differences(d,block_length,resamples,confidence,seed):
    n=len(d)
    rng=Random(seed)
    means=[]
    for _ in range(resamples):
        sample=[]
        while len(sample)<n:
            start=rng.randrange(n)
            sample.extend(d[(start+j)%n] for j in range(min(block_length,n-len(sample))))
        means.append(_finite(fmean(sample)))
    means.sort()
    def quantile(p):
        pos=p*(len(means)-1)
        lo=int(pos)
        hi=min(lo+1,len(means)-1)
        return _finite(means[lo]+(pos-lo)*(means[hi]-means[lo]))
    alpha=(1-confidence)/2
    return PairedInterval(n,_finite(fmean(d)),quantile(alpha),quantile(1-alpha),
                          confidence,block_length,resamples,seed,python_version())

def _liquidity_equity(result):
    from .liquidity import ExecutionResult, ExecutionPolicy
    if type(result) is not ExecutionResult:
        raise TypeError("ExecutionResult required")
    if type(result.policy) is not ExecutionPolicy:
        raise ValueError("invalid execution policy")
    ExecutionPolicy(**vars(result.policy))
    import re
    if type(result.data_digest) is not str or not re.fullmatch(r"[0-9a-f]{64}",result.data_digest):
        raise ValueError("invalid data digest")
    eq,ts=result.equity,result.timestamps
    if type(eq) is not tuple or type(ts) is not tuple or not 1<=len(eq)<=MAX_POINTS or len(eq)!=len(ts):
        raise ValueError("invalid equity/timestamp lengths")
    if any(type(t) is not datetime or t.tzinfo is not timezone.utc or t.fold!=0 for t in ts):
        raise ValueError("canonical UTC timestamps required")
    if len(ts)>1:
        dt=ts[1]-ts[0]
        if dt<=timedelta(0) or any(b-a!=dt for a,b in zip(ts,ts[1:])):
            raise ValueError("noncontiguous timestamps")
    if any(type(x) is not Fraction or x<=0 or max(x.numerator.bit_length(),x.denominator.bit_length())>8192 for x in eq):
        raise ValueError("positive bounded rational equity required")
    return eq

def analyze_liquidity(result, *, periods_per_year=None):
    """A08 metrics; preserve rational marks until the shared metric boundary."""
    if periods_per_year is not None and (type(periods_per_year) is not int or not 1<=periods_per_year<=10**7):
        raise ValueError("periods_per_year must be a positive bounded integer")
    return _analyze_equity(_liquidity_equity(result),periods_per_year)

def paired_bootstrap_liquidity(candidate,benchmark,*,block_length,resamples=1000,
                               confidence=0.95,seed=20261128):
    """Paired A08 interval, requiring matching declared data and cost assumptions."""
    from .liquidity import ExecutionResult
    if type(candidate) is not ExecutionResult or type(benchmark) is not ExecutionResult:
        raise TypeError("ExecutionResult required")
    if type(candidate.timestamps) is not tuple or type(benchmark.timestamps) is not tuple:
        raise ValueError("invalid timestamps")
    n=len(candidate.timestamps)-1
    if n<20 or n>=MAX_POINTS or len(benchmark.timestamps)!=n+1:
        raise ValueError("invalid paired sample size")
    if type(block_length) is not int or not 2<=block_length<=n//2:
        raise ValueError("invalid block length")
    if type(resamples) is not int or not 200<=resamples<=10000 or n*resamples>MAX_BOOTSTRAP_DRAWS:
        raise ValueError("bootstrap work outside reference limits")
    if type(confidence) is not float or not 0.5<=confidence<1 or resamples*(1-confidence)/2+1e-12<10:
        raise ValueError("invalid confidence or tail resolution")
    if type(seed) is not int or not 0<=seed<2**64:
        raise ValueError("unsigned 64-bit seed required")
    a,b=_liquidity_equity(candidate),_liquidity_equity(benchmark)
    if (candidate.data_digest!=benchmark.data_digest or candidate.policy!=benchmark.policy
        or candidate.timestamps!=benchmark.timestamps or a[0]!=b[0]):
        raise ValueError("paired liquidity runs must share data, policy, timestamps and capital")
    _returns(a)
    _returns(b)
    d=tuple(_finite(a1/a0-b1/b0) for a0,a1,b0,b1 in zip(a,a[1:],b,b[1:]))
    return _bootstrap_differences(d,block_length,resamples,confidence,seed)
