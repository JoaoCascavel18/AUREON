import unittest
from dataclasses import replace
from fractions import Fraction as F
from datetime import timedelta
from aureon.backtest import Strategy
from aureon.liquidity_replay import (freeze_liquidity_plan, append_liquidity_observation,
    verify_liquidity_receipts, audit_liquidity, _reconcile_ledger)
from test_integrated import split
from test_liquidity import policy

class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.h,self.p=split([10,11,12,13,14,15,16,17,14,13,12,11],[10]*12,6)
        self.plan=freeze_liquidity_plan(self.h,Strategy("sma",2),policy(participation="0.2"))
    def append(self,r,c,**kwargs):
        return append_liquidity_observation(self.plan,r,c,kwargs.get("arrival",c.closed_at),
                    expected_plan_digest=self.plan.digest,expected_head=kwargs.get("head",r[-1].digest if r else self.plan.digest))
    def records(self):
        r=()
        for c in self.p.candles:r=self.append(r,c)
        return r
    def audit(self,r,history=None,head=None):
        return audit_liquidity(self.plan,self.h if history is None else history,r,
                    expected_plan_digest=self.plan.digest,expected_head=r[-1].digest if head is None else head)
    def test_batch_and_partial_attempts(self):
        r=self.records();a=self.audit(r)
        self.assertEqual(a.prospective.equity,tuple(x.equity for x in r))
        self.assertTrue(any(x.status=="PARTIAL" for x in a.historical.attempts))
        self.assertEqual(a.return_gap,a.prospective_return-a.historical_return)
        self.assertEqual(a.head,r[-1].digest)
    def test_prefix_stability(self):
        r=self.records();x=()
        for c in self.p.candles[:3]:x=self.append(x,c)
        self.assertEqual(x,r[:3])
    def test_tampering(self):
        r=self.records()
        for b in (replace(r[0],target=int(r[0].target)),replace(r[0],index=False),
                  replace(r[0],cash=F(999)),replace(r[0],price_impact_cost=F(1))):
            with self.assertRaises(ValueError):self.audit((b,)+r[1:])
    def test_attempt_tampering(self):
        r=self.records();i=next(i for i,x in enumerate(r) if x.attempts)
        a=r[i].attempts[0]
        for b in (replace(a,status="FULL" if a.status!="FULL" else "PARTIAL"),
                  replace(a,fee=a.fee+1),replace(a,filled_quantity=int(a.filled_quantity))):
            with self.assertRaises(ValueError):self.audit(r[:i]+(replace(r[i],attempts=(b,)),)+r[i+1:])
    def test_wrong_head_and_missing(self):
        r=self.records()
        with self.assertRaises(ValueError):self.audit(r[:-1],head=r[-1].digest)
        with self.assertRaises(ValueError):self.audit(r[:-1])
        with self.assertRaises(ValueError):self.append((),self.p.candles[0],head="0"*64)
    def test_chronology(self):
        c=self.p.candles[0]
        for t in (c.closed_at-timedelta(seconds=1),c.closed_at+timedelta(seconds=1)):
            with self.assertRaises(ValueError):self.append((),c,arrival=t)
        with self.assertRaises(ValueError):self.append((),self.p.candles[1])
    def test_plan_and_history(self):
        r=self.records()
        with self.assertRaises(ValueError):self.audit(r,replace(self.h,instrument="OTHER"))
        with self.assertRaises(ValueError):
            verify_liquidity_receipts(replace(self.plan,policy=policy()),r,expected_plan_digest=self.plan.digest,expected_head=r[-1].digest)
    def test_horizon_bound(self):
        from test_liquidity import series
        with self.assertRaises(ValueError):
            freeze_liquidity_plan(series([10]*257,[10]*257),Strategy("sma",2),policy())

    def test_arithmetic_reconciliation(self):
        r=self.records()
        _reconcile_ledger(self.plan,r)
        with self.assertRaisesRegex(ValueError,"ledger reconciliation"):
            _reconcile_ledger(self.plan,(replace(r[0],equity=r[0].equity+1),)+r[1:])

    def test_duplicate_and_excess_observations(self):
        c=self.p.candles[0]
        with self.assertRaises(ValueError):self.append(self.append((),c),c)
        r=self.records()
        with self.assertRaisesRegex(ValueError,"horizon"):
            self.append(r,c)


    def test_numeric_domain_before_fraction_conversion(self):
        from decimal import Decimal
        r=self.records()
        bad=replace(r[0],candle=replace(r[0].candle,close=Decimal("1E+999999")))
        with self.assertRaisesRegex(ValueError,"reference precision"):
            self.audit((bad,)+r[1:])

    def test_chain_and_utc_tampering(self):
        from datetime import timezone
        r=self.records()
        anchor=r[-1].digest
        for bad in (replace(r[0],previous_digest="0"*64),replace(r[0],digest="0"*64),
                    replace(r[0],observed_at=r[0].observed_at.replace(fold=1)),
                    replace(r[0],observed_at=r[0].observed_at.astimezone(timezone(timedelta(hours=1)))),
                    replace(r[0],equity=F(-1)),replace(r[0],cash=F(2**8193))):
            with self.assertRaises(ValueError):
                self.audit((bad,)+r[1:],head=anchor)

    def test_attempts_preserved(self):
        r=self.records();a=self.audit(r)
        self.assertEqual(tuple(x for receipt in r for x in receipt.attempts),a.prospective.attempts)
