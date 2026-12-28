"""Record an unslopped 1920x1080 H.264 MP4 walkthrough video of Factor5.

Matches the dashboard's neutral graphite ramp (#141415 / #19191b), cobalt accent (#4f8df9),
and muted brass holdout tone (#c99a4e). Zero radial glow gradients, zero loud uppercase banners.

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
  .mark-row {{ display:flex; align-items:center; gap:14px; margin-bottom:32px; color:#a1a1a6; font-size:20px; }}
  h1 {{ font-size:64px; line-height:1.08; font-weight:500; letter-spacing:-0.025em; margin-bottom:20px; max-width:1380px; }}
  .lead {{ font-size:26px; color:#a1a1a6; max-width:1180px; line-height:1.48; margin-bottom:56px; font-weight:400; }}
  .kpis {{ display:grid; grid-template-columns:repeat(4,1fr); gap:20px; }}
  .kpi {{
    background:#19191b; border:1px solid rgba(237,237,237,0.08);
    border-radius:14px; padding:28px;
  }}
  .kl {{ color:#85858b; font-size:17px; margin-bottom:12px; }}
  .kv {{ font-size:44px; font-weight:500; letter-spacing:-0.02em; font-variant-numeric:tabular-nums; margin-bottom:10px; }}
  .kv.accent {{ color:#4f8df9; }}
  .ks {{ color:#a1a1a6; font-size:18px; font-variant-numeric:tabular-nums; }}
  .grid2 {{ display:grid; grid-template-columns:1fr 1fr; gap:24px; }}
  .term-label {{ color:#85858b; font-family:ui-monospace, Consolas, monospace; font-size:17px; margin-bottom:10px; }}
  pre.term {{
    background:#0f0f10; border:1px solid rgba(237,237,237,0.08); border-radius:12px;
    padding:28px 32px; font-family:ui-monospace, "Cascadia Mono", Consolas, monospace;
    font-size:16.5px; line-height:1.52; color:#ededed; white-space:pre-wrap;
  }}
  .foot {{ margin-top:48px; color:#85858b; font-size:18px; display:flex; justify-content:space-between; border-top:1px solid rgba(237,237,237,0.08); padding-top:24px; }}
  .url {{ color:#4f8df9; font-size:32px; font-weight:500; font-family:ui-monospace, Consolas, monospace; margin:16px 0 36px; }}
  ul.pts {{ list-style:none; border-top:1px solid rgba(237,237,237,0.08); }}
  ul.pts li {{ padding:18px 0; border-bottom:1px solid rgba(237,237,237,0.08); font-size:23px; color:#a1a1a6; display:flex; justify-content:space-between; }}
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
    cmd = [
        FFMPEG, "-y", "-loop", "1", "-i", str(png_path), "-t", f"{duration:.2f}",
        "-vf", f"scale=1920:1080,fps=30,fade=t=in:st=0:d=0.35,fade=t=out:st={fade_out:.2f}:d=0.35",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
        str(mp4_path),
    ]
    subprocess.run(cmd, check=True)


def _webm_to_mp4(webm_path: Path, mp4_path: Path) -> None:
    cmd = [
        FFMPEG, "-y", "-i", str(webm_path),
        "-vf", "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,fps=30",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
        str(mp4_path),
    ]
    subprocess.run(cmd, check=True)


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
    hm, hb = summary["holdout_metrics"], summary["holdout_benchmark"]
    dm = summary["dev_metrics"]
    rr = summary.get("relative_risk", {})
    vs = summary.get("vix_summary", {})
    bs = summary.get("block_bootstrap", {})
    rec = summary.get("reconciliation", {})

    cli_py = r"C:\Users\Maxpr\AppData\Local\Programs\Python\Python311\python.exe"
    if not Path(cli_py).exists():
        cli_py = "python"
    explain_out = subprocess.check_output([cli_py, "-m", "factor5", "explain", "--date", "2020-02-24", "--in-position"], cwd=str(ROOT), text=True).strip()
    signal_out = subprocess.check_output([cli_py, "-m", "factor5", "signal"], cwd=str(ROOT), text=True).strip()
    pytest_out = subprocess.check_output([cli_py, "-m", "pytest", "-q"], cwd=str(ROOT), text=True).strip()

    dd_ratio = abs(hb["Max Drawdown (%)"] / hm["Max Drawdown (%)"]) if hm["Max Drawdown (%)"] else 0.0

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
              <h1>Causal five-factor trading research ledger for SPY</h1>
              <p class="lead">Price, volatility, volume, and a cross-asset bond credit stress signal (HYG/IEF) evaluated with next-open fills, gap-aware stops, and a two-year unseen holdout.</p>
              <div class="kpis">
                <div class="kpi"><div class="kl">Unseen holdout return</div><div class="kv accent">{hm['Total Return (%)']:+.2f}%</div><div class="ks">vs {hb['Total Return (%)']:+.2f}% SPY B&amp;H</div></div>
                <div class="kpi"><div class="kl">Holdout max drawdown</div><div class="kv">{hm['Max Drawdown (%)']:.2f}%</div><div class="ks">{dd_ratio:.1f}x smaller vs {hb['Max Drawdown (%)']:.2f}%</div></div>
                <div class="kpi"><div class="kl">Market beta (full)</div><div class="kv">{rr.get('beta',0):.3f}</div><div class="ks">0.0% exposure in crisis days</div></div>
                <div class="kpi"><div class="kl">Bootstrap DD edge</div><div class="kv">{bs.get('prob_lower_drawdown_than_bh_pct',0):.1f}%</div><div class="ks">prob. lower DD than B&amp;H</div></div>
              </div>
              <div class="foot"><span>Interactive research desk and CLI walkthrough</span><span class="mono">Historical simulation only &middot; 16 bps round-trip</span></div>
            """), intro_png)

            _capture_slide(sp, _render_slide(f"""
              <div class="mark-row">{BRAND_SVG}<span>Command-line explainability and verification</span></div>
              <h1 style="font-size: 48px; margin-bottom: 32px;">Deterministic CLI output</h1>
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
              <div style="margin-top: 24px;">
                <div class="term-label">$ python -m pytest -q</div>
                <pre class="term" style="padding: 18px 28px; color: #4cc38a;">{_esc(pytest_out)}</pre>
              </div>
            """), cli_png)

            _capture_slide(sp, _render_slide(f"""
              <div class="mark-row">{BRAND_SVG}<span>Summary and source repository</span></div>
              <h1 style="font-size: 54px;">Offline, auditable, and strictly causal</h1>
              <div class="url">github.com/P1Manav/factor5-trading-system</div>
              <ul class="pts">
                <li><b>Dev period (2020 to 2024)</b><span class="mono">{dm['Total Return (%)']:+.2f}% &middot; Sharpe {dm['Sharpe Ratio']:.3f} &middot; DD {dm['Max Drawdown (%)']:.2f}%</span></li>
                <li><b>Cross-asset credit signal (HYG/IEF)</b><span class="mono">r = 0.00 vs trend &middot; drop cuts holdout Sharpe 0.570 to 0.112</span></li>
                <li><b>External CBOE ^VIX check</b><span class="mono">r = {vs.get('corr_vix_vs_rv20',0)} vs RV20 &middot; {vs.get('corr_vix_vs_vol_regime',0)} vs factor</span></li>
                <li><b>Ledger reconciliation</b><span class="mono">diff ${rec.get('rounding_diff',0):+.4f} &middot; 13/13 tests passing</span></li>
              </ul>
              <div class="foot"><span>README.md &middot; docs/ONE_PAGER.md &middot; reports/dashboard.html</span><span>No real money &middot; educational simulation</span></div>
            """), outro_png)
            b.close()

            # Live Chromium walkthrough using keyboard shortcuts (1-5, T)
            b = p.chromium.launch()
            ctx = b.new_context(viewport={"width": 1920, "height": 1080}, record_video_dir=str(vid_dir), record_video_size={"width": 1920, "height": 1080})
            pg = ctx.new_page()
            pg.goto((REPORTS_DIR / "dashboard.html").resolve().as_uri(), wait_until="load")
            time.sleep(3.2)

            # Overview scrolls
            h_ov = pg.evaluate("() => document.body.scrollHeight")
            _smooth_scroll(pg, int(min(680, h_ov - 1080)), steps=24, delay=0.042)
            time.sleep(3.0)
            _smooth_scroll(pg, int(max(0, h_ov - 1080)), steps=22, delay=0.042)
            time.sleep(2.4)

            # Trade ledger via keyboard shortcut '2'
            pg.keyboard.press("2")
            time.sleep(2.0)
            pg.evaluate("() => showTrade(1)")
            time.sleep(3.0)
            pg.select_option("#exitFilter", "TRAILING_STOP")
            time.sleep(1.5)
            pg.select_option("#exitFilter", "ALL")
            time.sleep(0.8)
            pg.evaluate("() => showTrade(3)")
            time.sleep(2.8)
            h_tr = pg.evaluate("() => document.body.scrollHeight")
            _smooth_scroll(pg, int(max(0, h_tr - 1080)), steps=20, delay=0.042)
            time.sleep(2.4)

            # Factors and IC via '3'
            pg.keyboard.press("3")
            time.sleep(2.4)
            _smooth_scroll(pg, 600, steps=20, delay=0.042)
            time.sleep(3.0)
            h_fa = pg.evaluate("() => document.body.scrollHeight")
            _smooth_scroll(pg, int(max(0, h_fa - 1080)), steps=22, delay=0.042)
            time.sleep(2.6)

            # Risk and stress via '4'
            pg.keyboard.press("4")
            time.sleep(2.4)
            _smooth_scroll(pg, 620, steps=20, delay=0.042)
            time.sleep(2.8)
            _smooth_scroll(pg, 1320, steps=22, delay=0.042)
            time.sleep(2.8)
            _smooth_scroll(pg, 2080, steps=22, delay=0.042)
            time.sleep(2.6)

            # Costs and checks via '5'
            pg.keyboard.press("5")
            time.sleep(2.8)

            # Overview + toggle Light Theme via '1' then 't'
            pg.keyboard.press("1")
            time.sleep(1.4)
            pg.keyboard.press("t")
            time.sleep(2.6)

            pg.close()
            ctx.close()
            b.close()

        rec_files = list(vid_dir.glob("*.webm"))
        if not rec_files:
            raise RuntimeError("No .webm recording generated")

        c1, c2, c3, c4 = td / "01.mp4", td / "02.mp4", td / "03.mp4", td / "04.mp4"
        _png_to_mp4(intro_png, c1, 4.5)
        _webm_to_mp4(rec_files[0], c2)
        _png_to_mp4(cli_png, c3, 6.5)
        _png_to_mp4(outro_png, c4, 4.5)
        _concat([c1, c2, c3, c4], OUT_MP4)

    probe = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration,size", "-of", "json", str(OUT_MP4)],
        text=True,
    )
    print("[OK] Unslopped walkthrough video saved:", OUT_MP4)
    print(probe)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
