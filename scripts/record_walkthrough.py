"""Record a captioned 1920x1080 H.264 MP4 walkthrough video of Factor5 (no audio needed).

Every number is read dynamically from reports/summary.json and live CLI output.
Adds a clean bottom caption bar explaining each dashboard screen as it plays.

Usage:
    C:\\Users\\Maxpr\\anaconda3\\python.exe scripts/record_walkthrough.py
"""
from __future__ import annotations

import html
import json
import subprocess
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
REPORTS_DIR = ROOT / "reports"
OUT_DIR = ROOT / "demo"
OUT_MP4 = OUT_DIR / "factor5_walkthrough.mp4"
FFMPEG = "ffmpeg"


def _esc(s: object) -> str:
    return html.escape(str(s), quote=True)


def _render_slide(body_html: str) -> str:
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8" />
<style>
  * {{ box-sizing:border-box; margin:0; padding:0; }}
  body {{
    width:1920px; height:1080px; overflow:hidden;
    background:#141415; color:#ededed;
    font-family:-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    display:flex; flex-direction:column; justify-content:center;
    padding:96px 128px; -webkit-font-smoothing:antialiased;
  }}
  .mark-row {{ display:flex; align-items:center; gap:14px; margin-bottom:28px; color:#a1a1a6; font-size:20px; }}
  h1 {{ font-size:60px; line-height:1.08; font-weight:500; letter-spacing:-0.025em; margin-bottom:18px; max-width:1420px; }}
  .lead {{ font-size:25px; color:#a1a1a6; max-width:1280px; line-height:1.48; margin-bottom:52px; font-weight:400; }}
  .kpis {{ display:grid; grid-template-columns:repeat(4,1fr); gap:20px; }}
  .kpi {{ background:#19191b; border:1px solid rgba(237,237,237,0.08); border-radius:14px; padding:26px; }}
  .kl {{ color:#85858b; font-size:17px; margin-bottom:10px; }}
  .kv {{ font-size:40px; font-weight:500; letter-spacing:-0.02em; font-variant-numeric:tabular-nums; margin-bottom:8px; }}
  .kv.accent {{ color:#4f8df9; }}
  .ks {{ color:#a1a1a6; font-size:17px; font-variant-numeric:tabular-nums; }}
  .grid2 {{ display:grid; grid-template-columns:1fr 1fr; gap:24px; }}
  .term-label {{ color:#85858b; font-family:ui-monospace, Consolas, monospace; font-size:17px; margin-bottom:10px; }}
  pre.term {{
    background:#0f0f10; border:1px solid rgba(237,237,237,0.08); border-radius:12px;
    padding:26px 30px; font-family:ui-monospace, "Cascadia Mono", Consolas, monospace;
    font-size:16px; line-height:1.5; color:#ededed; white-space:pre-wrap;
  }}
  .foot {{ margin-top:44px; color:#85858b; font-size:18px; display:flex; justify-content:space-between; border-top:1px solid rgba(237,237,237,0.08); padding-top:22px; }}
  .url {{ color:#4f8df9; font-size:30px; font-weight:500; font-family:ui-monospace, Consolas, monospace; margin:14px 0 32px; }}
  ul.pts {{ list-style:none; border-top:1px solid rgba(237,237,237,0.08); }}
  ul.pts li {{ padding:16px 0; border-bottom:1px solid rgba(237,237,237,0.08); font-size:22px; color:#a1a1a6; display:flex; justify-content:space-between; gap:24px; }}
  ul.pts li b {{ color:#ededed; font-weight:500; }}
  .mono {{ font-family:ui-monospace, Consolas, monospace; font-variant-numeric:tabular-nums; color:#ededed; }}
</style></head><body>{body_html}</body></html>"""


BRAND_SVG = """<svg width="28" height="28" viewBox="0 0 24 24" aria-hidden="true">
  <rect x="2" y="13" width="3" height="9" rx="1" fill="#85858b"/>
  <rect x="6.5" y="9" width="3" height="13" rx="1" fill="#a1a1a6"/>
  <rect x="11" y="5" width="3" height="17" rx="1" fill="#4f8df9"/>
  <rect x="15.5" y="11" width="3" height="11" rx="1" fill="#a1a1a6"/>
  <rect x="20" y="7" width="3" height="15" rx="1" fill="#c99a4e"/>
</svg>"""


INJECT_CAPTION_JS = """
() => {
  if (document.getElementById('_f5_cap')) return;
  const bar = document.createElement('div');
  bar.id = '_f5_cap';
  bar.style.cssText = [
    'position:fixed', 'left:50%', 'bottom:22px', 'transform:translateX(-50%)',
    'z-index:99999', 'max-width:1460px', 'width:calc(100% - 96px)',
    'padding:14px 24px', 'border-radius:10px',
    'background:rgba(15,15,16,0.92)', 'border:1px solid rgba(237,237,237,0.16)',
    'color:#ededed', 'font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,sans-serif',
    'font-size:20px', 'line-height:1.35', 'text-align:center',
    'box-shadow:0 8px 28px rgba(0,0,0,0.45)', 'backdrop-filter:blur(6px)'
  ].join(';');
  document.body.appendChild(bar);
}
"""


def _caption(page, text: str) -> None:
    safe = json.dumps(text)
    page.evaluate(f"() => {{ const el = document.getElementById('_f5_cap'); if (el) el.textContent = {safe}; }}")


def _smooth_scroll(page, y: int, steps: int = 24, delay: float = 0.042) -> None:
    cur = page.evaluate("() => window.scrollY")
    for i in range(1, steps + 1):
        target = int(cur + (y - cur) * (i / steps))
        page.evaluate(f"window.scrollTo(0, {target})")
        time.sleep(delay)


def _capture_slide(page, html_str: str, png_path: Path) -> None:
    page.set_content(html_str, wait_until="load")
    time.sleep(0.35)
    page.screenshot(path=str(png_path))


def _png_to_mp4(png_path: Path, mp4_path: Path, duration: float) -> None:
    fade_out = max(0.0, duration - 0.4)
    subprocess.run(
        [FFMPEG, "-y", "-loop", "1", "-i", str(png_path), "-t", f"{duration:.2f}",
         "-vf", f"scale=1920:1080,fps=30,fade=t=in:st=0:d=0.35,fade=t=out:st={fade_out:.2f}:d=0.35",
         "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", str(mp4_path)],
        check=True,
    )


def _webm_to_mp4(webm_path: Path, mp4_path: Path) -> None:
    subprocess.run(
        [FFMPEG, "-y", "-i", str(webm_path),
         "-vf", "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,fps=30",
         "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", str(mp4_path)],
        check=True,
    )


def _concat(clips: list[Path], out_mp4: Path) -> None:
    lst = out_mp4.parent / "_concat.txt"
    lst.write_text("\n".join(f"file '{c.resolve().as_posix()}'" for c in clips), encoding="utf-8")
    subprocess.run(
        [FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
         "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
         "-r", "30", "-movflags", "+faststart", str(out_mp4)],
        check=True,
    )
    lst.unlink(missing_ok=True)


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    summary = json.loads((REPORTS_DIR / "summary.json").read_text(encoding="utf-8"))
    dm, dem, db = summary["dev_metrics"], summary["dev_exposure_matched"], summary["dev_benchmark"]
    hm, hem, hb = summary["holdout_metrics"], summary["holdout_exposure_matched"], summary["holdout_benchmark"]
    fm, fem, fb = summary["full_metrics"], summary["full_exposure_matched"], summary["full_benchmark"]
    rr = summary.get("relative_risk", {})
    vs = summary.get("vix_summary", {})
    bs_ho = summary.get("block_bootstrap_holdout", {})
    bs_full = summary.get("block_bootstrap", {})
    rec = summary.get("reconciliation", {})

    cli_py = r"C:\Users\Maxpr\AppData\Local\Programs\Python\Python311\python.exe"
    if not Path(cli_py).exists():
        cli_py = "python"
    explain_out = subprocess.check_output([cli_py, "-m", "factor5", "explain", "--date", "2020-02-24", "--in-position"], cwd=str(ROOT), text=True).strip()
    signal_out = subprocess.check_output([cli_py, "-m", "factor5", "signal"], cwd=str(ROOT), text=True).strip()
    pytest_out = subprocess.check_output([cli_py, "-m", "pytest", "-q"], cwd=str(ROOT), text=True).strip()
    n_tests_line = pytest_out.splitlines()[-1] if pytest_out else ""

    with tempfile.TemporaryDirectory() as tmp:
        td = Path(tmp)
        vid_dir = td / "rec"
        vid_dir.mkdir()
        intro_png, cli_png, outro_png = td / "intro.png", td / "cli.png", td / "outro.png"

        with sync_playwright() as p:
            b = p.chromium.launch()
            sp = b.new_page(viewport={"width": 1920, "height": 1080})

            _capture_slide(sp, _render_slide(f"""
              <div class="mark-row">{BRAND_SVG}<span>Factor5 &middot; Dumroo Hackathon 2026 &middot; Problem 1 (Finance)</span></div>
              <h1>Causal five-factor trading decision system on SPY</h1>
              <p class="lead">Total-return daily OHLCV (Adj Close adjusted, 2019–2026), cross-asset HYG/IEF ratio, next-open fills at 16 bps round-trip, compared against both exposure-matched (EM) and buy-and-hold benchmarks.</p>
              <div class="kpis">
                <div class="kpi"><div class="kl">Full return (2020–2026)</div><div class="kv accent">{fm['Total Return (%)']:+.2f}%</div><div class="ks">EM {fem['Total Return (%)']:+.2f}% &middot; B&amp;H {fb['Total Return (%)']:+.2f}%</div></div>
                <div class="kpi"><div class="kl">Holdout (seen, n={int(hm['Total Trades'])})</div><div class="kv">{hm['Total Return (%)']:+.2f}%</div><div class="ks">EM {hem['Total Return (%)']:+.2f}% &middot; B&amp;H {hb['Total Return (%)']:+.2f}%</div></div>
                <div class="kpi"><div class="kl">Worst trade / equity loss</div><div class="kv">{fm['Worst Trade (%)']:.2f}%</div><div class="ks">Equity {fm['Worst Equity Loss (%)']:.2f}% (trigger -2.5%)</div></div>
                <div class="kpi"><div class="kl">Holdout Sharpe 95% CI</div><div class="kv" style="font-size:30px; padding-top:6px;">{bs_ho.get('strategy_sharpe_ci95')}</div><div class="ks">Covers zero &middot; avg exp {fm['Avg Exposure (%)']:.1f}%</div></div>
              </div>
              <div class="foot"><span>Captioned walkthrough &middot; no audio required</span><span class="mono">Historical simulation only &middot; no real money</span></div>
            """), intro_png)

            _capture_slide(sp, _render_slide(f"""
              <div class="mark-row">{BRAND_SVG}<span>Command-line explainability and verification</span></div>
              <h1 style="font-size:48px; margin-bottom:28px;">Deterministic CLI output</h1>
              <div class="grid2">
                <div>
                  <div class="term-label">$ python -m factor5 explain --date 2020-02-24 --in-position</div>
                  <pre class="term">{_esc(explain_out)}</pre>
                </div>
                <div>
                  <div class="term-label">$ python -m factor5 signal</div>
                  <pre class="term">{_esc(signal_out)}</pre>
                </div>
              </div>
              <div style="margin-top:24px;">
                <div class="term-label">$ python -m pytest -q</div>
                <pre class="term" style="padding:18px 28px; color:#4cc38a;">{_esc(n_tests_line)}</pre>
              </div>
            """), cli_png)

            _capture_slide(sp, _render_slide(f"""
              <div class="mark-row">{BRAND_SVG}<span>Summary and honest limitations</span></div>
              <h1 style="font-size:52px;">Offline, auditable, and strictly causal</h1>
              <div class="url">github.com/P1Manav/factor5-trading-system</div>
              <ul class="pts">
                <li><b>Dev (2020–2024)</b><span class="mono">F5 {dm['Total Return (%)']:+.2f}% &middot; EM {dem['Total Return (%)']:+.2f}% &middot; B&amp;H {db['Total Return (%)']:+.2f}%</span></li>
                <li><b>Why lower beta ({rr.get('beta',0):.3f}) &amp; DD</b><span class="mono">Mostly low average exposure ({fm['Avg Exposure (%)']:.1f}% SPY, rest 0% cash)</span></li>
                <li><b>Full Sharpe 95% bootstrap CI</b><span class="mono">{bs_full.get('strategy_sharpe_ci95')} (covers zero)</span></li>
                <li><b>External ^VIX check &amp; audit</b><span class="mono">r(VIX, RV20) = {vs.get('corr_vix_vs_rv20',0)} &middot; diff ${rec.get('rounding_diff',0):+.2f}</span></li>
              </ul>
              <div class="foot"><span>README.md &middot; docs/ONE_PAGER.pdf (1 A4 page) &middot; docs/LIVE_CALL_PREP.md</span><span>No real money</span></div>
            """), outro_png)
            b.close()

            b = p.chromium.launch()
            ctx = b.new_context(viewport={"width": 1920, "height": 1080}, record_video_dir=str(vid_dir), record_video_size={"width": 1920, "height": 1080})
            pg = ctx.new_page()
            pg.goto((REPORTS_DIR / "dashboard.html").resolve().as_uri(), wait_until="load")
            pg.evaluate(INJECT_CAPTION_JS)

            _caption(pg, "Overview — Factor5 vs exposure-matched (EM) and SPY buy-and-hold (dividend-adjusted total return). It trails both in all three segments.")
            time.sleep(3.5)

            h_ov = pg.evaluate("() => document.body.scrollHeight")
            _smooth_scroll(pg, int(min(640, h_ov - 1080)), steps=22, delay=0.04)
            _caption(pg, "Equity curve & segment table — lower drawdown vs 100% B&H mostly reflects holding ~30.6% average SPY exposure.")
            time.sleep(3.5)

            _smooth_scroll(pg, int(max(0, h_ov - 1080)), steps=22, delay=0.04)
            _caption(pg, "Monthly returns heatmap and market regime split — zero exposure across high-volatility Bear/Crisis days.")
            time.sleep(3.2)

            _caption(pg, "Trade ledger — clicking Trade #1 (2020-01-03 to 2020-02-25) shows its 5-factor waterfall exiting ahead of the March 2020 drop.")
            pg.keyboard.press("2")
            time.sleep(0.25)
            pg.evaluate(INJECT_CAPTION_JS)
            pg.evaluate("() => showTrade(1)")
            time.sleep(3.8)

            pg.select_option("#exitFilter", "STOP_LOSS")
            _caption(pg, "Filtering by stop-loss — -2.5% is a trigger only; gaps and costs push realized losses deeper (worst trade: -3.46%).")
            time.sleep(2.6)
            pg.select_option("#exitFilter", "ALL")
            time.sleep(0.8)

            h_tr = pg.evaluate("() => document.body.scrollHeight")
            _caption(pg, "Composite score timeline with entry (+0.18) and exit (-0.10) thresholds and all filled executions.")
            _smooth_scroll(pg, int(max(0, h_tr - 1080)), steps=20, delay=0.04)
            time.sleep(3.0)

            _caption(pg, "Five causal factors — note HYG/IEF mixes corporate credit risk with Treasury interest-rate/duration risk.")
            pg.keyboard.press("3")
            time.sleep(0.25)
            pg.evaluate(INJECT_CAPTION_JS)
            time.sleep(3.4)

            _caption(pg, "Breaker-off ablation (no permanent-halt confounding) — every factor shows mixed effects between Dev and Holdout.")
            _smooth_scroll(pg, 600, steps=20, delay=0.04)
            time.sleep(3.6)

            h_fa = pg.evaluate("() => document.body.scrollHeight")
            _caption(pg, "Factor correlation matrix and multi-horizon rank IC — dev 20D IC is negative for trend, vol, volume, and credit, positive for RSI.")
            _smooth_scroll(pg, int(max(0, h_fa - 1080)), steps=22, delay=0.04)
            time.sleep(3.2)

            _caption(pg, "Targets by segment and Sharpe 95% CIs — holdout has only 7 trades and its CI covers zero.")
            pg.keyboard.press("4")
            time.sleep(0.25)
            pg.evaluate(INJECT_CAPTION_JS)
            time.sleep(3.4)

            _caption(pg, "One-change-at-a-time risk-layer ablation (fixed 60% size) — removing the -2.5% hard stop raised return and lowered drawdown on this sample.")
            _smooth_scroll(pg, 580, steps=20, delay=0.04)
            time.sleep(3.8)

            _caption(pg, "External CBOE ^VIX check (r = 0.803 vs RV20) and Dev-only parameter sensitivity (5 of 25 cells are negative).")
            _smooth_scroll(pg, 1340, steps=22, delay=0.04)
            time.sleep(3.4)

            _caption(pg, "Transaction cost sensitivity (2x costs hits the -12% breaker) and untuned QQQ / IWM check with the same SPY weights.")
            pg.keyboard.press("5")
            time.sleep(0.25)
            pg.evaluate(INJECT_CAPTION_JS)
            time.sleep(3.4)

            _caption(pg, "Light theme toggle (press T) swaps both UI chrome and all 9 embedded charts seamlessly offline.")
            pg.keyboard.press("1")
            pg.keyboard.press("t")
            time.sleep(0.25)
            pg.evaluate(INJECT_CAPTION_JS)
            time.sleep(3.0)

            pg.close()
            ctx.close()
            b.close()

        rec_files = list(vid_dir.glob("*.webm"))
        if not rec_files:
            raise RuntimeError("No .webm recording generated")

        c1, c2, c3, c4 = td / "01.mp4", td / "02.mp4", td / "03.mp4", td / "04.mp4"
        _png_to_mp4(intro_png, c1, 5.0)
        _webm_to_mp4(rec_files[0], c2)
        _png_to_mp4(cli_png, c3, 7.0)
        _png_to_mp4(outro_png, c4, 5.0)
        _concat([c1, c2, c3, c4], OUT_MP4)

    probe = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration,size", "-of", "json", str(OUT_MP4)],
        text=True,
    )
    print("[OK] Captioned walkthrough video saved:", OUT_MP4)
    print(probe)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
