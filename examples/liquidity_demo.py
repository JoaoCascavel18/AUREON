"""Synthetic A08 scenario comparison, not market calibration."""
from datetime import datetime,timedelta,timezone
from collections import Counter
from aureon.data import Candle,validate_candles
from aureon.backtest import Strategy
from aureon.liquidity import ExecutionPolicy,sensitivity

def main():
    prices=[100,102,105,107,104,101,98,96,99,103,106,108,105,101,99,100]
    volumes=[20,20,20,20,20,4,0,20,20,20,20,20,20,20,20,20]
    t=datetime(2026,1,1,tzinfo=timezone.utc);dt=timedelta(minutes=15)
    data=validate_candles([Candle(t+i*dt,t+(i+1)*dt,p,p,p,p,v)
                          for i,(p,v) in enumerate(zip(prices,volumes))],
                          instrument="SYNTH",source="synthetic:a08-demo",interval=dt)
    cases=[("frictionless",ExecutionPolicy(0,0,0,1,"0.01","0.01",0)),
           ("moderate",ExecutionPolicy("0.001",10,5,"0.2","0.01","0.01",5)),
           ("stress",ExecutionPolicy("0.003",50,25,"0.05","0.01","0.01",5))]
    print("SYNTHETIC SCENARIOS — not calibrated to a market")
    for (name,_),r in zip(cases,sensitivity(data,Strategy("sma",3),[p for _,p in cases])):
        c=Counter(a.status for a in r.attempts)
        print(f"{name}: equity={float(r.equity[-1]):.2f}; fees={float(r.fees):.2f}; "
              f"adverse_price_cost={float(r.price_impact_cost):.2f}; "
              f"FULL={c['FULL']}; PARTIAL={c['PARTIAL']}; NO_FILL={c['NO_FILL']}")

if __name__=="__main__":
    main()
