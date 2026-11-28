import unittest
from dataclasses import replace
from datetime import datetime,timedelta,timezone
from hashlib import sha256
import json
from aureon.historical import HistoricalSource,archive_historical_csv,verify_historical_archive,HEADER,MAX_ROWS,MAX_RAW_BYTES
from aureon.provenance import _encode,Provenance,create_bundle
from aureon.backtest import backtest,Strategy
from aureon.liquidity import execute,ExecutionPolicy
from aureon.evaluation import dataset_digest

def fixture(n=4):
    t=datetime(2026,1,1,tzinfo=timezone.utc);dt=timedelta(minutes=15)
    rows=[]
    for i in range(n):
        start=t+i*dt;end=start+dt
        p=str(100+i)
        rows.append(",".join([start.isoformat(),end.isoformat(),p,p,p,p,"20",
                              (end+timedelta(seconds=30)).isoformat() if i%2 else ""]))
    raw=(HEADER+"\n"+"\n".join(rows)+"\n").encode()
    source=HistoricalSource("fixture-provider","https://example.invalid/data",t+(n+1)*dt,
                            "quote/base","base","unadjusted","unknown","","Generated parser fixture; no real source")
    return raw,source,dt

class HistoricalTests(unittest.TestCase):
    def setUp(self):
        self.raw,self.s,self.dt=fixture()
        self.m,self.a=archive_historical_csv(self.raw,instrument="FIXTURE",interval=self.dt,source=self.s)
    def verify(self,raw=None,manifest=None,anchor=None):
        return verify_historical_archive(self.raw if raw is None else raw,self.m if manifest is None else manifest,
                                  expected_manifest_digest=self.a if anchor is None else anchor)
    def create(self,raw=None,source=None):
        return archive_historical_csv(self.raw if raw is None else raw,instrument="FIXTURE",interval=self.dt,
                                      source=self.s if source is None else source)
    def test_roundtrip_unknown_publication(self):
        a=self.verify()
        self.assertEqual(a.raw_bytes,self.raw)
        self.assertEqual(a.source,self.s)
        self.assertEqual(a.raw_sha256,sha256(self.raw).hexdigest())
        self.assertEqual(a.manifest_sha256,self.a)
        self.assertIsNone(a.published_at[0])
        self.assertEqual(a.published_at[1],a.series.candles[1].closed_at+timedelta(seconds=30))
        self.assertEqual(a.series.source,"historical:fixture-provider")
    def test_historical_cannot_enter_synthetic_interfaces(self):
        a=self.verify()
        with self.assertRaises(ValueError):backtest(a.series,Strategy("cash"))
        with self.assertRaises(ValueError):execute(a.series,Strategy("cash"),ExecutionPolicy())
        with self.assertRaises(ValueError):dataset_digest(a.series)
        p=Provenance("fixture","1","quote","base","fixture")
        with self.assertRaises(ValueError):create_bundle(a.series,p,tuple(c.closed_at for c in a.series.candles))
    def test_raw_tamper(self):
        with self.assertRaisesRegex(ValueError,"raw file"):
            self.verify(raw=self.raw.replace(b",20,",b",21,",1))
    def test_anchor_tamper(self):
        with self.assertRaisesRegex(ValueError,"anchor"):
            self.verify(manifest=self.m+b" ")
        with self.assertRaises(ValueError):self.verify(anchor="0"*64)
    def test_rehashed_false_metadata(self):
        m=json.loads(self.m)
        for key,val in (("row_count",3),("known_publication_count",4),("normalized_sha256","0"*64)):
            b=_encode({**m,key:val})
            with self.assertRaisesRegex(ValueError,"reconstruction"):
                self.verify(manifest=b,anchor=sha256(b).hexdigest())
    def test_raw_representation_preserved(self):
        raw=self.raw.replace(b"\n",b"\r\n")
        m,a=self.create(raw)
        b=self.verify(raw,m,a)
        self.assertNotEqual(b.raw_sha256,self.verify().raw_sha256)
        self.assertEqual(b.normalized_sha256,self.verify().normalized_sha256)
    def test_invalid_csv(self):
        lines=self.raw.splitlines()
        for raw in (b"",b"x"*(MAX_RAW_BYTES+1),b"\xef\xbb\xbf"+self.raw,
                    self.raw.replace(b",20,",b",NaN,",1),
                    self.raw.replace(b",20,",b", 20,",1),
                    self.raw.replace(b",20,",b",\"20\",",1),
                    b"\n".join([lines[0],lines[1],lines[3]]),
                    b"\n".join([lines[0],lines[1],lines[1]]),
                    self.raw+b"\n"):
            with self.subTest(raw=raw[:64]),self.assertRaises(ValueError):self.create(raw)
    def test_publication_chronology(self):
        a=self.verify()
        t=a.published_at[1]
        for bad in (a.series.candles[1].closed_at-timedelta(seconds=1),self.s.retrieved_at+timedelta(seconds=1)):
            with self.assertRaises(ValueError):self.create(self.raw.replace(t.isoformat().encode(),bad.isoformat().encode()))
        with self.assertRaises(ValueError):
            self.create(source=replace(self.s,retrieved_at=a.series.candles[0].closed_at))
    def test_rights_and_url_declarations(self):
        for url in ("http://example.invalid/data","https://user:secret@example.invalid/data","https://example.invalid/data?token=x",
                    "https://example.invalid/data#x","https://example.invalid/a b"):
            with self.assertRaises(ValueError):replace(self.s,dataset_reference=url)
        with self.assertRaises(ValueError):replace(self.s,rights_status="declared_redistribution")
        source=replace(self.s,rights_status="declared_research_use",rights_reference="https://example.invalid/terms")
        m,a=self.create(source=source)
        self.assertEqual(self.verify(manifest=m,anchor=a).source.rights_status,"declared_research_use")
    def test_boundary_rows(self):
        raw,s,dt=fixture(MAX_ROWS)
        m,a=archive_historical_csv(raw,instrument="FIXTURE",interval=dt,source=s)
        self.assertEqual(len(self.verify(raw,m,a).series.candles),MAX_ROWS)
        raw,s,dt=fixture(MAX_ROWS+1)
        with self.assertRaises(ValueError):archive_historical_csv(raw,instrument="FIXTURE",interval=dt,source=s)
    def test_duplicate_manifest_keys(self):
        raw=b'{"schema":"x","schema":"y"}'
        with self.assertRaises(ValueError):self.verify(manifest=raw,anchor=sha256(raw).hexdigest())

    def test_fixed_hashes(self):
        a=self.verify()
        self.assertEqual(a.raw_sha256,"cb4b8a895dd8efcdb2db0bff3e86b362da6e9218b09494d5f70c7d23abf365f2")
        self.assertEqual(a.normalized_sha256,"49f3fb49405ed54d639dd3473f9b5cbab1f8b9dc0e339a827df2a8ccedf031f9")
        self.assertEqual(a.manifest_sha256,"f4bd51dbadd07715b49df9c5eb6f932251567450c787b2661395620b834ef1e7")

    def test_numeric_timestamp_and_order_boundaries(self):
        lines=self.raw.decode().splitlines();first=lines[1].split(",")
        for idx,value in ((2,"0"),(3,"99"),(6,"-1"),(6,"1"*29),(6,"1"+"0"*25),
                          (0,first[0].replace("+00:00","Z")),(1,first[1].replace("+00:00","+01:00"))):
            row=first.copy();row[idx]=value
            raw=("\n".join([lines[0],",".join(row),*lines[2:]])+"\n").encode()
            with self.subTest(idx=idx,value=value),self.assertRaises(ValueError):self.create(raw)
        raw=("\n".join([lines[0],lines[2],lines[1],*lines[3:]])+"\n").encode()
        with self.assertRaises(ValueError):self.create(raw)

    def test_normalized_decimal_equivalence(self):
        raw=self.raw.replace(b",100,100,100,100,20,",b",100.00,100.0,100.0,100.00,20.0,",1)
        self.assertNotEqual(raw,self.raw)
        m,a=self.create(raw)
        b=self.verify(raw,m,a)
        self.assertEqual(b.normalized_sha256,self.verify().normalized_sha256)
        self.assertNotEqual(b.raw_sha256,self.verify().raw_sha256)

    def test_reference_format_and_metadata_types(self):
        for url in ("https://example.invalid:bad/data","https://example.invalid:443/data",
                    "https://example.invalid/p;token=x","https://example.invalid/%41",
                    "https://localhost/data","https://127.0.0.1/data","https://[::1]/data",
                    "https://machine.local/data"):
            with self.subTest(url=url),self.assertRaises(ValueError):replace(self.s,dataset_reference=url)
        for kwargs in ({"rights_status":"licensed"},{"rights_reference":"http://example.invalid"},
                       {"retrieved_at":self.s.retrieved_at.replace(fold=1)}):
            with self.assertRaises(ValueError):replace(self.s,**kwargs)

    def test_manifest_shape_and_crossed_raw(self):
        m=json.loads(self.m)
        for b in (_encode({**m,"extra":True}),_encode({k:v for k,v in m.items() if k!="end"}),
                  _encode({**m,"interval_us":0}),_encode({**m,"source":{}}),b"{\"x\":1.0}"):
            with self.assertRaises(ValueError):self.verify(manifest=b,anchor=sha256(b).hexdigest())
        raw,_,_=fixture(5)
        with self.assertRaises(ValueError):self.verify(raw=raw)
