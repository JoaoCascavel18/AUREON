import unittest
from dataclasses import replace
from datetime import datetime,timedelta,timezone,date
from hashlib import sha256
import json
from aureon.historical import HistoricalSource
from aureon.provider_archive import archive_provider_csv,verify_provider_archive,EPOCH,CHANGE
from aureon.provenance import _encode
from aureon.liquidity import execute,ExecutionPolicy
from aureon.backtest import Strategy

DT=timedelta(minutes=15)
def source(provider):
    return HistoricalSource(provider,"https://example.invalid/data",datetime(2026,1,1,tzinfo=timezone.utc),
                            "quote/base","base","unadjusted","unknown","","Invented format fixture")
def binance(start,scale,n=3):
    lines=[]
    for i in range(n):
        t=start+i*DT
        a=(t-EPOCH)//timedelta(microseconds=scale)
        b=(t+DT-EPOCH)//timedelta(microseconds=scale)-1
        lines.append(f"{a},100,105,95,101,20,{b},2000,12,10,1000,0")
    return ("\n".join(lines)+"\n").encode()
def kraken():
    a=(CHANGE-EPOCH)//timedelta(seconds=1)
    return (f"{a},100,105,95,101,20,12\n{a+900},101,106,96,102,21,13\n").encode()
DAILY=b"timestamp,open,high,low,close,volume\n2025-01-06,100,105,95,101,20\n2025-01-03,101,106,96,102,21\n"

class ProviderTests(unittest.TestCase):
    def make(self,raw,profile,interval,provider=None):
        provider=provider or profile.split("_")[0]
        m,h=archive_provider_csv(raw,profile=profile,instrument="FIXTURE",interval=interval,source=source(provider))
        a=verify_provider_archive(raw,m,expected_manifest_digest=h)
        self.assertEqual(a.raw_bytes,raw)
        return a,m,h
    def test_binance_eras(self):
        for start,scale,profile in ((CHANGE-DT*3,1000,"binance_spot_ms_v1"),(CHANGE,1,"binance_spot_us_v1")):
            a,_,_=self.make(binance(start,scale),profile,DT)
            self.assertEqual(a.rows[0].opened_at,start)
            self.assertEqual(a.rows[-1].closed_at,start+3*DT)
            self.assertIsNone(a.rows[0].session_date)
    def test_timestamp_unit_and_inclusive_close(self):
        with self.assertRaises(ValueError):self.make(binance(CHANGE,1000),"binance_spot_ms_v1",DT)
        raw=binance(CHANGE,1)
        cols=raw.splitlines()[0].split(b",");cols[6]=str(int(cols[6])+1).encode()
        with self.assertRaises(ValueError):self.make(b",".join(cols),"binance_spot_us_v1",DT)
    def test_kraken(self):
        a,_,_=self.make(kraken(),"kraken_ohlcvt_s_v1",DT)
        self.assertEqual(a.rows[0].opened_at,CHANGE)
        self.assertEqual(a.rows[-1].closed_at,CHANGE+2*DT)
    def test_kraken_gap_and_zero_trades(self):
        raw=kraken().replace(str((CHANGE-EPOCH)//timedelta(seconds=1)+900).encode(),
                              str((CHANGE-EPOCH)//timedelta(seconds=1)+1800).encode())
        with self.assertRaises(ValueError):self.make(raw,"kraken_ohlcvt_s_v1",DT)
        with self.assertRaises(ValueError):self.make(kraken().replace(b",12\n",b",0\n"),"kraken_ohlcvt_s_v1",DT)
    def test_equity_daily_no_invented_sessions(self):
        a,_,_=self.make(DAILY,"alphavantage_daily_v1",None)
        self.assertEqual(a.rows[0].session_date,date(2025,1,6))
        self.assertIsNone(a.rows[0].opened_at)
        self.assertIsNone(a.rows[0].closed_at)
        self.assertFalse(hasattr(a,"series"))
        with self.assertRaises(TypeError):execute(a,Strategy("cash"),ExecutionPolicy())
    def test_daily_malformed_and_duplicates(self):
        for raw in (DAILY.replace(b"2025-01-03",b"2025-01-06"),DAILY.replace(b"2025-01-03",b"2025-02-30"),b'{"Note":"rate limit"}',DAILY.replace(b",20\n",b",-20\n")):
            with self.assertRaises(ValueError):self.make(raw,"alphavantage_daily_v1",None)
        with self.assertRaises(ValueError):self.make(DAILY,"alphavantage_daily_v1",DT)
    def test_integrity(self):
        raw=binance(CHANGE,1);a,m,h=self.make(raw,"binance_spot_us_v1",DT)
        with self.assertRaises(ValueError):verify_provider_archive(raw+b"\n",m,expected_manifest_digest=h)
        with self.assertRaises(ValueError):verify_provider_archive(raw,m+b" ",expected_manifest_digest=h)
        obj=json.loads(m);obj["availability"]="known";bad=_encode(obj)
        with self.assertRaises(ValueError):verify_provider_archive(raw,bad,expected_manifest_digest=sha256(bad).hexdigest())
    def test_provider_adjustment_and_aux_fields(self):
        raw=binance(CHANGE,1)
        with self.assertRaises(ValueError):self.make(raw,"binance_spot_us_v1",DT,"kraken")
        with self.assertRaises(ValueError):self.make(raw.replace(b",12,10,",b",12,21,"),"binance_spot_us_v1",DT)
        with self.assertRaises(ValueError):archive_provider_csv(raw,profile="binance_spot_us_v1",instrument="FIXTURE",interval=DT,source=replace(source("binance"),adjustment="adjusted"))
    def test_raw_vs_normalized(self):
        raw=kraken();a,_,_=self.make(raw,"kraken_ohlcvt_s_v1",DT)
        b,_,_=self.make(raw.replace(b"\n",b"\r\n"),"kraken_ohlcvt_s_v1",DT)
        self.assertNotEqual(a.raw_sha256,b.raw_sha256)
        self.assertEqual(a.normalized_sha256,b.normalized_sha256)

    def test_fixed_manifest_hashes(self):
        for raw,profile,dt,expected in (
            (binance(CHANGE-DT*3,1000),"binance_spot_ms_v1",DT,"832c0c3f6e6193a55d1a50f4d15ad5f20b8176b63f475c51f5ab6d6cfebfde03"),
            (binance(CHANGE,1),"binance_spot_us_v1",DT,"808259a2c8a137c5eb39f554e325dfc9c4d89cdb146519c52e950884b6af1f03"),
            (kraken(),"kraken_ohlcvt_s_v1",DT,"70576637462c6209b4f4109989e7bf3b08e7a8ad68c82c7fe3e900216d00d7bf"),
            (DAILY,"alphavantage_daily_v1",None,"0a882963a05654cd18b55b4e52e742a470eeaf16eb9c80791234e4efe8ddf315")):
            self.assertEqual(self.make(raw,profile,dt)[2],expected)
    def test_row_limit_and_retrieval(self):
        self.assertEqual(len(self.make(binance(CHANGE,1,2048),"binance_spot_us_v1",DT)[0].rows),2048)
        with self.assertRaises(ValueError):self.make(binance(CHANGE,1,2049),"binance_spot_us_v1",DT)
        with self.assertRaises(ValueError):
            archive_provider_csv(binance(CHANGE,1),profile="binance_spot_us_v1",instrument="FIXTURE",
                interval=DT,source=replace(source("binance"),retrieved_at=CHANGE))
