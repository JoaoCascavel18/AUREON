import unittest
from dataclasses import replace
from datetime import datetime,timedelta,timezone
from decimal import Decimal as D
from aureon.data import Candle,validate_candles
from aureon.backtest import Strategy
from aureon.prospective import freeze_plan,append_observation,verify_receipts,audit

def data(prices,offset=0):
    t=datetime(2026,1,1,tzinfo=timezone.utc)
    dt=timedelta(minutes=15)
    return validate_candles([Candle(t+(i+offset)*dt,t+(i+offset+1)*dt,p,p,p,p,0)
                             for i,p in enumerate(prices)],instrument="SYNTH",
                            source="synthetic:a06",interval=dt)

class ProspectiveTests(unittest.TestCase):
    def setUp(self):
        self.h=data([10,11,12,13,14,15])
        self.p=data([15,16,15,14,13,12],6)
        self.plan=freeze_plan(self.h,Strategy("sma",2),fee_rate=0)
    def append(self,records,c):
        return append_observation(self.plan,records,c,c.closed_at,
                                  expected_plan_digest=self.plan.digest)
    def records(self):
        r=()
        for c in self.p.candles:r=self.append(r,c)
        return r
    def audit(self,records,history=None,head=None):
        return audit(self.plan,self.h if history is None else history,records,
                     expected_plan_digest=self.plan.digest,
                     expected_head=records[-1].digest if head is None else head)
    def test_comparison(self):
        r=self.records()
        a=self.audit(r)
        self.assertTrue(a.same_input_replay_matches)
        self.assertGreater(a.historical_return,0)
        self.assertLess(a.prospective_return,0)
        self.assertEqual(a.return_gap,a.prospective_return-a.historical_return)
        self.assertEqual((a.historical_fills,a.prospective_fills),(1,2))
    def test_prefix_stability(self):
        r=self.records()
        partial=()
        for c in self.p.candles[:3]:partial=self.append(partial,c)
        self.assertEqual(partial,r[:3])
    def test_no_future_order(self):
        r=self.records()
        self.assertEqual(r[1].fills,())
        self.assertEqual(r[2].fills[0].signal_index,1)
        self.assertEqual(r[2].fills[0].fill_index,2)
    def test_receipt_mutation(self):
        r=self.records()
        for bad in (replace(r[2],equity=D(999999)),replace(r[2],previous_digest="0"*64),
                    replace(r[2],target=not r[2].target)):
            with self.assertRaises(ValueError):
                verify_receipts(self.plan,r[:2]+(bad,)+r[3:],expected_plan_digest=self.plan.digest)
    def test_truncation_and_incomplete(self):
        r=self.records()
        with self.assertRaises(ValueError):
            verify_receipts(self.plan,r[:-1],expected_plan_digest=self.plan.digest,expected_head=r[-1].digest)
        with self.assertRaises(ValueError):self.audit(r[:-1])
    def test_wrong_plan(self):
        with self.assertRaises(ValueError):
            append_observation(replace(self.plan,fee_rate=D("0.1")),(),self.p.candles[0],
                               self.p.candles[0].closed_at,expected_plan_digest=self.plan.digest)
    def test_gap_duplicate_and_extra(self):
        with self.assertRaises(ValueError):self.append((),self.p.candles[1])
        r=self.append((),self.p.candles[0])
        with self.assertRaises(ValueError):self.append(r,self.p.candles[0])
        with self.assertRaises(ValueError):self.append(self.records(),data([10],12).candles[0])
    def test_arrival(self):
        c=self.p.candles[0]
        for offset in (-1,1):
            with self.assertRaises(ValueError):
                append_observation(self.plan,(),c,c.closed_at+timedelta(seconds=offset),
                                   expected_plan_digest=self.plan.digest)
    def test_changed_history(self):
        with self.assertRaises(ValueError):self.audit(self.records(),data([10,11,12,13,14,16]))
    def test_same_input_replay(self):
        r=self.records()
        self.assertEqual(self.audit(r),self.audit(self.records()))

    def test_complete_audit_requires_head(self):
        for head in (None,True,"","x"*64):
            with self.subTest(head=head),self.assertRaises(ValueError):
                audit(self.plan,self.h,self.records(),expected_plan_digest=self.plan.digest,expected_head=head)

    def test_noncanonical_receipts(self):
        records=self.records()
        first=records[0]
        tz=timezone(timedelta(hours=2))
        bad_records=(replace(first,target=int(first.target)),
                     replace(first,index=False),
                     replace(first,observed_at=first.observed_at.astimezone(tz)),
                     replace(first,cash=int(first.cash)),
                     replace(first,candle=replace(first.candle,close=int(first.candle.close))),
                     replace(first,candle=replace(first.candle,opened_at=first.candle.opened_at.astimezone(tz))))
        for bad in bad_records:
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                verify_receipts(self.plan,(bad,)+records[1:],expected_plan_digest=self.plan.digest)

    def test_financial_and_fill_adulteration(self):
        records=self.records()
        t=records[2]
        for bad in (replace(t,cash=t.cash+1),replace(t,quantity=t.quantity+1),
                    replace(t,fees=t.fees+1),replace(t,order_pending=not t.order_pending),
                    replace(t,fills=(replace(t.fills[0],signal_index=True),))):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                verify_receipts(self.plan,records[:2]+(bad,)+records[3:],expected_plan_digest=self.plan.digest)

    def test_malformed_plan(self):
        for bad in (replace(self.plan,interval="15m"),replace(self.plan,horizon=True),
                    replace(self.plan,initial_cash=1000),replace(self.plan,source=None),
                    replace(self.plan,start=self.plan.start.replace(tzinfo=None))):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                verify_receipts(bad,(),expected_plan_digest=self.plan.digest)

    def test_audit_identifiers(self):
        result=self.audit(self.records())
        self.assertEqual(result.plan_digest,self.plan.digest)
        self.assertEqual(len(result.prospective_digest),64)
