"""Synthetic replay benchmark, same inputs before and after optimization."""
from datetime import datetime,timedelta,timezone
from dataclasses import replace
from time import perf_counter
from tracemalloc import start,stop,get_traced_memory
from statistics import median
from random import Random
from aureon.data import Candle,validate_candles
from aureon.backtest import Strategy
from aureon.liquidity import ExecutionPolicy
from aureon.liquidity_replay import freeze_liquidity_plan,append_liquidity_observation,verify_liquidity_receipts

def fixture(n):
    rng=Random(12028); t=datetime(2026,1,1,tzinfo=timezone.utc);dt=timedelta(minutes=15)
    rows=[]
    for i in range(2*n):
        p=rng.randrange(80,121)
        rows.append(Candle(t+i*dt,t+(i+1)*dt,p,p,p,p,rng.randrange(0,51)))
    s=validate_candles(rows,instrument="SYNTH",source="synthetic:a12-replay",interval=dt)
    policy=ExecutionPolicy("0.001",10,5,"0.2","0.01","0.01",5)
    plan=freeze_liquidity_plan(replace(s,candles=s.candles[:n]),Strategy("sma",8),policy)
    return plan,s.candles[n:]

def chain(plan,bars):
    r=()
    for c in bars:
        r=append_liquidity_observation(plan,r,c,c.closed_at,expected_plan_digest=plan.digest,
                                      expected_head=r[-1].digest if r else plan.digest)
    return r

def main():
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--bars",type=int,choices=(64,128,256),default=64)
    args=parser.parse_args()
    p,b=fixture(args.bars)
    t=perf_counter();r=chain(p,b);elapsed=perf_counter()-t
    times=[]
    for _ in range(3):
        t=perf_counter();verify_liquidity_receipts(p,r,expected_plan_digest=p.digest,expected_head=r[-1].digest);times.append(perf_counter()-t)
    start()
    try:
        verify_liquidity_receipts(p,r,expected_plan_digest=p.digest,expected_head=r[-1].digest)
        _,peak=get_traced_memory()
    finally:stop()
    print(f"bars={args.bars} chain_seconds={elapsed:.6f} verify_seconds={median(times):.6f} verify_peak_bytes={peak} head={r[-1].digest}",flush=True)

if __name__=="__main__":main()
