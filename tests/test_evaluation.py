import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from aureon.data import Candle, validate_candles
from aureon.evaluation import dataset_digest, select_training, evaluate_holdout, walk_forward, _selection_digest

def series(prices, offset=0, source="synthetic:fixture"):
    start=datetime(2026,1,1,tzinfo=timezone.utc)
    dt=timedelta(minutes=15)
    return validate_candles([Candle(start+(offset+i)*dt,start+(offset+i+1)*dt,p,p,p,p,0)
                            for i,p in enumerate(prices)],
                           instrument="SYNTH",source=source,interval=dt)

class EvaluationTests(unittest.TestCase):
    def test_tie_break(self):
        plan=select_training(series([10]*6),[4,2,3],fee_rate=0)
        self.assertEqual(plan.strategy.window,2)
        self.assertEqual(tuple(x.strategy.window for x in plan.scores),(2,3,4))
    def test_training_selection_actual_ranking(self):
        plan=select_training(series([10,11,12,13,14,15]),[3,2],fee_rate=0)
        self.assertEqual(plan.strategy.window,2)
        self.assertGreater(plan.scores[0].final_equity,plan.scores[1].final_equity)
    def test_holdout_mutation_never_reranks(self):
        train=series([10,11,12,13,14,15])
        plan=select_training(train,[2,3],fee_rate=0)
        a=evaluate_holdout(plan,series([30,31,32,33,34],6))
        b=evaluate_holdout(plan,series([30,31,1,999,1],6))
        self.assertEqual(a.selection,b.selection)
        self.assertNotEqual(a.evaluation_digest,b.evaluation_digest)
        self.assertEqual(a.candidate.targets[:2],b.candidate.targets[:2])
        self.assertEqual(a.candidate.financial.equity[:2],b.candidate.financial.equity[:2])
    def test_overlap_gap_metadata_and_short(self):
        plan=select_training(series([10]*6),[2,3])
        for s in (series([10]*5,5),series([10]*5,7),
                  series([10]*5,6,"synthetic:other"),series([10]*2,6)):
            with self.subTest(s=s),self.assertRaises(ValueError):
                evaluate_holdout(plan,s)
    def test_digest_tampering(self):
        plan=select_training(series([10]*6),[2,3])
        with self.assertRaises(ValueError):
            evaluate_holdout(replace(plan,fee_rate=D("0.5")),series([10]*5,6))
    def test_digest_canonicalization(self):
        self.assertEqual(dataset_digest(series(["10.00","11.0"])),dataset_digest(series([10,11])))
        self.assertNotEqual(dataset_digest(series([10,11])),dataset_digest(series([10,12])))
        self.assertNotEqual(dataset_digest(series([10,11])),dataset_digest(series([10,11],1)))
    def test_walk_forward(self):
        wf=walk_forward(series(list(range(10,27))),[2,3],training_count=6,evaluation_count=5,fee_rate=0)
        self.assertEqual(len(wf.folds),2)
        self.assertEqual(wf.unused_tail_count,1)
        self.assertEqual([x.selection.training_count for x in wf.folds],[6,11])
        for f in wf.folds:
            self.assertEqual(f.candidate.financial.equity[0],D(1000))
            self.assertEqual(f.cash.financial.equity[-1],D(1000))
            self.assertEqual(f.candidate.timestamps,f.buy_hold.timestamps)
            self.assertGreater(f.candidate.timestamps[0],f.selection.training_end)
        self.assertLess(wf.folds[0].candidate.timestamps[-1],wf.folds[1].candidate.timestamps[0])
    def test_walk_forward_future_mutation(self):
        prices=list(range(10,27))
        a=walk_forward(series(prices),[2,3],training_count=6,evaluation_count=5)
        b=walk_forward(series(prices[:11]+[100]*6),[2,3],training_count=6,evaluation_count=5)
        self.assertEqual(a.folds[0],b.folds[0])
        self.assertEqual(a.folds[1].selection,b.folds[1].selection)
    def test_invalid_configuration(self):
        for windows in ([],[2,2],[True],[1]):
            with self.assertRaises(ValueError): select_training(series([10]*6),windows)
        with self.assertRaises(ValueError): select_training(series([10]*3),[3])
        with self.assertRaises(ValueError): walk_forward(series([10]*8),[2],training_count=6,evaluation_count=3)
        with self.assertRaises(ValueError): select_training(series([10]*6),[2],fee_rate=1)
    def test_reject_non_synthetic(self):
        with self.assertRaises(ValueError):
            select_training(series([10]*6,source="provider"),[2])


    def test_inconsistent_selection_with_recomputed_hash(self):
        plan=select_training(series([10,11,12,13,14,15]),[2,3],fee_rate=0)
        forged=replace(plan,strategy=plan.scores[1].strategy)
        forged=replace(forged,selection_digest=_selection_digest(forged))
        with self.assertRaisesRegex(ValueError,"contradicts"):
            evaluate_holdout(forged,series([10]*5,6))

    def test_unsorted_scores_with_recomputed_hash(self):
        plan=select_training(series([10]*6),[2,3])
        forged=replace(plan,scores=tuple(reversed(plan.scores)))
        forged=replace(forged,selection_digest=_selection_digest(forged))
        with self.assertRaises(ValueError):
            evaluate_holdout(forged,series([10]*5,6))
