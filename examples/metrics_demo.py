"""Synthetic A07 demonstration; not empirical evidence."""
from datetime import datetime, timedelta, timezone
from aureon.data import Candle, validate_candles
from aureon.backtest import Strategy, compare
from aureon.metrics import analyze, paired_bootstrap

def main():
    prices = [100,102,105,107,104,101,98,96,99,103,106,108,105,101,99,100,
              102,98,95,97,103,105,109,107,103,100,97,99,102,104,106,103]
    start=datetime(2026,1,1,tzinfo=timezone.utc)
    dt=timedelta(minutes=15)
    data=validate_candles([Candle(start+i*dt,start+(i+1)*dt,p,p,p,p,0)
                           for i,p in enumerate(prices)],instrument="SYNTH",
                          source="synthetic:a07-demo",interval=dt)
    runs=compare(data,Strategy("sma",3))
    print("SYNTHETIC METRICS — unannualized, zero target")
    for name,r in runs.items():
        m=analyze(r)
        fmt=lambda x: "undefined" if x is None else f"{x:.6f}"
        print(name, "return=",fmt(m.total_return),"drawdown=",fmt(m.max_drawdown),
              "volatility=",fmt(m.sample_period_volatility),"sharpe=",fmt(m.sharpe_period),
              "sortino=",fmt(m.sortino_period))
    p=paired_bootstrap(runs["candidate"],runs["buy_hold"],block_length=4,resamples=1000)
    print("paired mean=",f"{p.mean_difference:.6f}","interval=",f"[{p.lower:.6f}, {p.upper:.6f}]",
          "n=",p.observations,"block=",p.block_length,"resamples=",p.resamples)

if __name__=="__main__":
    main()
