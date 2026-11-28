import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from fractions import Fraction
from random import Random
from aureon.data import Candle, validate_candles
from aureon.backtest import Strategy, backtest, compare

def series(prices):
    start = datetime(2026,1,1,tzinfo=timezone.utc)
    dt = timedelta(minutes=15)
    return validate_candles(
        [Candle(start+i*dt,start+(i+1)*dt,p,p,p,p,0)
         for i,p in enumerate(prices)], instrument="SYNTH",source="synthetic:fixture",interval=dt)

class BacktestTests(unittest.TestCase):
    def test_baselines(self):
        r=compare(series([10,20,30]),Strategy("sma",2),fee_rate=0)
        self.assertEqual(r["cash"].financial.equity,(D(1000),)*3)
        self.assertEqual(r["buy_hold"].financial.equity,(D(1000),D(1000),D(1500)))
        self.assertEqual(r["candidate"].financial.equity,(D(1000),)*3)
        self.assertEqual(len(r["candidate"].trades),1)
    def test_warmup_and_ties(self):
        r=backtest(series([10,10,12,9,9]),Strategy("sma",2))
        self.assertEqual(r.targets,(False,False,True,False,False))
        self.assertEqual([x.trade.side for x in r.trades],["BUY","SELL"])
        self.assertEqual(r.trades[0].signal_at,r.timestamps[2])
        self.assertEqual(r.trades[0].fill_at,r.timestamps[3])
    def test_pending_target(self):
        r=backtest(series([10,11]),Strategy("sma",2))
        self.assertTrue(r.final_target)
        self.assertFalse(r.trades)
    def test_one_bar(self):
        r=backtest(series([10]),Strategy("buy_hold"))
        self.assertTrue(r.final_target)
        self.assertFalse(r.trades)
    def test_invalid_strategy(self):
        for name,w in [("sma",1),("unknown",0),("cash",2)]:
            with self.assertRaises(ValueError): Strategy(name,w)
        with self.assertRaises(TypeError): Strategy("sma",True)
    def test_revalidate_forged_series(self):
        s=series([10,11])
        with self.assertRaises(ValueError):
            backtest(replace(s,candles=(s.candles[0],s.candles[0])),Strategy("cash"))
    def test_future_suffix_invariance(self):
        rng=Random(719)
        for i in range(120):
            p=[rng.randrange(1,1000) for _ in range(12)]
            n=rng.randrange(1,len(p))
            s=Strategy("sma",rng.randrange(2,7))
            with self.subTest(case=i):
                full=backtest(series(p),s)
                prefix=backtest(series(p[:n]),s)
                self.assertEqual(prefix.targets,full.targets[:n])
                self.assertEqual(prefix.financial.equity,full.financial.equity[:n])
                self.assertEqual(prefix.trades,tuple(t for t in full.trades if t.trade.fill_index<n))
    def test_accounting_exact_fixture(self):
        r=backtest(series([10,20,30,40]),Strategy("sma",2),initial_cash=330,fee_rate="0.1")
        self.assertEqual(r.financial.quantity,D(10))
        self.assertEqual(r.financial.cash,D(0))
        self.assertEqual(r.financial.fees,D(30))
        self.assertEqual(r.financial.equity[-1],D(400))
    def test_independent_ledger_approximation(self):
        rng=Random(921)
        for i in range(120):
            p=[rng.randrange(1,1000) for _ in range(16)]
            r=backtest(series(p),Strategy("sma",3))
            cash,qty,fees=Fraction(1000),Fraction(0),Fraction(0)
            for t in r.financial.trades:
                q,price,fee=map(Fraction,(t.quantity,t.price,t.fee))
                fees+=fee
                if t.side=="BUY":
                    cash-=q*price+fee; qty+=q
                else:
                    cash+=q*price-fee; qty-=q
            tolerance=Fraction(1,10**24)
            self.assertLess(abs(cash-Fraction(r.financial.cash)),tolerance)
            self.assertEqual(qty,Fraction(r.financial.quantity))
            self.assertLess(abs(fees-Fraction(r.financial.fees)),tolerance)
            self.assertLess(abs(cash+qty*p[-1]-Fraction(r.financial.equity[-1])),tolerance)


    def test_synthetic_label_and_metadata(self):
        s=series([10,11,12])
        r=backtest(s,Strategy("buy_hold"))
        self.assertEqual((r.instrument,r.source,r.interval),(s.instrument,s.source,s.interval))
        self.assertTrue(r.final_target)
        self.assertFalse(r.order_pending)
        with self.assertRaises(ValueError):
            backtest(replace(s,source="unverified provider"),Strategy("cash"))
        with self.assertRaises(ValueError):
            backtest(replace(s,source="synthetic:"),Strategy("cash"))

    def test_untrusted_numeric_rejected_before_signal(self):
        s=series([10,11])
        for number in (D("1E-999999999"),D("1E+999999999")):
            bar=replace(s.candles[0],open=number,high=number,low=number,close=number)
            with self.assertRaises(ValueError):
                backtest(replace(s,candles=(bar,s.candles[1])),Strategy("sma",2))

    def test_future_mutation(self):
        for strategy in (Strategy("cash"),Strategy("buy_hold"),Strategy("sma",2)):
            a=backtest(series([10,11,12,13,14,15]),strategy)
            b=backtest(series([10,11,12,1,999,1]),strategy)
            self.assertEqual(a.targets[:3],b.targets[:3])
            self.assertEqual(a.financial.equity[:3],b.financial.equity[:3])
            self.assertEqual(tuple(t for t in a.trades if t.trade.fill_index<3),
                             tuple(t for t in b.trades if t.trade.fill_index<3))
