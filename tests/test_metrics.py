import unittest
from dataclasses import replace
from datetime import datetime,timedelta,timezone
from decimal import Decimal as D
from math import sqrt
from aureon.data import Candle,validate_candles
from aureon.backtest import Strategy,backtest
from aureon.metrics import analyze,paired_bootstrap

def result(equity):
    t=datetime(2026,1,1,tzinfo=timezone.utc)
    dt=timedelta(minutes=15)
    data=validate_candles([Candle(t+i*dt,t+(i+1)*dt,10,10,10,10,0)
                           for i in range(len(equity))],instrument="SYNTH",
                          source="synthetic:metrics-fixture",interval=dt)
    r=backtest(data,Strategy("cash"))
    return replace(r,financial=replace(r.financial,equity=tuple(D(x) for x in equity)))

class MetricsTests(unittest.TestCase):
    def test_exact_fixture(self):
        m=analyze(result([100,110,99,"108.9"]))
        self.assertAlmostEqual(m.total_return,.089)
        self.assertAlmostEqual(m.max_drawdown,.1)
        self.assertAlmostEqual(m.mean_period_return,1/30)
        self.assertAlmostEqual(m.sample_period_volatility,sqrt(1/75))
        self.assertAlmostEqual(m.sharpe_period,(1/30)/sqrt(1/75))
        self.assertAlmostEqual(m.sortino_period,(1/30)/sqrt(.01/3))
    def test_cash_undefined_ratios(self):
        m=analyze(result([100]*4),periods_per_year=252)
        self.assertEqual((m.total_return,m.max_drawdown,m.sample_period_volatility),(0,0,0))
        self.assertIsNone(m.sharpe_period)
        self.assertIsNone(m.sortino_period)
        self.assertIsNone(m.annualized_sharpe)
    def test_one_point(self):
        m=analyze(result([100]))
        self.assertEqual(m.observations,0)
        self.assertIsNone(m.mean_period_return)
        self.assertIsNone(m.sample_period_volatility)
    def test_one_return(self):
        m=analyze(result([100,90]))
        self.assertIsNone(m.sharpe_period)
        self.assertEqual(m.sortino_period,-1)
    def test_annualization(self):
        m=analyze(result([100,110,99]),periods_per_year=4)
        self.assertAlmostEqual(m.annualized_volatility,m.sample_period_volatility*2)
        self.assertAlmostEqual(m.annualized_sharpe,m.sharpe_period*2)
    def test_bad_equity(self):
        for x in ("0","-1","NaN","Infinity","1E-999999999"):
            with self.subTest(x=x),self.assertRaises(ValueError):
                analyze(result([100,x]))
    def test_bad_timestamp_and_source(self):
        r=result([100,101])
        with self.assertRaises(ValueError):analyze(replace(r,timestamps=(r.timestamps[0],)*2))
        with self.assertRaises(ValueError):analyze(replace(r,source="provider"))
    def test_identical_bootstrap(self):
        r=result([100+i for i in range(25)])
        x=paired_bootstrap(r,r,block_length=3,resamples=500)
        self.assertEqual((x.mean_difference,x.lower,x.upper),(0,0,0))
    def test_bootstrap_determinism(self):
        a=result([100+i+(i%3)*2 for i in range(30)])
        b=result([100+i for i in range(30)])
        x=paired_bootstrap(a,b,block_length=4,resamples=500,seed=42)
        self.assertEqual(x,paired_bootstrap(a,b,block_length=4,resamples=500,seed=42))
        self.assertLess(x.lower,x.upper)
    def test_constant_paired_difference(self):
        a=result([str(2**i*100) for i in range(25)])
        b=result([100]*25)
        x=paired_bootstrap(a,b,block_length=3,resamples=500)
        self.assertEqual((x.mean_difference,x.lower,x.upper),(1,1,1))
    def test_bootstrap_rejects_misaligned(self):
        a=result([100]*25)
        b=replace(a,timestamps=tuple(t+timedelta(days=1) for t in a.timestamps))
        with self.assertRaises(ValueError):paired_bootstrap(a,b,block_length=3)
    def test_invalid_configuration(self):
        r=result([100]*25)
        for kwargs in (dict(block_length=1),dict(block_length=13),dict(block_length=3,resamples=199),
                       dict(block_length=3,confidence=float("nan")),dict(block_length=3,seed=True)):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):paired_bootstrap(r,r,**kwargs)
        with self.assertRaises(ValueError):paired_bootstrap(result([100]*5),result([100]*5),block_length=2)
        with self.assertRaises(ValueError):analyze(r,periods_per_year=True)

    def test_tail_resolution(self):
        r=result([100+i for i in range(25)])
        with self.assertRaisesRegex(ValueError,"tail resolution"):
            paired_bootstrap(r,r,block_length=3,resamples=200,confidence=.999)

    def test_large_return_rejected(self):
        with self.assertRaisesRegex(ValueError,"reference domain"):
            analyze(result(["1E-100","1E+100"]))

    def test_multiple_peaks(self):
        m=analyze(result([100,120,90,110,150,105,135]))
        self.assertAlmostEqual(m.max_drawdown,.3)

    def test_paired_metadata_and_capital(self):
        a=result([100]*25)
        for b in (replace(a,instrument="OTHER"),replace(a,source="synthetic:other"),
                  result([200]*25)):
            with self.assertRaises(ValueError):
                paired_bootstrap(a,b,block_length=3,resamples=500)

    def test_known_paired_mean(self):
        a=result([100,110]*12+[100])
        b=result([100]*25)
        m=paired_bootstrap(a,b,block_length=3,resamples=500)
        self.assertAlmostEqual(m.mean_difference,(.1-1/11)/2)
        self.assertTrue(m.python_version)

    def test_work_limit_before_conversion(self):
        a=result([100]*25)
        a=replace(a,timestamps=(a.timestamps[0],)*10001)
        with self.assertRaisesRegex(ValueError,"work outside"):
            paired_bootstrap(a,a,block_length=4,resamples=10000)
