#!/usr/bin/env python3
"""Build GUIDE.pdf from GUIDE.md, so the PDF never falls behind the guide.

    python3 tools/build_guide_pdf.py [--chrome /usr/bin/google-chrome]

Needs the 'markdown' package and Chrome or Chromium. Run it after any change to GUIDE.md.
"""

import argparse
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSS = """
@page { size: A4; margin: 18mm 17mm }
body { font: 10.5pt/1.5 "Helvetica Neue", Arial, "Liberation Sans", sans-serif; color: #1f1e1d }
h1, h2, h3 { font-family: Georgia, "Liberation Serif", serif; font-weight: 500; break-after: avoid; line-height: 1.25 }
h1 { font-size: 23pt } h2 { font-size: 17pt; margin-top: 1.7em } h3 { font-size: 13pt; margin-top: 1.4em }
pre { background: #f6f5f1; padding: 10px 12px; font: 8.6pt/1.45 "Liberation Mono", monospace;
      white-space: pre-wrap; overflow-wrap: anywhere; border-radius: 4px }
code { font: 9pt "Liberation Mono", monospace; background: #f6f5f1 } pre code { font: inherit; background: none }
table { border-collapse: collapse; width: 100%; font-size: 9.5pt } tr { break-inside: avoid }
th, td { border: 1px solid #dedcd3; padding: 5px 8px; text-align: left; vertical-align: top } th { background: #f0eee6 }
img { max-width: 100%; max-height: 150mm; display: block; margin: 8px 0; break-inside: avoid }
a { color: #1a5fb4; overflow-wrap: anywhere } li { margin: 2px 0 } li.box { list-style: none; margin-left: -1.2em }
blockquote { border-left: 3px solid #dedcd3; margin-left: 0; padding-left: 12px }
"""


def to_html(text):
    import markdown
    text = re.sub(r"(?m)^(\s*[-*] )\[ \] ", r"\1&#9744; ", text)
    text = blocks(text).replace("\\~", "~")
    body = markdown.markdown(text, extensions=["tables", "fenced_code", "sane_lists", "toc"], tab_length=2)
    title = re.search(r"(?m)^# (.+)$", text)
    return ("<!doctype html><html lang=en><meta charset=utf-8><title>%s</title><base href='file://%s/'><style>%s</style>%s"
            % (html.escape(title.group(1) if title else "Guide"), ROOT, CSS, body))


def blocks(text):
    """Give a list its blank line, outside code fences only."""
    out = []
    for i, part in enumerate(re.split(r"(?ms)(^```.*?^```$)", text)):
        out.append(part if i % 2 else re.sub(r"(?m)^([^\s\-*|>#\d`].*)\n(?=(?:[-*]|\d+\.) )", r"\1\n\n", part))
    return "".join(out)


def main(argv=None):
    p = argparse.ArgumentParser(description="GUIDE.md to GUIDE.pdf.")
    p.add_argument("--chrome", default=next((c for c in map(shutil.which, ("google-chrome", "chromium", "chrome")) if c), None))
    p.add_argument("--out", default=os.path.join(ROOT, "GUIDE.pdf"))
    a = p.parse_args(argv)
    if not a.chrome:
        print("error: Chrome or Chromium not found (pass --chrome)", file=sys.stderr)
        return 2
    with open(os.path.join(ROOT, "GUIDE.md"), encoding="utf-8") as fh:
        page = to_html(fh.read())
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "guide.html")
        with open(src, "w", encoding="utf-8") as fh:
            fh.write(page)
        subprocess.run([a.chrome, "--headless", "--no-sandbox", "--disable-gpu", "--allow-file-access-from-files",
                        "--no-pdf-header-footer", "--user-data-dir=" + os.path.join(d, "p"), "--print-to-pdf=" + a.out,
                        "file://" + src], check=True, capture_output=True, timeout=180)
    print("wrote %s" % a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
