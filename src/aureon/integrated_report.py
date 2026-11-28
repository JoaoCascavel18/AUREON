"""Offline A11 report generated from replayed synthetic inputs, not supplied claims."""
from base64 import b64encode
from hashlib import sha256
from .integrated import walk_forward_liquidity, _policy_payload
from .liquidity_replay import audit_liquidity
from .metrics import analyze_liquidity
from .report import _fmt, _table, _chart

def render_integrated_report(series,windows,policy,*,training_count,evaluation_count,
                             plan,history,receipts,expected_plan_digest,expected_head):
    """Keep fold resets separate from equal-horizon prospective comparison."""
    if policy!=plan.policy:
        raise ValueError("report requires the same execution policy")
    a=audit_liquidity(plan,history,receipts,expected_plan_digest=expected_plan_digest,
                      expected_head=expected_head)
    w=walk_forward_liquidity(series,windows,policy,training_count=training_count,
                             evaluation_count=evaluation_count,initial_cash=plan.initial_cash)
    rows=[]
    for i,f in enumerate(w.folds,1):
        m=analyze_liquidity(f.candidate)
        rows.append((i,f.selection.strategy.window,f.candidate.timestamps[0].isoformat(),
                     f.candidate.timestamps[-1].isoformat(),_fmt(f.candidate.equity[-1]),
                     _fmt(f.cash.equity[-1]),_fmt(f.buy_hold.equity[-1]),
                     _fmt(m.max_drawdown,percent=True),_fmt(f.candidate.fees),f.selection.digest,f.holdout_digest))
    audit_rows=[]
    for label,r,ret in (("Historical",a.historical,a.historical_return),
                        ("Prospective replay",a.prospective,a.prospective_return)):
        audit_rows.append((label,r.data_digest,_fmt(ret,percent=True),_fmt(r.equity[-1]),str(r.equity[-1]),
                          _fmt(r.fees),_fmt(r.price_impact_cost),
                          *(sum(x.status==s for x in r.attempts) for s in ("FULL","PARTIAL","NO_FILL"))))
    css=("body{font:15px system-ui,sans-serif;color:#17233a;background:#f3f5f7;margin:0}"
         "main{max-width:1180px;margin:auto;padding:24px}section,header{background:white;border:1px solid #d5dce3;padding:20px;margin-bottom:16px;border-radius:10px}"
         "h1{font-size:28px}h2{font-size:20px}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}"
         "th,td{padding:9px;text-align:left;border-bottom:1px solid #d5dce3;overflow-wrap:anywhere}th{background:#eef2f6}"
         ".wrap{overflow-x:auto}.note{font-size:13px;color:#536278}.legend{display:flex;gap:18px}.c0{color:#007f85}.c1{color:#64748b}svg{width:100%;height:auto}")
    digest=b64encode(sha256(css.encode()).digest()).decode()
    csp="default-src 'none'; style-src 'sha256-"+digest+"'; base-uri 'none'; form-action 'none'"
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="'+csp+'"><title>AUREON | Integrated synthetic research</title><style>'+css+'</style></head>'
            '<body><main><header><h1>AUREON integrated research</h1><p><strong>SYNTHETIC ONLY.</strong> No real-market evidence or independent financial certification.</p></header>'
            '<section><h2>Frozen execution policy</h2><div class="wrap">'+_table(("Parameter","Value"),list(_policy_payload(plan.policy).items())+
            [("Engine",plan.engine),("Capital",_fmt(plan.initial_cash)),("Plan SHA-256",a.plan_digest),("Receipt head SHA-256",a.head)])+'</div></section>'
            '<section><h2>Liquidity-aware walk-forward</h2><p>Each fold independently resets capital. No compounding. Unused tail: '+str(w.unused_tail_count)+'.</p><div class="wrap">'
            +_table(("Fold","SMA window","First mark UTC","Last mark UTC","Candidate","Cash","Buy & hold","Drawdown","Fees","Selection SHA-256","Holdout data SHA-256"),rows)+'</div></section>'
            '<section><h2>Matched historical and modeled prospective audit</h2>'
            +_chart([("Historical",a.historical.equity),("Prospective replay",a.prospective.equity)],"Independent equal-horizon marked equity")+
            '<div class="wrap">'+_table(("Period","Data SHA-256","Return","Final equity (rounded)","Exact final equity","Fees","Adverse price cost","FULL","PARTIAL","NO_FILL"),audit_rows)+'</div>'
            '<p>Return gap (prospective minus historical): '+_fmt(a.return_gap*100)+' percentage points.</p>'
            '<p class="note">Same-input batch/prefix consistency verified with the same execution engine. The curve axis compares observation index, not shared calendar time. Walk-forward and audit are separate synthetic experiments; they need not share datasets or selection parameters.</p></section>'
            '<section><h2>Limitations</h2><p>Caller-provided anchors and modeled close timestamps do not authenticate data provenance, actual observation time, or independent preregistration. Reported decimal metrics are rounded; exact final equity is shown as a rational value. The meta CSP is not a browser sandbox. No durable journal or real trading.</p></section></main></body></html>')
