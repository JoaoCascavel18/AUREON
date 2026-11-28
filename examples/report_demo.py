"""Generate an offline synthetic report under the ignored .local/ directory."""
from datetime import datetime,timedelta,timezone
from pathlib import Path
from aureon.data import Candle,validate_candles
from aureon.backtest import Strategy
from aureon.report import render_report

def main():
    prices=[100,102,105,107,104,101,98,96,99,103,106,108,105,101,99,100]
    volume=[20,20,20,20,20,4,0,20,20,20,20,20,20,20,20,20]
    t=datetime(2026,1,1,tzinfo=timezone.utc);dt=timedelta(minutes=15)
    data=validate_candles([Candle(t+i*dt,t+(i+1)*dt,p,p,p,p,v)
                          for i,(p,v) in enumerate(zip(prices,volume,strict=True))],
                          instrument="SYNTH",source="synthetic:a09-demo",interval=dt)
    path=Path(__file__).resolve().parents[1]/".local"/"reports"/"aureon-synthetic.html"
    if not path.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("report output outside workspace")
    if any(p.is_symlink() for p in (path,path.parent,path.parent.parent)):
        raise ValueError("symlink report destination refused")
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(render_report(data,Strategy("sma",3)),encoding="utf-8")
    print(path)

if __name__=="__main__":
    main()
