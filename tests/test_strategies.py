import unittest
from dataclasses import replace
from decimal import Decimal,localcontext
from random import Random
from aureon.backtest import Strategy,backtest,compare
from aureon.liquidity import execute,ExecutionPolicy
from aureon.liquidity_replay import freeze_liquidity_plan,append_liquidity_observation,audit_liquidity
from aureon.strategies import NAMES
from test_liquidity import series

class StrategyTests(unittest.TestCase):
    def test_known_signals(self):
        cases=[
            ("ema",2,[10,12,11,14,9],(False,True,False,True,False)),
            ("rsi",2,[10,9,8,9,10,8,6],(False,False,True,False,False,False,True)),
            ("momentum",2,[10,12,11,9,13],(False,False,True,False,True)),
            ("donchian",2,[10,11,12,11,9,10,12],(False,False,True,True,False,False,True)),
            ("mean_reversion",2,[10,12,11,11,9],(False,False,True,False,True)),
        ]
        for name,w,p,expected in cases:
            with self.subTest(name=name):
                self.assertEqual(backtest(series(p,[100]*len(p)),Strategy(name,w)).targets,expected)
    def test_flat_and_warmup(self):
        for name in NAMES:
            for n in (1,2,10):
                self.assertEqual(backtest(series([10]*n,[100]*n),Strategy(name,3)).targets,(False,)*n)
    def test_donchian_uses_prior_high_low(self):
        s=series([10,11,12,13,9],[100]*5)
        bars=list(s.candles);bars[1]=replace(bars[1],high=Decimal(12))
        s=replace(s,candles=tuple(bars))
        self.assertEqual(backtest(s,Strategy("donchian",2)).targets,(False,False,False,True,False))
    def test_prefix_and_engine_equivalence(self):
        rng=Random(15026);policy=ExecutionPolicy("0.001",10,5,"0.2","0.01","0.01",5)
        for seed in range(8):
            s=series([rng.randrange(10,100) for _ in range(24)],[rng.randrange(0,30) for _ in range(24)])
            for name in NAMES:
                st=Strategy(name,4)
                full=backtest(s,st);liquid=execute(s,st,policy)
                self.assertEqual(full.targets,liquid.targets)
                for k in (1,4,5,12,23):
                    pre=replace(s,candles=s.candles[:k])
                    a=backtest(pre,st);b=execute(pre,st,policy)
                    self.assertEqual(a.targets,full.targets[:k])
                    self.assertEqual(a.financial.equity,full.financial.equity[:k])
                    self.assertEqual(b.equity,liquid.equity[:k])
                    self.assertEqual(b.attempts,tuple(t for t in liquid.attempts if t.fill_at<=pre.candles[-1].closed_at))
                for t in liquid.attempts:
                    i=liquid.timestamps.index(t.fill_at)
                    self.assertGreater(i,0)
                    self.assertEqual(t.side,"BUY" if liquid.targets[i-1] else "SELL")
    def test_policy_and_benchmarks(self):
        s=series([10,11,12,9,8,12,15],[100]*7)
        for name in NAMES:
            r=compare(s,Strategy(name,2))
            self.assertEqual(r["cash"].financial.equity,(Decimal(1000),)*7)
            self.assertEqual(r["candidate"].timestamps,r["buy_hold"].timestamps)
    def test_validation(self):
        for name in NAMES:
            for w in (0,1,513):
                with self.assertRaises(ValueError):Strategy(name,w)
            with self.assertRaises(TypeError):Strategy(name,True)
        s=series([10]*2049,[20]*2049)
        with self.assertRaises(ValueError):backtest(s,Strategy("ema",2))
    def test_context_independence(self):
        s=series(["1.000000000000000000000000001","1.000000000000000000000000002","1.000000000000000000000000003","1"],[100]*4)
        for name in NAMES:
            a=backtest(s,Strategy(name,2))
            with localcontext() as ctx:
                ctx.prec=3
                self.assertEqual(a.targets,backtest(s,Strategy(name,2)).targets)
    def test_new_strategy_replay(self):
        s=series([10,11,12,13,10,9,8,11,13,12,9,10],[100]*12)
        h=replace(s,candles=s.candles[:6])
        for name in NAMES:
            st=Strategy(name,2);p=freeze_liquidity_plan(h,st,ExecutionPolicy())
            r=()
            for c in s.candles[6:]:
                r=append_liquidity_observation(p,r,c,c.closed_at,expected_plan_digest=p.digest,expected_head=r[-1].digest if r else p.digest)
            a=audit_liquidity(p,h,r,expected_plan_digest=p.digest,expected_head=r[-1].digest)
            self.assertEqual(a.prospective.equity,tuple(x.equity for x in r))

    def test_exact_warmup_and_rsi_boundary(self):
        for name,prices,first in (
            ("ema",[10,11,12,13,14],2),
            ("mean_reversion",[14,13,12,11,10],2),
            ("rsi",[14,13,12,11,10],3),
            ("momentum",[10,11,12,13,14],3),
            ("donchian",[10,11,12,13,14],3)):
            for n in (2,3,4,5):
                t=backtest(series(prices[:n],[100]*n),Strategy(name,3)).targets
                self.assertEqual(t,(False,)*min(first,n)+(True,)*max(0,n-first))
        # Changes +3,-7 produce RSI=30 exactly; strict inequality stays cash.
        self.assertEqual(backtest(series([10,13,6],[100]*3),Strategy("rsi",2)).targets,(False,False,False))
        self.assertTrue(backtest(series([10,13,5],[100]*3),Strategy("rsi",2)).targets[-1])

    def test_legacy_plan_hashes_and_new_versions(self):
        from aureon.prospective import freeze_plan,_plan_digest
        from aureon.liquidity_replay import _plan_hash
        from unittest.mock import patch
        s=series([10,11,12,13,10,9],[100]*6)
        a=freeze_plan(s,Strategy("sma",2));b=freeze_liquidity_plan(s,Strategy("sma",2),ExecutionPolicy())
        self.assertEqual(a.digest,"7b3853e94b2d3f410893f097de7b1d75e6366aea7d02f5314ca1a163d5b2c16e")
        self.assertEqual(b.digest,"75208f8d7e168ae22da8513b07e9d81a82c7f21e8db7331193945b58ed9cf48d")
        for name in NAMES:
            x=freeze_plan(s,Strategy(name,2));y=freeze_liquidity_plan(s,Strategy(name,2),ExecutionPolicy())
            with patch("aureon.prospective.SEMANTICS_VERSION","future"):
                self.assertNotEqual(_plan_digest(x),x.digest)
                self.assertEqual(_plan_digest(a),a.digest)
            with patch("aureon.liquidity_replay.SEMANTICS_VERSION","future"):
                self.assertNotEqual(_plan_hash(y),y.digest)
                self.assertEqual(_plan_hash(b),b.digest)

    def test_large_ema_horizon(self):
        rng=Random(15027)
        s=series([rng.randrange(80,121) for _ in range(2048)],[100]*2048)
        r=execute(s,Strategy("ema",512),ExecutionPolicy())
        self.assertEqual(len(r.targets),2048)
        self.assertEqual(r.targets[:511],(False,)*511)
