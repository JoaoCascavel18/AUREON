import unittest
import json
from dataclasses import replace
from datetime import timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from aureon.provenance import (Provenance,create_bundle,verify_bundle,admit_close_research,
                               MAX_ROWS,MAX_BYTES,_encode)
from aureon.evaluation import dataset_digest
from aureon.backtest import backtest,Strategy
from test_liquidity import series

class ProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.s=series([10,11,12,10],[20]*4)
        self.p=Provenance("fixture","1","synthetic quote/base","synthetic base","Generated test data")
        self.a=tuple(c.closed_at for c in self.s.candles)
        self.raw,self.anchor=create_bundle(self.s,self.p,self.a)
    def verify(self,raw=None,anchor=None):
        return verify_bundle(self.raw if raw is None else raw,
                             expected_manifest_digest=self.anchor if anchor is None else anchor)
    def test_roundtrip(self):
        b=self.verify()
        self.assertEqual((b.series,b.provenance,b.availability),(self.s,self.p,self.a))
        self.assertEqual(b.dataset_digest,dataset_digest(self.s))
        self.assertEqual((self.raw,self.anchor),create_bundle(b.series,b.provenance,b.availability))
        s=admit_close_research(self.raw,expected_manifest_digest=self.anchor)
        self.assertEqual(backtest(s,Strategy("sma",2)),backtest(self.s,Strategy("sma",2)))
    def test_decimal_normalization(self):
        s=replace(self.s,candles=tuple(replace(c,close=c.close.quantize(Decimal("0.00"))) for c in self.s.candles))
        self.assertEqual(create_bundle(s,self.p,self.a),(self.raw,self.anchor))
    def test_tampering(self):
        obj=json.loads(self.raw)
        obj["payload"]["rows"][1][6]="21"
        with self.assertRaisesRegex(ValueError,"payload digest"):self.verify(_encode(obj))
        obj=json.loads(self.raw)
        obj["manifest"]["provenance"]["generator"]="other"
        with self.assertRaisesRegex(ValueError,"anchor"):self.verify(_encode(obj))
        with self.assertRaises(ValueError):self.verify(anchor="0"*64)
    def test_recomputed_forgery_requires_new_anchor(self):
        raw,anchor=create_bundle(self.s,replace(self.p,rights_note="Different declaration"),self.a)
        with self.assertRaises(ValueError):self.verify(raw)
        self.assertNotEqual(anchor,self.anchor)
        self.assertEqual(self.verify(raw,anchor).provenance.rights_note,"Different declaration")
    def test_delayed_availability(self):
        p=replace(self.p,availability_mode="modeled_delay")
        a=tuple(t+timedelta(seconds=30) for t in self.a)
        raw,anchor=create_bundle(self.s,p,a)
        self.assertEqual(self.verify(raw,anchor).availability,a)
        with self.assertRaisesRegex(ValueError,"delayed data"):
            admit_close_research(raw,expected_manifest_digest=anchor)
        with self.assertRaises(ValueError):create_bundle(self.s,self.p,a)
    def test_early_missing_out_of_order(self):
        p=replace(self.p,availability_mode="modeled_delay")
        for a in (self.a[:-1],(self.a[0]-timedelta(seconds=1),)+self.a[1:],
                  (self.a[-1],)+self.a[1:],
                  (self.a[0].astimezone(timezone(timedelta(hours=1))),)+self.a[1:]):
            with self.assertRaises(ValueError):create_bundle(self.s,p,a)
    def test_real_data_rejected(self):
        with self.assertRaises(ValueError):create_bundle(replace(self.s,source="provider:real"),self.p,self.a)
    def test_noncanonical_encoding_and_duplicate(self):
        for raw in (b" "+self.raw,self.raw+b"\n",b'{"manifest":{},"manifest":{},"payload":{}}',
                    b'{"manifest":NaN,"payload":{}}',b'{"manifest":1.0,"payload":{}}'):
            with self.assertRaises(ValueError):self.verify(raw)
    def test_rehashed_inconsistent_metadata(self):
        obj=json.loads(self.raw);obj["manifest"]["row_count"]=3
        anchor=sha256(_encode(obj["manifest"])).hexdigest()
        with self.assertRaises(ValueError):self.verify(_encode(obj),anchor)
    def test_bounds_and_types(self):
        for raw in (b"",b"x"*(MAX_BYTES+1),bytearray(self.raw)):
            with self.assertRaises(ValueError):self.verify(raw)
        s=replace(self.s,candles=self.s.candles[:1]*(MAX_ROWS+1))
        with self.assertRaises(ValueError):create_bundle(s,self.p,self.a)
        for v in ("","x"*257,"\ninvalid",True):
            with self.assertRaises(ValueError):replace(self.p,generator=v)
    def test_candle_change_binds_data_and_manifest(self):
        s=replace(self.s,candles=self.s.candles[:-1]+(replace(self.s.candles[-1],volume=Decimal(21)),))
        raw,anchor=create_bundle(s,self.p,self.a)
        b=self.verify(raw,anchor)
        self.assertNotEqual(b.dataset_digest,dataset_digest(self.s))
        self.assertNotEqual(b.manifest_digest,self.anchor)

    def test_create_verify_interval_symmetry(self):
        from datetime import datetime
        from aureon.data import Candle,CandleSeries
        start=datetime(1970,1,1,tzinfo=timezone.utc)
        for days in (1000,1001):
            dt=timedelta(days=days)
            s=CandleSeries("SYNTH","synthetic:interval",dt,
                           (Candle(start,start+dt,Decimal(10),Decimal(10),Decimal(10),Decimal(10),Decimal(0)),))
            if days==1000:
                raw,anchor=create_bundle(s,self.p,(start+dt,))
                self.assertEqual(self.verify(raw,anchor).series,s)
            else:
                with self.assertRaises(ValueError):create_bundle(s,self.p,(start+dt,))

    def test_nested_and_invalid_shape_rejected(self):
        obj=json.loads(self.raw)
        obj["payload"]["rows"][0][2]=["10"]
        with self.assertRaises(ValueError):self.verify(_encode(obj))
        obj=json.loads(self.raw);obj["manifest"]["start"]=["2026"]
        with self.assertRaises(ValueError):self.verify(_encode(obj))
        with self.assertRaises(ValueError):self.verify(b"["*5000+b"]"*5000)

    def test_fixed_canonical_hashes(self):
        b=self.verify()
        self.assertEqual(sha256(self.raw).hexdigest(),"bdd8c7a7cce08eec20eb865ebdc47b588e64f7019ee0b8281abd6ededce7be4a")
        self.assertEqual(self.anchor,"ad240ae8cc03f67f7e4af466704bf34523403f71030f71eaa09a69292766ab33")
        self.assertEqual(b.payload_digest,"b0cbd4806f60197c52c92097beb93f8f464a33b4796cc63068d91fad251d8ab8")
        self.assertEqual(b.dataset_digest,"33711bd32744e58eb647f4266a92c835532f60a35531f33213906394fcc947a7")

    def test_extreme_decimal_roundtrip(self):
        for price in (Decimal("1E-24"),Decimal("1E+24"),Decimal("1.234567890123456789012345678")):
            s=replace(self.s,candles=tuple(replace(c,open=price,high=price,low=price,close=price) for c in self.s.candles))
            raw,anchor=create_bundle(s,self.p,self.a)
            self.assertEqual(self.verify(raw,anchor).series,s)

    def test_maximum_rows_and_noncanonical_utc(self):
        s=series([10]*MAX_ROWS,[20]*MAX_ROWS)
        a=tuple(c.closed_at for c in s.candles)
        raw,anchor=create_bundle(s,self.p,a)
        self.assertEqual(len(self.verify(raw,anchor).series.candles),MAX_ROWS)
        named=timezone(timedelta(0),"custom UTC")
        with self.assertRaises(ValueError):
            create_bundle(self.s,self.p,tuple(t.astimezone(named) for t in self.a))
