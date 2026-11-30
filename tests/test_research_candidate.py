import unittest
from dataclasses import replace
from fractions import Fraction as F
from decimal import Decimal
from aureon.backtest import Strategy,backtest
from aureon.liquidity import execute,ExecutionPolicy
from aureon.family import select_family,evaluate_family,walk_forward_family,drawdown
from aureon.portfolio import Sleeve,simulate_portfolio
from aureon.regimes import classify_regimes
from aureon.robustness import stress_strategy
from aureon.research_report import render_research_report
from test_liquidity import series

class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.s=series([100+i%7 for i in range(96)],[100]*96)
        self.t=replace(self.s,candles=self.s.candles[:48])
        self.h=replace(self.s,candles=self.s.candles[48:72])
        self.p=ExecutionPolicy()
        self.cs=tuple(Strategy(n,4) for n in ("sma","ema","rsi","donchian","momentum","mean_reversion","vol_trend"))
        self.sleeves=(Sleeve(self.s,Strategy("buy_hold"),"600"),Sleeve(replace(self.s,instrument="OTHER"),Strategy("cash"),"400"))
    def test_exact_family_scores(self):
        a=select_family(self.t,self.cs,self.p)
        self.assertEqual(a,select_family(self.t,self.cs[::-1],self.p))
        for x in a.scores:
            r=execute(self.t,x.strategy,self.p)
            self.assertEqual(x.final_equity,r.equity[-1])
            self.assertEqual(x.objective,x.final_equity/1000-1-drawdown(r.equity))
        self.assertEqual(a.winner,max(a.scores,key=lambda x:x.objective).strategy)
    def test_tie_and_invalid(self):
        s=series([100]*30,[0]*30)
        a=select_family(s,self.cs,self.p)
        self.assertEqual(a.winner.name,"donchian")
        for cs in ((),(self.cs[0],)*2,(Strategy("sma",129),)):
            with self.assertRaises(ValueError):select_family(self.t,cs,self.p)
    def test_holdout_integrity(self):
        a=select_family(self.t,self.cs,self.p)
        b=evaluate_family(a,self.t,self.h,expected_digest=a.digest)
        self.assertEqual(b.candidate.strategy,a.winner)
        self.assertEqual(b.cash.equity,(F(1000),)*24)
        with self.assertRaises(ValueError):evaluate_family(a,self.t,self.t,expected_digest=a.digest)
        with self.assertRaises(ValueError):evaluate_family(replace(a,winner=Strategy("cash")),self.t,self.h,expected_digest=a.digest)
        with self.assertRaises(ValueError):evaluate_family(a,self.t,self.h,expected_digest="0"*64)
    def test_walk_forward_causal(self):
        a,tail=walk_forward_family(self.s,self.cs,self.p,training_count=48,evaluation_count=24)
        self.assertEqual((len(a),tail),(2,0))
        changed=replace(self.s,candles=self.s.candles[:72]+tuple(replace(c,volume=Decimal(0)) for c in self.s.candles[72:]))
        b,_=walk_forward_family(changed,self.cs,self.p,training_count=48,evaluation_count=24)
        self.assertEqual(a[0],b[0]);self.assertEqual(a[1].selection,b[1].selection)
    def test_portfolio_accounting(self):
        a=simulate_portfolio(self.sleeves,self.p,quote_unit="SYNTH")
        self.assertEqual(a,simulate_portfolio(self.sleeves[::-1],self.p,quote_unit="SYNTH"))
        self.assertEqual(a.equity[0],1000)
        self.assertEqual(a.equity,tuple(sum(v,F(0)) for v in zip(*(x.equity for x in a.runs))))
        self.assertEqual(a.fees,sum(x.fees for x in a.runs))
        self.assertEqual(a.cash,sum(x.cash for x in a.runs))
    def test_portfolio_rejects_duplicate_and_unaligned(self):
        with self.assertRaises(ValueError):simulate_portfolio((self.sleeves[0],self.sleeves[0]),self.p,quote_unit="SYNTH")
        s=replace(self.sleeves[1].series,candles=self.s.candles[1:])
        with self.assertRaises(ValueError):simulate_portfolio((self.sleeves[0],replace(self.sleeves[1],series=s)),self.p,quote_unit="SYNTH")
    def test_regime_examples_and_prefix(self):
        s=series([100,101,102,103,150,151],[100]*6)
        self.assertEqual(classify_regimes(s,2),("warmup","warmup","uptrend","uptrend","high_volatility","high_volatility"))
        a=backtest(s,Strategy("vol_trend",2))
        self.assertEqual(a.targets,(False,False,True,True,False,False))
        for k in range(1,7):
            pre=replace(s,candles=s.candles[:k])
            self.assertEqual(classify_regimes(pre,2),classify_regimes(s,2)[:k])
            self.assertEqual(backtest(pre,Strategy("vol_trend",2)).targets,a.targets[:k])
    def test_stress_reproducibility(self):
        ps=(self.p,replace(self.p,fee_rate=Decimal("0.005")))
        a=stress_strategy(self.h,Strategy("cash"),ps)
        self.assertEqual(a,stress_strategy(self.h,Strategy("cash"),ps))
        self.assertEqual(a[0].final_equity,1000);self.assertEqual(a[0].fees,0)
        self.assertEqual(a[0].paired.observations,23)
        with self.assertRaises(ValueError):stress_strategy(self.h,Strategy("cash"),())
    def test_report_and_quarantine(self):
        kwargs=dict(training_count=48,evaluation_count=24,regime_window=4,quote_unit="SYNTH")
        html=render_research_report(self.s,self.cs,self.p,self.sleeves,(self.p,),**kwargs)
        self.assertEqual(html,render_research_report(self.s,self.cs,self.p,self.sleeves,(self.p,),**kwargs))
        for s in ("SYNTHETIC ONLY","Multi-family","Fixed independent","Regime diagnostics","400 resamples","sha256-"):
            self.assertIn(s,html)
        self.assertNotIn("<script",html)
        with self.assertRaises(ValueError):select_family(replace(self.t,source="historical:provider"),self.cs,self.p)

    def test_hash_and_forged_selection_types(self):
        a=select_family(self.t,self.cs,self.p)
        bad=replace(a,scores=(replace(a.scores[0],max_drawdown=0),)+a.scores[1:])
        with self.assertRaises(ValueError):evaluate_family(bad,self.t,self.h,expected_digest=a.digest)
        bad=replace(a,training_end=a.training_end.replace(fold=1))
        with self.assertRaises(ValueError):evaluate_family(bad,self.t,self.h,expected_digest=a.digest)
        with self.assertRaises(ValueError):evaluate_family(replace(a,digest="x"),self.t,self.h,expected_digest="x")
    def test_regime_threshold_exact_and_random_reference(self):
        from random import Random
        s=series(["100","102","104.04"],[100]*3)
        self.assertEqual(classify_regimes(s,2)[-1],"uptrend")
        rng=Random(17026)
        s=series([rng.randrange(90,111) for _ in range(72)],[100]*72)
        p=[F(c.close) for c in s.candles]
        for w in (2,4,20):
            expected=[]
            for i,v in enumerate(p):
                if i<w:expected.append("warmup");continue
                q=sum(((p[j]/p[j-1]-1)**2 for j in range(i-w+1,i+1)),F(0))
                expected.append("high_volatility" if q>w*F(1,2500) else "uptrend" if v>p[i-w] else "downtrend" if v<p[i-w] else "flat")
            self.assertEqual(classify_regimes(s,w),tuple(expected))
    def test_portfolio_all_cash_conservation_and_digest(self):
        sleeves=tuple(replace(x,strategy=Strategy("cash")) for x in self.sleeves)
        a=simulate_portfolio(sleeves,self.p,quote_unit="SYNTH")
        self.assertEqual(a.equity,(F(1000),)*96)
        self.assertEqual((a.cash,a.fees,a.impact),(F(1000),F(0),F(0)))
        self.assertNotEqual(a.digest,simulate_portfolio(sleeves,self.p,quote_unit="other").digest)
        self.assertNotEqual(a.digest,simulate_portfolio(sleeves,replace(self.p,fee_rate="0.005"),quote_unit="SYNTH").digest)
    def test_report_active_content_and_css_hash(self):
        from hashlib import sha256
        from base64 import b64encode
        from html.parser import HTMLParser
        html=render_research_report(self.s,self.cs,self.p,self.sleeves,(self.p,),training_count=48,evaluation_count=24,regime_window=4,quote_unit="SYNTH")
        css=html.split("<style>",1)[1].split("</style>",1)[0]
        self.assertIn("style-src 'sha256-"+b64encode(sha256(css.encode()).digest()).decode()+"'",html)
        class Parser(HTMLParser):
            def handle_starttag(self,tag,attrs):
                if tag=="script" or any(k in ("src","href","style","action") or k.startswith("on") for k,v in attrs):
                    raise AssertionError("unexpected active HTML")
        Parser().feed(html)
        with self.assertRaises(ValueError):
            render_research_report(self.s,self.cs,self.p,self.sleeves,(self.p,),training_count=48,evaluation_count=20,regime_window=4,quote_unit="SYNTH")

    def test_drawdown_domain(self):
        for values in ((),(F(0),),(F(1),F(-1)),(1,2),[F(1)]):
            with self.assertRaises(ValueError):drawdown(values)
        self.assertEqual(drawdown((F(100),F(120),F(90),F(150))),F(1,4))

    def test_dashboard_synthetic_gate_and_metadata(self):
        kwargs=dict(training_count=48,evaluation_count=24,regime_window=4,quote_unit="SYNTH")
        for bad in (replace(self.s,source="historical:provider"),replace(self.s,instrument="x"*257)):
            with self.assertRaises(ValueError):
                render_research_report(bad,self.cs,self.p,self.sleeves,(self.p,),**kwargs)
        for bad in (replace(self.sleeves[0].series,source="historical:provider"),
                    replace(self.sleeves[0].series,instrument="x"*257)):
            sleeves=(replace(self.sleeves[0],series=bad),self.sleeves[1])
            with self.assertRaises(ValueError):
                render_research_report(self.s,self.cs,self.p,sleeves,(self.p,),**kwargs)

    def test_stress_strategy_types(self):
        with self.assertRaises(TypeError):stress_strategy(self.h,"sma",(self.p,))
        s=Strategy("cash");object.__setattr__(s,"window",4)
        with self.assertRaises(ValueError):stress_strategy(self.h,s,(self.p,))
