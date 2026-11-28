"""Offline, self-contained HTML report for synthetic AUREON experiments."""
from fractions import Fraction
from base64 import b64encode
from hashlib import sha256
from .data import CandleSeries
from html import escape
from math import isfinite
from .backtest import Strategy, compare
from .evaluation import _validated, dataset_digest
from .metrics import analyze
from .liquidity import ExecutionPolicy, sensitivity

COLORS=("#007f85","#64748b","#a64c14")
MAX_REPORT_BARS=512

def _fmt(value, *, percent=False):
    if value is None:
        return "Undefined"
    try:
        v=float(value)*(100 if percent else 1)
    except (OverflowError,ValueError) as exc:
        raise ValueError("metric outside report range") from exc
    if not isfinite(v):
        raise ValueError("metric outside report range")
    text=f"{v:,.4f}"
    return ("0.0000" if text=="-0.0000" else text) + ("%" if percent else "")

def _chart(curves,title):
    values=[tuple(map(Fraction,v)) for _,v in curves]
    n=len(values[0])
    if not n or any(len(v)!=n for v in values):
        raise ValueError("unaligned chart curves")
    lo=min(min(v) for v in values); hi=max(max(v) for v in values)
    def y(v):
        return 112 if lo==hi else 205-185*float((v-lo)/(hi-lo))
    lines=[]
    dashes=("none","7 4","2 4")
    for i,series in enumerate(values):
        pts=" ".join(f"{20+600*j/max(n-1,1):.2f},{y(v):.2f}" for j,v in enumerate(series))
        color=COLORS[i]
        lines.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="2.5" stroke-dasharray="{dashes[i]}"/>')
        if n==1:
            lines.append(f'<circle cx="20" cy="{y(series[0]):.2f}" r="3" fill="{color}"/>')
    legend="".join(f'<span class="c{i}">{escape(label)}</span>' for i,(label,_) in enumerate(curves))
    return (f'<svg viewBox="0 0 640 225" role="img" aria-label="{escape(title)}"><title>{escape(title)}</title><desc>Marked equity curves in chronological order; line patterns distinguish series.</desc>'
            '<path d="M20 20 V205 H620" fill="none" stroke="#94a3b8"/>'
            + "".join(lines) + '</svg><p class="legend">'+legend+'</p>'
            + '<p class="note">Equity range: '+_fmt(lo)+' to '+_fmt(hi)+'; '+str(n)+' marks.</p>')

def _table(headers, rows):
    return '<table><thead><tr>'+''.join('<th scope="col">'+escape(str(h))+'</th>' for h in headers)+'</tr></thead><tbody>'+''.join(
        '<tr>'+''.join('<td>'+escape(str(v))+'</td>' for v in row)+'</tr>' for row in rows)+'</tbody></table>'

def render_report(series, strategy: Strategy, *, initial_cash="1000", fee_rate="0.001") -> str:
    """Recompute a bounded synthetic experiment; never read files or start a server."""
    if type(series) is not CandleSeries or type(series.candles) is not tuple:
        raise TypeError("CandleSeries with tuple of bars required")
    if len(series.candles)>MAX_REPORT_BARS:
        raise ValueError("report horizon exceeds reference limit")
    if any(type(x) is not str or len(x)>256 for x in (series.instrument,series.source)):
        raise ValueError("report metadata exceeds reference limits")
    if any(isinstance(x,str) and len(x)>128 for x in (initial_cash,fee_rate)):
        raise ValueError("report numeric input too long")
    s=_validated(series)
    runs=compare(s,strategy,initial_cash=initial_cash,fee_rate=fee_rate)
    labels=(("Candidate","candidate"),("Cash","cash"),("Buy & hold","buy_hold"))
    rows=[]
    for label,key in labels:
        result=runs[key]
        m=analyze(result)
        f=result.financial
        rows.append((label,_fmt(f.equity[-1]),_fmt(m.total_return,percent=True),
                     _fmt(m.max_drawdown,percent=True),_fmt(m.sample_period_volatility,percent=True),
                     _fmt(m.sharpe_period),_fmt(m.sortino_period),_fmt(f.fees),len(f.trades)))
    cases=(("Zero fee / modeled full participation",ExecutionPolicy(0,0,0,1,"0.01","0.01",0)),
           ("Moderate",ExecutionPolicy("0.001",10,5,"0.2","0.01","0.01",5)),
           ("Stress",ExecutionPolicy("0.003",50,25,"0.05","0.01","0.01",5)))
    liquid=sensitivity(s,strategy,[p for _,p in cases],initial_cash=initial_cash)
    costs=[]
    for (name,p),r in zip(cases,liquid,strict=True):
        counts=[sum(a.status==status for a in r.attempts) for status in ("FULL","PARTIAL","NO_FILL")]
        costs.append((name,_fmt(p.fee_rate,percent=True),_fmt(p.spread_bps),_fmt(p.slippage_bps),
                      _fmt(p.participation,percent=True),_fmt(r.equity[-1]),_fmt(r.fees),
                      _fmt(r.price_impact_cost),*counts))
    metadata=_table(("Field","Value"),[
        ("Instrument",s.instrument),("Source",s.source),("Strategy",strategy.name),
        ("Window",strategy.window),("Initial cash",_fmt(runs["cash"].financial.equity[0])),
        ("Reference fee rate",_fmt(fee_rate,percent=True)),("Start UTC",s.candles[0].opened_at.isoformat()),
        ("End UTC",s.candles[-1].closed_at.isoformat()),("Bars",len(s.candles)),("Dataset SHA-256",dataset_digest(s))])
    html = ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">'
        '<title>AUREON | Synthetic research report</title><style>'
        'body{font:15px system-ui,sans-serif;background:#f3f5f7;color:#17233a;margin:0}main{max-width:1120px;margin:auto;padding:28px}'
        'header,section{background:white;border:1px solid #d5dce3;padding:22px;border-radius:12px;margin:0 0 18px}'
        'h1{font-size:30px;margin:0 0 8px}h2{font-size:20px;margin:0 0 12px}.note{color:#536278;font-size:13px}'
        '.warning{background:#fff5da;padding:12px;border-left:4px solid #a64c14}.table-wrap{overflow-x:auto}'
        'table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}th,td{text-align:left;padding:9px;border-bottom:1px solid #e3e7ed;overflow-wrap:anywhere}'
        'th{background:#eef2f6;font-size:13px}svg{display:block;width:100%;height:auto}.legend{display:flex;gap:20px;flex-wrap:wrap;font-weight:600}.c0{color:#007f85}.c1{color:#64748b}.c2{color:#a64c14}'
        '</style></head><body><main><header><h1>AUREON research report</h1>'
        '<p class="warning"><strong>SYNTHETIC ONLY.</strong> No empirical performance, live trading, or investment recommendation.</p>'
        '<p>Offline deterministic report. Marked equity, next-close model, independent runs.</p></header>'
        '<section><h2>Experiment metadata</h2><div class="table-wrap">'+metadata+'</div></section>'
        '<section><h2>Reference engine: equity and risk</h2>'
        +_chart([(label,runs[key].financial.equity) for label,key in labels],"Reference engine equity")+
        '<div class="table-wrap">'+_table(("Strategy","Final equity","Return","Max drawdown","Period volatility","Period Sharpe","Period Sortino","Fees","Fills"),rows)+'</div>'
        '<p class="note">Ratios use a zero target; undefined values are not replaced with zero. No annualization.</p></section>'
        '<section><h2>Alternative execution engine: sensitivity</h2>'
        +_chart([(name,r.equity) for (name,_),r in zip(cases,liquid,strict=True)],"Alternative execution sensitivity equity")+
        '<div class="table-wrap">'+_table(("Scenario","Fee","Spread bps","Slippage bps","Participation","Final equity","Fees","Adverse price cost","FULL","PARTIAL","NO_FILL"),costs)+'</div>'
        '<p class="note">Independent alternative A08 runs; not directly interchangeable with the reference engine. Zero fees still allow volume limits and tick/lot constraints. Costs can alter exposure. No market calibration.</p></section>'
        '<section><h2>Limitations</h2><p>Synthetic source labels are declarative; actual availability and provenance are not authenticated. No trusted external timestamps, real-time capture, order book, or independent certification. A05/A06 outputs are not included in this report.</p></section>'
        '</main></body></html>')

    css=html.split("<style>",1)[1].split("</style>",1)[0]
    digest=b64encode(sha256(css.encode("utf-8")).digest()).decode("ascii")
    return html.replace("style-src 'unsafe-inline'", "style-src 'sha256-"+digest+"'",1)
