"""Causal long/cash strategy signals for the synthetic reference engines."""
from collections import deque
from fractions import Fraction as F

NAMES=("ema","rsi","donchian","momentum","mean_reversion","vol_trend")
SEMANTICS_VERSION="aureon-extended-targets-v1"
MAX_NEW_WINDOW=512
MAX_NEW_BARS=2048

def targets(name,window,bars):
    """Fixed semantics; inputs are validated candles and a validated strategy."""
    if name not in NAMES or type(window) is not int or not 2<=window<=MAX_NEW_WINDOW:
        raise ValueError("invalid strategy or window")
    if len(bars)>MAX_NEW_BARS:
        raise ValueError("new-strategy reference horizon exceeds 2048 bars")
    if name=="vol_trend":
        from .regimes import _regimes
        return tuple(x=="uptrend" for x in _regimes(bars,window))
    out=[]; prices=deque(); total=F(0); ema=None
    gains=deque(); up=down=F(0); prev=None; held=False
    highs=deque(); lows=deque()
    for i,c in enumerate(bars):
        p=F(c.close)
        if name=="ema":
            if i<window:
                total+=p
                if i+1==window:ema=total/window
            else:
                ema=(2*p+(window-1)*ema)/(window+1)
            target=ema is not None and p>ema
        elif name=="rsi":
            # Simple rolling RSI, not Wilder smoothing; long below 30, cash at or above 30.
            if prev is not None:
                g=max(p-prev,F(0));l=max(prev-p,F(0))
                gains.append((g,l));up+=g;down+=l
                if len(gains)>window:
                    g,l=gains.popleft();up-=g;down-=l
            prev=p
            target=len(gains)==window and up+down>0 and 100*up<30*(up+down)
        elif name=="momentum":
            target=len(prices)==window and p>prices[0]
            prices.append(p)
            if len(prices)>window:prices.popleft()
        elif name=="donchian":
            # Strict breakout of the previous window's high/low; preserve position inside.
            if len(highs)==window:
                if p>max(highs):held=True
                elif p<min(lows):held=False
            target=held
            highs.append(F(c.high));lows.append(F(c.low))
            if len(highs)>window:highs.popleft();lows.popleft()
        else:
            prices.append(p);total+=p
            if len(prices)>window:total-=prices.popleft()
            target=len(prices)==window and p*window<total
        out.append(target)
    return tuple(out)
