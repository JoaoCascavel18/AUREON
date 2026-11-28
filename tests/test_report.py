import unittest
from dataclasses import replace
from html.parser import HTMLParser
from aureon.backtest import Strategy
from aureon.report import render_report, MAX_REPORT_BARS
from test_liquidity import series

class ReportTests(unittest.TestCase):
    def setUp(self):
        self.data=series([10,11,12,10,9,13],[100]*6)
    def test_self_contained_and_deterministic(self):
        a=render_report(self.data,Strategy("sma",2))
        self.assertEqual(a,render_report(self.data,Strategy("sma",2)))
        self.assertTrue(a.startswith("<!doctype html>"))
        for marker in ("SYNTHETIC ONLY","Dataset SHA-256","Max drawdown","NO_FILL","Undefined","Content-Security-Policy"):
            self.assertIn(marker,a)
        self.assertNotIn("<script",a)
        self.assertNotIn("https://",a)
        self.assertEqual(a.count("<svg"),2)
    def test_escape_untrusted_metadata(self):
        a=render_report(replace(self.data,instrument='<img src=x onerror=alert(1)>',
                                source='synthetic:<script>bad</script>'),Strategy("cash"))
        self.assertNotIn("<img",a)
        self.assertNotIn("<script",a)
        self.assertIn("&lt;img",a)
        self.assertIn("&lt;script&gt;",a)
    def test_flat_and_single_observation(self):
        for prices in ([10],[10,10,10]):
            a=render_report(series(prices,[0]*len(prices)),Strategy("cash"))
            self.assertNotIn("nan,",a.lower())
            self.assertNotIn("inf,",a.lower())
            self.assertIn("Undefined",a)
    def test_non_synthetic(self):
        with self.assertRaises(ValueError):
            render_report(replace(self.data,source="provider"),Strategy("cash"))
    def test_horizon_bound(self):
        s=series([10]*(MAX_REPORT_BARS+1),[0]*(MAX_REPORT_BARS+1))
        with self.assertRaisesRegex(ValueError,"horizon"):
            render_report(s,Strategy("cash"))


    def test_csp_style_hash(self):
        from hashlib import sha256
        from base64 import b64encode
        a=render_report(self.data,Strategy("cash"))
        css=a.split("<style>",1)[1].split("</style>",1)[0]
        digest=b64encode(sha256(css.encode()).digest()).decode()
        self.assertIn("style-src 'sha256-"+digest+"'",a)
        self.assertIn("default-src 'none'",a)
        self.assertNotIn("unsafe-inline",a)
        self.assertNotIn(' style="',a)

    def test_policy_separation(self):
        a=render_report(self.data,Strategy("sma",2),fee_rate="0.001")
        b=render_report(self.data,Strategy("sma",2),fee_rate="0.01")
        marker="<section><h2>Alternative execution engine: sensitivity"
        self.assertNotEqual(a.split(marker)[0],b.split(marker)[0])
        self.assertEqual(a.split(marker)[1],b.split(marker)[1])

    def test_metadata_numeric_and_exact_limit(self):
        with self.assertRaises(ValueError):
            render_report(replace(self.data,source="synthetic:"+"x"*257),Strategy("cash"))
        with self.assertRaises(ValueError):
            render_report(self.data,Strategy("cash"),initial_cash="1"*129)
        with self.assertRaises(ValueError):
            render_report(self.data,Strategy("cash"),fee_rate="1")
        s=series([10]*MAX_REPORT_BARS,[0]*MAX_REPORT_BARS)
        self.assertIn("512 marks",render_report(s,Strategy("cash")))
