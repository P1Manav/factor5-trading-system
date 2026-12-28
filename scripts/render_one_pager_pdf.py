"""Render docs/ONE_PAGER.md to a single-page A4 PDF (docs/ONE_PAGER.pdf) and verify page count == 1."""
from __future__ import annotations

import html
import re
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
MD_PATH = ROOT / "docs" / "ONE_PAGER.md"
PDF_PATH = ROOT / "docs" / "ONE_PAGER.pdf"


def _inline(text: str) -> str:
    s = html.escape(text)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", s)
    return s


def md_to_html(md: str) -> str:
    lines = md.splitlines()
    out: list[str] = []
    i = 0
    while i < len(lines):
        ln = lines[i].strip()
        if not ln:
            i += 1
            continue
        if ln.startswith("# "):
            out.append(f"<h1>{_inline(ln[2:])}</h1>")
            i += 1
        elif ln.startswith("## "):
            out.append(f"<h2>{_inline(ln[3:])}</h2>")
            i += 1
        elif ln.startswith("- "):
            items = []
            while i < len(lines) and lines[i].strip().startswith("- "):
                items.append(f"<li>{_inline(lines[i].strip()[2:])}</li>")
                i += 1
            out.append("<ul>" + "".join(items) + "</ul>")
        elif ln.startswith("|"):
            tbl_lines = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                tbl_lines.append(lines[i].strip())
                i += 1
            headers = [c.strip() for c in tbl_lines[0].strip("|").split("|")]
            aligns = []
            for c in tbl_lines[1].strip("|").split("|"):
                cs = c.strip()
                aligns.append("right" if cs.endswith(":") else "left")
            ths = "".join(f"<th style='text-align:{a}'>{_inline(h)}</th>" for h, a in zip(headers, aligns))
            rows = []
            for rl in tbl_lines[2:]:
                cols = [c.strip() for c in rl.strip("|").split("|")]
                tds = "".join(f"<td style='text-align:{a}'>{_inline(v)}</td>" for v, a in zip(cols, aligns))
                rows.append(f"<tr>{tds}</tr>")
            out.append(f"<table><thead><tr>{ths}</tr></thead><tbody>{''.join(rows)}</tbody></table>")
        else:
            para = [ln]
            i += 1
            while i < len(lines) and lines[i].strip() and not lines[i].strip().startswith(("#", "-", "|")):
                para.append(lines[i].strip())
                i += 1
            out.append(f"<p>{_inline(' '.join(para))}</p>")
    return "\n".join(out)


def count_pdf_pages(pdf_path: Path) -> int:
    data = pdf_path.read_bytes()
    # Standard reliable fallback: count /Type /Page (excluding /Pages)
    matches = re.findall(rb"/Type\s*/Page(?!s)\b", data)
    return len(matches)


def main() -> int:
    body = md_to_html(MD_PATH.read_text(encoding="utf-8"))
    page_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<style>
  @page {{ size: A4; margin: 13mm 14mm; }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
    font-size: 9.2pt;
    line-height: 1.38;
    color: #171717;
  }}
  h1 {{
    font-size: 16pt;
    font-weight: 600;
    letter-spacing: -0.02em;
    margin: 0 0 4pt;
    padding-bottom: 5pt;
    border-bottom: 1.5pt solid #171717;
  }}
  h2 {{
    font-size: 10.6pt;
    font-weight: 600;
    color: #171717;
    margin: 10pt 0 4pt;
    padding-bottom: 2pt;
    border-bottom: 0.6pt solid #d4d4d8;
  }}
  p {{ margin: 0 0 5pt; color: #262626; }}
  ul {{ margin: 2pt 0 6pt 14pt; padding: 0; }}
  li {{ margin: 0 0 2.5pt; color: #262626; }}
  code {{
    font-family: ui-monospace, Consolas, monospace;
    font-size: 8.1pt;
    background: #f4f4f5;
    padding: 0.5pt 2.5pt;
    border-radius: 2pt;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    margin: 4pt 0 6pt;
    font-size: 8.2pt;
    font-variant-numeric: tabular-nums;
  }}
  th, td {{
    padding: 3.5pt 5pt;
    border-bottom: 0.6pt solid #e4e4e7;
    white-space: nowrap;
  }}
  th {{
    font-weight: 600;
    background: #f4f4f5;
    border-top: 0.6pt solid #d4d4d8;
  }}
</style>
</head>
<body>{body}</body>
</html>"""

    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.set_content(page_html, wait_until="load")
        pg.pdf(path=str(PDF_PATH), format="A4", print_background=True)
        b.close()

    n_pages = count_pdf_pages(PDF_PATH)
    print(f"[OK] Rendered {PDF_PATH} ({PDF_PATH.stat().st_size} bytes) | pages={n_pages}")
    if n_pages != 1:
        print(f"[ERROR] Expected 1 page, got {n_pages}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
