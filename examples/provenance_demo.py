"""Create and verify a synthetic provenance bundle; no network or file writes."""
from datetime import datetime,timedelta,timezone
from aureon.data import Candle,validate_candles
from aureon.provenance import Provenance,create_bundle,verify_bundle,admit_close_research
from aureon.backtest import backtest,Strategy

def main():
    t=datetime(2026,1,1,tzinfo=timezone.utc);dt=timedelta(minutes=15)
    s=validate_candles([Candle(t+i*dt,t+(i+1)*dt,p,p,p,p,20)
                          for i,p in enumerate([100,103,105,98,96,101,104,102])],
                         instrument="SYNTH",source="synthetic:a13-demo",interval=dt)
    p=Provenance("fixed-example","1","synthetic quote/base","synthetic base",
                 "Original synthetic fixture, no provider data")
    raw,anchor=create_bundle(s,p,tuple(c.closed_at for c in s.candles))
    # For demonstration only; a real integrity workflow preserves the anchor separately.
    b=verify_bundle(raw,expected_manifest_digest=anchor)
    r=backtest(admit_close_research(raw,expected_manifest_digest=anchor),Strategy("sma",3))
    print("SYNTHETIC ONLY; modeled timestamps and declarative source")
    print("rows:",len(b.series.candles),"bytes:",len(raw))
    print("manifest SHA-256:",b.manifest_digest)
    print("dataset SHA-256:",b.dataset_digest)
    print("payload SHA-256:",b.payload_digest)
    print("final marked equity:",r.financial.equity[-1])

if __name__=="__main__":main()
