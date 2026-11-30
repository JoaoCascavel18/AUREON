import unittest
from dataclasses import replace
from fractions import Fraction as F
from decimal import Decimal as D
from aureon.backtest import Strategy
from aureon.liquidity import execute
from aureon.integrated import (select_liquidity,evaluate_liquidity,compare_liquidity,
                               walk_forward_liquidity,ENGINE_ID)
from aureon.metrics import analyze,analyze_liquidity,paired_bootstrap_liquidity
from test_liquidity import series,policy

def split(prices,volumes,index):
    s=series(prices,volumes)
    return replace(s,candles=s.candles[:index]),replace(s,candles=s.candles[index:])

class IntegratedTests(unittest.TestCase):
    def setUp(self):
        self.p=policy(fee_rate="0.001",spread_bps=10,slippage_bps=5,
                      participation="0.2",price_tick="0.01",lot="0.01",min_notional=5)
        self.t,self.h=split([10,11,12,13,14,15,16,15,13,12,14,16],[100]*12,6)
    def test_matched_baselines(self):
        r=compare_liquidity(self.h,Strategy("sma",2),self.p)
        self.assertEqual(r["candidate"],execute(self.h,Strategy("sma",2),self.p))
        self.assertEqual(r["cash"].equity,(F(1000),)*6)
        for x in r.values():
            self.assertEqual(x.policy,self.p)
            self.assertEqual(x.data_digest,r["cash"].data_digest)
    def test_exact_ranking(self):
        s=select_liquidity(self.t,[3,2],self.p)
        self.assertEqual(s.engine,ENGINE_ID)
        self.assertEqual(s.strategy,max(s.scores,key=lambda x:x.final_equity).strategy)
        for score in s.scores:
            self.assertEqual(score.final_equity,execute(self.t,score.strategy,self.p).equity[-1])
            self.assertIs(type(score.final_equity),F)
    def test_tie_break(self):
        s=select_liquidity(series([10]*6,[0]*6),[4,3,2],self.p)
        self.assertEqual(s.strategy.window,2)
    def test_frozen_holdout(self):
        s=select_liquidity(self.t,[2,3],self.p)
        r=evaluate_liquidity(s,self.t,self.h,expected_digest=s.digest)
        self.assertEqual(r.candidate.equity[0],1000)
        self.assertEqual(r.candidate,execute(self.h,s.strategy,self.p))
        alt=replace(self.h,candles=self.h.candles[:-1]+(replace(self.h.candles[-1],volume=D(0)),))
        b=evaluate_liquidity(s,self.t,alt,expected_digest=s.digest)
        self.assertEqual(r.selection,b.selection)
        self.assertEqual(r.candidate.equity[:-1],b.candidate.equity[:-1])
        self.assertNotEqual(r.holdout_digest,b.holdout_digest)
    def test_reject_tampering(self):
        s=select_liquidity(self.t,[2,3],self.p)
        for bad in (replace(s,engine="a01"),replace(s,initial_cash=D(500)),
                    replace(s,policy=policy()),replace(s,scores=s.scores[::-1])):
            with self.assertRaises(ValueError):
                evaluate_liquidity(bad,self.t,self.h,expected_digest=s.digest)
        with self.assertRaises(ValueError):
            evaluate_liquidity(s,self.t,self.h,expected_digest="0"*64)
        alt=replace(self.t,candles=self.t.candles[:-1]+(replace(self.t.candles[-1],volume=D(0)),))
        with self.assertRaises(ValueError):
            evaluate_liquidity(s,alt,self.h,expected_digest=s.digest)
    def test_chronological_checks(self):
        s=select_liquidity(self.t,[2,3],self.p)
        for bad in (self.t,replace(self.h,source="synthetic:other"),
                    replace(self.h,candles=self.h.candles[1:]),
                    replace(self.h,candles=self.h.candles[:3])):
            with self.assertRaises(ValueError):
                evaluate_liquidity(s,self.t,bad,expected_digest=s.digest)
    def test_walk_forward(self):
        data=series(list(range(10,29)),[100]*19)
        a=walk_forward_liquidity(data,[2,3],self.p,training_count=6,evaluation_count=6)
        self.assertEqual(len(a.folds),2)
        self.assertEqual(a.unused_tail_count,1)
        self.assertLess(a.folds[0].candidate.timestamps[-1],a.folds[1].candidate.timestamps[0])
        self.assertEqual([x.candidate.equity[0] for x in a.folds],[1000,1000])
        alt=replace(data,candles=data.candles[:12]+tuple(replace(c,volume=D(0)) for c in data.candles[12:]))
        b=walk_forward_liquidity(alt,[2,3],self.p,training_count=6,evaluation_count=6)
        self.assertEqual(a.folds[0],b.folds[0])
        self.assertEqual(a.folds[1].selection,b.folds[1].selection)
    def test_invalid_configuration(self):
        for windows in ([],[2,2],[True],list(range(2,19))):
            with self.assertRaises(ValueError):select_liquidity(self.t,windows,self.p)
        with self.assertRaises(ValueError):
            walk_forward_liquidity(self.t,[2],self.p,training_count=4,evaluation_count=3)
    def test_rational_metrics(self):
        r=compare_liquidity(self.h,Strategy("sma",2),self.p)["candidate"]
        m=analyze_liquidity(r)
        self.assertAlmostEqual(m.total_return,float(r.equity[-1]/r.equity[0]-1))
        self.assertEqual(m.observations,5)
        self.assertIs(type(r.equity[0]),F)
        with self.assertRaises(TypeError):analyze(r)
    def test_paired_metrics_and_policy_guard(self):
        d=series([100+i%7 for i in range(25)],[100]*25)
        r=compare_liquidity(d,Strategy("sma",3),self.p)
        a=paired_bootstrap_liquidity(r["candidate"],r["buy_hold"],block_length=3,resamples=500)
        self.assertEqual(a,paired_bootstrap_liquidity(r["candidate"],r["buy_hold"],block_length=3,resamples=500))
        z=paired_bootstrap_liquidity(r["cash"],r["cash"],block_length=3,resamples=500)
        self.assertEqual((z.mean_difference,z.lower,z.upper),(0,0,0))
        for bad in (replace(r["buy_hold"],policy=policy()),replace(r["buy_hold"],data_digest="0"*64)):
            with self.assertRaises(ValueError):
                paired_bootstrap_liquidity(r["candidate"],bad,block_length=3,resamples=500)
    def test_invalid_rational_marks(self):
        r=execute(self.h,Strategy("cash"),self.p)
        for value in (F(0),F(-1),D(1000),F(2**8193)):
            with self.assertRaises(ValueError):
                analyze_liquidity(replace(r,equity=(value,)+r.equity[1:]))

    def test_execution_policy_changes_training_selection(self):
        from aureon.evaluation import select_training
        data=series([92,81,90,106,105,108,111,107,104,94,96,104],
                    [23,49,27,24,7,49,0,10,45,18,7,15])
        reference=select_training(data,[2,3,4],fee_rate="0.001")
        alternative=select_liquidity(data,[2,3,4],self.p)
        self.assertEqual(reference.strategy.window,4)
        self.assertEqual(alternative.strategy.window,2)

    def test_selection_rejects_recomputed_score_claim(self):
        s=select_liquidity(self.t,[2,3],self.p)
        forged=replace(s,scores=(replace(s.scores[0],final_equity=F(10**6)),s.scores[1]))
        with self.assertRaisesRegex(ValueError,"training replay"):
            evaluate_liquidity(forged,self.t,self.h,expected_digest=s.digest)

    def test_cash_and_input_limits(self):
        for capital in (0,-1,"NaN",True):
            with self.subTest(capital=capital),self.assertRaises((ValueError,TypeError)):
                select_liquidity(self.t,[2],self.p,initial_cash=capital)
        for data in (replace(self.t,candles=()),series([10]*513,[10]*513)):
            with self.assertRaises(ValueError):
                select_liquidity(data,[2],self.p)
        with self.assertRaises(ValueError):
            walk_forward_liquidity(series([10]*60,[10]*60),[2],self.p,
                                   training_count=3,evaluation_count=3)
        with self.assertRaisesRegex(ValueError,"work exceeds"):
            walk_forward_liquidity(series([10]*512,[10]*512),list(range(2,18)),self.p,
                                   training_count=224,evaluation_count=18)

    def test_empty_and_changed_instrument(self):
        s=select_liquidity(self.t,[2,3],self.p)
        for h in (replace(self.h,candles=()),replace(self.h,instrument="OTHER")):
            with self.assertRaises(ValueError):
                evaluate_liquidity(s,self.t,h,expected_digest=s.digest)

    def test_holdout_digest_is_dataset_only(self):
        a=select_liquidity(self.t,[2,3],self.p)
        b=select_liquidity(self.t,[2,3],policy())
        ra=evaluate_liquidity(a,self.t,self.h,expected_digest=a.digest)
        rb=evaluate_liquidity(b,self.t,self.h,expected_digest=b.digest)
        self.assertNotEqual(a.digest,b.digest)
        self.assertEqual(ra.holdout_digest,rb.holdout_digest)
