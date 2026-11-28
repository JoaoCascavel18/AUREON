import unittest
from dataclasses import replace
from datetime import datetime,timedelta,timezone
from fractions import Fraction as F
from random import Random
from aureon.data import Candle,validate_candles
from aureon.backtest import Strategy
from aureon.liquidity import ExecutionPolicy,execute,sensitivity

def series(prices,volumes):
    t=datetime(2026,1,1,tzinfo=timezone.utc)
    dt=timedelta(minutes=15)
    return validate_candles([Candle(t+i*dt,t+(i+1)*dt,p,p,p,p,v)
                             for i,(p,v) in enumerate(zip(prices,volumes,strict=True))],
                            instrument="SYNTH",source="synthetic:a08",interval=dt)

def policy(**kw):
    d=dict(fee_rate=0,spread_bps=0,slippage_bps=0,participation=1,price_tick=1,lot=1,min_notional=0)
    d.update(kw)
    return ExecutionPolicy(**d)

class LiquidityTests(unittest.TestCase):
    def test_partial_and_full_buy(self):
        r=execute(series([100]*4,[0,2,3,20]),Strategy("buy_hold"),policy())
        self.assertEqual([a.status for a in r.attempts],["PARTIAL","PARTIAL","FULL"])
        self.assertEqual([a.filled_quantity for a in r.attempts],[2,3,5])
        self.assertEqual((r.cash,r.quantity,r.equity[-1]),(0,10,1000))
    def test_zero_volume(self):
        r=execute(series([100,100],[100,0]),Strategy("buy_hold"),policy())
        self.assertEqual(r.attempts[0].reason,"VOLUME_LIMIT")
        self.assertEqual(r.attempts[0].status,"NO_FILL")
        self.assertEqual(r.cash,1000)
    def test_fee_tick_spread_slippage(self):
        p=policy(fee_rate="0.01",spread_bps=100,slippage_bps=25)
        r=execute(series([100,100],[100,100]),Strategy("buy_hold"),p)
        a=r.attempts[0]
        self.assertEqual((a.execution_price,a.filled_quantity,a.fee,a.price_impact_cost),(101,9,F(909,100),9))
        self.assertEqual(r.cash,F(8191,100))
        self.assertEqual(r.equity[-1],F(98191,100))
    def test_min_notional_and_lot(self):
        r=execute(series([10,10],[100,1]),Strategy("buy_hold"),policy(min_notional=20))
        self.assertEqual(r.attempts[0].reason,"BELOW_MIN_NOTIONAL")
        r=execute(series([10,10],[100,100]),Strategy("buy_hold"),policy(lot=1000))
        self.assertEqual(r.attempts[0].reason,"BELOW_LOT")
    def test_partial_sell_and_retry(self):
        r=execute(series([90,100,110,100,90,80],[0,0,20,20,2,20]),
                  Strategy("sma",2),policy())
        sells=[a for a in r.attempts if a.side=="SELL"]
        self.assertEqual([a.status for a in sells],["PARTIAL","FULL"])
        self.assertEqual([a.filled_quantity for a in sells],[2,7])
        self.assertEqual(r.quantity,0)
    def test_sell_below_tick(self):
        r=execute(series([1,2,4,3,"0.1"],[1000]*5),Strategy("sma",2),policy())
        self.assertEqual(r.attempts[-1].reason,"PRICE_BELOW_TICK")
        self.assertGreater(r.quantity,0)
    def test_participation_rounds_down(self):
        r=execute(series([10,10],[100,19]),Strategy("buy_hold"),policy(participation="0.1"))
        self.assertEqual(r.attempts[0].filled_quantity,1)
    def test_no_lookahead_and_no_terminal_fill(self):
        a=execute(series([10,11,12,13],[20]*4),Strategy("sma",2),policy())
        b=execute(series([10,11,12,1],[20]*4),Strategy("sma",2),policy())
        self.assertEqual(a.targets[:3],b.targets[:3])
        self.assertEqual(a.equity[:3],b.equity[:3])
        self.assertEqual(a.attempts[0].signal_at,a.timestamps[1])
        self.assertEqual(a.attempts[0].fill_at,a.timestamps[2])
    def test_cash_baseline(self):
        r=execute(series([10,20,5],[0]*3),Strategy("cash"),policy())
        self.assertEqual(r.equity,(F(1000),)*3)
        self.assertFalse(r.attempts)
    def test_sensitivity(self):
        r=sensitivity(series([100,100],[100]*2),Strategy("buy_hold"),
                      [policy(),policy(fee_rate="0.01",spread_bps=100)])
        self.assertGreater(r[0].equity[-1],r[1].equity[-1])
        self.assertEqual(r[0].data_digest,r[1].data_digest)
    def test_policy_validation(self):
        for kw in (dict(fee_rate=1),dict(participation="1.1"),dict(lot=0),
                   dict(slippage_bps=-1),dict(spread_bps=20000),dict(min_notional=-1)):
            with self.subTest(kw=kw),self.assertRaises(ValueError):policy(**kw)
    def test_exact_ledger_stress(self):
        rng=Random(88208)
        for i in range(150):
            ps=[rng.randrange(10,1000) for _ in range(20)]
            vs=[rng.randrange(0,100) for _ in ps]
            p=policy(fee_rate="0.001",spread_bps=11,slippage_bps=7,
                     lot="0.01",price_tick="0.01",participation="0.2",min_notional=3)
            r=execute(series(ps,vs),Strategy("sma",3),p)
            cash,qty,fees,impact=F(1000),F(0),F(0),F(0)
            for a in r.attempts:
                q=a.filled_quantity
                self.assertLessEqual(q,min(a.requested_quantity,a.volume_capacity))
                self.assertEqual(q%F(p.lot),0)
                if q:
                    self.assertGreaterEqual(q*a.execution_price,F(p.min_notional))
                    self.assertEqual(a.fee,q*a.execution_price*F(p.fee_rate))
                    if a.side=="BUY":
                        self.assertGreaterEqual(a.execution_price,a.reference_price)
                        cash-=q*a.execution_price+a.fee;qty+=q
                    else:
                        self.assertLessEqual(a.execution_price,a.reference_price)
                        cash+=q*a.execution_price-a.fee;qty-=q
                self.assertGreaterEqual(min(cash,qty),0)
                fees+=a.fee;impact+=a.price_impact_cost
            self.assertEqual((r.cash,r.quantity,r.fees,r.price_impact_cost),(cash,qty,fees,impact))
            self.assertEqual(r.equity[-1],cash+qty*ps[-1])
