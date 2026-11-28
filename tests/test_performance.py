import unittest
from decimal import Decimal,localcontext
from random import Random
from unittest.mock import patch
from aureon.backtest import Strategy,_signal,_targets,backtest
from aureon.liquidity import execute
from test_liquidity import series,policy

def slow(strategy,bars):
    return tuple(_signal(strategy,bars[:i+1]) for i in range(len(bars)))

class PerformanceTests(unittest.TestCase):
    def test_exact_random_signals(self):
        rng=Random(12026)
        for _ in range(40):
            prices=[Decimal(rng.randrange(1,100000)).scaleb(-rng.randrange(0,7)) for _ in range(35)]
            bars=series(prices,[100]*len(prices)).candles
            for st in (Strategy("cash"),Strategy("buy_hold"),*(Strategy("sma",w) for w in (2,3,7,35,36,512))):
                self.assertEqual(_targets(st,bars),slow(st,bars))
    def test_ties_and_precision(self):
        bars=series([Decimal("1.000000000000000000000000001"),
                     Decimal("1.000000000000000000000000002"),
                     Decimal("1.000000000000000000000000001")],[100]*3).candles
        with localcontext() as ctx:
            ctx.prec=3
            self.assertEqual(_targets(Strategy("sma",2),bars),(False,True,False))
            self.assertEqual(_targets(Strategy("sma",2),bars),slow(Strategy("sma",2),bars))
        flat=series([10]*20,[100]*20).candles
        self.assertEqual(_targets(Strategy("sma",4),flat),(False,)*20)
    def test_prefix_independence(self):
        bars=series([10,11,8,7,12,9],[100]*6).candles
        for st in (Strategy("cash"),Strategy("buy_hold"),Strategy("sma",2),Strategy("sma",5)):
            full=_targets(st,bars)
            for i in range(1,len(bars)+1):
                self.assertEqual(_targets(st,bars[:i]),full[:i])
    def test_complete_engine_equivalence(self):
        rng=Random(412)
        p=policy(fee_rate="0.001",spread_bps=10,slippage_bps=5,participation="0.2",
                 price_tick="0.01",lot="0.01",min_notional=5)
        for _ in range(15):
            s=series([rng.randrange(10,100) for _ in range(30)],[rng.randrange(0,30) for _ in range(30)])
            for st in (Strategy("cash"),Strategy("buy_hold"),Strategy("sma",2),Strategy("sma",11)):
                a=backtest(s,st);b=execute(s,st,p)
                with patch("aureon.backtest._targets",slow):
                    self.assertEqual(a,backtest(s,st))
                with patch("aureon.liquidity._targets",slow):
                    self.assertEqual(b,execute(s,st,p))

    def test_scale_reference_equivalence(self):
        rng=Random(12027)
        bars=series([rng.randrange(10,1000) for _ in range(2048)],[100]*2048).candles
        st=Strategy("sma",512)
        self.assertEqual(_targets(st,bars),slow(st,bars))

    def test_invalid_forged_strategy(self):
        st=Strategy("cash")
        object.__setattr__(st,"name","unknown")
        bars=series([10,11],[100,100]).candles
        with self.assertRaises(ValueError):
            _targets(st,bars)
