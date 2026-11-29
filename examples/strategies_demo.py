"""Compare fixed strategies on one invented price series, not an empirical ranking."""
from datetime import datetime,timedelta,timezone
from random import Random
from aureon.data import Candle,validate_candles
from aureon.backtest import Strategy
from aureon.liquidity import execute,ExecutionPolicy
from aureon.strategies import NAMES

def main():
    rng=Random(15027);n=2048
    prices=[rng.randrange(80,121) for _ in range(n)]
    volumes=[rng.randrange(0,51) for _ in range(n)]
    t=datetime(2026,1,1,tzinfo=timezone.utc);dt=timedelta(minutes=15)
    data=validate_candles([Candle(t+i*dt,t+(i+1)*dt,p,p,p,p,v)
                         for i,(p,v) in enumerate(zip(prices,volumes,strict=True))],
                         instrument="SYNTH",source="synthetic:a15-demo",interval=dt)
    policy=ExecutionPolicy("0.001",10,5,"0.2","0.01","0.01",5)
    print("SYNTHETIC ONLY; fixed window 20; no strategy selection or performance claim")
    for name in ("cash","buy_hold","sma",*NAMES):
        r=execute(data,Strategy(name,0 if name in ("cash","buy_hold") else 20),policy)
        print(name,"marked equity",round(float(r.equity[-1]),4),"attempts",len(r.attempts))

if __name__=="__main__":main()
