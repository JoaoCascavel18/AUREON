import unittest
from decimal import Decimal as D
from fractions import Fraction as F
from random import Random
from aureon import simulate

class ExtremeLedgerTests(unittest.TestCase):
    def test_seeded_extreme_ledger(self):
        rng = Random(882)
        for i in range(3000):
            p = [D(rng.randrange(1,10**12)).scaleb(rng.randrange(-24,13)) for _ in range(8)]
            initial = D(rng.randrange(1,10**12)).scaleb(rng.randrange(-24,13))
            rate = D(rng.randrange(0,10**12)).scaleb(-12)
            r = simulate(p, [bool(rng.randrange(2)) for _ in p],
                         initial_cash=initial, fee_rate=rate)
            cash, qty, fees, scale = F(initial), F(0), F(0), F(initial)
            for t in r.trades:
                q,price,fee = map(F,(t.quantity,t.price,t.fee))
                n = q*price
                fees += fee
                scale += abs(n)+fee
                if t.side == "BUY":
                    cash -= n+fee
                    qty += q
                else:
                    cash += n-fee
                    qty -= q
            with self.subTest(case=i):
                self.assertEqual(qty,F(r.quantity))
                self.assertGreaterEqual(r.cash,0)
                scale += abs(qty*F(p[-1]))
                tol = scale*F(1,10**35)
                self.assertLess(abs(cash-F(r.cash)),tol)
                self.assertLess(abs(fees-F(r.fees)),tol)
                self.assertLess(abs(cash+qty*F(p[-1])-F(r.equity[-1])),tol)
