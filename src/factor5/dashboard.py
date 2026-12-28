"""Unslopped, zero-CDN interactive quant research desk (reports/dashboard.html).

Design system:
  - Neutral graphite ramp (dark #141415 / #19191b, light #fafafa / #ffffff)
  - Single accent cobalt (#4f8df9 dark / #2563eb light) + quiet brass holdout tint (#c99a4e)
  - Dual-theme embedded charts matched to the card surface (no white boxes on dark UI)
  - Signature centered zero-line factor gauges + tabular-nums + keyboard keycaps (1-5, /, T)
"""
from __future__ import annotations

import base64
import html
import json
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

from .factors import FACTOR_METADATA, FACTOR_NAMES


def _b64(path: Path | None) -> str:
    if path is None or not path.exists():
        return ""
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _fmt_money(v: float, signed: bool = False) -> str:
    sign = ""
    if v < 0:
        sign = "-"
    elif signed and v > 0:
        sign = "+"
    return f"{sign}${abs(v):,.2f}"


def _fmt_money_int(v: float) -> str:
    return f"-${abs(v):,.0f}" if v < 0 else f"${v:,.0f}"


def _clean_table(
    df: pd.DataFrame,
    columns: List[tuple[str, str, str]],
    highlight_first: bool = False,
) -> str:
    """Render a clean table with human labels, aligned columns, and exact formats.

    columns: list of (df_col, header_label, fmt_type) where fmt_type is one of:
        text | int | pct | spct | money | money0 | f3 | f2 | bool_yn
    """
    if df.empty:
        return "<p class='empty'>No records.</p>"
    ths = []
    for _, label, ftype in columns:
        align = " class='num'" if ftype not in ("text", "bool_yn") else ""
        ths.append(f"<th{align}>{_esc(label)}</th>")
    body = []
    for idx, (_, row) in enumerate(df.iterrows()):
        tr_cls = " class='row-hl'" if (highlight_first and idx == 0) else ""
        tds = []
        for col, _, ftype in columns:
            v = row.get(col, "")
            cls_parts = []
            if ftype not in ("text", "bool_yn"):
                cls_parts.append("num")
            if ftype == "text":
                txt = _esc(v)
            elif ftype == "bool_yn":
                txt = "Triggered" if bool(v) else "Clear"
                cls_parts.append("neg" if bool(v) else "muted")
            elif ftype == "int":
                txt = f"{int(round(float(v))):,}"
            elif ftype == "pct":
                fv = float(v)
                txt = f"{fv:.1f}%"
            elif ftype == "pct3":
                fv = float(v)
                txt = f"{fv:.3f}%"
            elif ftype == "spct":
                fv = float(v)
                txt = f"{fv:+.2f}%"
                if fv > 0:
                    cls_parts.append("pos")
                elif fv < 0:
                    cls_parts.append("neg")
            elif ftype == "money":
                fv = float(v)
                txt = _fmt_money(fv)
            elif ftype == "money0":
                fv = float(v)
                txt = _fmt_money_int(fv)
            elif ftype == "f3":
                fv = float(v)
                txt = f"{fv:.3f}"
            elif ftype == "sf3":
                fv = float(v)
                txt = f"{fv:+.3f}"
                if fv > 0:
                    cls_parts.append("pos")
                elif fv < 0:
                    cls_parts.append("neg")
            elif ftype == "f2":
                txt = f"{float(v):.2f}"
            else:
                txt = _esc(v)
            c_attr = f" class='{' '.join(cls_parts)}'" if cls_parts else ""
            tds.append(f"<td{c_attr}>{txt}</td>")
        body.append(f"<tr{tr_cls}>{''.join(tds)}</tr>")
    return f"<div class='tbl-scroll'><table><thead><tr>{''.join(ths)}</tr></thead><tbody>{''.join(body)}</tbody></table></div>"


ICONS = {
    "overview": '<svg class="ico" viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></svg>',
    "trades": '<svg class="ico" viewBox="0 0 24 24"><path d="M3 17l6-6 4 4 8-8"/><path d="M17 7h4v4"/></svg>',
    "factors": '<svg class="ico" viewBox="0 0 24 24"><path d="M4 20V10"/><path d="M10 20V4"/><path d="M16 20v-6"/><path d="M22 20v-9"/></svg>',
    "risk": '<svg class="ico" viewBox="0 0 24 24"><path d="M12 3l8 4v5c0 5-3.5 8-8 9-4.5-1-8-4-8-9V7l8-4z"/></svg>',
    "robust": '<svg class="ico" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><path d="M12 3a15 15 0 0 1 0 18"/><path d="M12 3a15 15 0 0 0 0 18"/></svg>',
    "theme": '<svg class="ico" viewBox="0 0 24 24"><path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9z"/></svg>',
    "download": '<svg class="ico" viewBox="0 0 24 24"><path d="M12 4v12"/><path d="M7 11l5 5 5-5"/><path d="M4 20h16"/></svg>',
}


def build_dashboard_html(
    out_path: Path,
    cfg: Dict[str, Any],
    summary: Dict[str, Any],
    chart_suites: Dict[str, Dict[str, Path]],
    trades_df: pd.DataFrame,
    ablation_df: pd.DataFrame,
    annual_df: pd.DataFrame,
    cost_df: pd.DataFrame,
    stress_df: pd.DataFrame,
    regime_df: pd.DataFrame,
    ic_df: pd.DataFrame,
    cross_df: pd.DataFrame,
    exit_df: pd.DataFrame | None = None,
    dev_grid_df: pd.DataFrame | None = None,
    risk_layer_df: pd.DataFrame | None = None,
    ablation_locked_df: pd.DataFrame | None = None,
) -> Path:
    sym = cfg["product"]["symbol"]
    dm, db, dem = summary["dev_metrics"], summary["dev_benchmark"], summary["dev_exposure_matched"]
    hm, hb, hem = summary["holdout_metrics"], summary["holdout_benchmark"], summary["holdout_exposure_matched"]
    fm, fb, fem = summary["full_metrics"], summary["full_benchmark"], summary["full_exposure_matched"]
    td_s, th_s, tf = summary["targets_dev"], summary["targets_holdout"], summary["targets_full"]
    bs = summary.get("block_bootstrap", {})
    bs_ho = summary.get("block_bootstrap_holdout", {})
    mc = summary.get("monte_carlo", {})
    cy = summary.get("cash_yield_comparison", {})
    rr = summary.get("relative_risk", {})
    vs = summary.get("vix_summary", {})
    ls = summary.get("latest_signal", {})
    rec = summary.get("reconciliation", {})
    exit_df = exit_df if exit_df is not None else pd.DataFrame()
    risk_layer_df = risk_layer_df if risk_layer_df is not None else pd.DataFrame()
    ablation_locked_df = ablation_locked_df if ablation_locked_df is not None else pd.DataFrame()

    # Build dual-theme embedded chart JSON map
    chart_keys = list(set(chart_suites.get("dark", {}).keys()) | set(chart_suites.get("light", {}).keys()))
    dark_map = {k: _b64(chart_suites.get("dark", {}).get(k)) for k in chart_keys}
    light_map = {k: _b64(chart_suites.get("light", {}).get(k)) for k in chart_keys}
    charts_json = json.dumps({"dark": dark_map, "light": light_map}).replace("</", "<\\/")

    trades_records = trades_df.to_dict(orient="records") if not trades_df.empty else []
    trades_json = json.dumps(trades_records, default=str).replace("</", "<\\/")
    factor_labels_json = json.dumps({k: FACTOR_METADATA[k]["short"] for k in FACTOR_NAMES}).replace("</", "<\\/")
    weights_json = json.dumps(cfg["factors"]["weights"]).replace("</", "<\\/")

    def _chart_img(key: str, alt: str) -> str:
        src = dark_map.get(key, "")
        if not src:
            return ""
        return f"<img class='chart' data-chart='{_esc(key)}' src='{src}' alt='{_esc(alt)}' />"

    # Centered zero-axis factor rows for the latest bar snapshot
    latest_rows_html = ""
    if ls.get("contributions"):
        buf = []
        for k in FACTOR_NAMES:
            raw = float(ls["factor_values"].get(k, 0.0))
            c = float(ls["contributions"].get(k, 0.0))
            half_pct = min(abs(c) / 0.25, 1.0) * 50.0
            if c >= 0:
                fill = f"<div class='g-fill pos' style='left:50%; width:{half_pct:.1f}%'></div>"
                c_cls = "pos"
            else:
                fill = f"<div class='g-fill neg' style='left:{50.0 - half_pct:.1f}%; width:{half_pct:.1f}%'></div>"
                c_cls = "neg"
            buf.append(
                f"<div class='gauge-row'>"
                f"<span class='g-name'>{_esc(FACTOR_METADATA[k]['short'])}</span>"
                f"<span class='g-raw mono'>{raw:+.2f}</span>"
                f"<div class='g-track'><div class='g-zero'></div>{fill}</div>"
                f"<span class='g-val mono {c_cls}'>{c:+.3f}</span>"
                f"</div>"
            )
        latest_rows_html = "".join(buf)

    # Clean 5-row factor specification ledger (replaces orphan 3+2 cards)
    factor_ledger_rows = []
    for k in FACTOR_NAMES:
        meta = FACTOR_METADATA[k]
        w = float(cfg["factors"]["weights"][k])
        tag = " <span class='tag-quiet'>Cross-asset</span>" if meta["is_bonus"] == "Yes" else ""
        factor_ledger_rows.append(
            f"<tr>"
            f"<td><div class='f-title'>{_esc(meta['label'])}{tag}</div><div class='f-desc'>{_esc(meta['rationale'])}</div></td>"
            f"<td class='num mono'>{w:.2f}<div class='w-bar'><span style='width:{w*250:.0f}%'></span></div></td>"
            f"<td><code class='formula'>{_esc(meta['formula'])}</code></td>"
            f"</tr>"
        )
    factor_ledger_html = (
        "<div class='tbl-scroll'><table class='spec-tbl'>"
        "<thead><tr><th>Factor and rationale</th><th class='num'>Weight</th><th>Causal formula</th></tr></thead>"
        f"<tbody>{''.join(factor_ledger_rows)}</tbody></table></div>"
    )

    dd_ratio = abs(hb["Max Drawdown (%)"] / hm["Max Drawdown (%)"]) if hm["Max Drawdown (%)"] else 0.0
    annual_tbl = _clean_table(
        annual_df,
        [
            ("year", "Year", "int"),
            ("strategy_return_pct", "Factor5", "spct"),
            ("benchmark_return_pct", f"{sym} B&H", "spct"),
            ("excess_return_pct", "Excess", "spct"),
            ("max_drawdown_pct", "Max DD", "spct"),
            ("end_equity", "End equity", "money0"),
        ],
    )
    regime_tbl = _clean_table(
        regime_df,
        [
            ("regime", "Regime", "text"),
            ("days", "Days", "int"),
            ("share_pct", "Share", "pct"),
            ("strategy_ann_ret_pct", "Factor5 ann.", "spct"),
            ("benchmark_ann_ret_pct", "B&H ann.", "spct"),
            ("avg_exposure_pct", "Exposure", "pct"),
        ],
    )
    ablation_tbl = _clean_table(
        ablation_df,
        [
            ("label", "Variant", "text"),
            ("dev_return_pct", "Dev ret.", "spct"),
            ("dev_sharpe", "Dev Sharpe", "f3"),
            ("dev_max_dd_pct", "Dev DD", "spct"),
            ("holdout_return_pct", "Holdout ret.", "spct"),
            ("holdout_sharpe", "Holdout Sharpe", "f3"),
            ("holdout_max_dd_pct", "Holdout DD", "spct"),
            ("holdout_trades", "Trades", "int"),
            ("holdout_sharpe_delta", "Holdout Δ", "sf3"),
        ],
        highlight_first=True,
    )
    ablation_locked_tbl = _clean_table(
        ablation_locked_df,
        [
            ("label", "Variant", "text"),
            ("dev_return_pct", "Dev ret.", "spct"),
            ("dev_sharpe", "Dev Sharpe", "f3"),
            ("dev_halted", "Dev halt", "bool_yn"),
            ("holdout_return_pct", "Holdout ret.", "spct"),
            ("holdout_sharpe", "Holdout Sharpe", "f3"),
            ("holdout_halted", "HO halt", "bool_yn"),
        ],
        highlight_first=True,
    )
    comp_tbl = _clean_table(
        pd.DataFrame(
            [
                {"seg": "Dev (2020–2024)", "f5": dm["Total Return (%)"], "em": dem["Total Return (%)"], "bh": db["Total Return (%)"], "sh": dm["Sharpe Ratio"], "em_sh": dem["Sharpe Ratio"], "bh_sh": db["Sharpe Ratio"], "dd": dm["Max Drawdown (%)"], "em_dd": dem["Max Drawdown (%)"], "bh_dd": db["Max Drawdown (%)"], "exp": dm["Avg Exposure (%)"]},
                {"seg": "Holdout (2025–2026, seen)", "f5": hm["Total Return (%)"], "em": hem["Total Return (%)"], "bh": hb["Total Return (%)"], "sh": hm["Sharpe Ratio"], "em_sh": hem["Sharpe Ratio"], "bh_sh": hb["Sharpe Ratio"], "dd": hm["Max Drawdown (%)"], "em_dd": hem["Max Drawdown (%)"], "bh_dd": hb["Max Drawdown (%)"], "exp": hm["Avg Exposure (%)"]},
                {"seg": "Full (2020–2026)", "f5": fm["Total Return (%)"], "em": fem["Total Return (%)"], "bh": fb["Total Return (%)"], "sh": fm["Sharpe Ratio"], "em_sh": fem["Sharpe Ratio"], "bh_sh": fb["Sharpe Ratio"], "dd": fm["Max Drawdown (%)"], "em_dd": fem["Max Drawdown (%)"], "bh_dd": fb["Max Drawdown (%)"], "exp": fm["Avg Exposure (%)"]},
            ]
        ),
        [
            ("seg", "Segment", "text"),
            ("f5", "Factor5", "spct"),
            ("em", "Exp-matched", "spct"),
            ("bh", f"{sym} B&H", "spct"),
            ("sh", "Sharpe", "f3"),
            ("em_sh", "EM Sharpe", "f3"),
            ("bh_sh", "B&H Sharpe", "f3"),
            ("dd", "Max DD", "spct"),
            ("em_dd", "EM DD", "spct"),
            ("bh_dd", "B&H DD", "spct"),
            ("exp", "Avg exp.", "pct"),
        ],
    )
    ic_tbl = _clean_table(
        ic_df,
        [
            ("factor", "Factor", "text"),
            ("ic_5d", "5D IC", "sf3"),
            ("ic_20d", "20D IC", "sf3"),
            ("ic_60d", "60D IC", "sf3"),
            ("ic_120d", "120D IC", "sf3"),
            ("q_icir_20d", "Q-ICIR", "sf3"),
        ],
    )
    exit_tbl = _clean_table(
        exit_df,
        [
            ("exit_type", "Exit mechanism", "text"),
            ("count", "Trades", "int"),
            ("share_pct", "Share", "pct"),
            ("avg_pnl_pct", "Avg P&L", "spct"),
            ("total_pnl_usd", "Total P&L", "money"),
            ("avg_hold_days", "Avg days", "f2"),
        ],
    )
    risk_layer_tbl = _clean_table(
        risk_layer_df,
        [
            ("configuration", "Configuration", "text"),
            ("return_pct", "Return", "spct"),
            ("sharpe", "Sharpe", "f3"),
            ("max_dd_pct", "Max DD", "spct"),
            ("ann_vol_pct", "Ann. vol", "pct"),
            ("win_rate_pct", "Win rate", "pct"),
            ("trades", "Trades", "int"),
            ("halted", "Breaker", "bool_yn"),
        ],
        highlight_first=True,
    )
    stress_tbl = _clean_table(
        stress_df,
        [
            ("scenario", "Scenario", "text"),
            ("total_return_pct", "Return", "spct"),
            ("sharpe", "Sharpe", "f3"),
            ("max_dd_pct", "Max DD", "spct"),
            ("win_rate_pct", "Win rate", "pct"),
            ("circuit_breaker", "Breaker", "bool_yn"),
        ],
        highlight_first=True,
    )
    cost_tbl = _clean_table(
        cost_df,
        [
            ("cost_multiplier", "Multiplier", "text"),
            ("commission_pct_side", "Comm / side", "pct3"),
            ("slippage_bps_side", "Slip bps", "f2"),
            ("round_trip_bps", "Round-trip bps", "f2"),
            ("total_return_pct", "Return", "spct"),
            ("sharpe", "Sharpe", "f3"),
            ("max_dd_pct", "Max DD", "spct"),
            ("commissions_usd", "Fees paid", "money"),
        ],
    )
    cross_clean = cross_df.copy()
    if "role" in cross_clean.columns:
        cross_clean["role"] = cross_clean["role"].replace({"Untuned Check": "Untuned check"})
    cross_tbl = _clean_table(
        cross_clean,
        [
            ("symbol", "Symbol", "text"),
            ("role", "Role", "text"),
            ("return_pct", "Factor5", "spct"),
            ("bh_return_pct", "B&H", "spct"),
            ("sharpe", "Sharpe", "f3"),
            ("bh_sharpe", "B&H Sharpe", "f3"),
            ("max_dd_pct", "Max DD", "spct"),
            ("bh_max_dd_pct", "B&H DD", "spct"),
            ("trades", "Trades", "int"),
        ],
        highlight_first=True,
    )

    page = f"""<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Factor5 — {_esc(sym)} research ledger</title>
<style>
  :root {{
    --sidebar: #0f0f10;
    --bg: #141415;
    --card: #19191b;
    --raised: #232325;
    --line: rgba(237, 237, 237, 0.08);
    --line-strong: rgba(237, 237, 237, 0.14);
    --text: #ededed;
    --sub: #a1a1a6;
    --muted: #85858b;
    --accent: #4f8df9;
    --pos: #4cc38a;
    --neg: #e5484d;
    --brass: #c99a4e;
    --row-hover: rgba(237, 237, 237, 0.035);
    --row-sel: rgba(79, 141, 249, 0.12);
    --ease: cubic-bezier(0.22, 1, 0.36, 1);
    --shadow-sm: none;
  }}
  html[data-theme="light"] {{
    --sidebar: #f4f4f5;
    --bg: #fafafa;
    --card: #ffffff;
    --raised: #f4f4f5;
    --line: rgba(23, 23, 23, 0.08);
    --line-strong: rgba(23, 23, 23, 0.14);
    --text: #171717;
    --sub: #525252;
    --muted: #737373;
    --accent: #2563eb;
    --pos: #16a34a;
    --neg: #dc2626;
    --brass: #9a6f20;
    --row-hover: rgba(23, 23, 23, 0.03);
    --row-sel: rgba(37, 99, 235, 0.08);
    --shadow-sm: 0 1px 2px rgba(0, 0, 0, 0.04);
  }}
  * {{ box-sizing: border-box; }}
  html, body {{ margin: 0; padding: 0; }}
  body {{
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    font-size: 14px;
    line-height: 1.5;
    background: var(--bg);
    color: var(--text);
    -webkit-font-smoothing: antialiased;
    transition: background-color 160ms var(--ease), color 160ms var(--ease);
  }}
  .mono {{ font-family: ui-monospace, "Cascadia Mono", SFMono-Regular, Menlo, Consolas, monospace; font-variant-numeric: tabular-nums; }}
  .app {{ display: flex; min-height: 100vh; }}

  /* Sidebar */
  aside {{
    width: 248px;
    flex-shrink: 0;
    background: var(--sidebar);
    border-right: 1px solid var(--line);
    padding: 20px 12px;
    display: flex;
    flex-direction: column;
    position: sticky;
    top: 0;
    height: 100vh;
  }}
  .brand {{
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 4px 12px 20px;
  }}
  .brand-name {{ font-size: 16px; font-weight: 500; letter-spacing: -0.01em; color: var(--text); }}
  .brand-sub {{ font-size: 12px; color: var(--muted); }}
  .nav-group-label {{
    font-size: 12px;
    font-weight: 400;
    color: var(--muted);
    padding: 20px 12px 8px;
  }}
  .nav-group-label:first-of-type {{ padding-top: 4px; }}
  .nav-btn {{
    width: 100%;
    height: 36px;
    padding: 0 12px;
    margin-bottom: 4px;
    display: flex;
    align-items: center;
    gap: 10px;
    background: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    color: var(--sub);
    font-size: 14px;
    font-weight: 400;
    text-align: left;
    cursor: pointer;
    transition: background-color 140ms var(--ease), color 140ms var(--ease), border-color 140ms var(--ease);
  }}
  .nav-btn:hover {{ background: var(--row-hover); color: var(--text); }}
  .nav-btn.active {{
    background: var(--raised);
    border-color: var(--line);
    color: var(--text);
    font-weight: 500;
  }}
  .nav-btn:focus-visible, .btn:focus-visible, input:focus-visible, select:focus-visible {{
    outline: 2px solid var(--accent);
    outline-offset: 2px;
  }}
  .ico {{ width: 16px; height: 16px; flex-shrink: 0; fill: none; stroke: currentColor; stroke-width: 1.5; stroke-linecap: round; stroke-linejoin: round; opacity: 0.85; }}
  .nav-label {{ flex: 1; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  kbd {{
    font-family: ui-monospace, Consolas, monospace;
    font-size: 11px;
    color: var(--muted);
    background: var(--bg);
    border: 1px solid var(--line);
    border-radius: 4px;
    padding: 1px 5px;
    line-height: 1.3;
  }}
  .sidebar-spacer {{ flex: 1; }}
  .side-meta {{
    border-top: 1px solid var(--line);
    padding: 16px 12px 4px;
    font-size: 12px;
    color: var(--muted);
    line-height: 1.65;
  }}
  .side-meta-row {{ display: flex; justify-content: space-between; gap: 8px; }}
  .side-meta-val {{ color: var(--sub); }}

  /* Main stage */
  .main {{
    flex: 1;
    min-width: 0;
    max-width: 1280px;
    padding: 24px 32px 64px;
  }}
  .topbar {{
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
    gap: 16px;
    padding-bottom: 20px;
    border-bottom: 1px solid var(--line);
    margin-bottom: 24px;
  }}
  .page-title {{ margin: 0; font-size: 28px; line-height: 1.15; font-weight: 500; letter-spacing: -0.02em; }}
  .page-sub {{ margin: 4px 0 0; font-size: 13px; color: var(--muted); }}
  .top-actions {{ display: flex; align-items: center; gap: 8px; flex-shrink: 0; }}
  .btn {{
    height: 36px;
    padding: 0 12px;
    border-radius: 8px;
    border: 1px solid var(--line);
    background: var(--card);
    color: var(--text);
    font-size: 13px;
    font-weight: 500;
    display: inline-flex;
    align-items: center;
    gap: 8px;
    cursor: pointer;
    box-shadow: var(--shadow-sm);
    transition: background-color 140ms var(--ease), border-color 140ms var(--ease), transform 120ms var(--ease);
  }}
  .btn:hover {{ background: var(--raised); border-color: var(--line-strong); }}
  .btn:active {{ transform: scale(0.98); }}

  /* Sections */
  section.tab {{ display: none; }}
  section.tab.active {{
    display: block;
    animation: enter 280ms var(--ease);
  }}
  @keyframes enter {{
    from {{ opacity: 0; transform: translateY(6px); }}
    to {{ opacity: 1; transform: translateY(0); }}
  }}

  /* KPI row: numbers only, equal heights, no color stripes */
  .kpi-row {{
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 16px;
    margin-bottom: 24px;
  }}
  .kpi {{
    background: var(--card);
    border: 1px solid var(--line);
    border-radius: 12px;
    padding: 20px;
    box-shadow: var(--shadow-sm);
  }}
  .kpi-label {{ font-size: 12px; color: var(--muted); margin-bottom: 8px; }}
  .kpi-val {{
    font-size: 28px;
    line-height: 1.05;
    font-weight: 500;
    letter-spacing: -0.02em;
    font-variant-numeric: tabular-nums;
    margin-bottom: 8px;
  }}
  .kpi-val.accent {{ color: var(--accent); }}
  .kpi-delta {{ font-size: 12px; color: var(--sub); font-variant-numeric: tabular-nums; }}

  /* Cards & grids */
  .card {{
    background: var(--card);
    border: 1px solid var(--line);
    border-radius: 12px;
    padding: 20px 24px;
    margin-bottom: 20px;
    box-shadow: var(--shadow-sm);
  }}
  .card-head {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 12px;
    margin-bottom: 12px;
  }}
  .card-title {{ margin: 0; font-size: 15px; font-weight: 500; color: var(--text); }}
  .card-note {{ margin: 0 0 12px; font-size: 13px; color: var(--muted); }}
  .card-meta {{ font-size: 12px; color: var(--muted); }}
  .split-main {{
    display: grid;
    grid-template-columns: minmax(0, 1.55fr) minmax(0, 1fr);
    gap: 20px;
    margin-bottom: 20px;
  }}
  .split-even {{
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 20px;
    margin-bottom: 20px;
  }}
  .split-main > .card, .split-even > .card {{ margin-bottom: 0; }}
  img.chart {{ width: 100%; height: auto; display: block; border-radius: 8px; }}

  /* Centered zero-axis factor gauges (Signature detail) */
  .gauge-row {{
    display: grid;
    grid-template-columns: 128px 56px minmax(100px, 1fr) 60px;
    gap: 12px;
    align-items: center;
    padding: 8px 0;
    border-bottom: 1px solid var(--line);
    font-size: 13px;
  }}
  .gauge-row:last-child {{ border-bottom: none; }}
  .g-name {{ color: var(--sub); white-space: nowrap; }}
  .g-raw {{ color: var(--muted); text-align: right; font-size: 12px; }}
  .g-val {{ text-align: right; font-size: 12px; font-weight: 500; }}
  .g-track {{
    height: 8px;
    background: var(--raised);
    border-radius: 4px;
    position: relative;
    overflow: hidden;
  }}
  .g-zero {{
    position: absolute;
    left: 50%;
    top: 0;
    bottom: 0;
    width: 1px;
    background: var(--line-strong);
    z-index: 2;
  }}
  .g-fill {{ position: absolute; top: 0; bottom: 0; border-radius: 2px; transition: width 220ms var(--ease); }}
  .g-fill.pos {{ background: var(--pos); }}
  .g-fill.neg {{ background: var(--neg); }}

  /* Tables */
  .tbl-scroll {{ overflow-x: auto; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{
    padding: 8px 12px;
    border-bottom: 1px solid var(--line);
    text-align: left;
    white-space: nowrap;
  }}
  th {{
    font-size: 12px;
    font-weight: 500;
    color: var(--muted);
    background: var(--card);
    position: sticky;
    top: 0;
    user-select: none;
  }}
  th.sortable {{ cursor: pointer; }}
  th.sortable:hover {{ color: var(--text); }}
  th.num, td.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  tr.row-hl td {{ background: var(--row-hover); font-weight: 500; }}
  tr.clickable {{ cursor: pointer; transition: background-color 120ms var(--ease); }}
  tr.clickable:hover td {{ background: var(--row-hover); }}
  tr.selected td {{ background: var(--row-sel); }}
  .pos {{ color: var(--pos); }}
  .neg {{ color: var(--neg); }}
  .muted {{ color: var(--muted); }}
  .empty {{ font-size: 13px; color: var(--muted); margin: 0; }}

  /* Factor spec ledger */
  .spec-tbl td {{ white-space: normal; vertical-align: top; padding: 12px; }}
  .f-title {{ font-weight: 500; color: var(--text); margin-bottom: 4px; }}
  .f-desc {{ font-size: 12px; color: var(--sub); line-height: 1.45; }}
  .w-bar {{ height: 4px; background: var(--raised); border-radius: 2px; margin-top: 8px; overflow: hidden; }}
  .w-bar span {{ display: block; height: 100%; background: var(--accent); }}
  code.formula {{
    display: block;
    font-family: ui-monospace, Consolas, monospace;
    font-size: 11px;
    color: var(--sub);
    background: var(--raised);
    border: 1px solid var(--line);
    border-radius: 6px;
    padding: 6px 8px;
    line-height: 1.45;
  }}
  .tag-quiet {{
    display: inline-block;
    margin-left: 8px;
    font-size: 11px;
    font-weight: 500;
    color: var(--brass);
    border: 1px solid rgba(201, 154, 78, 0.35);
    border-radius: 4px;
    padding: 1px 6px;
    vertical-align: middle;
  }}
  .status-text {{
    font-size: 12px;
    font-weight: 500;
    color: var(--sub);
    background: var(--raised);
    border: 1px solid var(--line);
    border-radius: 6px;
    padding: 3px 8px;
  }}

  /* Trade controls & inspector */
  .controls {{ display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 16px; }}
  .controls input, .controls select {{
    height: 36px;
    padding: 0 12px;
    background: var(--bg);
    color: var(--text);
    border: 1px solid var(--line);
    border-radius: 8px;
    font-size: 13px;
  }}
  .controls input {{ width: 220px; }}
  .inspector {{
    background: var(--bg);
    border: 1px solid var(--line);
    border-radius: 8px;
    padding: 16px 20px;
    margin-top: 16px;
  }}
  .inspector-head {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    flex-wrap: wrap;
    gap: 12px;
    padding-bottom: 12px;
    border-bottom: 1px solid var(--line);
    margin-bottom: 8px;
  }}
  .inspector-meta {{ font-size: 12px; color: var(--sub); margin: 12px 0 0; padding-top: 10px; border-top: 1px solid var(--line); line-height: 1.55; }}
  .inspector-meta b {{ font-weight: 500; color: var(--text); }}

  /* Stat list */
  .kv-list {{ margin: 0; padding: 0; list-style: none; }}
  .kv-list li {{
    display: flex;
    justify-content: space-between;
    gap: 16px;
    padding: 8px 0;
    border-bottom: 1px solid var(--line);
    font-size: 13px;
  }}
  .kv-list li:last-child {{ border-bottom: none; }}
  .kv-k {{ color: var(--sub); }}
  .kv-v {{ color: var(--text); font-family: ui-monospace, Consolas, monospace; font-variant-numeric: tabular-nums; text-align: right; }}

  footer {{
    margin-top: 32px;
    padding-top: 16px;
    border-top: 1px solid var(--line);
    font-size: 12px;
    color: var(--muted);
    display: flex;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px;
  }}

  @media (max-width: 1080px) {{
    .app {{ flex-direction: column; }}
    aside {{ width: 100%; height: auto; position: static; border-right: none; border-bottom: 1px solid var(--line); }}
    .kpi-row {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
    .split-main, .split-even {{ grid-template-columns: 1fr; }}
    .main {{ padding: 20px 16px 48px; }}
  }}
</style>
</head>
<body>
<div class="app">
  <aside>
    <div class="brand">
      <svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true">
        <rect x="2" y="13" width="3" height="9" rx="1" fill="var(--muted)" />
        <rect x="6.5" y="9" width="3" height="13" rx="1" fill="var(--sub)" />
        <rect x="11" y="5" width="3" height="17" rx="1" fill="var(--accent)" />
        <rect x="15.5" y="11" width="3" height="11" rx="1" fill="var(--sub)" />
        <rect x="20" y="7" width="3" height="15" rx="1" fill="var(--brass)" />
      </svg>
      <div>
        <div class="brand-name">Factor5</div>
        <div class="brand-sub">{_esc(sym)} research ledger</div>
      </div>
    </div>

    <div class="nav-group-label">Analysis</div>
    <button class="nav-btn active" data-tab="overview" onclick="openTab('overview', this)">
      {ICONS['overview']}<span class="nav-label">Overview</span><kbd>1</kbd>
    </button>
    <button class="nav-btn" data-tab="trades" onclick="openTab('trades', this)">
      {ICONS['trades']}<span class="nav-label">Trade ledger</span><kbd>2</kbd>
    </button>

    <div class="nav-group-label">Research</div>
    <button class="nav-btn" data-tab="factors" onclick="openTab('factors', this)">
      {ICONS['factors']}<span class="nav-label">Factors and IC</span><kbd>3</kbd>
    </button>
    <button class="nav-btn" data-tab="risk" onclick="openTab('risk', this)">
      {ICONS['risk']}<span class="nav-label">Risk and stress</span><kbd>4</kbd>
    </button>
    <button class="nav-btn" data-tab="robust" onclick="openTab('robust', this)">
      {ICONS['robust']}<span class="nav-label">Costs and checks</span><kbd>5</kbd>
    </button>

    <div class="sidebar-spacer"></div>
    <div class="side-meta">
      <div class="side-meta-row"><span>Instrument</span><span class="side-meta-val mono">{_esc(sym)}</span></div>
      <div class="side-meta-row"><span>Exchange</span><span class="side-meta-val">NYSE Arca</span></div>
      <div class="side-meta-row"><span>Credit proxy</span><span class="side-meta-val mono">HYG/IEF</span></div>
      <div class="side-meta-row"><span>Round-trip cost</span><span class="side-meta-val mono">16 bps</span></div>
      <div class="side-meta-row"><span>Audit diff</span><span class="side-meta-val mono">{_fmt_money(float(rec.get('rounding_diff', 0)), signed=True)}</span></div>
      <div class="side-meta-row"><span>Shortcuts</span><span class="side-meta-val"><kbd>T</kbd> <kbd>/</kbd></span></div>
    </div>
  </aside>

  <main class="main">
    <div class="topbar">
      <div>
        <h1 class="page-title" id="pageTitle">Overview</h1>
        <p class="page-sub">Dev {cfg['splits']['dev_start']} to {cfg['splits']['dev_end']} &middot; Holdout {cfg['splits']['holdout_start']} to {cfg['splits']['holdout_end']} (seen) &middot; Next-open causal fills</p>
      </div>
      <div class="top-actions">
        <button class="btn" id="themeBtn" onclick="toggleTheme()">{ICONS['theme']}<span id="themeTxt">Light theme</span></button>
      </div>
    </div>

    <!-- OVERVIEW -->
    <section id="tab-overview" class="tab active">
      <div class="kpi-row">
        <div class="kpi">
          <div class="kpi-label">Holdout return (seen)</div>
          <div class="kpi-val accent">{hm['Total Return (%)']:+.2f}%</div>
          <div class="kpi-delta">EM {hem['Total Return (%)']:+.2f}% &middot; B&amp;H {hb['Total Return (%)']:+.2f}%</div>
        </div>
        <div class="kpi">
          <div class="kpi-label">Holdout max drawdown</div>
          <div class="kpi-val">{hm['Max Drawdown (%)']:.2f}%</div>
          <div class="kpi-delta">EM {hem['Max Drawdown (%)']:.2f}% &middot; B&amp;H {hb['Max Drawdown (%)']:.2f}%</div>
        </div>
        <div class="kpi">
          <div class="kpi-label">Holdout Sharpe (n={int(hm['Total Trades'])})</div>
          <div class="kpi-val">{hm['Sharpe Ratio']:.3f}</div>
          <div class="kpi-delta">EM {hem['Sharpe Ratio']:.3f} &middot; 95% CI {bs_ho.get('strategy_sharpe_ci95')}</div>
        </div>
        <div class="kpi">
          <div class="kpi-label">Market beta (full)</div>
          <div class="kpi-val">{rr.get('beta', 0):.3f}</div>
          <div class="kpi-delta">Mostly low exposure ({fm['Avg Exposure (%)']:.1f}% avg)</div>
        </div>
      </div>

      <div class="card">
        <div class="card-head">
          <h2 class="card-title">Equity curve and drawdown</h2>
          <span class="card-meta mono">Full span {fm['Total Return (%)']:+.2f}% vs EM {fem['Total Return (%)']:+.2f}% &middot; Breaker {'clear' if not fm['Circuit Breaker Triggered'] else 'hit'}</span>
        </div>
        {_chart_img('equity_and_drawdown', 'Portfolio value and drawdown')}
      </div>

      <div class="card">
        <div class="card-head">
          <h2 class="card-title">Segment comparison (total return, with dividends)</h2>
          <span class="card-meta">EM = constant average-exposure SPY blend in 0% cash</span>
        </div>
        {comp_tbl}
      </div>

      <div class="split-main">
        <div class="card">
          <div class="card-head">
            <h2 class="card-title">Annual returns</h2>
            <span class="card-meta">Net of 16 bps round-trip</span>
          </div>
          {annual_tbl}
        </div>
        <div class="card">
          <div class="card-head">
            <h2 class="card-title">Latest session ({_esc(ls.get('date',''))})</h2>
            <span class="status-text mono">{_esc(ls.get('action','STAY_OUT'))}</span>
          </div>
          <p class="card-note mono">Close {_fmt_money(float(ls.get('close',0)))} &middot; Score {float(ls.get('score',0)):+.3f} &middot; Stop {_fmt_money(float(ls.get('suggested_stop_price',0)))}</p>
          {latest_rows_html}
        </div>
      </div>

      <div class="card">
        <div class="card-head">
          <h2 class="card-title">Monthly returns heatmap</h2>
          <span class="card-meta">Calendar month returns, 2020 to 2026</span>
        </div>
        {_chart_img('monthly_returns_heatmap', 'Monthly returns heatmap')}
      </div>

      <div class="card">
        <div class="card-head">
          <h2 class="card-title">Performance by market regime</h2>
          <span class="card-meta">Causal SMA200 and trailing volatility split</span>
        </div>
        {regime_tbl}
      </div>
    </section>

    <!-- TRADES -->
    <section id="tab-trades" class="tab">
      <div class="card">
        <div class="card-head">
          <h2 class="card-title">Executed trade ledger</h2>
          <button class="btn" onclick="exportCsv()">{ICONS['download']}<span>Export CSV</span></button>
        </div>
        <div class="controls">
          <input id="tradeSearch" type="text" placeholder="Search trades" oninput="renderTrades()" />
          <select id="exitFilter" onchange="renderTrades()">
            <option value="ALL">All exits</option>
            <option value="SIGNAL">Signal</option>
            <option value="STOP_LOSS">Stop-loss</option>
            <option value="TRAILING_STOP">Trailing stop</option>
            <option value="CIRCUIT_BREAKER">Circuit breaker</option>
          </select>
          <select id="outcomeFilter" onchange="renderTrades()">
            <option value="ALL">All outcomes</option>
            <option value="WIN">Winners</option>
            <option value="LOSS">Losers</option>
          </select>
          <span class="card-meta mono" id="tradeCount"></span>
        </div>
        <div class="tbl-scroll" style="max-height: 360px; overflow-y: auto;">
          <table>
            <thead><tr>
              <th class="sortable num" onclick="sortTrades('trade_id')">#</th>
              <th class="sortable" onclick="sortTrades('entry_date')">Entry</th>
              <th class="sortable" onclick="sortTrades('exit_date')">Exit</th>
              <th class="sortable num" onclick="sortTrades('shares')">Shares</th>
              <th class="sortable num" onclick="sortTrades('entry_price')">Entry $</th>
              <th class="sortable num" onclick="sortTrades('exit_price')">Exit $</th>
              <th class="sortable num" onclick="sortTrades('position_pct')">Size</th>
              <th class="sortable num" onclick="sortTrades('entry_score')">Score</th>
              <th class="sortable num" onclick="sortTrades('pnl_pct')">P&amp;L %</th>
              <th class="sortable num" onclick="sortTrades('pnl_dollars')">P&amp;L $</th>
              <th class="sortable num" onclick="sortTrades('holding_days')">Days</th>
              <th class="sortable" onclick="sortTrades('exit_type')">Exit</th>
            </tr></thead>
            <tbody id="tradeBody"></tbody>
          </table>
        </div>
        <div id="tradeDetail" class="inspector muted">Select a trade row to view its weighted factor attribution. Use Up and Down arrow keys to step through trades.</div>
      </div>

      <div class="card">
        <div class="card-head">
          <h2 class="card-title">Composite score and execution timeline</h2>
          <span class="card-meta">Entry +{cfg['strategy']['entry_threshold']:.2f} &middot; Exit {cfg['strategy']['exit_threshold']:.2f}</span>
        </div>
        {_chart_img('composite_score_and_trades', 'Composite score and executions')}
      </div>
    </section>

    <!-- FACTORS -->
    <section id="tab-factors" class="tab">
      <div class="card">
        <div class="card-head">
          <h2 class="card-title">Factor specification</h2>
          <span class="card-meta">Weights locked before holdout evaluation</span>
        </div>
        {factor_ledger_html}
      </div>

      <div class="card">
        <div class="card-head">
          <h2 class="card-title">Ablation study (breaker off)</h2>
          <span class="card-meta">Negative delta means the locked factor helped without halt confounding</span>
        </div>
        {_chart_img('factor_ablation', 'Leave-one-out Sharpe ablation')}
        <div style="margin-top: 16px;">{ablation_tbl}</div>
      </div>

      <div class="card">
        <div class="card-head">
          <h2 class="card-title">Ablation study (locked rules, halts marked)</h2>
          <span class="card-meta">Shows which runs hit the 12% circuit breaker and stopped trading</span>
        </div>
        {ablation_locked_tbl}
      </div>

      <div class="split-even">
        <div class="card">
          <div class="card-head">
            <h2 class="card-title">Factor correlation (dev)</h2>
            <span class="card-meta">Pearson r</span>
          </div>
          {_chart_img('factor_correlation', 'Factor correlation matrix')}
        </div>
        <div class="card">
          <div class="card-head">
            <h2 class="card-title">Multi-horizon rank IC (dev)</h2>
            <span class="card-meta">Diagnostic only</span>
          </div>
          {ic_tbl}
          <p class="card-note" style="margin: 12px 0 0;">Rank IC measures alignment between each factor and subsequent forward returns over 5, 20, 60, and 120 sessions. It is never fed back into trading rules.</p>
        </div>
      </div>
    </section>

    <!-- RISK -->
    <section id="tab-risk" class="tab">
      <div class="split-even">
        <div class="card">
          <h2 class="card-title" style="margin-bottom: 12px;">Targets vs actuals (by segment)</h2>
          <table>
            <thead><tr><th>Segment / Period</th><th class="num">Target</th><th class="num">Avg actual</th><th class="num">Hits</th><th class="num">Hit rate</th></tr></thead>
            <tbody>
              <tr><td>Dev &middot; Daily</td><td class="num">+{td_s['daily']['target_pct']:.2f}%</td><td class="num">{td_s['daily']['avg_return_pct']:+.3f}%</td><td class="num">{td_s['daily']['hit_count']}/{td_s['daily']['periods']}</td><td class="num">{td_s['daily']['hit_rate_pct']:.1f}%</td></tr>
              <tr><td>Dev &middot; Weekly</td><td class="num">+{td_s['weekly']['target_pct']:.2f}%</td><td class="num">{td_s['weekly']['avg_return_pct']:+.3f}%</td><td class="num">{td_s['weekly']['hit_count']}/{td_s['weekly']['periods']}</td><td class="num">{td_s['weekly']['hit_rate_pct']:.1f}%</td></tr>
              <tr><td>Dev &middot; Monthly</td><td class="num">+{td_s['monthly']['target_pct']:.2f}%</td><td class="num">{td_s['monthly']['avg_return_pct']:+.3f}%</td><td class="num">{td_s['monthly']['hit_count']}/{td_s['monthly']['periods']}</td><td class="num">{td_s['monthly']['hit_rate_pct']:.1f}%</td></tr>
              <tr><td>Holdout &middot; Daily</td><td class="num">+{th_s['daily']['target_pct']:.2f}%</td><td class="num">{th_s['daily']['avg_return_pct']:+.3f}%</td><td class="num">{th_s['daily']['hit_count']}/{th_s['daily']['periods']}</td><td class="num">{th_s['daily']['hit_rate_pct']:.1f}%</td></tr>
              <tr><td>Holdout &middot; Weekly</td><td class="num">+{th_s['weekly']['target_pct']:.2f}%</td><td class="num">{th_s['weekly']['avg_return_pct']:+.3f}%</td><td class="num">{th_s['weekly']['hit_count']}/{th_s['weekly']['periods']}</td><td class="num">{th_s['weekly']['hit_rate_pct']:.1f}%</td></tr>
              <tr><td>Holdout &middot; Monthly</td><td class="num">+{th_s['monthly']['target_pct']:.2f}%</td><td class="num">{th_s['monthly']['avg_return_pct']:+.3f}%</td><td class="num">{th_s['monthly']['hit_count']}/{th_s['monthly']['periods']}</td><td class="num">{th_s['monthly']['hit_rate_pct']:.1f}%</td></tr>
              <tr><td>Full &middot; Daily</td><td class="num">+{tf['daily']['target_pct']:.2f}%</td><td class="num">{tf['daily']['avg_return_pct']:+.3f}%</td><td class="num">{tf['daily']['hit_count']}/{tf['daily']['periods']}</td><td class="num">{tf['daily']['hit_rate_pct']:.1f}%</td></tr>
              <tr><td>Full &middot; Weekly</td><td class="num">+{tf['weekly']['target_pct']:.2f}%</td><td class="num">{tf['weekly']['avg_return_pct']:+.3f}%</td><td class="num">{tf['weekly']['hit_count']}/{tf['weekly']['periods']}</td><td class="num">{tf['weekly']['hit_rate_pct']:.1f}%</td></tr>
              <tr><td>Full &middot; Monthly</td><td class="num">+{tf['monthly']['target_pct']:.2f}%</td><td class="num">{tf['monthly']['avg_return_pct']:+.3f}%</td><td class="num">{tf['monthly']['hit_count']}/{tf['monthly']['periods']}</td><td class="num">{tf['monthly']['hit_rate_pct']:.1f}%</td></tr>
            </tbody>
          </table>
          <p class="card-note" style="margin: 12px 0 0;">Triggers vs realized: worst trade {fm.get('Worst Trade (%)',0):.2f}% (trigger -2.5%), worst equity loss {fm.get('Worst Equity Loss (%)',0):.2f}% (target -1.5%). Daily pauses: {tf['limit_event_counts'].get('DAILY_LOSS_LIMIT',0)} &middot; Monthly pauses: {tf['limit_event_counts'].get('MONTHLY_LOSS_LIMIT',0)} &middot; Vol vetoes: {fm.get('Vetoed Signals',0)}</p>
        </div>
        <div class="card">
          <h2 class="card-title" style="margin-bottom: 8px;">Risk and resampling summary</h2>
          <ul class="kv-list">
            <li><span class="kv-k">Market beta vs {_esc(sym)}</span><span class="kv-v">{rr.get('beta',0)}</span></li>
            <li><span class="kv-k">Ulcer index</span><span class="kv-v">{rr.get('ulcer_index',0)}</span></li>
            <li><span class="kv-k">Max drawdown duration</span><span class="kv-v">{rr.get('max_dd_duration_days',0)} trading days</span></li>
            <li><span class="kv-k">Monthly capture (up / down vs B&amp;H)</span><span class="kv-v">{rr.get('monthly_upside_capture_pct',0)}% / {rr.get('monthly_downside_capture_pct',0)}%</span></li>
            <li><span class="kv-k">Longest streak (win / loss)</span><span class="kv-v">{rr.get('max_win_streak',0)} / {rr.get('max_loss_streak',0)} trades</span></li>
            <li><span class="kv-k">Holdout Sharpe 95% CI (n={int(hm['Total Trades'])} trades)</span><span class="kv-v">{bs_ho.get('strategy_sharpe_ci95')}</span></li>
            <li><span class="kv-k">Full Sharpe 95% CI</span><span class="kv-v">{bs.get('strategy_sharpe_ci95')}</span></li>
            <li><span class="kv-k">Monte Carlo max DD (p50 / p5 worst)</span><span class="kv-v">{mc.get('max_dd_p50_pct',0):.2f}% / {mc.get('max_dd_p5_worst_pct',0):.2f}%</span></li>
          </ul>
        </div>
      </div>

      <div class="card">
        <div class="card-head">
          <h2 class="card-title">One-change-at-a-time risk-layer ablation (fixed 60% size)</h2>
          <span class="card-meta">Size held constant so stop width does not confound exposure</span>
        </div>
        {risk_layer_tbl}
      </div>

      <div class="card">
        <div class="card-head">
          <h2 class="card-title">External CBOE ^VIX cross-check</h2>
          <span class="card-meta mono">r(VIX, RV20) = {vs.get('corr_vix_vs_rv20',0)} &middot; r(VIX, factor) = {vs.get('corr_vix_vs_vol_regime',0)}</span>
        </div>
        <p class="card-note">Average ^VIX on vetoed entry signals: {vs.get('avg_vix_when_vetoed',0)} vs {vs.get('avg_vix_otherwise',0)} otherwise ({vs.get('vix_gt_30_days',0)} days with VIX at or above 30).</p>
        {_chart_img('vix_and_vol_regime', 'CBOE VIX vs causal volatility regime')}
      </div>

      <div class="card">
        <div class="card-head">
          <h2 class="card-title">Dev-only parameter plateau and exit forensics</h2>
          <span class="card-meta">No holdout tuning</span>
        </div>
        {_chart_img('dev_sensitivity_and_exits', 'Dev Sharpe plateau and exit forensics')}
        <div style="margin-top: 16px;">{exit_tbl}</div>
      </div>

      <div class="card">
        <div class="card-head">
          <h2 class="card-title">Rolling 1-year Sharpe ratio</h2>
          <span class="card-meta">252-day trailing window</span>
        </div>
        {_chart_img('rolling_sharpe', 'Rolling 1-year Sharpe ratio')}
      </div>

      <div class="card">
        <div class="card-head">
          <h2 class="card-title">Regime comparison and Monte Carlo sequence risk</h2>
          <span class="card-meta">2,000 trade-order permutations</span>
        </div>
        {_chart_img('regime_and_montecarlo', 'Regime breakdown and Monte Carlo')}
      </div>

      <div class="card">
        <div class="card-head">
          <h2 class="card-title">Stress test suite (dev window)</h2>
          <span class="card-meta">Five invariant-preserving shock scenarios</span>
        </div>
        {stress_tbl}
      </div>
    </section>

    <!-- ROBUSTNESS -->
    <section id="tab-robust" class="tab">
      <div class="card">
        <div class="card-head">
          <h2 class="card-title">Transaction cost sensitivity</h2>
          <span class="card-meta">Full span 2020 to 2026</span>
        </div>
        {cost_tbl}
      </div>

      <div class="card">
        <div class="card-head">
          <h2 class="card-title">Untuned cross-instrument check</h2>
          <span class="card-meta">Same locked SPY weights, zero retuning</span>
        </div>
        {cross_tbl}
      </div>

      <div class="card">
        <div class="card-head">
          <h2 class="card-title">Idle cash yield context</h2>
          <span class="card-meta">Reference only; core baseline uses 0%</span>
        </div>
        <ul class="kv-list">
          <li><span class="kv-k">Average idle cash balance</span><span class="kv-v">{cy.get('avg_idle_cash_pct',0):.1f}%</span></li>
          <li><span class="kv-k">Core baseline (0% idle cash)</span><span class="kv-v">{cy.get('core_0pct_return_pct',0):+.2f}%</span></li>
          <li><span class="kv-k">Illustrative flat {cy.get('annual_yield_pct',4.0):.1f}% sweep (actual rates ~0%–5% across 2020–2026)</span><span class="kv-v">{cy.get('with_tbill_sweep_return_pct',0):+.2f}% (Sharpe {cy.get('with_tbill_sweep_sharpe',0):.3f})</span></li>
        </ul>
      </div>
    </section>

    <footer>
      <span>Factor5 &middot; Historical simulation only, no real money</span>
      <span class="mono">Generated offline from bundled CSV data</span>
    </footer>
  </main>
</div>

<script>
const TRADES = {trades_json};
const FLABELS = {factor_labels_json};
const FWEIGHTS = {weights_json};
const CHARTS = {charts_json};
const PAGE_TITLES = {{
  overview: 'Overview',
  trades: 'Trade ledger',
  factors: 'Factors and IC',
  risk: 'Risk and stress',
  robust: 'Costs and checks'
}};
const TAB_ORDER = ['overview', 'trades', 'factors', 'risk', 'robust'];
let SORT_KEY = 'trade_id';
let SORT_ASC = true;
let SELECTED_ID = TRADES.length ? TRADES[0].trade_id : null;
let LAST_FILTERED = [];

function esc(s) {{
  return String(s ?? '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}}

function fmtMoney(v, signed = false) {{
  const n = Number(v);
  const abs = Math.abs(n).toLocaleString('en-US', {{ minimumFractionDigits: 2, maximumFractionDigits: 2 }});
  if (n < 0) return `-$${{abs}}`;
  if (signed && n > 0) return `+$${{abs}}`;
  return `$${{abs}}`;
}}

function applyChartTheme(theme) {{
  const suite = CHARTS[theme] || CHARTS.dark;
  document.querySelectorAll('img[data-chart]').forEach(img => {{
    const key = img.getAttribute('data-chart');
    if (suite[key]) img.src = suite[key];
  }});
}}

function toggleTheme() {{
  const root = document.documentElement;
  const next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
  root.setAttribute('data-theme', next);
  document.getElementById('themeTxt').textContent = next === 'dark' ? 'Light theme' : 'Dark theme';
  applyChartTheme(next);
}}

function openTab(name, btn) {{
  document.querySelectorAll('section.tab').forEach(el => el.classList.remove('active'));
  document.querySelectorAll('.nav-btn').forEach(el => el.classList.remove('active'));
  document.getElementById('tab-' + name).classList.add('active');
  const targetBtn = btn || document.querySelector(`.nav-btn[data-tab="${{name}}"]`);
  if (targetBtn) targetBtn.classList.add('active');
  document.getElementById('pageTitle').textContent = PAGE_TITLES[name] || name;
  window.scrollTo({{ top: 0, behavior: 'instant' }});
}}

function sortTrades(key) {{
  if (SORT_KEY === key) SORT_ASC = !SORT_ASC;
  else {{ SORT_KEY = key; SORT_ASC = true; }}
  renderTrades();
}}

function exitLabel(code) {{
  if (code === 'STOP_LOSS') return 'Stop-loss';
  if (code === 'TRAILING_STOP') return 'Trailing stop';
  if (code === 'CIRCUIT_BREAKER') return 'Circuit breaker';
  if (code === 'SIGNAL') return 'Signal';
  return code;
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
  }}).sort((a, b) => {{
    const va = a[SORT_KEY], vb = b[SORT_KEY];
    if (typeof va === 'number' && typeof vb === 'number') return SORT_ASC ? va - vb : vb - va;
    return SORT_ASC ? String(va).localeCompare(String(vb)) : String(vb).localeCompare(String(va));
  }});
  LAST_FILTERED = rows;
  document.getElementById('tradeCount').textContent = `${{rows.length}} of ${{TRADES.length}} trades`;
  document.getElementById('tradeBody').innerHTML = rows.map(t => `
    <tr class="clickable ${{t.trade_id === SELECTED_ID ? 'selected' : ''}}" onclick="showTrade(${{t.trade_id}})">
      <td class="num mono">${{t.trade_id}}</td>
      <td class="mono">${{esc(t.entry_date)}}</td>
      <td class="mono">${{esc(t.exit_date)}}</td>
      <td class="num mono">${{t.shares}}</td>
      <td class="num mono">${{fmtMoney(t.entry_price)}}</td>
      <td class="num mono">${{fmtMoney(t.exit_price)}}</td>
      <td class="num mono">${{Number(t.position_pct).toFixed(0)}}%</td>
      <td class="num mono">${{Number(t.entry_score).toFixed(3)}}</td>
      <td class="num mono ${{t.pnl_pct >= 0 ? 'pos' : 'neg'}}">${{t.pnl_pct >= 0 ? '+' : ''}}${{Number(t.pnl_pct).toFixed(2)}}%</td>
      <td class="num mono ${{t.pnl_dollars >= 0 ? 'pos' : 'neg'}}">${{fmtMoney(t.pnl_dollars, true)}}</td>
      <td class="num mono">${{t.holding_days}}</td>
      <td>${{esc(exitLabel(t.exit_type))}}</td>
    </tr>`).join('');
}}

function showTrade(id) {{
  SELECTED_ID = id;
  renderTrades();
  const t = TRADES.find(x => x.trade_id === id);
  if (!t) return;
  const bars = Object.keys(FLABELS).map(k => {{
    const raw = Number(t['entry_' + k] ?? 0);
    const contrib = Number(t['contrib_' + k] ?? 0);
    const half = Math.min(Math.abs(contrib) / 0.25, 1) * 50;
    const fill = contrib >= 0
      ? `<div class="g-fill pos" style="left:50%; width:${{half}}%"></div>`
      : `<div class="g-fill neg" style="left:${{50 - half}}%; width:${{half}}%"></div>`;
    const cls = contrib >= 0 ? 'pos' : 'neg';
    return `<div class="gauge-row">
      <span class="g-name">${{esc(FLABELS[k])}} <span class="muted mono">(${{Number(FWEIGHTS[k]).toFixed(2)}})</span></span>
      <span class="g-raw mono">${{raw >= 0 ? '+' : ''}}${{raw.toFixed(2)}}</span>
      <div class="g-track"><div class="g-zero"></div>${{fill}}</div>
      <span class="g-val mono ${{cls}}">${{contrib >= 0 ? '+' : ''}}${{contrib.toFixed(3)}}</span>
    </div>`;
  }}).join('');
  document.getElementById('tradeDetail').innerHTML = `
    <div class="inspector-head">
      <span style="font-weight:500;">Trade #${{t.trade_id}} &middot; <span class="mono">${{esc(t.entry_date)}}</span> to <span class="mono">${{esc(t.exit_date)}}</span> (${{t.holding_days}} days)</span>
      <span class="mono ${{t.pnl_pct >= 0 ? 'pos' : 'neg'}}">${{t.pnl_pct >= 0 ? '+' : ''}}${{Number(t.pnl_pct).toFixed(2)}}% (${{fmtMoney(t.pnl_dollars, true)}}) &middot; Fees ${{fmtMoney(t.commission_paid)}}</span>
    </div>
    ${{bars}}
    <p class="inspector-meta"><b>Entry:</b> ${{esc(t.entry_reason)}}</p>
    <p class="inspector-meta" style="margin-top:6px; padding-top:0; border-top:none;"><b>Exit (${{esc(exitLabel(t.exit_type))}}):</b> ${{esc(t.exit_reason)}}</p>
  `;
}}

function exportCsv() {{
  if (!LAST_FILTERED.length) return;
  const cols = ['trade_id','entry_date','exit_date','shares','entry_price','exit_price','position_pct','entry_score','pnl_pct','pnl_dollars','holding_days','exit_type','entry_reason','exit_reason'];
  const lines = [cols.join(',')].concat(LAST_FILTERED.map(r => cols.map(c => '"' + String(r[c] ?? '').replace(/"/g,'""') + '"').join(',')));
  const blob = new Blob([lines.join('\\n')], {{ type: 'text/csv' }});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'factor5_trades.csv';
  a.click();
}}

document.addEventListener('keydown', e => {{
  const tag = (document.activeElement?.tagName || '').toLowerCase();
  if (tag === 'input' || tag === 'select' || tag === 'textarea') return;
  if (e.key >= '1' && e.key <= '5') {{
    openTab(TAB_ORDER[Number(e.key) - 1]);
  }} else if (e.key === 't' || e.key === 'T') {{
    toggleTheme();
  }} else if (e.key === '/') {{
    e.preventDefault();
    openTab('trades');
    setTimeout(() => document.getElementById('tradeSearch').focus(), 20);
  }} else if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && document.getElementById('tab-trades').classList.contains('active') && LAST_FILTERED.length) {{
    e.preventDefault();
    const idx = Math.max(0, LAST_FILTERED.findIndex(x => x.trade_id === SELECTED_ID));
    const nextIdx = e.key === 'ArrowDown' ? Math.min(LAST_FILTERED.length - 1, idx + 1) : Math.max(0, idx - 1);
    showTrade(LAST_FILTERED[nextIdx].trade_id);
  }}
}});

renderTrades();
if (TRADES.length) showTrade(TRADES[0].trade_id);
</script>
</body>
</html>"""
    out_path.write_text(page, encoding="utf-8")
    return out_path
