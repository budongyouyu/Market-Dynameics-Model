#!/usr/bin/env python3
"""Render the Markdown market report to a print-friendly A4 PDF via Chrome."""

from __future__ import annotations

import html
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MD = ROOT / "reports" / "market_report.md"
HTML = ROOT / "reports" / "market_report.html"
PDF = ROOT / "reports" / "market_report.pdf"
CHROME = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")


def inline(text: str) -> str:
    text = html.escape(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    return text


def markdown_to_html(md: str) -> str:
    lines = md.splitlines()
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue

        if line.startswith("# "):
            out.append(f"<h1>{inline(line[2:].strip())}</h1>")
            i += 1
            continue
        if line.startswith("## "):
            out.append(f"<h2>{inline(line[3:].strip())}</h2>")
            i += 1
            continue
        if line.startswith(">"):
            buf = []
            while i < len(lines) and lines[i].startswith(">"):
                buf.append(inline(lines[i].lstrip("> ").strip()))
                i += 1
            out.append(f"<blockquote>{'<br>'.join(buf)}</blockquote>")
            continue
        if line.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|?$", lines[i + 1]):
            header = [c.strip() for c in line.strip().strip("|").split("|")]
            i += 2
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            out.append("<table><thead><tr>" + "".join(f"<th>{inline(c)}</th>" for c in header) + "</tr></thead><tbody>")
            for row in rows:
                out.append("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in row) + "</tr>")
            out.append("</tbody></table>")
            continue
        if line.startswith("- "):
            buf = []
            while i < len(lines) and lines[i].startswith("- "):
                buf.append(f"<li>{inline(lines[i][2:].strip())}</li>")
                i += 1
            out.append("<ul>" + "".join(buf) + "</ul>")
            continue
        if line.startswith("*") and line.endswith("*"):
            out.append(f"<p class='meta'>{inline(line.strip('*'))}</p>")
            i += 1
            continue
        if line.startswith("---"):
            out.append("<hr>")
            i += 1
            continue

        buf = []
        while i < len(lines) and lines[i].strip() and not lines[i].startswith(("#", ">", "|", "- ")):
            buf.append(lines[i].strip())
            i += 1
        if buf:
            out.append(f"<p>{inline(' '.join(buf))}</p>")
        else:
            i += 1
    return "\n".join(out)


def build_html(body: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<style>
  @page {{ size: A4; margin: 16mm 14mm; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; color: #1f2937; font-family: "Microsoft YaHei", "Segoe UI", sans-serif; font-size: 10.5pt; line-height: 1.75; }}
  h1 {{ margin: 0 0 10pt; padding-bottom: 10pt; border-bottom: 3px solid #0f766e; font-size: 22pt; line-height: 1.3; color: #0f172a; }}
  h2 {{ margin: 18pt 0 8pt; padding-left: 8pt; border-left: 4px solid #0f766e; font-size: 13.5pt; color: #0f172a; page-break-after: avoid; }}
  p {{ margin: 6pt 0; }}
  blockquote {{ margin: 8pt 0 12pt; padding: 9pt 12pt; border-left: 3px solid #f59e0b; background: #fffbeb; color: #57534e; font-size: 9.5pt; page-break-inside: avoid; }}
  table {{ width: 100%; border-collapse: collapse; margin: 8pt 0 12pt; font-size: 9pt; page-break-inside: auto; }}
  tr {{ page-break-inside: avoid; }}
  th {{ background: #0f766e; color: #fff; text-align: left; padding: 6pt 7pt; font-weight: 600; }}
  td {{ padding: 5.5pt 7pt; border-bottom: 1px solid #e5e7eb; }}
  tr:nth-child(even) td {{ background: #f8fafc; }}
  ul {{ margin: 6pt 0 10pt; padding-left: 18pt; }}
  li {{ margin: 3pt 0; }}
  code {{ background: #f1f5f9; padding: 1pt 4pt; border-radius: 3px; font-size: 9pt; }}
  hr {{ border: 0; border-top: 1px solid #e5e7eb; margin: 14pt 0; }}
  .meta {{ color: #64748b; font-size: 9pt; }}
  strong {{ color: #0f172a; }}
</style></head><body>{body}</body></html>"""


def main() -> None:
    body = markdown_to_html(MD.read_text(encoding="utf-8"))
    HTML.write_text(build_html(body), encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="market-pdf-") as tmp:
        subprocess.run([
            str(CHROME),
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            f"--user-data-dir={tmp}",
            "--no-pdf-header-footer",
            "--run-all-compositor-stages-before-draw",
            "--virtual-time-budget=2000",
            f"--print-to-pdf={PDF}",
            HTML.resolve().as_uri(),
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(PDF)


if __name__ == "__main__":
    main()
