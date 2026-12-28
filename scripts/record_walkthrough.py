"""Record a real 1920x1080 H.264 MP4 walkthrough video of Factor5.

Captures:
  1. Intro title card (real summary KPIs from reports/summary.json)
  2. Live Chromium walkthrough of reports/dashboard.html (clicking tabs, filtering,
     inspecting Trade #1 pre-COVID exit & Trade #3 trailing winner, scrolling charts, theme toggle)
  3. Real CLI output card (factor5 explain 2020-02-24, factor5 signal, pytest summary)
  4. Outro summary card with repo URL

Usage (run with Python that has Playwright + Chromium installed, e.g. Anaconda Python):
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


def _render_slide_html(body_html: str) -> str:
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8" />
<style>
  * {{ box-sizing:border-box; margin:0; padding:0; }}
  body {{
    width:1920px; height:1080px; overflow:hidden;
    background: radial-gradient(circle at 18% 20%, #1e3a8a 0%, #0b1120 52%, #060a14 100%);
    color:#f8fafc; font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
    display:flex; flex-direction:column; justify-content:center; padding:80px 120px;
  }}
  .tag {{ display:inline-block; background:rgba(59,130,246,0.22); border:1px solid #60a5fa; color:#bfdbfe;
    padding:8px 20px; border-radius:999px; font-size:22px; font-weight:700; letter-spacing:0.04em; width:fit-content; margin-bottom:28px; }}
  h1 {{ font-size:74px; line-height:1.08; letter-spacing:-0.025em; margin-bottom:22px; }}
  .lead {{ font-size:31px; color:#cbd5e1; max-width:1420px; line-height:1.42; margin-bottom:46px; }}
  .kpis {{ display:grid; grid-template-columns:repeat(4,1fr); gap:24px; }}
  .kpi {{ background:rgba(23,32,51,0.88); border:1px solid #334155; border-left:5px solid #3b82f6; border-radius:16px; padding:26px 28px; }}
  .kpi.g {{ border-left-color:#22c55e; }}
  .kpi.a {{ border-left-color:#f59e0b; }}
  .kl {{ color:#94a3b8; font-size:18px; text-transform:uppercase; letter-spacing:0.06em; }}
  .kv {{ font-size:44px; font-weight:800; margin:10px 0 6px; }}
  .ks {{ color:#cbd5e1; font-size:19px; }}
  pre.term {{
    background:#020617; border:1px solid #334155; border-radius:16px; padding:32px 38px;
    font-family: Consolas, 'Cascadia Mono', monospace; font-size:20px; line-height:1.48;
    color:#e2e8f0; white-space:pre-wrap; box-shadow:0 24px 60px rgba(0,0,0,0.45);
  }}
  .grid2 {{ display:grid; grid-template-columns:1fr 1fr; gap:28px; }}
  .term-label {{ color:#60a5fa; font-family:Consolas, monospace; font-size:21px; font-weight:700; margin-bottom:10px; }}
  .foot {{ margin-top:46px; color:#94a3b8; font-size:22px; }}
  .url {{ color:#60a5fa; font-size:38px; font-weight:700; margin:18px 0 30px; font-family:Consolas, monospace; }}
  ul.pts {{ font-size:28px; color:#e2e8f0; line-height:1.75; margin-left:32px; }}
</style></head><body>{body_html}</body></html>"""


def _smooth_scroll_to(page, y: int, steps: int = 24, delay: float = 0.045) -> None:
    cur = page.evaluate("() => window.scrollY")
    for i in range(1, steps + 1):
        target = int(cur + (y - cur) * (i / steps))
        page.evaluate(f"window.scrollTo(0, {target})")
        time.sleep(delay)


def _capture_slide(page, html_str: str, png_path: Path) -> None:
    page.set_content(html_str, wait_until="load")
    time.sleep(0.4)
    page.screenshot(path=str(png_path))


def _ffmpeg_concat_and_encode(clips: list[Path], out_mp4: Path) -> None:
    list_file = out_mp4.parent / "_concat_list.txt"
    lines = [f"file '{c.resolve().as_posix()}'" for c in clips]
    list_file.write_text("\n".join(lines), encoding="utf-8")
    cmd = [
        FFMPEG, "-y",
        "-f", "concat", "-safe", "0", "-i", str(list_file),
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-pix_fmt", "yuv420p", "-r", "30", "-movflags", "+faststart",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)
    list_file.unlink(missing_ok=True)


def _png_to_mp4(png_path: Path, mp4_path: Path, duration: float) -> None:
    cmd = [
        FFMPEG, "-y",
        "-loop", "1", "-i", str(png_path),
        "-t", f"{duration:.2f}",
        "-vf", "scale=1920:1080,fps=30,fade=t=in:st=0:d=0.45,fade=t=out:st=" + f"{duration-0.45:.2f}" + ":d=0.45",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-pix_fmt", "yuv420p",
        str(mp4_path),
    ]
    subprocess.run(cmd, check=True)


def _webm_to_mp4(webm_path: Path, mp4_path: Path) -> None:
    cmd = [
        FFMPEG, "-y",
        "-i", str(webm_path),
        "-vf", "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,fps=30",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-pix_fmt", "yuv420p",
        str(mp4_path),
    ]
    subprocess.run(cmd, check=True)


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    summary = json.loads((REPORTS_DIR / "summary.json").read_text(encoding="utf-8"))
    hm, hb = summary["holdout_metrics"], summary["holdout_benchmark"]
    dm = summary["dev_metrics"]
    rr = summary.get("relative_risk", {})
    vs = summary.get("vix_summary", {})
    bs = summary.get("block_bootstrap", {})

    # Capture real CLI output using the Python interpreter where factor5 is installed
    cli_py = r"C:\Users\Maxpr\AppData\Local\Programs\Python\Python311\python.exe"
    if not Path(cli_py).exists():
        cli_py = "python"
    explain_out = subprocess.check_output(
        [cli_py, "-m", "factor5", "explain", "--date", "2020-02-24", "--in-position"],
        cwd=str(ROOT), text=True,
    ).strip()
    signal_out = subprocess.check_output(
        [cli_py, "-m", "factor5", "signal"],
        cwd=str(ROOT), text=True,
    ).strip()
    pytest_out = subprocess.check_output(
        [cli_py, "-m", "pytest", "-q"],
        cwd=str(ROOT), text=True,
    ).strip()

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        vid_dir = tmp_dir / "rec"
        vid_dir.mkdir()

        intro_png = tmp_dir / "intro.png"
        cli_png = tmp_dir / "cli.png"
        outro_png = tmp_dir / "outro.png"

        with sync_playwright() as p:
            # 1. Static crisp 1080p title / CLI / outro slides
            browser = p.chromium.launch()
            sp = browser.new_page(viewport={"width": 1920, "height": 1080})

            dd_ratio = abs(hb["Max Drawdown (%)"] / hm["Max Drawdown (%)"]) if hm["Max Drawdown (%)"] else 0.0
            intro_html = _render_slide_html(f"""
              <div class="tag">DUMROO HACKATHON 2026 &middot; PROBLEM 1 (FINANCE)</div>
              <h1>Factor5 Trading Decision System</h1>
              <p class="lead">Strictly causal 5-factor strategy for <b>SPY</b> (US Equities, 2020&ndash;2026) with a <b>bonus cross-asset bond-market signal (HYG/IEF)</b>, gap-aware stop-losses, circuit breakers, ablation &amp; stress tests.</p>
              <div class="kpis">
                <div class="kpi g"><div class="kl">Unseen Holdout Max DD</div><div class="kv">{hm['Max Drawdown (%)']:.2f}%</div><div class="ks">vs {hb['Max Drawdown (%)']:.2f}% B&amp;H ({dd_ratio:.1f}&times; lower)</div></div>
                <div class="kpi"><div class="kl">Unseen Holdout Return</div><div class="kv">{hm['Total Return (%)']:+.2f}%</div><div class="ks">Win Rate {hm['Win Rate (%)']:.1f}% &middot; Sharpe {hm['Sharpe Ratio']:.3f}</div></div>
                <div class="kpi a"><div class="kl">Market Beta / Crisis Exp.</div><div class="kv">{rr.get('beta', 0):.3f}</div><div class="ks">0.0% exposure in high-vol crises</div></div>
                <div class="kpi g"><div class="kl">Bootstrap DD Advantage</div><div class="kv">{bs.get('prob_lower_drawdown_than_bh_pct', 0):.1f}%</div><div class="ks">prob. lower DD than SPY B&amp;H</div></div>
              </div>
              <div class="foot">Interactive Dashboard &amp; CLI Walkthrough &nbsp;&bull;&nbsp; Historical Simulation Only (No Real Money)</div>
            """)
            _capture_slide(sp, intro_html, intro_png)

            cli_html = _render_slide_html(f"""
              <div class="tag">LIVE CLI &amp; EXPLAINABILITY</div>
              <h1 style="font-size:52px; margin-bottom:26px;">Reproducible Terminal Commands</h1>
              <div class="grid2">
                <div>
                  <div class="term-label">$ python -m factor5 explain --date 2020-02-24 --in-position</div>
                  <pre class="term" style="font-size:16.5px;">{_esc(explain_out)}</pre>
                </div>
                <div>
                  <div class="term-label">$ python -m factor5 signal</div>
                  <pre class="term" style="font-size:16.5px;">{_esc(signal_out)}</pre>
                </div>
              </div>
              <div style="margin-top:26px;">
                <div class="term-label">$ python -m pytest -q</div>
                <pre class="term" style="font-size:20px; padding:18px 28px; color:#4ade80;">{_esc(pytest_out)}</pre>
              </div>
            """)
            _capture_slide(sp, cli_html, cli_png)

            outro_html = _render_slide_html(f"""
              <div class="tag">SUMMARY &amp; REPOSITORY</div>
              <h1 style="font-size:62px;">100% Offline, Honest &amp; Auditable</h1>
              <div class="url">github.com/P1Manav/factor5-trading-system</div>
              <ul class="pts">
                <li><b>Dev (2020&ndash;2024):</b> {dm['Total Return (%)']:+.2f}% | Max DD {dm['Max Drawdown (%)']:.2f}% | Sharpe {dm['Sharpe Ratio']:.3f}</li>
                <li><b>Bonus HYG/IEF Credit Factor:</b> r = 0.00 vs Trend; dropping it cut Holdout Sharpe 0.570 &rarr; 0.112</li>
                <li><b>External ^VIX Check:</b> r = {vs.get('corr_vix_vs_vol_regime', 0)} vs internal volatility regime factor</li>
                <li><b>One-command reproduce:</b> <code>python -m factor5 run</code> &nbsp;&bull;&nbsp; <code>python -m factor5 demo</code></li>
              </ul>
              <div class="foot">Docs: README.md &nbsp;&bull;&nbsp; docs/ONE_PAGER.md &nbsp;&bull;&nbsp; reports/BACKTEST_REPORT.md &nbsp;&bull;&nbsp; reports/dashboard.html</div>
            """)
            _capture_slide(sp, outro_html, outro_png)
            browser.close()

            # 2. Record live interactive dashboard walkthrough in Chromium at 1920x1080
            browser = p.chromium.launch()
            ctx = browser.new_context(
                viewport={"width": 1920, "height": 1080},
                record_video_dir=str(vid_dir),
                record_video_size={"width": 1920, "height": 1080},
            )
            page = ctx.new_page()
            dash_url = (REPORTS_DIR / "dashboard.html").resolve().as_uri()
            page.goto(dash_url, wait_until="load")
            time.sleep(2.4)

            # Overview tab scroll through charts
            h = page.evaluate("() => document.body.scrollHeight")
            _smooth_scroll_to(page, int(min(680, h - 1080)), steps=22, delay=0.045)
            time.sleep(3.2)
            _smooth_scroll_to(page, int(max(0, h - 1080)), steps=22, delay=0.045)
            time.sleep(2.8)

            # Trade Explorer tab: filter, inspect Trade #1 (pre-COVID exit) & Trade #3 (trailing winner)
            page.click("nav button[data-tab='trades']")
            time.sleep(1.8)
            page.select_option("#exitFilter", "TRAILING_STOP")
            time.sleep(1.4)
            page.select_option("#exitFilter", "ALL")
            time.sleep(1.0)
            page.evaluate("() => showTrade(1)")
            time.sleep(3.0)
            page.evaluate("() => showTrade(3)")
            time.sleep(2.8)
            h_tr = page.evaluate("() => document.body.scrollHeight")
            _smooth_scroll_to(page, int(max(0, h_tr - 1080)), steps=20, delay=0.045)
            time.sleep(2.5)

            # Factors & Ablation tab
            page.click("nav button[data-tab='factors']")
            time.sleep(2.2)
            _smooth_scroll_to(page, 620, steps=20, delay=0.045)
            time.sleep(3.2)
            h_fa = page.evaluate("() => document.body.scrollHeight")
            _smooth_scroll_to(page, int(max(0, h_fa - 1080)), steps=22, delay=0.045)
            time.sleep(2.8)

            # Risk, VIX & Stress tab
            page.click("nav button[data-tab='risk']")
            time.sleep(2.0)
            _smooth_scroll_to(page, 520, steps=20, delay=0.045)
            time.sleep(2.8)
            _smooth_scroll_to(page, 1320, steps=22, delay=0.045)
            time.sleep(2.8)
            h_rk = page.evaluate("() => document.body.scrollHeight")
            _smooth_scroll_to(page, int(max(0, h_rk - 1080)), steps=24, delay=0.045)
            time.sleep(2.8)

            # Costs & Generalization tab
            page.click("nav button[data-tab='robust']")
            time.sleep(2.8)
            h_rb = page.evaluate("() => document.body.scrollHeight")
            if h_rb > 1120:
                _smooth_scroll_to(page, int(h_rb - 1080), steps=16, delay=0.045)
                time.sleep(2.2)

            # Toggle Light Mode on Overview for quick polish showcase
            page.click("nav button[data-tab='overview']")
            time.sleep(1.0)
            page.click("#themeBtn")
            time.sleep(2.0)

            page.close()
            ctx.close()
            browser.close()

        rec_files = list(vid_dir.glob("*.webm"))
        if not rec_files:
            raise RuntimeError("Playwright did not produce a .webm recording")

        c_intro = tmp_dir / "01_intro.mp4"
        c_dash = tmp_dir / "02_dash.mp4"
        c_cli = tmp_dir / "03_cli.mp4"
        c_outro = tmp_dir / "04_outro.mp4"

        _png_to_mp4(intro_png, c_intro, 4.5)
        _webm_to_mp4(rec_files[0], c_dash)
        _png_to_mp4(cli_png, c_cli, 6.5)
        _png_to_mp4(outro_png, c_outro, 4.5)

        _ffmpeg_concat_and_encode([c_intro, c_dash, c_cli, c_outro], OUT_MP4)

    probe = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration,size", "-of", "json", str(OUT_MP4)],
        text=True,
    )
    print("[OK] Walkthrough video saved:", OUT_MP4)
    print(probe)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
