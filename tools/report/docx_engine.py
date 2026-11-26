# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-db883635c2c4852ab46a
"""A small document model for the project report, rendered to DOCX with python-docx.

Content modules append blocks to a Report; render() numbers figures, tables and equations by chapter,
resolves cross-references ({fig:x}, {tab:x}, {eq:x}) and citations ([@key] or [@a; @b], numbered
in order of first use, IEEE style), and writes the document:
  - A4, Times New Roman 12 pt, 1.5 line spacing, justified body text;
  - preliminary pages numbered i, ii, ... (no number on the title page), chapters numbered 1, 2, ...;
  - Word fields for the table of contents, the list of figures and the list of tables (Word fills
    them; tools/report/to_pdf.ps1 updates them and writes the PDF).
"""
from __future__ import annotations

import os
import re

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor

FONT = "Times New Roman"


class Report:
    def __init__(self, refs: dict[str, str]):
        self.blocks: list[tuple] = []
        self.refs = refs
        self.cite_order: list[str] = []

    # ---------------------------------------------------------------- blocks
    def raw(self, kind, *a, **k):
        self.blocks.append((kind, a, k))

    def chapter(self, title):
        self.raw("chapter", title)

    def h2(self, t):
        self.raw("h2", t)

    def h3(self, t):
        self.raw("h3", t)

    def p(self, t, **k):
        self.raw("p", t, **k)

    def bullets(self, items):
        self.raw("bullets", items)

    def numbered(self, items):
        self.raw("numbered", items)

    def table(self, label, caption, header, rows, widths=None, fs=10, source=None):
        self.raw("table", label, caption, header, rows, widths=widths, fs=fs, source=source)

    def fig(self, label, path, caption, width=6.0, source=None):
        self.raw("fig", label, path, caption, width=width, source=source)

    def eq(self, label, latex):
        self.raw("eq", label, latex)

    def code(self, text):
        self.raw("code", text)

    def pagebreak(self):
        self.raw("pagebreak")

    # ---------------------------------------------------------------- numbering
    def _number(self):
        nums, ch, prefix, cnt = {}, 0, "0", {"fig": 0, "tab": 0, "eq": 0}
        for kind, a, _k in self.blocks:
            if kind == "chapter":
                ch += 1
                prefix = str(ch)
                nums[f"ch:{ch}"] = prefix
                cnt = {"fig": 0, "tab": 0, "eq": 0}
            elif kind == "appendix":
                prefix = "ABCDEFGHIJ"[a[0]]
                cnt = {"fig": 0, "tab": 0, "eq": 0}
            elif kind in ("fig", "table", "eq"):
                key = {"fig": "fig", "table": "tab", "eq": "eq"}[kind]
                cnt[key] += 1
                label = f"{key}:{a[0]}"
                if label in nums:
                    raise KeyError(f"duplicate label {label}")
                nums[label] = f"{prefix}.{cnt[key]}"
        return nums

    def resolve(self, text: str) -> str:
        def xref(m):
            k = m.group(1)
            if k not in self.nums:
                raise KeyError(f"unknown reference {{{k}}}")
            return self.nums[k]
        text = re.sub(r"\{((?:fig|tab|eq):[\w-]+)\}", xref, text)

        def cite(m):
            keys = [x.strip().lstrip("@") for x in m.group(1).split(";")]
            out = []
            for k in keys:
                if k not in self.refs:
                    raise KeyError(f"unknown citation {k}")
                if k not in self.cite_order:
                    self.cite_order.append(k)
                out.append(f"[{self.cite_order.index(k) + 1}]")
            return ", ".join(out)
        return re.sub(r"\[(@[^\]]+)\]", cite, text)

    # ---------------------------------------------------------------- render
    def render(self, path: str, prelims, eq_dir: str):
        self.nums = self._number()
        doc = Document()
        _styles(doc)
        sec = doc.sections[0]
        _page(sec)
        _page_numbers(sec, "lowerRoman", start=1, title_page=True, doc=doc)
        prelims(self, doc)                       # title page, certificate, ..., TOC, lists
        body = doc.add_section(WD_SECTION.NEW_PAGE)
        _page(body)
        body.footer.is_linked_to_previous = False
        body.different_first_page_header_footer = False
        _page_numbers(body, "decimal", start=1, title_page=False, doc=doc)
        ch = 0
        for kind, a, k in self.blocks:
            if kind == "chapter":
                ch += 1
                hp = doc.add_paragraph(f"Chapter {ch}: {a[0]}", style="Heading 1")
                if ch > 1:
                    hp.paragraph_format.page_break_before = True
            elif kind == "appendix":
                doc.add_paragraph(f"Appendix {'ABCDEFGHIJ'[a[0]]}: {a[1]}",
                                  style="Heading 1").paragraph_format.page_break_before = True
            elif kind == "h2":
                doc.add_paragraph(a[0], style="Heading 2")
            elif kind == "h3":
                doc.add_paragraph(a[0], style="Heading 3")
            elif kind == "p":
                para = doc.add_paragraph(style=k.get("style", "Normal"))
                _runs(para, self.resolve(a[0]))
                if k.get("center"):
                    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                elif k.get("left") or _long_code(a[0]):
                    para.alignment = WD_ALIGN_PARAGRAPH.LEFT
            elif kind in ("bullets", "numbered"):
                st = "List Bullet" if kind == "bullets" else "List Number"
                num_id = _restart_numbering(doc) if kind == "numbered" else None
                for it in a[0]:
                    para = doc.add_paragraph(style=st)
                    _runs(para, self.resolve(it))
                    if _long_code(it):
                        para.alignment = WD_ALIGN_PARAGRAPH.LEFT   # justified lines around long code spread badly
                    if num_id is not None:
                        ppr = para._p.get_or_add_pPr()
                        npr = OxmlElement("w:numPr")
                        il = OxmlElement("w:ilvl")
                        il.set(qn("w:val"), "0")
                        ni = OxmlElement("w:numId")
                        ni.set(qn("w:val"), str(num_id))
                        npr.append(il)
                        npr.append(ni)
                        ppr.append(npr)
            elif kind == "table":
                self._table(doc, *a, **k)
            elif kind == "fig":
                self._fig(doc, *a, **k)
            elif kind == "eq":
                self._eq(doc, a[0], a[1], eq_dir)
            elif kind == "code":
                lines = a[0].strip("\n").split("\n")
                for i, line in enumerate(lines):
                    cp = doc.add_paragraph(line, style="Code")
                    if i == 0:
                        cp.paragraph_format.space_before = Pt(4)
                    if i == len(lines) - 1:
                        cp.paragraph_format.space_after = Pt(10)
            elif kind == "pagebreak":
                doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
            elif kind == "references":
                self._references(doc)
        doc.save(path)

    def appendix(self, letter_index: int, title: str):
        self.raw("appendix", letter_index, title)

    def references(self):
        self.raw("references")

    def _references(self, doc):
        h = doc.add_paragraph("References", style="Heading 1")
        h.paragraph_format.page_break_before = True
        for i, k in enumerate(self.cite_order, 1):
            para = doc.add_paragraph(style="Reference")
            _runs(para, f"[{i}]\t{self.refs[k]}")

    def _table(self, doc, label, caption, header, rows, widths=None, fs=10, source=None):
        cap = doc.add_paragraph(style="Table Caption")
        _runs(cap, f"Table {self.nums['tab:' + label]}: {self.resolve(caption)}")
        cap.paragraph_format.keep_with_next = True
        t = doc.add_table(rows=1, cols=len(header))
        t.style = "Table Grid"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        for i, h in enumerate(header):
            c = t.rows[0].cells[i]
            c.text = ""
            _runs(c.paragraphs[0], f"**{self.resolve(h)}**", size=fs)
            _shade(c, "D9E2F3")
        _repeat_header(t.rows[0])
        for r in rows:
            cells = t.add_row().cells
            for i, v in enumerate(r):
                cells[i].text = ""
                _runs(cells[i].paragraphs[0], self.resolve(str(v)), size=fs)
        for row in t.rows:
            for c in row.cells:
                for para in c.paragraphs:
                    para.alignment = WD_ALIGN_PARAGRAPH.LEFT
                    pf = para.paragraph_format
                    pf.space_after = Pt(1)
                    pf.space_before = Pt(1)
                    pf.line_spacing = 1.0
        if widths:
            for row in t.rows:
                for i, w in enumerate(widths):
                    row.cells[i].width = Inches(w)
        if source:
            sp = doc.add_paragraph(style="Source Note")
            _runs(sp, "Source: " + self.resolve(source))
        else:
            doc.add_paragraph(style="Source Note")

    def _fig(self, doc, label, path, caption, width=6.0, source=None):
        if not os.path.exists(path):
            raise FileNotFoundError(path)
        para = doc.add_paragraph(style="Figure")
        para.add_run().add_picture(path, width=Inches(width))
        para.paragraph_format.keep_with_next = True
        cap = doc.add_paragraph(style="Figure Caption")
        text = f"Figure {self.nums['fig:' + label]}: {self.resolve(caption)}"
        if source:
            text += f" (Source: {self.resolve(source)})"
        _runs(cap, text)

    def _eq(self, doc, label, latex, eq_dir):
        img = _render_eq(latex, os.path.join(eq_dir, f"eq_{label}.png"))
        t = doc.add_table(rows=1, cols=2)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        c0, c1 = t.rows[0].cells
        c0.width, c1.width = Inches(5.2), Inches(0.9)
        p0 = c0.paragraphs[0]
        p0.alignment = WD_ALIGN_PARAGRAPH.CENTER
        from PIL import Image
        with Image.open(img) as im:
            w_px, h_px = im.size
        h_in = min(0.9, h_px / 300.0)
        max_w = 4.9                                   # keep the equation inside its cell so the number never wraps
        if w_px / h_px * h_in > max_w:
            p0.add_run().add_picture(img, width=Inches(max_w))
        else:
            p0.add_run().add_picture(img, height=Inches(h_in))
        p1 = c1.paragraphs[0]
        p1.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p1.add_run(f"({self.nums['eq:' + label]})")
        for c in (c0, c1):
            c.vertical_alignment = 1
        doc.add_paragraph(style="Source Note")


# ------------------------------------------------------------------ helpers
def _long_code(text: str) -> bool:
    """True when the text has an inline code span of 20 characters or more (paths, commands)."""
    return any(len(m) >= 20 for m in re.findall(r"`([^`]+)`", text))


def _restart_numbering(doc):
    """A new w:num on the List Number abstract list with start reset to 1, so each list counts from 1."""
    numbering = doc.part.numbering_part.element
    style_ppr = doc.styles["List Number"].element.pPr
    base_id = style_ppr.find(qn("w:numPr")).find(qn("w:numId")).get(qn("w:val"))
    abstract = None
    for n in numbering.findall(qn("w:num")):
        if n.get(qn("w:numId")) == base_id:
            abstract = n.find(qn("w:abstractNumId")).get(qn("w:val"))
    ids = [int(n.get(qn("w:numId"))) for n in numbering.findall(qn("w:num"))]
    new_id = max(ids) + 1
    num = OxmlElement("w:num")
    num.set(qn("w:numId"), str(new_id))
    an = OxmlElement("w:abstractNumId")
    an.set(qn("w:val"), abstract)
    num.append(an)
    ov = OxmlElement("w:lvlOverride")
    ov.set(qn("w:ilvl"), "0")
    so = OxmlElement("w:startOverride")
    so.set(qn("w:val"), "1")
    ov.append(so)
    num.append(ov)
    numbering.append(num)
    return new_id


def _render_eq(latex, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    matplotlib.rcParams["mathtext.fontset"] = "stix"
    fig = plt.figure(figsize=(0.01, 0.01))
    fig.text(0, 0, f"${latex}$", fontsize=13)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.savefig(path, dpi=300, bbox_inches="tight", pad_inches=0.04, transparent=False, facecolor="white")
    plt.close(fig)
    return path


INLINE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)")


def _runs(para, text, size=None):
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            r = para.add_run(part[2:-2])
            r.bold = True
        elif part.startswith("`") and part.endswith("`"):
            r = para.add_run(part[1:-1])
            r.font.name = "Consolas"
            r._element.rPr.rFonts.set(qn("w:eastAsia"), "Consolas")
            r.font.size = Pt((size or 12) - 1.5)
            continue
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            r = para.add_run(part[1:-1])
            r.italic = True
        else:
            r = para.add_run(part)
        if size:
            r.font.size = Pt(size)


def _shade(cell, hex_color):
    tc_pr = cell._element.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tc_pr.append(shd)


def _repeat_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:tblHeader")
    el.set(qn("w:val"), "true")
    tr_pr.append(el)


def _page(sec):
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.left_margin, sec.right_margin = Cm(3.81), Cm(2.54)
    sec.top_margin, sec.bottom_margin = Cm(2.54), Cm(2.54)


def field(paragraph, instr: str, placeholder: str = ""):
    """A Word field (PAGE, TOC, ...): begin, instruction, separate, placeholder text, end."""
    def fc(t):
        r = paragraph.add_run()
        el = OxmlElement("w:fldChar")
        el.set(qn("w:fldCharType"), t)      # not marked dirty: Word would ask to update on open (hangs automation)
        r._r.append(el)
        return r
    fc("begin")
    r = paragraph.add_run()
    it = OxmlElement("w:instrText")
    it.set(qn("xml:space"), "preserve")
    it.text = f" {instr} "
    r._r.append(it)
    fc("separate")
    paragraph.add_run(placeholder)
    fc("end")


def _page_numbers(sec, fmt, start, title_page, doc):
    sect_pr = sec._sectPr
    pg = sect_pr.find(qn("w:pgNumType"))
    if pg is None:
        pg = OxmlElement("w:pgNumType")
        sect_pr.append(pg)
    pg.set(qn("w:fmt"), fmt)
    pg.set(qn("w:start"), str(start))
    sec.different_first_page_header_footer = title_page
    fp = sec.footer.paragraphs[0] if sec.footer.paragraphs else sec.footer.add_paragraph()
    fp.text = ""
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    field(fp, "PAGE", "1")
    if title_page:
        sec.first_page_footer.paragraphs[0].text = ""


def _styles(doc):
    st = doc.styles
    n = st["Normal"]
    n.font.name = FONT
    n.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    n.font.size = Pt(12)
    pf = n.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf.space_after = Pt(6)
    for name, size, before, after, center in (("Heading 1", 16, 0, 18, False), ("Heading 2", 14, 12, 6, False),
                                              ("Heading 3", 12, 10, 4, False), ("Title", 20, 0, 12, True)):
        s = st[name]
        s.font.name = FONT
        rpr = s.element.get_or_add_rPr()
        rf = rpr.find(qn("w:rFonts"))
        if rf is None:
            rf = OxmlElement("w:rFonts")
            rpr.append(rf)
        for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
            rf.set(qn(a), FONT)
        for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
            if rf.get(qn(a)) is not None:
                del rf.attrib[qn(a)]
        s.font.size = Pt(size)
        s.font.bold = True
        s.font.color.rgb = RGBColor(0, 0, 0)
        s.paragraph_format.space_before = Pt(before)
        s.paragraph_format.space_after = Pt(after)
        s.paragraph_format.keep_with_next = True
        s.paragraph_format.line_spacing = 1.15
        s.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.LEFT

    def para_style(name, size=11, bold=False, italic=False, align=WD_ALIGN_PARAGRAPH.CENTER, font=FONT,
                   spacing=1.0, after=6, before=0):
        s = st.add_style(name, 1)
        s.base_style = st["Normal"]
        s.font.name = font
        s.font.size = Pt(size)
        s.font.bold = bold
        s.font.italic = italic
        s.paragraph_format.alignment = align
        s.paragraph_format.line_spacing = spacing
        s.paragraph_format.space_after = Pt(after)
        s.paragraph_format.space_before = Pt(before)
        return s
    para_style("Figure Caption", 11, italic=False, after=12)
    para_style("Table Caption", 11, bold=True, after=4, before=8)
    para_style("Figure", 11, after=2, before=6)
    para_style("Source Note", 9, italic=True, align=WD_ALIGN_PARAGRAPH.LEFT, after=8)
    code = para_style("Code", 9.5, align=WD_ALIGN_PARAGRAPH.LEFT, font="Consolas", after=0)
    code.paragraph_format.left_indent = Cm(0.6)
    ref = para_style("Reference", 11, align=WD_ALIGN_PARAGRAPH.LEFT, spacing=1.15, after=6)
    ref.paragraph_format.left_indent = Cm(1.0)
    ref.paragraph_format.first_line_indent = Cm(-1.0)
    ref.paragraph_format.tab_stops.add_tab_stop(Cm(1.0))
    para_style("Front Center", 12, align=WD_ALIGN_PARAGRAPH.CENTER, spacing=1.5, after=6)
    for ls in ("List Bullet", "List Number"):
        s = st[ls]
        s.font.name = FONT
        s.font.size = Pt(12)
        s.paragraph_format.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
        s.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        s.paragraph_format.space_after = Pt(3)
