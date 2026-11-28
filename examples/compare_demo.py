"""Synthetic comparison; no empirical or investment interpretation."""
from datetime import datetime, timedelta, timezone
from aureon.data import Candle, validate_candles
from aureon.backtest import Strategy, compare

def main():
    prices = [100, 103, 105, 110, 108, 99, 95, 98, 102, 106, 101, 100]
    start = datetime(2026,1,1,tzinfo=timezone.utc)
    dt = timedelta(minutes=15)
    data = validate_candles(
        [Candle(start+i*dt, start+(i+1)*dt, p,p,p,p,0)
         for i,p in enumerate(prices)],
        instrument="SYNTH", source="synthetic:fixture", interval=dt)
    print("SYNTHETIC COMPARISON — no empirical evidence")
    for name,result in compare(data,Strategy("sma",3)).items():
        f=result.financial
        print(f"{name}: equity={f.equity[-1]:.2f}; fees={f.fees:.2f}; fills={len(f.trades)}")

if __name__ == "__main__":
    main()
