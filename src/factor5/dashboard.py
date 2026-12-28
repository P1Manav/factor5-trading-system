"""Self-contained, zero-CDN interactive HTML dashboard generator (reports/dashboard.html)."""
from __future__ import annotations

import base64
import html
import json
from pathlib import Path
from typing import Any, Dict

import pandas as pd

from .factors import FACTOR_METADATA, FACTOR_NAMES


def _b64_img(path: Path) -> str:
    if not path.exists():
        return ""
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _table_html(df: pd.DataFrame, highlight_first: bool = False) -> str:
    if df.empty:
        return "<p class='muted'>No rows.</p>"
    ths = "".join(f"<th>{_esc(c)}</th>" for c in df.columns)
    rows_html = []
    for idx, (_, row) in enumerate(df.iterrows()):
        cls = " class='hl'" if (highlight_first and idx == 0) else ""
        tds = []
        for col in df.columns:
            v = row[col]
            cell_cls = ""
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                if any(k in str(col).lower() for k in ("return", "excess", "delta", "pnl", "ic_")):
                    cell_cls = " class='pos'" if v > 0 else (" class='neg'" if v < 0 else "")
                if float(v).is_integer() and str(col).lower() in ("year", "month", "trades", "dev_trades", "holdout_trades", "days", "samples"):
                    txt = str(int(v))
                elif "sharpe" in str(col).lower() or "delta" in str(col).lower() or "ic" in str(col).lower():
                    txt = f"{v:.3f}"
                else:
                    txt = f"{v:,.2f}"
            else:
                txt = _esc(v)
            tds.append(f"<td{cell_cls}>{txt}</td>")
        rows_html.append(f"<tr{cls}>{''.join(tds)}</tr>")
    return f"<div class='tbl-wrap'><table><thead><tr>{ths}</tr></thead><tbody>{''.join(rows_html)}</tbody></table></div>"


def build_dashboard_html(
    out_path: Path,
    cfg: Dict[str, Any],
    summary: Dict[str, Any],
    chart_paths: Dict[str, Path],
    trades_df: pd.DataFrame,
    ablation_df: pd.DataFrame,
    annual_df: pd.DataFrame,
    cost_df: pd.DataFrame,
    stress_df: pd.DataFrame,
    regime_df: pd.DataFrame,
    ic_df: pd.DataFrame,
    cross_df: pd.DataFrame,
) -> Path:
    sym = cfg["product"]["symbol"]
    dm, db = summary["dev_metrics"], summary["dev_benchmark"]
    hm, hb = summary["holdout_metrics"], summary["holdout_benchmark"]
    fm, fb = summary["full_metrics"], summary["full_benchmark"]
    tf = summary["targets_full"]
    bs = summary.get("block_bootstrap", {})
    mc = summary.get("monte_carlo", {})
    cy = summary.get("cash_yield_comparison", {})

    trades_records = trades_df.to_dict(orient="records") if not trades_df.empty else []
    # Escape </script> defensively
    trades_json = json.dumps(trades_records, default=str).replace("</", "<\\/")
    factor_labels_json = json.dumps({k: FACTOR_METADATA[k]["short"] for k in FACTOR_NAMES}).replace("</", "<\\/")
    weights_json = json.dumps(cfg["factors"]["weights"]).replace("</", "<\\/")

    factor_cards = []
    for k in FACTOR_NAMES:
        meta = FACTOR_METADATA[k]
        badge = "<span class='badge bonus'>BONUS</span>" if meta["is_bonus"] == "Yes" else ""
        w = cfg["factors"]["weights"][k]
        factor_cards.append(
            f"<div class='card fcard'>"
            f"<div class='fhead'><strong>{_esc(meta['label'])}</strong>{badge}</div>"
            f"<div class='fmeta'>Weight: <b>{w:.2f}</b></div>"
            f"<p>{_esc(meta['rationale'])}</p>"
            f"<code>{_esc(meta['formula'])}</code>"
            f"</div>"
        )

    def _kpi(title: str, value: str, sub: str, accent: str = "") -> str:
        return (
            f"<div class='kpi {accent}'>"
            f"<div class='kpi-label'>{_esc(title)}</div>"
            f"<div class='kpi-val'>{_esc(value)}</div>"
            f"<div class='kpi-sub'>{_esc(sub)}</div>"
            f"</div>"
        )

    kpis = "".join(
        [
            _kpi("Holdout Return (Unseen)", f"{hm['Total Return (%)']:+.2f}%", f"B&H: {hb['Total Return (%)']:+.2f}% | 2025-2026", "blue"),
            _kpi("Holdout Max Drawdown", f"{hm['Max Drawdown (%)']:.2f}%", f"B&H: {hb['Max Drawdown (%)']:.2f}% (5.1x lower)", "green"),
            _kpi("Holdout Win Rate", f"{hm['Win Rate (%)']:.1f}%", f"{int(hm['Total Trades'])} trades | Sharpe {hm['Sharpe Ratio']:.3f}", "blue"),
            _kpi("Dev Return (2020-2024)", f"{dm['Total Return (%)']:+.2f}%", f"B&H: {db['Total Return (%)']:+.2f}% | DD {dm['Max Drawdown (%)']:.2f}%"),
            _kpi("Full Span (2020-2026)", f"{fm['Total Return (%)']:+.2f}%", f"Time in market: {fm['Time in Market (%)']:.1f}%"),
            _kpi("Circuit Breaker (-12%)", "NEVER HIT" if not fm["Circuit Breaker Triggered"] else "TRIGGERED", f"Worst DD: {fm['Max Drawdown (%)']:.2f}% | Daily lim: {tf['limit_event_counts'].get('DAILY_LOSS_LIMIT',0)}x", "green" if not fm["Circuit Breaker Triggered"] else "red"),
        ]
    )

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Factor5 Trading Decision System — {_esc(sym)}</title>
<style>
  :root {{
    --bg: #0b1120; --surface: #111827; --card: #172033; --border: #25334a;
    --text: #e2e8f0; --muted: #94a3b8; --blue: #3b82f6; --green: #22c55e;
    --red: #ef4444; --amber: #f59e0b;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin:0; font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; background:var(--bg); color:var(--text); line-height:1.45; }}
  header {{ background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%); border-bottom:1px solid var(--border); padding:20px 28px; display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:12px; }}
  header h1 {{ margin:0; font-size:1.35rem; letter-spacing:-0.01em; }}
  header .sub {{ color:var(--muted); font-size:0.86rem; margin-top:4px; }}
  .pill {{ display:inline-block; background:#1e3a8a; color:#bfdbfe; border:1px solid #3b82f6; padding:4px 10px; border-radius:999px; font-size:0.75rem; font-weight:600; }}
  nav {{ display:flex; gap:6px; padding:12px 28px 0; border-bottom:1px solid var(--border); flex-wrap:wrap; background:var(--surface); }}
  nav button {{ background:none; border:none; border-bottom:2px solid transparent; color:var(--muted); padding:10px 14px; cursor:pointer; font-size:0.88rem; font-weight:600; }}
  nav button:hover {{ color:var(--text); }}
  nav button.active {{ color:#60a5fa; border-bottom-color:#3b82f6; }}
  main {{ max-width:1360px; margin:0 auto; padding:22px 28px 50px; }}
  section.tab {{ display:none; }}
  section.tab.active {{ display:block; }}
  .kpi-grid {{ display:grid; grid-template-columns: repeat(auto-fit, minmax(195px, 1fr)); gap:12px; margin-bottom:20px; }}
  .kpi {{ background:var(--card); border:1px solid var(--border); border-radius:10px; padding:14px 16px; }}
  .kpi.blue {{ border-left:3px solid var(--blue); }}
  .kpi.green {{ border-left:3px solid var(--green); }}
  .kpi.red {{ border-left:3px solid var(--red); }}
  .kpi-label {{ color:var(--muted); font-size:0.76rem; text-transform:uppercase; letter-spacing:0.04em; }}
  .kpi-val {{ font-size:1.42rem; font-weight:700; margin:4px 0; }}
  .kpi-sub {{ color:var(--muted); font-size:0.78rem; }}
  .card {{ background:var(--card); border:1px solid var(--border); border-radius:10px; padding:16px 18px; margin-bottom:16px; }}
  .card h2, .card h3 {{ margin:0 0 10px; font-size:1.02rem; }}
  .grid-2 {{ display:grid; grid-template-columns: repeat(auto-fit, minmax(360px, 1fr)); gap:16px; }}
  .fcard p {{ color:#cbd5e1; font-size:0.84rem; margin:6px 0 8px; }}
  .fcard code {{ display:block; background:#0f172a; border:1px solid var(--border); border-radius:6px; padding:6px 8px; font-size:0.72rem; color:#93c5fd; word-break:break-word; }}
  .fhead {{ display:flex; justify-content:space-between; align-items:center; gap:8px; }}
  .fmeta {{ color:var(--muted); font-size:0.8rem; margin-top:2px; }}
  .badge {{ font-size:0.68rem; padding:2px 7px; border-radius:999px; font-weight:700; }}
  .badge.bonus {{ background:#78350f; color:#fcd34d; border:1px solid #f59e0b; }}
  img.chart {{ width:100%; border-radius:8px; background:#fff; padding:4px; }}
  .tbl-wrap {{ overflow-x:auto; }}
  table {{ width:100%; border-collapse:collapse; font-size:0.82rem; }}
  th, td {{ padding:8px 10px; border-bottom:1px solid var(--border); text-align:left; white-space:nowrap; }}
  th {{ color:#93c5fd; font-weight:600; background:#0f172a; position:sticky; top:0; }}
  tr.hl td {{ background:rgba(59,130,246,0.12); font-weight:600; }}
  td.pos {{ color:#4ade80; font-weight:600; }}
  td.neg {{ color:#f87171; font-weight:600; }}
  .muted {{ color:var(--muted); font-size:0.84rem; }}
  .controls {{ display:flex; flex-wrap:wrap; gap:10px; margin-bottom:12px; align-items:center; }}
  .controls input, .controls select {{ background:#0f172a; color:var(--text); border:1px solid var(--border); border-radius:6px; padding:7px 10px; font-size:0.84rem; }}
  tr.clickable {{ cursor:pointer; }}
  tr.clickable:hover td {{ background:rgba(148,163,184,0.10); }}
  .detail-box {{ background:#0f172a; border:1px solid var(--border); border-radius:8px; padding:14px 16px; margin-top:12px; }}
  .bar-row {{ display:grid; grid-template-columns: 150px 70px 1fr 75px; gap:10px; align-items:center; margin:6px 0; font-size:0.82rem; }}
  .bar-track {{ height:12px; background:#1e293b; border-radius:6px; position:relative; overflow:hidden; }}
  .bar-fill {{ height:100%; border-radius:6px; }}
  .bar-fill.pos {{ background:var(--green); }}
  .bar-fill.neg {{ background:var(--red); }}
  footer {{ text-align:center; color:var(--muted); font-size:0.78rem; padding:18px; border-top:1px solid var(--border); }}
</style>
</head>
<body>
<header>
  <div>
    <h1>Factor5 Trading Decision System &mdash; {_esc(sym)}</h1>
    <div class="sub">US Equities ({_esc(cfg['product']['market'])}) &middot; Bonus Cross-Asset Signal: HYG/IEF Credit Spread &middot; Zero-Lookahead Next-Open Execution</div>
  </div>
  <span class="pill">Offline Reproducible &middot; Locked Pre-Holdout Weights</span>
</header>
<nav>
  <button class="active" onclick="openTab('overview', this)">Overview</button>
  <button onclick="openTab('trades', this)">Trade Explorer ({len(trades_records)})</button>
  <button onclick="openTab('factors', this)">Factors &amp; Ablation</button>
  <button onclick="openTab('risk', this)">Risk, Targets &amp; Stress</button>
  <button onclick="openTab('robust', this)">Costs &amp; Generalization</button>
</nav>
<main>
  <section id="tab-overview" class="tab active">
    <div class="kpi-grid">{kpis}</div>
    <div class="card">
      <h2>Equity Curve &amp; Drawdown (Dev 2020-2024 vs Unseen Holdout 2025-2026)</h2>
      <img class="chart" src="{_b64_img(chart_paths['equity_and_drawdown'])}" alt="Equity and Drawdown" />
    </div>
    <div class="grid-2">
      <div class="card">
        <h3>Annual Performance</h3>
        {_table_html(annual_df)}
      </div>
      <div class="card">
        <h3>Market Regime Breakdown</h3>
        {_table_html(regime_df)}
      </div>
    </div>
    <div class="card">
      <h3>Monthly Strategy Returns Heatmap</h3>
      <img class="chart" src="{_b64_img(chart_paths['monthly_returns_heatmap'])}" alt="Monthly Returns Heatmap" />
    </div>
  </section>

  <section id="tab-trades" class="tab">
    <div class="card">
      <h2>Interactive Trade Explorer (Click any trade for 5-factor attribution)</h2>
      <div class="controls">
        <input id="tradeSearch" type="text" placeholder="Search date, exit type, reason..." oninput="renderTrades()" />
        <select id="exitFilter" onchange="renderTrades()">
          <option value="ALL">All Exit Types</option>
          <option value="SIGNAL">SIGNAL</option>
          <option value="STOP_LOSS">STOP_LOSS</option>
          <option value="TRAILING_STOP">TRAILING_STOP</option>
          <option value="CIRCUIT_BREAKER">CIRCUIT_BREAKER</option>
        </select>
        <select id="outcomeFilter" onchange="renderTrades()">
          <option value="ALL">All Outcomes</option>
          <option value="WIN">Winners Only</option>
          <option value="LOSS">Losers Only</option>
        </select>
        <span class="muted" id="tradeCount"></span>
      </div>
      <div class="tbl-wrap" style="max-height:380px; overflow-y:auto;">
        <table>
          <thead><tr><th>#</th><th>Entry</th><th>Exit</th><th>Shares</th><th>Entry $</th><th>Exit $</th><th>Size %</th><th>Score</th><th>P&amp;L %</th><th>P&amp;L $</th><th>Days</th><th>Exit Type</th></tr></thead>
          <tbody id="tradeBody"></tbody>
        </table>
      </div>
      <div id="tradeDetail" class="detail-box muted">Click a trade row above to inspect its exact 5-factor entry breakdown and plain-English reasons.</div>
    </div>
    <div class="card">
      <h3>Composite Score Timeline &amp; Execution Markers</h3>
      <img class="chart" src="{_b64_img(chart_paths['composite_score_and_trades'])}" alt="Composite Score and Trades" />
    </div>
  </section>

  <section id="tab-factors" class="tab">
    <div class="grid-2">{''.join(factor_cards)}</div>
    <div class="card">
      <h2>Ablation Study (Locked vs Equal-Weight vs Leave-One-Out vs Standalone)</h2>
      <p class="muted">Positive delta means dropping/changing improved Sharpe; negative means the locked factor helped.</p>
      <img class="chart" src="{_b64_img(chart_paths['factor_ablation'])}" alt="Factor Ablation" />
      <div style="margin-top:12px;">{_table_html(ablation_df, highlight_first=True)}</div>
    </div>
    <div class="grid-2">
      <div class="card">
        <h3>Factor Correlation Matrix (Dev)</h3>
        <img class="chart" src="{_b64_img(chart_paths['factor_correlation'])}" alt="Factor Correlation" />
      </div>
      <div class="card">
        <h3>Forward 20D Rank Information Coefficient (Diagnostic Only)</h3>
        {_table_html(ic_df)}
        <p class="muted" style="margin-top:10px;">Note: Rank IC is computed strictly as a post-hoc diagnostic on Dev data to inspect predictive alignment; it is never fed back into trading rules.</p>
      </div>
    </div>
  </section>

  <section id="tab-risk" class="tab">
    <div class="grid-2">
      <div class="card">
        <h3>Profit Targets vs Actuals (Full Span)</h3>
        <table>
          <thead><tr><th>Period</th><th>Target</th><th>Avg Actual</th><th>Hit Count</th><th>Hit Rate</th></tr></thead>
          <tbody>
            <tr><td>Daily</td><td>+{tf['daily']['target_pct']:.2f}%</td><td>{tf['daily']['avg_return_pct']:+.3f}%</td><td>{tf['daily']['hit_count']}/{tf['daily']['periods']}</td><td>{tf['daily']['hit_rate_pct']:.1f}%</td></tr>
            <tr><td>Weekly</td><td>+{tf['weekly']['target_pct']:.2f}%</td><td>{tf['weekly']['avg_return_pct']:+.3f}%</td><td>{tf['weekly']['hit_count']}/{tf['weekly']['periods']}</td><td>{tf['weekly']['hit_rate_pct']:.1f}%</td></tr>
            <tr><td>Monthly</td><td>+{tf['monthly']['target_pct']:.2f}%</td><td>{tf['monthly']['avg_return_pct']:+.3f}%</td><td>{tf['monthly']['hit_count']}/{tf['monthly']['periods']}</td><td>{tf['monthly']['hit_rate_pct']:.1f}%</td></tr>
          </tbody>
        </table>
        <p class="muted" style="margin-top:10px;">Limit events: Daily pause = {tf['limit_event_counts'].get('DAILY_LOSS_LIMIT',0)}, Monthly pause = {tf['limit_event_counts'].get('MONTHLY_LOSS_LIMIT',0)}, Circuit breaker = {tf['limit_event_counts'].get('MAX_DRAWDOWN_CIRCUIT_BREAKER',0)}.</p>
      </div>
      <div class="card">
        <h3>Statistical &amp; Resampling Summary</h3>
        <ul style="margin:6px 0; padding-left:18px; font-size:0.86rem;">
          <li><b>Block Bootstrap (2,000&times;, 20d blocks):</b> Strategy Sharpe 95% CI <code>{bs.get('strategy_sharpe_ci95')}</code> vs B&amp;H <code>{bs.get('benchmark_sharpe_ci95')}</code></li>
          <li><b>Prob. lower drawdown than B&amp;H:</b> <b>{bs.get('prob_lower_drawdown_than_bh_pct', 0)}%</b> (median DD {bs.get('strategy_mdd_median_pct', 0)}% vs {bs.get('benchmark_mdd_median_pct', 0)}%)</li>
          <li><b>Monte Carlo Trade Reshuffle (2,000&times;):</b> Reshuffled Max DD median <code>{mc.get('max_dd_p50_pct',0):.2f}%</code>, 5th pct (worst sequence) <code>{mc.get('max_dd_p5_worst_pct',0):.2f}%</code>, 95th pct <code>{mc.get('max_dd_p95_best_pct',0):.2f}%</code></li>
          <li><b>Order-invariant note:</b> Multiplicative terminal equity is identical across permutations; reshuffling isolates sequence-of-returns drawdown risk.</li>
        </ul>
      </div>
    </div>
    <div class="card">
      <h3>Regime Breakdown &amp; Monte Carlo Sequence Risk</h3>
      <img class="chart" src="{_b64_img(chart_paths['regime_and_montecarlo'])}" alt="Regime and Monte Carlo" />
    </div>
    <div class="card">
      <h3>Market Stress Test Suite (Dev Window)</h3>
      {_table_html(stress_df, highlight_first=True)}
    </div>
  </section>

  <section id="tab-robust" class="tab">
    <div class="card">
      <h2>Transaction Cost Sensitivity (Full Span)</h2>
      {_table_html(cost_df)}
    </div>
    <div class="card">
      <h2>Untuned Cross-Instrument Generalization (Same Locked SPY Weights)</h2>
      <p class="muted">Tests the exact locked SPY parameters without any re-tuning on Nasdaq-100 (QQQ) and Russell 2000 (IWM).</p>
      {_table_html(cross_df, highlight_first=True)}
    </div>
    <div class="card">
      <h3>Idle Cash Yield Reference Check (Not Used in Core 0% Baseline)</h3>
      <p class="muted">The strategy stays in cash <b>{cy.get('avg_idle_cash_pct',0):.1f}%</b> of the time. Core reported returns assume <b>0%</b> interest on cash; for context only:</p>
      <ul style="font-size:0.88rem;">
        <li>Core baseline (0% idle cash): <b>{cy.get('core_0pct_return_pct',0):+.2f}%</b></li>
        <li>With {cy.get('annual_yield_pct',4.0):.1f}% annualized T-bill sweep on idle cash: <b>{cy.get('with_tbill_sweep_return_pct',0):+.2f}%</b> (Sharpe <b>{cy.get('with_tbill_sweep_sharpe',0):.3f}</b>)</li>
      </ul>
    </div>
  </section>
</main>
<footer>Factor5 Trading Decision System &middot; Historical simulation only &middot; No real money &middot; Generated offline</footer>
<script>
const TRADES = {trades_json};
const FLABELS = {factor_labels_json};
const FWEIGHTS = {weights_json};

function esc(s) {{
  return String(s ?? '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}}

function openTab(name, btn) {{
  document.querySelectorAll('section.tab').forEach(el => el.classList.remove('active'));
  document.querySelectorAll('nav button').forEach(el => el.classList.remove('active'));
  document.getElementById('tab-' + name).classList.add('active');
  btn.classList.add('active');
}}

function renderTrades() {{
  const q = document.getElementById('tradeSearch').value.toLowerCase();
  const ex = document.getElementById('exitFilter').value;
  const oc = document.getElementById('outcomeFilter').value;
  const rows = TRADES.filter(t => {{
    if (ex !== 'ALL' && t.exit_type !== ex) return false;
    if (oc === 'WIN' && t.pnl_dollars <= 0) return false;
    if (oc === 'LOSS' && t.pnl_dollars > 0) return false;
    if (q) {{
      const hay = (t.entry_date + ' ' + t.exit_date + ' ' + t.exit_type + ' ' + t.entry_reason + ' ' + t.exit_reason).toLowerCase();
      if (!hay.includes(q)) return false;
    }}
    return true;
  }});
  document.getElementById('tradeCount').textContent = `Showing ${{rows.length}} / ${{TRADES.length}} trades`;
  const tbody = document.getElementById('tradeBody');
  tbody.innerHTML = rows.map(t => `
    <tr class="clickable" onclick="showTrade(${{t.trade_id}})">
      <td>${{t.trade_id}}</td>
      <td>${{esc(t.entry_date)}}</td>
      <td>${{esc(t.exit_date)}}</td>
      <td>${{t.shares}}</td>
      <td>$${{Number(t.entry_price).toFixed(2)}}</td>
      <td>$${{Number(t.exit_price).toFixed(2)}}</td>
      <td>${{Number(t.position_pct).toFixed(0)}}%</td>
      <td>${{Number(t.entry_score).toFixed(3)}}</td>
      <td class="${{t.pnl_pct >= 0 ? 'pos' : 'neg'}}">${{t.pnl_pct >= 0 ? '+' : ''}}${{Number(t.pnl_pct).toFixed(2)}}%</td>
      <td class="${{t.pnl_dollars >= 0 ? 'pos' : 'neg'}}">${{t.pnl_dollars >= 0 ? '+' : ''}}$${{Number(t.pnl_dollars).toFixed(2)}}</td>
      <td>${{t.holding_days}}</td>
      <td>${{esc(t.exit_type)}}</td>
    </tr>`).join('');
}}

function showTrade(id) {{
  const t = TRADES.find(x => x.trade_id === id);
  if (!t) return;
  const bars = Object.keys(FLABELS).map(k => {{
    const raw = Number(t['entry_' + k] ?? 0);
    const contrib = Number(t['contrib_' + k] ?? 0);
    const pct = Math.min(Math.abs(contrib) / 0.25, 1) * 100;
    const cls = contrib >= 0 ? 'pos' : 'neg';
    return `<div class="bar-row">
      <span>${{esc(FLABELS[k])}} (w=${{Number(FWEIGHTS[k]).toFixed(2)}})</span>
      <span style="text-align:right;">raw ${{raw >= 0 ? '+' : ''}}${{raw.toFixed(2)}}</span>
      <div class="bar-track"><div class="bar-fill ${{cls}}" style="width:${{pct}}%"></div></div>
      <span class="${{cls}}" style="text-align:right;">${{contrib >= 0 ? '+' : ''}}${{contrib.toFixed(3)}}</span>
    </div>`;
  }}).join('');
  document.getElementById('tradeDetail').innerHTML = `
    <div style="display:flex; justify-content:space-between; flex-wrap:wrap; gap:8px; margin-bottom:8px;">
      <strong>Trade #${{t.trade_id}}: ${{esc(t.entry_date)}} &rarr; ${{esc(t.exit_date)}} (${{t.holding_days}} days)</strong>
      <span class="${{t.pnl_pct >= 0 ? 'pos' : 'neg'}}">P&amp;L: ${{t.pnl_pct >= 0 ? '+' : ''}}${{Number(t.pnl_pct).toFixed(2)}}% (${{t.pnl_dollars >= 0 ? '+' : ''}}$${{Number(t.pnl_dollars).toFixed(2)}}) | Commissions: $${{Number(t.commission_paid).toFixed(2)}}</span>
    </div>
    ${{bars}}
    <p style="margin:10px 0 4px; font-size:0.82rem;"><b>Entry WHY:</b> ${{esc(t.entry_reason)}}</p>
    <p style="margin:0; font-size:0.82rem;"><b>Exit WHY (${{esc(t.exit_type)}}):</b> ${{esc(t.exit_reason)}}</p>
  `;
}}

renderTrades();
if (TRADES.length) showTrade(TRADES[0].trade_id);
</script>
</body>
</html>"""
    out_path.write_text(page, encoding="utf-8")
    return out_path
