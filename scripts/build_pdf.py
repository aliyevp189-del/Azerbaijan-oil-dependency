"""Optional last step: report/paper.md -> report/paper.pdf, printed by Microsoft Edge or Google Chrome."""
import os
import re
import subprocess
import tempfile
from pathlib import Path

import markdown

from common import REPORT

CSS = """
@page { size: A4; margin: 20mm 18mm; @bottom-center { content: counter(page); font: 9pt Cambria, serif; color: #555; } }
body { font: 11pt/1.4 Cambria, 'Times New Roman', serif; color: #191919; }
h1 { font-size: 18pt; line-height: 1.25; } h2 { font-size: 14pt; margin-top: 1.6em; } h3 { font-size: 11.5pt; margin-top: 1.3em; }
h1, h2, h3 { break-after: avoid; } a { color: #1b4f8a; text-decoration: none; }
sub { font-size: 70%; line-height: 0; } .nb { white-space: nowrap; }
table { break-inside: avoid; border-collapse: collapse; width: 100%; font-size: 8.5pt; line-height: 1.3; margin: .6em 0 1em; }
th, td { border-bottom: .5pt solid #ccc; padding: 3pt 5pt; text-align: left; vertical-align: top; }
th { border-bottom: 1pt solid #333; } tr { break-inside: avoid; } thead { display: table-header-group; }
figure { margin: 1em 0; break-inside: avoid; } img { width: 100%; } figcaption { font-size: 9pt; font-weight: bold; margin-bottom: .3em; }
blockquote { margin: .8em 1.5em; font-style: italic; } p.lead { break-after: avoid; } li { margin: .2em 0; } code { font-size: 9pt; }
"""


def main():
    html = markdown.markdown((REPORT / "paper.md").read_text(encoding="utf-8"), extensions=["tables", "sane_lists"])
    html = re.sub(r'<p><img alt="([^"]*)" src="([^"]*)" ?/></p>', r"<figure><figcaption>\1</figcaption><img src='\2'></figure>", html)
    html = re.sub(r'<a href="\.\./[^"]*">(.*?)</a>', r"\1", html)  # local links would not work for other readers
    html = html.replace("<p><strong>Table", "<p class='lead'><strong>Table ")
    html = re.sub(r"<t([dh])[^>]*>.*?</t\1>", lambda m: re.sub(r"\d{4}[-–]\d{4}|\[[^\]<]*\]", r"<span class='nb'>\g<0></span>", m[0]), html)
    page = f"<!doctype html><html lang='en'><meta charset='utf-8'><title>Oil Prices and Non-Oil Growth in Azerbaijan: Evidence from Annual and Quarterly Data, 2001–2025</title><meta name='author' content='Parviz Aliyev and Ibrahim Aliyev'><base href='{REPORT.as_uri()}/'><style>{CSS}</style>{html}</html>"
    folders = [os.environ.get(k, "") for k in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
    browser = next((b for f in folders for t in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe")
                    if (b := Path(f) / t).exists()), None)
    assert browser, "Edge or Chrome not found; paper.md is complete without the PDF"
    out = REPORT / "paper.pdf"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        source, made = Path(tmp) / "paper.html", Path(tmp) / "paper.pdf"
        source.write_text(page, encoding="utf-8")
        subprocess.run([str(browser), "--headless", "--disable-gpu", f"--user-data-dir={tmp}/profile", "--no-pdf-header-footer",
                        "--allow-file-access-from-files", f"--print-to-pdf={made}", source.as_uri()],
                       check=True, timeout=90, capture_output=True)
        out.write_bytes(made.read_bytes())
    print("PDF ready:", out)


if __name__ == "__main__":
    main()
