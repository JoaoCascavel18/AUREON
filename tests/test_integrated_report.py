import unittest
from dataclasses import replace
from aureon.backtest import Strategy
from aureon.liquidity_replay import freeze_liquidity_plan, append_liquidity_observation
from aureon.integrated_report import render_integrated_report
from test_integrated import split
from test_liquidity import policy,series

class IntegratedReportTests(unittest.TestCase):
    def setUp(self):
        self.data=series([10,11,12,13,14,15,16,17,14,13,12,11],[10]*12)
        self.h,self.f=split([10,11,12,13,14,15,16,17,14,13,12,11],[10]*12,6)
        self.p=policy(participation="0.2")
        self.plan=freeze_liquidity_plan(self.h,Strategy("sma",2),self.p)
        self.r=()
        for c in self.f.candles:
            self.r=append_liquidity_observation(self.plan,self.r,c,c.closed_at,
                expected_plan_digest=self.plan.digest,expected_head=self.r[-1].digest if self.r else self.plan.digest)
    def render(self,**kwargs):
        args=dict(training_count=6,evaluation_count=6,plan=self.plan,history=self.h,
                  receipts=self.r,expected_plan_digest=self.plan.digest,expected_head=self.r[-1].digest)
        args.update(kwargs)
        return render_integrated_report(self.data,[2,3],self.p,**args)
    def test_determinism_and_content(self):
        a=self.render()
        self.assertEqual(a,self.render())
        for s in ("SYNTHETIC ONLY","Liquidity-aware walk-forward","Matched historical",self.plan.digest,self.r[-1].digest,"NO_FILL"):
            self.assertIn(s,a)
        self.assertNotIn("<script",a)
        self.assertNotIn("https://",a)
        self.assertIn("style-src 'sha256-",a)
    def test_invalid_anchor(self):
        with self.assertRaises(ValueError):self.render(expected_head="0"*64)
    def test_incomplete_receipts(self):
        with self.assertRaises(ValueError):self.render(receipts=self.r[:-1],expected_head=self.r[-2].digest)

    def test_exact_equity_and_csp(self):
        from hashlib import sha256
        from base64 import b64encode
        from html.parser import HTMLParser
        html=self.render()
        css=html.split("<style>",1)[1].split("</style>",1)[0]
        self.assertIn("style-src 'sha256-"+b64encode(sha256(css.encode()).digest()).decode()+"'",html)
        self.assertIn("Exact final equity",html)
        self.assertIn("percentage points",html)
        class Parser(HTMLParser):
            def handle_starttag(self,tag,attrs):
                if tag=="script" or any(k in ("src","href","style","action") or k.startswith("on") for k,v in attrs):
                    raise AssertionError("unexpected active HTML")
        Parser().feed(html)

    def test_policy_mismatch(self):
        with self.assertRaisesRegex(ValueError,"same execution policy"):
            render_integrated_report(self.data,[2,3],policy(),training_count=6,evaluation_count=6,
                plan=self.plan,history=self.h,receipts=self.r,expected_plan_digest=self.plan.digest,expected_head=self.r[-1].digest)
