"""Synthetic A06 demonstration — not a real prospective experiment."""
from datetime import datetime, timedelta, timezone
from aureon.data import Candle, validate_candles
from aureon.backtest import Strategy
from aureon.prospective import freeze_plan, append_observation, audit

def make_series(prices, offset):
    start=datetime(2026,1,1,tzinfo=timezone.utc)
    dt=timedelta(minutes=15)
    return validate_candles([Candle(start+(offset+i)*dt,start+(offset+i+1)*dt,p,p,p,p,0)
                            for i,p in enumerate(prices)],instrument="SYNTH",
                           source="synthetic:a06-demo",interval=dt)

def main():
    historical=make_series([10,11,12,13,14,15],0)
    plan=freeze_plan(historical,Strategy("sma",2),fee_rate="0.001")
    expected=plan.digest
    modeled_future=make_series([15,16,15,14,13,12],6)
    records=()
    for c in modeled_future.candles:
        records=append_observation(plan,records,c,c.closed_at,expected_plan_digest=expected)
    result=audit(plan,historical,records,expected_plan_digest=expected,
                 expected_head=records[-1].digest)
    print("SYNTHETIC A06 — no real prospective observations")
    for name in ("historical_return","prospective_return","return_gap",
                 "historical_excess_buy_hold","prospective_excess_buy_hold"):
        print(f"{name}={100*float(getattr(result,name)):.4f}%")
    print("historical_fees=",round(result.historical_fees,4))
    print("prospective_fees=",round(result.prospective_fees,4))
    print("historical_fills=",result.historical_fills)
    print("prospective_fills=",result.prospective_fills)
    print("same_input_replay_matches=",result.same_input_replay_matches)

if __name__ == "__main__":
    main()
