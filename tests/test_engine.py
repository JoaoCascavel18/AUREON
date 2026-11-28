import unittest
from decimal import Decimal as D
from aureon import simulate

class ReferenceEngineTests(unittest.TestCase):
    def test_cash(self):
        r = simulate([10, 20, 5], [False]*3)
        self.assertEqual(r.equity, (D(1000),)*3)
        self.assertEqual(r.trades, ())

    def test_next_observation(self):
        r = simulate([10, 20, 30], [True, False, False], fee_rate=0)
        self.assertEqual([(t.signal_index,t.fill_index,t.side) for t in r.trades],
                         [(0,1,"BUY"),(1,2,"SELL")])
        self.assertEqual(r.equity, (D(1000),D(1000),D(1500)))

    def test_no_terminal_fill(self):
        self.assertFalse(simulate([10, 20], [False, True]).trades)

    def test_one_observation(self):
        self.assertEqual(simulate([10], [True]).equity, (D(1000),))

    def test_costs(self):
        r = simulate([100,100,100], [True,False,False], initial_cash=110,
                     fee_rate="0.1")
        self.assertEqual(r.cash, D(90))
        self.assertEqual(r.fees, D(20))

    def test_no_forced_liquidation(self):
        r = simulate([10,20,30], [True]*3, fee_rate=0)
        self.assertEqual(len(r.trades),1)
        self.assertEqual(r.quantity,D(50))
        self.assertEqual(r.equity[-1],D(1500))

    def test_prefix_invariance(self):
        p=[10,20,30,40]; s=[True,False,True,False]
        full=simulate(p,s)
        prefix=simulate(p[:3],s[:3])
        self.assertEqual(prefix.equity,full.equity[:3])
        self.assertEqual(prefix.trades,tuple(t for t in full.trades if t.fill_index<3))

    def test_determinism(self):
        self.assertEqual(simulate([7,13,9],[True,False,True]),
                         simulate([7,13,9],[True,False,True]))

    def test_validation(self):
        for p,s in [([],[]),([1],[]),([0],[True]),(["NaN"],[False])]:
            with self.subTest(p=p,s=s), self.assertRaises(ValueError):
                simulate(p,s)
        with self.assertRaises(TypeError): simulate([1],[1])
        with self.assertRaises(ValueError): simulate([1],[True],fee_rate=1)

if __name__ == "__main__":
    unittest.main()
