"""Synthetic A11 liquidity-aware walk-forward example."""
from datetime import datetime,timedelta,timezone
from aureon.data import Candle,validate_candles
from aureon.integrated import walk_forward_liquidity
from aureon.liquidity import ExecutionPolicy

def main():
    prices=[100,102,105,107,104,101,98,96,99,103,106,108,105,101,99,100,
            102,98,95,97,103,105,109,107,103,100,97,99,102,104,106,103]
    volumes=[20,20,20,20,20,4,0,20,20,20,20,20,20,20,20,20]*2
    t=datetime(2026,1,1,tzinfo=timezone.utc)
    dt=timedelta(minutes=15)
    data=validate_candles([Candle(t+i*dt,t+(i+1)*dt,p,p,p,p,v)
                          for i,(p,v) in enumerate(zip(prices,volumes,strict=True))],
                          instrument="SYNTH",source="synthetic:a11-demo",interval=dt)
    policy=ExecutionPolicy("0.001",10,5,"0.2","0.01","0.01",5)
    result=walk_forward_liquidity(data,[2,3,4],policy,training_count=12,evaluation_count=6)
    print("SYNTHETIC ONLY — independent cash resets")
    for i,f in enumerate(result.folds,1):
        print(f"fold={i} window={f.selection.strategy.window} "
              f"candidate={float(f.candidate.equity[-1]):.2f} "
              f"cash={float(f.cash.equity[-1]):.2f} "
              f"buy_hold={float(f.buy_hold.equity[-1]):.2f}")
    print("unused_tail=",result.unused_tail_count)

if __name__=="__main__":
    main()
