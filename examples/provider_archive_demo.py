"""Invented provider-format records only; no provider acquisition or financial use."""
from datetime import datetime,timedelta,timezone
from aureon.historical import HistoricalSource
from aureon.provider_archive import archive_provider_csv,verify_provider_archive

def main():
    source=HistoricalSource("alphavantage","https://example.invalid/data",datetime(2026,1,1,tzinfo=timezone.utc),
                            "quote/share","shares","unadjusted","unknown","","Invented parser fixture")
    raw=b"timestamp,open,high,low,close,volume\n2025-01-03,100,105,95,101,20\n2025-01-06,101,106,96,102,21\n"
    manifest,anchor=archive_provider_csv(raw,profile="alphavantage_daily_v1",instrument="FIXTURE",interval=None,source=source)
    archive=verify_provider_archive(raw,manifest,expected_manifest_digest=anchor)
    print("INVENTED DATA; archive only:",len(archive.rows))
    print("Manifest SHA-256:",anchor)
    print("Financial admission: BLOCKED")

if __name__=="__main__":main()
