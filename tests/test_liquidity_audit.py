import unittest
from dataclasses import replace
from fractions import Fraction as F
from random import Random
from aureon.backtest import Strategy
from aureon.liquidity import execute, sensitivity, ExecutionPolicy, MAX_BARS
from test_liquidity import series, policy

class LiquidityAuditTests(unittest.TestCase):
    def test_exact_independent_execution_oracle(self):
        rng=Random(88209)
        for case in range(100):
            prices=[rng.randrange(10,1000) for _ in range(18)]
            volumes=[rng.randrange(0,100) for _ in prices]
            data=series(prices,volumes)
            p=policy(fee_rate="0.001",spread_bps=11,slippage_bps=7,
                     lot="0.01",price_tick="0.01",participation="0.2",min_notional=3)
            r=execute(data,Strategy("sma",3),p)
            cash,qty,fees,impact=F(1000),F(0),F(0),F(0)
            targets=[]; marks=[]; expected=[]
            for i,price in enumerate(prices):
                ref=F(price)
                if i and ((targets[-1] and cash>0) or (not targets[-1] and qty>0)):
                    buy=targets[-1]
                    raw=ref*(1+F(1,800) if buy else 1-F(1,800))
                    ticks=raw*100
                    px=F(-(-ticks.numerator//ticks.denominator) if buy else ticks.numerator//ticks.denominator,100)
                    lots=(cash/(px*F(1001,1000))*100) if buy else qty*100
                    request=F(lots.numerator//lots.denominator,100)
                    cap=F(volumes[i]//1,5)
                    fill=min(request,cap)
                    reason="FILLED"
                    if px<=0: fill=F(0);reason="PRICE_BELOW_TICK"
                    elif request==0: fill=F(0);reason="BELOW_LOT"
                    elif cap==0: fill=F(0);reason="VOLUME_LIMIT"
                    elif fill*px<3: fill=F(0);reason="BELOW_MIN_NOTIONAL"
                    status="NO_FILL"
                    if fill:
                        status="FULL" if fill==request else "PARTIAL"
                        reason="FILLED" if status=="FULL" else "VOLUME_LIMIT"
                    fee=fill*px/1000; cost=fill*abs(px-ref)
                    if buy:cash-=fill*px+fee;qty+=fill
                    else:cash+=fill*px-fee;qty-=fill
                    fees+=fee;impact+=cost
                    expected.append((i,"BUY" if buy else "SELL",status,reason,ref,px,request,fill,cap,fee,cost))
                marks.append(cash+qty*ref)
                targets.append(i>=2 and prices[i]*3>sum(prices[i-2:i+1]))
            actual=[(r.timestamps.index(a.fill_at),a.side,a.status,a.reason,a.reference_price,a.execution_price,
                     a.requested_quantity,a.filled_quantity,a.volume_capacity,a.fee,a.price_impact_cost) for a in r.attempts]
            with self.subTest(case=case):
                self.assertEqual(actual,expected)
                self.assertEqual(r.targets,tuple(targets))
                self.assertEqual(r.equity,tuple(marks))
                self.assertEqual((r.cash,r.quantity,r.fees,r.price_impact_cost),(cash,qty,fees,impact))

    def test_admission_and_limits(self):
        s=series([10]*3,[20]*3)
        for bad in (replace(s,candles=list(s.candles)),replace(s,source="provider")):
            with self.assertRaises((ValueError,TypeError)):execute(bad,Strategy("cash"),policy())
        for capital in (0,-1):
            with self.assertRaises(ValueError):execute(s,Strategy("cash"),policy(),initial_cash=capital)
        for p in ([],[policy()]*17):
            with self.assertRaises(ValueError):sensitivity(s,Strategy("cash"),p)
        with self.assertRaises(ValueError):
            execute(replace(s,candles=s.candles[:1]*(MAX_BARS+1)),Strategy("cash"),policy())
        for v in ("NaN","Infinity","1e3",True,0.5):
            with self.assertRaises((ValueError,TypeError)):ExecutionPolicy(fee_rate=v)

    def test_future_volume_mutation(self):
        a=execute(series([10,11,12,13],[20]*4),Strategy("sma",2),policy())
        b=execute(series([10,11,12,1],[20,20,20,0]),Strategy("sma",2),policy())
        self.assertEqual(a.targets[:3],b.targets[:3])
        self.assertEqual(a.equity[:3],b.equity[:3])
        self.assertEqual(tuple(x for x in a.attempts if x.fill_at<a.timestamps[-1]),
                         tuple(x for x in b.attempts if x.fill_at<b.timestamps[-1]))

    def test_dust_position_explicitly_not_liquidated(self):
        r=execute(series([9,10,10,5,4],[0,0,100,100,100]),Strategy("sma",2),
                  policy(min_notional=10),initial_cash=10)
        # SMA buy at index 2, cash signal at index 2, sell at index 3.
        self.assertEqual(r.quantity,1)
        self.assertEqual(r.attempts[-1].reason,"BELOW_MIN_NOTIONAL")
