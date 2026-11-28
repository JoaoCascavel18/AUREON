import unittest
from decimal import Decimal as D, DefaultContext, Inexact, localcontext, ROUND_UP
from random import Random
from aureon import simulate

class StressTests(unittest.TestCase):
    def test_seeded_scenarios(self):
        random = Random(20261128)
        for i in range(1000):
            p = [random.randrange(1, 100000) for _ in range(8)]
            targets = [bool(random.randrange(2)) for _ in p]
            with self.subTest(case=i):
                result = simulate(p, targets)
                self.assertGreaterEqual(result.cash, 0)
                self.assertGreaterEqual(result.quantity, 0)
                self.assertGreaterEqual(result.fees, 0)
                self.assertTrue(all(t.fill_index == t.signal_index+1 for t in result.trades))
                self.assertEqual(len(result.equity), len(p))

    def test_caller_decimal_context_independence(self):
        p = [7,13,9,15]
        targets = [True,False,True,False]
        expected = simulate(p,targets)
        with localcontext() as ctx:
            ctx.prec = 6
            ctx.rounding = ROUND_UP
            self.assertEqual(simulate(p,targets),expected)


    def test_decimal_rounding_affordability(self):
        price = "533143804768311.621"
        cash = "217757823587225.269"
        r = simulate([price, price], [True, False], initial_cash=cash,
                     fee_rate="0.683690931472")
        self.assertGreaterEqual(r.cash, 0)
        self.assertGreater(r.quantity, 0)
        self.assertEqual(len(r.trades), 1)

    def test_fractional_price_fee_stress(self):
        random = Random(81)
        for i in range(20000):
            p = D(random.randrange(1,10**18)).scaleb(-random.randrange(0,20))
            cash = D(random.randrange(1,10**18)).scaleb(-random.randrange(0,20))
            rate = D(random.randrange(1,10**12)).scaleb(-12)
            with self.subTest(case=i):
                r = simulate([p,p], [True,False], initial_cash=cash,fee_rate=rate)
                self.assertGreaterEqual(r.cash,0)
                self.assertGreater(r.quantity,0)


    def test_default_decimal_context_independence(self):
        p = [7,13,9,15]
        targets = [True,False,True,False]
        expected = simulate(p,targets)
        previous = DefaultContext.copy()
        try:
            DefaultContext.Emax = 2
            DefaultContext.traps[Inexact] = True
            self.assertEqual(simulate(p,targets),expected)
        finally:
            DefaultContext.Emax = previous.Emax
            DefaultContext.traps[Inexact] = previous.traps[Inexact]

    def test_strict_numeric_input(self):
        for v in ("1e3", " 1", "1_0", "1e999999", "0.00000000000000000000000001"):
            with self.subTest(v=v), self.assertRaises(ValueError):
                simulate([v],[False])
        with self.assertRaises(TypeError):
            simulate("123",[True,True,True])
