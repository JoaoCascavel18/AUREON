"""Causal descriptive regime labels; fixed per-bar threshold, not fitted."""
from collections import deque
from fractions import Fraction as F

def _regimes(bars,window):
    if type(window) is not int or not 2<=window<=512:raise ValueError("window outside [2,512]")
    if len(bars)>2048:raise ValueError("too many bars")
    prices=deque();changes=deque();prev=None;result=[];squared=F(0)
    for c in bars:
        p=F(c.close)
        if prev is not None:
            change=(p/prev-1)**2
            changes.append(change);squared+=change
            if len(changes)>window:squared-=changes.popleft()
        if len(changes)<window:
            label="warmup"
        elif squared>window*F(1,2500):
            label="high_volatility"
        else:
            label="uptrend" if p>prices[0] else "downtrend" if p<prices[0] else "flat"
        result.append(label);prices.append(p)
        if len(prices)>window:prices.popleft()
        prev=p
    return tuple(result)

def classify_regimes(series,window):
    from .integrated import _series
    return _regimes(_series(series).candles,window)
