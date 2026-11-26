# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-fd7c90fdf542e8ca2020
"""Contact sheets of the report PDF for a visual check (writes .tools/view/pdf/sheet_N.png).

    .tools\\reportenv\\Scripts\\python.exe tools\\report\\preview_pdf.py [first_page last_page dpi]
"""
from __future__ import annotations

import os
import sys

import pymupdf
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, ".tools", "view", "pdf")


def main() -> None:
    doc = pymupdf.open(os.path.join(ROOT, "docs", "project_report", "report.pdf"))
    first = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    last = int(sys.argv[2]) if len(sys.argv) > 2 else doc.page_count
    dpi = int(sys.argv[3]) if len(sys.argv) > 3 else 40
    os.makedirs(OUT, exist_ok=True)
    imgs = []
    for i in range(first - 1, min(last, doc.page_count)):
        pix = doc[i].get_pixmap(dpi=dpi)
        imgs.append(Image.frombytes("RGB", [pix.width, pix.height], pix.samples))
    w, h = imgs[0].size
    cols = 6 if dpi <= 50 else 3
    per = cols * (3 if dpi <= 50 else 1)
    for s in range(0, len(imgs), per):
        part = imgs[s:s + per]
        rows = (len(part) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * w, rows * h), "white")
        for j, im in enumerate(part):
            sheet.paste(im, ((j % cols) * w, (j // cols) * h))
        name = os.path.join(OUT, f"p{first + s:03d}_{dpi}.png")
        sheet.save(name)
        print(name)
    print("pages", doc.page_count)


if __name__ == "__main__":
    main()
