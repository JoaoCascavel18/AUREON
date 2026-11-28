"""Deterministic, next-observation long/cash reference simulator."""
from dataclasses import dataclass
from decimal import (Context, Decimal, DivisionByZero, InvalidOperation, Overflow,
                     ROUND_CEILING, ROUND_DOWN, ROUND_HALF_EVEN, localcontext)
import re
from collections.abc import Sequence

D = Decimal

@dataclass(frozen=True)
class Trade:
    signal_index: int
    fill_index: int
    side: str
    price: Decimal
    quantity: Decimal
    fee: Decimal

@dataclass(frozen=True)
class Result:
    equity: tuple[Decimal, ...]
    cash: Decimal
    quantity: Decimal
    fees: Decimal
    trades: tuple[Trade, ...]

def _decimal(value: str | int | Decimal) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        raise TypeError("use Decimal, integer or decimal string")
    if isinstance(value, str) and not re.fullmatch(r"-?(?:0|[1-9][0-9]*)(?:[.][0-9]+)?", value):
        raise ValueError("plain decimal string required")
    result = D(value)
    if not result.is_finite():
        raise ValueError("nonfinite numeric input")
    if len(result.as_tuple().digits) > 28 or not -28 <= result.as_tuple().exponent <= 28:
        raise ValueError("numeric input outside reference precision domain")
    if result and not -24 <= result.adjusted() <= 24:
        raise ValueError("numeric input outside reference magnitude domain")
    return result

def simulate(prices: Sequence[str | int | Decimal],
             targets: Sequence[bool], *,
             initial_cash: str | int | Decimal = "1000",
             fee_rate: str | int | Decimal = "0.001") -> Result:
    """Target at index i may execute only at close i+1. True means long."""
    if isinstance(prices, (str, bytes, bytearray)):
        raise TypeError("prices must be a sequence of numeric values")
    if len(prices) != len(targets) or not prices:
        raise ValueError("nonempty aligned prices and targets required")
    if any(type(t) is not bool for t in targets):
        raise TypeError("targets must be boolean")
    ps = tuple(_decimal(p) for p in prices)
    cash = _decimal(initial_cash)
    rate = _decimal(fee_rate)
    if cash <= 0 or any(p <= 0 for p in ps) or not D(0) <= rate < D(1):
        raise ValueError("invalid cash, price or fee rate")
    with localcontext(Context(prec=40, rounding=ROUND_HALF_EVEN,
                              Emin=-999999, Emax=999999, capitals=1, clamp=0,
                              flags=[], traps=[InvalidOperation, DivisionByZero, Overflow])):
        quantity = D(0)
        fees = D(0)
        equity = []
        trades = []
        for i, price in enumerate(ps):
            if i:
                desired = targets[i-1]
                if desired and quantity == 0:
                    # An upward-rounded denominator bounds the unit cost.
                    with localcontext() as buy_ctx:
                        buy_ctx.rounding = ROUND_CEILING
                        unit_cost = price * (1 + rate)
                        buy_ctx.rounding = ROUND_DOWN
                        quantity = cash / unit_cost
                    # Separately rounded notional and fee may still sum above
                    # the cash balance by a rounding unit. Reduce quantity,
                    # never manufacture cash or silently waive fees.
                    for _ in range(8):
                        notional = quantity * price
                        fee = notional * rate
                        total = notional + fee
                        if total <= cash:
                            break
                        quantity = quantity.next_minus()
                    else:
                        raise ArithmeticError("cannot represent affordable purchase")
                    if quantity <= 0 or notional <= 0:
                        raise ArithmeticError("purchase below numeric precision")
                    cash -= total
                    fees += fee
                    trades.append(Trade(i-1, i, "BUY", price, quantity, fee))
                elif not desired and quantity > 0:
                    notional = quantity * price
                    fee = notional * rate
                    cash += notional - fee
                    fees += fee
                    trades.append(Trade(i-1, i, "SELL", price, quantity, fee))
                    quantity = D(0)
            equity.append(cash + quantity * price)
        return Result(tuple(equity), cash, quantity, fees, tuple(trades))
