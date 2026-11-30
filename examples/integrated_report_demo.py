"""Generate an offline integrated synthetic report; no market connectivity."""
from datetime import datetime,timedelta,timezone
from pathlib import Path
from dataclasses import replace
from aureon.data import Candle,validate_candles
from aureon.backtest import Strategy
from aureon.liquidity import ExecutionPolicy
from aureon.liquidity_replay import freeze_liquidity_plan,append_liquidity_observation
from aureon.integrated_report import render_integrated_report

def main():
    prices=[100,102,105,107,104,101,98,96,99,103,106,108,105,101,99,100]
    t=datetime(2026,1,1,tzinfo=timezone.utc);dt=timedelta(minutes=15)
    data=validate_candles([Candle(t+i*dt,t+(i+1)*dt,p,p,p,p,20)
                          for i,p in enumerate(prices)],instrument="SYNTH",
                          source="synthetic:a11-report",interval=dt)
    h=replace(data,candles=data.candles[:8])
    p=ExecutionPolicy("0.001",10,5,"0.2","0.01","0.01",5)
    plan=freeze_liquidity_plan(h,Strategy("sma",3),p)
    r=()
    for c in data.candles[8:]:
        r=append_liquidity_observation(plan,r,c,c.closed_at,expected_plan_digest=plan.digest,
                                       expected_head=r[-1].digest if r else plan.digest)
    html=render_integrated_report(data,[2,3],p,training_count=8,evaluation_count=8,
                                  plan=plan,history=h,receipts=r,expected_plan_digest=plan.digest,
                                  expected_head=r[-1].digest)
    root=Path(__file__).resolve().parents[1]
    path=root/".local"/"reports"/"aureon-integrated.html"
    if not path.resolve().is_relative_to(root) or any(x.is_symlink() for x in (path,path.parent,path.parent.parent)):
        raise ValueError("unsafe report destination")
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(html,encoding="utf-8")
    print(path)

if __name__=="__main__":
    main()
