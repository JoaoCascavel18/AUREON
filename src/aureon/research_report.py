"""Offline research dashboard, recomputed from bounded synthetic inputs."""
from hashlib import sha256
from base64 import b64encode
from collections import Counter
from .family import walk_forward_family,drawdown
from .portfolio import Sleeve,simulate_portfolio
from .data import CandleSeries
from .regimes import classify_regimes
from .robustness import stress_strategy
from .report import _table,_chart,_fmt

def render_research_report(series,candidates,policy,sleeves,stress_policies,*,training_count,
                           evaluation_count,regime_window,quote_unit,initial_cash="1000"):
    if type(evaluation_count) is not int or evaluation_count<21:
        raise ValueError("dashboard bootstrap requires at least 21 evaluation bars")
    from .integrated import _series
    def check_metadata(s):
        if type(s) is not CandleSeries:
            raise TypeError("CandleSeries required")
        if any(type(x) is not str or len(x)>256 for x in (s.instrument,s.source)):
            raise ValueError("report metadata exceeds reference limits")
    check_metadata(series)
    if type(sleeves) is not tuple or not 1<=len(sleeves)<=8:
        raise ValueError("one to eight sleeves required")
    for sleeve in sleeves:
        if type(sleeve) is not Sleeve:raise TypeError("Sleeve required")
        check_metadata(sleeve.series)
    series=_series(series)
    folds,tail=walk_forward_family(series,candidates,policy,training_count=training_count,
                                  evaluation_count=evaluation_count,initial_cash=initial_cash)
    portfolio=simulate_portfolio(sleeves,policy,quote_unit=quote_unit)
    counts=Counter(classify_regimes(series,regime_window))
    # Stress the last frozen winner on its own holdout, never reselect from the stress results.
    last=folds[-1]
    from .evaluation import _slice
    end=training_count+(len(folds)-1)*evaluation_count
    holdout=_slice(series,end,end+evaluation_count)
    cases=stress_strategy(holdout,last.selection.winner,stress_policies,
                          initial_cash=initial_cash,block_length=3,resamples=400)
    css="body{font:15px system-ui,sans-serif;color:#17233a;background:#f3f5f7;margin:0}main{max-width:1180px;margin:auto;padding:24px}header,section{background:white;border:1px solid #d5dce3;padding:20px;margin-bottom:16px;border-radius:10px}h1{font-size:28px}h2{font-size:20px}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}th,td{text-align:left;padding:9px;border-bottom:1px solid #d5dce3;overflow-wrap:anywhere}th{background:#eef2f6}.wrap{overflow-x:auto}svg{width:100%;height:auto}.legend{display:flex;gap:12px}.note{font-size:13px;color:#536278}"
    csp="default-src 'none'; style-src 'sha256-"+b64encode(sha256(css.encode()).digest()).decode()+"'; base-uri 'none'; form-action 'none'"
    def section(title,body):
        return "<section><h2>"+title+'</h2><div class="wrap">'+body+"</div></section>"
    fold_rows=[(i,f.selection.winner.name,f.selection.winner.window,_fmt(f.candidate.equity[-1]),
                 _fmt(f.cash.equity[-1]),_fmt(f.buy_hold.equity[-1]),f.selection.digest,f.holdout_digest)
                for i,f in enumerate(folds,1)]
    p_rows=[(name,r.strategy.name,_fmt(r.equity[0]),_fmt(r.equity[-1]),_fmt(r.fees),r.data_digest)
            for name,r in zip(portfolio.instruments,portfolio.runs,strict=True)]
    stress_rows=[(_fmt(x.policy.fee_rate,percent=True),_fmt(x.policy.spread_bps),_fmt(x.policy.slippage_bps),_fmt(x.policy.participation,percent=True),
                  _fmt(x.final_equity),_fmt(x.drawdown,percent=True),x.full,x.partial,x.no_fill,
                  _fmt(x.paired.mean_difference,percent=True),_fmt(x.paired.lower,percent=True),_fmt(x.paired.upper,percent=True)) for x in cases]
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="'+csp+'"><title>AUREON research dashboard</title><style>'+css+'</style></head>'
            '<body><main><header><h1>AUREON research dashboard</h1><p><strong>SYNTHETIC ONLY.</strong> Separate experiments; not empirical evidence or investment advice.</p></header>'
            +section("Multi-family walk-forward",'<p>Independent cash and indicator-state resets; no training warm-up. Unused tail: '+str(tail)+'.</p>'+_table(("Fold","Winner","Window","Final equity","Cash","Buy & hold","Selection hash","Holdout hash"),fold_rows))
            +section("Fixed independent portfolio sleeves",_table(("Instrument","Strategy","Initial cash","Final equity","Fees","Data hash"),p_rows)
                     +_chart([("Aggregate marked equity",portfolio.equity)],"Aggregate sleeve equity")
                     +_table(("Field","Value"),[("Declared common quote unit",portfolio.quote_unit),("Portfolio digest",portfolio.digest),("Regime window",regime_window),
                      ("Drawdown",_fmt(drawdown(portfolio.equity),percent=True)),("Exact final equity",str(portfolio.equity[-1]))]))
            +section("Regime diagnostics (whole series)",_table(("Regime","Bars"),sorted(counts.items())))
            +section("Frozen last-fold winner: cost and resampling stress",_table(("Fee","Spread bps","Slippage bps","Participation","Final equity","Drawdown","FULL","PARTIAL","NO_FILL","Mean paired return difference","95% lower","95% upper"),stress_rows)
                     +'<p>Paired circular block bootstrap, 400 resamples; descriptive per-period arithmetic return difference versus buy & hold, not a probability of profit. No selection adjustment.</p>')
            +section("Limits","<p>Fixed sleeves have no shared cash, FX or rebalancing. Regimes use a fixed uncalibrated per-bar threshold. Historical provider archives remain quarantined. No authenticated provenance, trusted arrival, independent preregistration or actual market execution. No script or external resources.</p>")
            +'</main></body></html>')
