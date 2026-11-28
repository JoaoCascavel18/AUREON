import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from aureon.data import Candle, validate_candles

class DataTests(unittest.TestCase):
    def setUp(self):
        self.t=datetime(2026,1,1,tzinfo=timezone.utc)
        self.dt=timedelta(minutes=15)
        self.a=Candle(self.t,self.t+self.dt,"10","12","9","11","0")
        self.b=replace(self.a,opened_at=self.t+self.dt,closed_at=self.t+2*self.dt)
    def validate(self, rows, **kw):
        params=dict(instrument="SYNTH",source="synthetic fixture",interval=self.dt)
        params.update(kw)
        return validate_candles(rows,**params)
    def test_normalization(self):
        x=self.validate([self.a,self.b])
        self.assertEqual(len(x.candles),2)
        self.assertEqual(x.candles[0].close,Decimal(11))
        self.assertIs(x.candles[0].opened_at.tzinfo,timezone.utc)
    def test_timezone_conversion(self):
        tz=timezone(timedelta(hours=2))
        a=replace(self.a,opened_at=self.a.opened_at.astimezone(tz),
                  closed_at=self.a.closed_at.astimezone(tz))
        self.assertEqual(self.validate([a]),self.validate([self.a]))
    def test_naive_timestamp(self):
        with self.assertRaises(ValueError):
            self.validate([replace(self.a,opened_at=self.t.replace(tzinfo=None))])
    def test_gaps_duplicates_overlap(self):
        for rows in ([self.b,self.a],[self.a,self.a],
                     [self.a,replace(self.b,opened_at=self.t+2*self.dt,
                                     closed_at=self.t+3*self.dt)],
                     [self.a,replace(self.b,opened_at=self.t+self.dt/2,
                                     closed_at=self.t+3*self.dt/2)]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.validate(rows)
    def test_duration(self):
        with self.assertRaises(ValueError):
            self.validate([replace(self.a,closed_at=self.t+2*self.dt)])
    def test_ohlcv(self):
        for kw in (dict(high="9"),dict(low="12"),dict(open="0"),
                   dict(volume="-1"),dict(close="NaN"),dict(high="Infinity")):
            with self.subTest(kw=kw),self.assertRaises(ValueError):
                self.validate([replace(self.a,**kw)])
    def test_numeric_type(self):
        for x in (True,10.5):
            with self.assertRaises(TypeError):
                self.validate([replace(self.a,close=x)])
    def test_metadata(self):
        for kw in (dict(instrument=""),dict(source=" "),dict(interval=timedelta(0))):
            with self.assertRaises(ValueError):
                self.validate([self.a],**kw)
    def test_empty(self):
        with self.assertRaises(ValueError):
            self.validate([])


    def test_grid_anchor(self):
        shift=timedelta(seconds=1)
        with self.assertRaises(ValueError):
            self.validate([replace(self.a,opened_at=self.a.opened_at+shift,
                                   closed_at=self.a.closed_at+shift)])

    def test_shared_numeric_domain(self):
        for v in ("1_0"," 1","1e3",Decimal("1E-999999999")):
            with self.subTest(v=v), self.assertRaises(ValueError):
                self.validate([replace(self.a,open=v)])
