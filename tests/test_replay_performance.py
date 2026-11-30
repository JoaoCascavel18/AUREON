import unittest
from dataclasses import replace
from datetime import datetime,timedelta,timezone
from random import Random
from aureon.backtest import Strategy
from aureon.data import CandleSeries,Candle,validate_candles
from aureon.liquidity import execute,ExecutionPolicy
from aureon.liquidity_replay import (
    LiquidityReceipt,freeze_liquidity_plan,_receipt_hash,_replay,
    verify_liquidity_receipts,append_liquidity_observation,audit_liquidity)

def fixture(n,seed=12028):
    rng=Random(seed); t=datetime(2026,1,1,tzinfo=timezone.utc);dt=timedelta(minutes=15)
    rows=[]
    for i in range(2*n):
        p=rng.randrange(80,121)
        rows.append(Candle(t+i*dt,t+(i+1)*dt,p,p,p,p,rng.randrange(0,51)))
    s=validate_candles(rows,instrument="SYNTH",source="synthetic:a12-replay",interval=dt)
    return replace(s,candles=s.candles[:n]),s.candles[n:]

def slow(plan,bars):
    """Previous per-prefix execution structure; independent of receipt generator."""
    result=[];prev=plan.digest
    for i,c in enumerate(bars):
        r=execute(CandleSeries(plan.instrument,plan.source,plan.interval,bars[:i+1]),
                  plan.strategy,plan.policy,initial_cash=plan.initial_cash)
        item=LiquidityReceipt(i,c,c.closed_at,r.targets[-1],r.equity[-1],r.cash,r.quantity,
              r.fees,r.price_impact_cost,tuple(a for a in r.attempts if a.fill_at==c.closed_at),prev,"")
        item=replace(item,digest=_receipt_hash(item));result.append(item);prev=item.digest
    return tuple(result)

class ReplayPerformanceTests(unittest.TestCase):
    def test_reference_head_64(self):
        h,bars=fixture(64)
        p=freeze_liquidity_plan(h,Strategy("sma",8),ExecutionPolicy("0.001",10,5,"0.2","0.01","0.01",5))
        r=_replay(p,((c,c.closed_at) for c in bars))
        self.assertEqual(r[-1].digest,"b29648566e0265eef9ef0b0957fcd3f88e00a389c3377b340a4090e9c11b6e26")
        self.assertEqual(r,slow(p,bars))
    def test_prefix_reference_randomized(self):
        policy=ExecutionPolicy("0.001",10,5,"0.2","0.01","0.01",5)
        for seed in range(8):
            h,bars=fixture(18,seed)
            for st in (Strategy("cash"),Strategy("buy_hold"),Strategy("sma",2),Strategy("sma",7)):
                p=freeze_liquidity_plan(h,st,policy)
                expected=slow(p,bars)
                actual=_replay(p,((c,c.closed_at) for c in bars))
                self.assertEqual(actual,expected)
                for k in (0,1,7,17,18):
                    self.assertEqual(_replay(p,((c,c.closed_at) for c in bars[:k])),expected[:k])
    def test_empty_chain(self):
        h,bars=fixture(6)
        p=freeze_liquidity_plan(h,Strategy("cash"),ExecutionPolicy())
        self.assertEqual(verify_liquidity_receipts(p,(),expected_plan_digest=p.digest,expected_head=p.digest),p.digest)
        self.assertEqual(_replay(p,()),())
    def test_larger_horizon(self):
        h,bars=fixture(256)
        p=freeze_liquidity_plan(h,Strategy("sma",16),ExecutionPolicy())
        r=_replay(p,((c,c.closed_at) for c in bars[:-1]))
        r=append_liquidity_observation(p,r,bars[-1],bars[-1].closed_at,expected_plan_digest=p.digest,expected_head=r[-1].digest)
        self.assertEqual(len(r),256)
        result=audit_liquidity(p,h,r,expected_plan_digest=p.digest,expected_head=r[-1].digest)
        self.assertEqual(result.prospective.equity,tuple(x.equity for x in r))
        self.assertEqual(result.prospective.attempts,tuple(a for x in r for a in x.attempts))
        with self.assertRaises(ValueError):
            append_liquidity_observation(p,r,bars[-1],bars[-1].closed_at,expected_plan_digest=p.digest,expected_head=r[-1].digest)
        h,_=fixture(257)
        with self.assertRaises(ValueError):freeze_liquidity_plan(h,Strategy("sma",16),ExecutionPolicy())

    def test_large_window_and_midchain_tampering(self):
        h,bars=fixture(256,12029)
        plan=freeze_liquidity_plan(h,Strategy("sma",255),ExecutionPolicy())
        receipts=_replay(plan,((c,c.closed_at) for c in bars))
        self.assertEqual(receipts,slow(plan,bars))
        self.assertTrue(all(not r.target for r in receipts[:254]))
        anchor=receipts[-1].digest
        bad=receipts[:128]+(replace(receipts[128],cash=receipts[128].cash+1),)+receipts[129:]
        with self.assertRaises(ValueError):
            verify_liquidity_receipts(plan,bad,expected_plan_digest=plan.digest,expected_head=anchor)
