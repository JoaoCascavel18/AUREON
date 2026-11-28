"""Synthetic expanding walk-forward example, not empirical evidence."""
from datetime import datetime, timedelta, timezone
from aureon.data import Candle, validate_candles
from aureon.evaluation import walk_forward

def main():
    prices = [100,102,105,107,104,101,98,96,99,103,106,108,105,101,99,100,
              102,98,95,97,103,105,109,107,103,100,97,99,102,104,106,103]
    start = datetime(2026,1,1,tzinfo=timezone.utc)
    dt = timedelta(minutes=15)
    data = validate_candles([Candle(start+i*dt,start+(i+1)*dt,p,p,p,p,0)
                             for i,p in enumerate(prices)], instrument="SYNTH",
                            source="synthetic:a05-demo",interval=dt)
    result = walk_forward(data,[2,3,4],training_count=12,evaluation_count=6)
    print("SYNTHETIC WALK-FORWARD — independent cash resets, no compounding")
    for i,f in enumerate(result.folds,1):
        print(f"fold={i} training={f.selection.training_count} window={f.selection.strategy.window} "
              f"candidate={f.candidate.financial.equity[-1]:.2f} cash={f.cash.financial.equity[-1]:.2f} "
              f"buy_hold={f.buy_hold.financial.equity[-1]:.2f}")
    print("unused_tail=",result.unused_tail_count)

if __name__ == "__main__":
    main()
