"""Deterministic A12 signal benchmark; timings vary by machine."""
from datetime import datetime, timedelta, timezone
from statistics import median
from time import perf_counter
from tracemalloc import start, stop, get_traced_memory
from aureon.data import Candle, validate_candles
from aureon.backtest import Strategy, _signal, backtest
from aureon.liquidity import execute, ExecutionPolicy
from hashlib import sha256
from random import Random

def fixture(n):
    rng=Random(12026)
    t=datetime(2026,1,1,tzinfo=timezone.utc)
    dt=timedelta(minutes=15)
    prices=[rng.randrange(8000,12000) for _ in range(n)]
    return validate_candles([Candle(t+i*dt,t+(i+1)*dt,p,p,p,p,rng.randrange(0,100))
                             for i,p in enumerate(prices)],instrument="SYNTH",
                            source="synthetic:a12-benchmark",interval=dt)

def measure(fn):
    times=[]
    for _ in range(3):
        t=perf_counter();r=fn();times.append(perf_counter()-t)
    start()
    try:
        r=fn();_,peak=get_traced_memory()
    finally:stop()
    return median(times),peak,sha256(repr(r).encode()).hexdigest()

def main():
    s=fixture(2048);st=Strategy("sma",512)
    policy=ExecutionPolicy("0.001",10,5,"0.2","0.01","0.01",5)
    for name,fn in (("A01",lambda:backtest(s,st)),("A08",lambda:execute(s,st,policy))):
        seconds,peak,digest=measure(fn)
        print(f"{name} seconds={seconds:.6f} peak_bytes={peak} result_sha256={digest}",flush=True)

if __name__=="__main__":main()
