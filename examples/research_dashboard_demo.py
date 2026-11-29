"""End-to-end synthetic research dashboard; no market connectivity."""
from datetime import datetime,timedelta,timezone
from dataclasses import replace
from pathlib import Path
from aureon.data import Candle,validate_candles
from aureon.backtest import Strategy
from aureon.liquidity import ExecutionPolicy
from aureon.portfolio import Sleeve
from aureon.research_report import render_research_report

def main():
    t=datetime(2026,1,1,tzinfo=timezone.utc);dt=timedelta(minutes=15)
    s=validate_candles([Candle(t+i*dt,t+(i+1)*dt,p,p,p,p,100) for i in range(96) for p in (100+i%7,)],
        instrument="SYNTH-A",source="synthetic:research-dashboard",interval=dt)
    candidates=tuple(Strategy(name,4) for name in ("sma","ema","rsi","donchian","momentum","mean_reversion","vol_trend"))
    policy=ExecutionPolicy()
    sleeves=(Sleeve(s,Strategy("buy_hold"),"600"),Sleeve(replace(s,instrument="SYNTH-B"),Strategy("cash"),"400"))
    html=render_research_report(s,candidates,policy,sleeves,(policy,replace(policy,fee_rate="0.005",spread_bps=50)),
            training_count=48,evaluation_count=24,regime_window=4,quote_unit="synthetic quote")
    root=Path(__file__).resolve().parents[1];p=root/".local"/"reports"/"aureon-research.html"
    if not p.resolve().is_relative_to(root) or any(x.is_symlink() for x in (p,p.parent,p.parent.parent)):
        raise ValueError("unsafe report destination")
    p.parent.mkdir(parents=True,exist_ok=True);p.write_text(html,encoding="utf-8");print(p)
if __name__=="__main__":main()
