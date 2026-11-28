"""Offline A14 example with invented historical-format prices, never traded."""
from datetime import datetime,timedelta,timezone
from aureon.historical import HistoricalSource,HEADER,archive_historical_csv,verify_historical_archive

def main():
    start=datetime(2026,1,1,tzinfo=timezone.utc)
    dt=timedelta(minutes=15)
    rows=[]
    for i,price in enumerate(("100","103","105","98")):
        a=start+i*dt;b=a+dt
        rows.append(",".join((a.isoformat(),b.isoformat(),price,price,price,price,"20","")))
    raw=(HEADER+"\n"+"\n".join(rows)+"\n").encode("ascii")
    source=HistoricalSource("parser-fixture","https://example.invalid/data",start+5*dt,
        "quote/base","base","unadjusted","unknown","","Invented parser fixture; no real market data")
    manifest,anchor=archive_historical_csv(raw,instrument="FIXTURE",interval=dt,source=source)
    archive=verify_historical_archive(raw,manifest,expected_manifest_digest=anchor)
    print("INVENTED HISTORICAL-FORMAT FIXTURE; ARCHIVE ONLY")
    print("rows:",len(archive.series.candles))
    print("unknown publication timestamps:",sum(t is None for t in archive.published_at))
    print("raw SHA-256:",archive.raw_sha256)
    print("normalized SHA-256:",archive.normalized_sha256)
    print("manifest SHA-256:",archive.manifest_sha256)
    print("financial admission: BLOCKED")

if __name__=="__main__":main()
