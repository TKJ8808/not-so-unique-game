# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-a46c2034f63912772779
"""Export the project report to a LaTeX project (docs/project_report/latex/), built with XeLaTeX.

The text comes from the same checked content modules as the Word build (tools/report/content_*.py).
LaTeX numbers chapters, sections, figures, tables, equations and listings itself; hard-coded
"Section 7.6" / "Chapter 4" / "Appendix F" / "Listing 5.1" references in the text become \\ref{...},
{fig:x}/{tab:x}/{eq:x} become \\ref/\\eqref, and [@key] becomes \\cite{key} (IEEEtran, references.bib).

    .tools\\reportenv\\Scripts\\python.exe tools\\report\\latex_export.py
    powershell -ExecutionPolicy Bypass -File docs\\project_report\\latex\\build.ps1

Never overwritten by a re-export: config.tex (team and university details), references.bib,
preamble.tex, main.tex and build.ps1 once they exist. The chapter, appendix and front-matter files are
regenerated; their authorship header (tools/authorship.py) is kept.
"""
from __future__ import annotations

import math
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from content_back import back  # noqa: E402
from content_ch1_3 import ROOT, ch1, ch2, ch3  # noqa: E402
from content_ch4_5 import ch4, ch5  # noqa: E402
from content_ch6_8 import ch6, ch7, ch8  # noqa: E402
from content_front import ABBREV, ABSTRACT, PH, TEAM, TEAM_TEXT, TITLE  # noqa: E402
from docx_engine import Report  # noqa: E402
from refs import REFS  # noqa: E402

OUT = os.path.join(ROOT, "docs", "project_report", "latex")
FIG_SRC = os.path.join(ROOT, "docs", "project_report", "figures")
WIDEST_IN = 6.3                        # the widest figure in the content fills the text width

# Prose written as plain text in the content modules that should be set as mathematics.
MATH = [
    ("A = lambda I + sum(A_k - lambda I) and b = lambda theta + sum(b_k - lambda theta)",
     r"$A=\lambda I+\sum_k(A_k-\lambda I)$ and $\mathbf{b}=\lambda\symbfit{\theta}+\sum_k(\mathbf{b}_k-\lambda\symbfit{\theta})$"),
    ("alpha = 0.5, lambda = 1, gamma = 0.995 and tau = 0.1",
     r"$\alpha=0.5$, $\lambda=1$, $\gamma=0.995$ and $\tau=0.1$"),
    ("Because b is discounted toward 0 rather than toward lambda times the prior",
     r"Because $\mathbf{b}$ is discounted toward $\mathbf{0}$ rather than toward $\lambda\symbfit{\theta}^{\mathrm{prior}}$"),
    ("while A stays well conditioned", r"while $A$ stays well conditioned"),
    ("prior precision lambda I and its vector toward 0", r"prior precision $\lambda I$ and its vector toward $\mathbf{0}$"),
    ("0.3 p / ||p||^2", r"$0.3\,\mathbf{p}/\lVert\mathbf{p}\rVert^{2}$"),
    ("Level L has min(8, 4 + L/2) aliens with 80 + 10(L - 1)", r"Level $L$ has $\min(8,\,4+L/2)$ aliens with $80+10(L-1)$"),
    ("min(1, V/0.5), where V is", r"$\min(1,\,V/0.5)$, where $V$ is"),
    ("min(1, L/3)", r"$\min(1,\,L/3)$"),
    ("with gamma = 1", r"with $\gamma=1$"),
    ("sigma = 0.15", r"$\sigma=0.15$"),
    ("K = 8 arms", r"$K=8$ arms"), ("and d = 29", r"and $d=29$"),
    ("with c = 60", r"with $c=60$"), ("with k = 4", r"with $k=4$"), ("at k = 6", r"at $k=6$"),
    ("distance d and falls with skill s", r"distance $d$ and falls with skill $s$"),
    ("AI aim (skill s)", r"AI aim (skill $s$)"),
    ("reaction (0.55 - 0.35s) seconds; turn (200 + 400s) degrees/s",
     r"reaction $(0.55-0.35s)$~s; turn $(200+400s)$\textdegree/s"),
    ("at the default s = 0.6", r"at the default $s=0.6$"),
    ("(p = 0.22)", r"($p=0.22$)"),
]
UNICODE = {"â†’": r"$\rightarrow$", "â†": r"$\leftarrow$", "â‰¥": r"$\geq$", "â‰¤": r"$\leq$", "Ã—": r"$\times$",
           "Â±": r"$\pm$", "âˆ’": r"$-$", "Â°": r"\textdegree{}", "Î¸": r"$\theta$", "Ï‰": r"$\omega$", "Ï": r"$\rho$",
           "Î±": r"$\alpha$", "Î³": r"$\gamma$", "Î»": r"$\lambda$", "Ï„": r"$\tau$", "Ïƒ": r"$\sigma$", "â‰ˆ": r"$\approx$"}
SPECIAL = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_\allowbreak{}", "{": r"\{",
           "}": r"\}", "~": r"$\sim$", "^": r"\textasciicircum{}"}


class Exporter:
    def __init__(self):
        self.r = Report(REFS)
        for ch in (ch1, ch2, ch3, ch4, ch5, ch6, ch7, ch8, back):
            ch(self.r)
        self.r.nums = self.r._number()          # checks every {fig|tab|eq:...} label exists and is unique
        self.sections: set[str] = set()
        self.listings: set[str] = set()
        self.cited: set[str] = set()
        self._collect_numbers()

    # ------------------------------------------------------------ numbering checks
    def _collect_numbers(self):
        ch = sec = sub = lst = 0
        for kind, a, k in self.r.blocks:
            if kind == "chapter":
                ch, sec, sub, lst = ch + 1, 0, 0, 0
            elif kind == "appendix":
                ch, sec, sub, lst = None, 0, 0, 0
            elif kind == "h2":
                sec, sub = sec + 1, 0
                num, _t = _split_number(a[0])
                if ch is not None and num != f"{ch}.{sec}":
                    raise ValueError(f"heading {a[0]!r} is section {ch}.{sec} in LaTeX")
                self.sections.add(num)
            elif kind == "h3":
                sub += 1
                num, _t = _split_number(a[0])
                if ch is not None and num != f"{ch}.{sec}.{sub}":
                    raise ValueError(f"heading {a[0]!r} is subsection {ch}.{sec}.{sub} in LaTeX")
                self.sections.add(num)
            elif kind == "p" and str(a[0]).startswith("Listing "):
                lst += 1
                num = a[0].split(":")[0].split()[1]
                if num != f"{ch}.{lst}":
                    raise ValueError(f"{a[0]!r} is listing {ch}.{lst} in LaTeX")
                self.listings.add(num)

    # ------------------------------------------------------------ inline text
    def tx(self, s: str) -> str:
        store: list[str] = []

        def keep(v: str) -> str:
            store.append(v)
            return f"\x00{len(store) - 1}\x00"

        for a, b in MATH:
            s = s.replace(a, keep(b))
        s = re.sub(r"`([^`]+)`", lambda m: keep(code(m.group(1))), s)

        def cite(m):
            keys = [x.strip().lstrip("@") for x in m.group(1).split(";")]
            for key in keys:
                if key not in REFS:
                    raise KeyError(f"unknown citation {key}")
                self.cited.add(key)
            return keep("~\\cite{" + ",".join(keys) + "}")
        s = re.sub(r"\s*\[(@[^\]]+)\]", cite, s)
        s = re.sub(r"\s*\{((?:fig|tab):[\w-]+)\}", lambda m: keep("~\\ref{" + m.group(1) + "}"), s)
        s = re.sub(r"\s*\{(eq:[\w-]+)\}", lambda m: keep("~\\eqref{" + m.group(1) + "}"), s)

        def secref(m):
            nums = re.findall(r"\d+(?:\.\d+)+", m.group(0))
            out = m.group(1)
            rest = m.group(0)[len(m.group(1)):]
            for n in nums:
                if n not in self.sections:
                    raise KeyError(f"text refers to Section {n}, which does not exist")
                rest = rest.replace(n, keep("\\ref{sec:" + n + "}"), 1)
            return out + re.sub(r"^\s+", lambda _m: keep("~"), rest)
        s = re.sub(r"\b(Sections?)\s+\d+(?:\.\d+)+(?:\s*(?:,|and)\s*\d+(?:\.\d+)+)*", secref, s)
        s = re.sub(r"\bChapter (\d)\b", lambda m: keep("Chapter~\\ref{ch:" + m.group(1) + "}"), s)
        s = re.sub(r"\bAppendix ([A-G])\b", lambda m: keep("Appendix~\\ref{app:" + m.group(1) + "}"), s)

        def lstref(m):
            if m.group(1) not in self.listings:
                raise KeyError(f"text refers to Listing {m.group(1)}, which does not exist")
            return keep("Listing~\\ref{lst:" + m.group(1) + "}")
        s = re.sub(r"\bListing (\d+\.\d+)\b", lstref, s)
        s = re.sub(r"\bA\*", lambda m: keep("A*"), s)
        s = re.sub(r"\bp < 0\.001", lambda m: keep(r"$p<0.001$"), s)
        s = re.sub(r"\*\*(.+?)\*\*", lambda m: keep("\\textbf{" + self._esc(m.group(1)) + "}"), s)
        s = re.sub(r"(?<![\w*])\*(?!\s)([^*]+?)(?<!\s)\*(?![\w*])", lambda m: keep("\\emph{" + self._esc(m.group(1)) + "}"), s)
        s = self._esc(s)
        while "\x00" in s:
            s = re.sub(r"\x00(\d+)\x00", lambda m: store[int(m.group(1))], s)
        return s

    @staticmethod
    def _esc(s: str) -> str:
        out = []
        for ch in s:
            out.append(SPECIAL.get(ch) or UNICODE.get(ch) or ch)
        s = "".join(out)
        s = re.sub(r'"([^"]*)"', r"``\1''", s)
        s = re.sub(r"(?<![\w.\-])(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)(?![\d.]*-\d)", r"\1--\2", s)   # ranges: 0.40--0.50
        s = re.sub(r"(?<![\w)\-])-(\d)", r"$-$\1", s)                                        # minus signs
        s = re.sub(r"(\d) x (\d)", r"\1\\,$\\times$\\,\2", s)
        s = re.sub(r"(\d) (s|ms|m|Hz|GB|KB|MB|m/s)(?=[\s.,;:)\]]|$)", r"\1~\2", s)          # 0.10~s
        return s

    # ------------------------------------------------------------ blocks
    def render(self):
        files: list[tuple[str, list[str]]] = []
        cur: list[str] | None = None
        ch = 0
        blocks = self.r.blocks
        i = 0
        while i < len(blocks):
            kind, a, k = blocks[i]
            if kind == "chapter":
                ch += 1
                cur = []
                files.append((f"chapters/{ch:02d}-{CHAPTER_FILES.get(ch) or slug(a[0])}.tex", cur))
                cur += [f"\\chapter{{{self.tx(a[0])}}}\\label{{ch:{ch}}}", ""]
            elif kind == "appendix":
                letter = "ABCDEFGHIJ"[a[0]]
                cur = []
                files.append((f"appendices/{letter}-{APPENDIX_FILES.get(letter) or slug(a[1])}.tex", cur))
                cur += [f"\\chapter{{{self.tx(a[1])}}}\\label{{app:{letter}}}", ""]
            elif kind == "references":
                pass                                   # main.tex places the bibliography before the appendices
            elif kind in ("h2", "h3"):
                num, title = _split_number(a[0])
                cmd = "section" if kind == "h2" else "subsection"
                lab = f"\\label{{sec:{num}}}" if num else ""
                cur += [f"\\{cmd}{{{self.tx(title)}}}{lab}", ""]
            elif kind == "p":
                text = a[0]
                if k.get("style") == "Source Note":
                    cur += [f"\\sourcenote{{{self.tx(text)}}}", ""]
                elif k.get("left") or _long_code(text):
                    cur += ["{\\RaggedRight " + wrap(self.tx(text)) + "\\par}", ""]
                else:
                    cur += [wrap(self.tx(text)), ""]
            elif kind in ("bullets", "numbered"):
                env = "itemize" if kind == "bullets" else "enumerate"
                ragged = "\\RaggedRight" if any(_long_code(it) for it in a[0]) else ""
                cur.append(f"\\begin{{{env}}}{ragged}")
                for it in a[0]:
                    cur.append(wrap("\\item " + self.tx(it), indent="  "))
                cur += [f"\\end{{{env}}}", ""]
            elif kind == "table":
                cur += self._table(*a, **k, here=_after_heading(blocks, i)) + [""]
            elif kind == "fig":
                cur += self._fig(*a, **k, here=_after_heading(blocks, i)) + [""]
            elif kind == "eq":
                cur += self._eq(*a) + [""]
            elif kind == "code":
                nxt = blocks[i + 1] if i + 1 < len(blocks) else None
                opts = ""
                if nxt and nxt[0] == "p" and str(nxt[1][0]).startswith("Listing "):
                    num, cap = nxt[1][0].split(":", 1)
                    cap = cap.strip().rstrip(".")
                    opts = (f"[float=!htbp,caption={{{self.tx(cap[0].upper() + cap[1:])}}},"   # never split
                            f"label=lst:{num.split()[1]}]")
                    i += 1
                cur += [f"\\begin{{lstlisting}}{opts}", a[0].strip("\n"), "\\end{lstlisting}", ""]
            elif kind == "pagebreak":
                cur += ["\\clearpage", ""]
            i += 1
        return files

    def _table(self, label, caption, header, rows, widths=None, fs=10, source=None, here=False):
        n = len(header)
        widths = TABLE_WIDTHS.get(label) or widths or [1.0] * n
        tot = sum(widths)
        spec = "@{}" + "".join(f">{{\\RaggedRight\\arraybackslash\\hsize={w * n / tot:.3f}\\hsize}}X" for w in widths) + "@{}"
        size = "\\small" if fs >= 10 else "\\footnotesize"
        head = " & ".join(f"\\textbf{{{self.tx(h)}}}" for h in header) + r" \\"
        body = [" & ".join(self.tx(str(c)) for c in r) + r" \\" for r in rows]
        long_ = _est_lines(header, rows, widths) > 30
        full, short = self.tx(caption), self.tx(_short(caption))
        note = [f"\\tablesource{{Source: {self.tx(source)}}}"] if source else []
        if long_:
            out = ["{" + size + "\\setstretch{1.0}", f"\\begin{{xltabular}}{{\\linewidth}}{{{spec}}}",
                   f"\\caption[{short}]{{{full}}}\\label{{tab:{label}}}\\\\", "\\toprule", "\\rowcolor{tablehead}" + head,
                   "\\midrule", "\\endfirsthead",
                   f"\\multicolumn{{{n}}}{{@{{}}l}}{{\\footnotesize\\itshape Table~\\thetable\\ (continued)}}\\\\",
                   "\\toprule", "\\rowcolor{tablehead}" + head, "\\midrule", "\\endhead",
                   "\\bottomrule", "\\endlastfoot"] + body + ["\\end{xltabular}}"] + note
            return out
        return ([f"\\begin{{table}}[{'H' if here else '!htbp'}]", "\\centering", f"\\caption[{short}]{{{full}}}\\label{{tab:{label}}}",
                 size + "\\setstretch{1.0}", f"\\begin{{tabularx}}{{\\linewidth}}{{{spec}}}", "\\toprule",
                 "\\rowcolor{tablehead}" + head, "\\midrule"] + body + ["\\bottomrule", "\\end{tabularx}"] + note
                + ["\\end{table}"])

    def _fig(self, label, path, caption, width=6.0, source=None, here=False):
        rel = copy_figure(path)
        frac = min(1.0, width / WIDEST_IN)
        full = self.tx(caption + (f" (Source: {source})" if source else ""))
        short = self.tx(_short(caption))
        return [f"\\begin{{figure}}[{'H' if here else '!htbp'}]", "\\centering", f"\\includegraphics[width={frac:.2f}\\linewidth]{{{rel}}}",
                f"\\caption[{short}]{{{full}}}\\label{{fig:{label}}}", "\\end{figure}"]

    def _eq(self, label, latex):
        body = latex.replace(r"\boldsymbol{", r"\symbfit{")
        if label in SPLIT_EQ:
            first, second = body.split(r"\qquad", 1)
            body = "\\begin{gathered}" + first.rstrip() + r"\\" + second.strip() + "\\end{gathered}"
        return ["\\begin{equation}", "  " + body, f"  \\label{{eq:{label}}}", "\\end{equation}"]


SPLIT_EQ = {"upd"}                        # equations too wide for one line: break at the first \qquad
TABLE_WIDTHS = {"plans": [2.0, 2.0, 0.75, 0.85, 1.4]}   # column shares that keep plan names on one line
CHAPTER_FILES = {1: "introduction", 2: "literature-review", 3: "requirements", 4: "design", 5: "implementation",
                 6: "testing", 7: "results", 8: "conclusion"}
APPENDIX_FILES = {"A": "protocol", "B": "tests", "C": "database", "D": "setup", "E": "user-manual",
                  "F": "discrepancies", "G": "authorship"}


# ------------------------------------------------------------------ helpers
def _split_number(t: str):
    m = re.match(r"^(\d+(?:\.\d+)+)\s+(.*)$", t)
    return (m.group(1), m.group(2)) if m else ("", t)


def _after_heading(blocks, i) -> bool:
    """A table or figure that directly follows a section heading is set in place, so the heading never
    ends a page on its own."""
    return i > 0 and blocks[i - 1][0] in ("h2", "h3")


def _long_code(text: str) -> bool:
    """True when the text has an inline code span of 20 characters or more (paths, commands)."""
    return any(len(m) >= 20 for m in re.findall(r"`([^`]+)`", text))


def _short(caption: str) -> str:
    c = re.sub(r"\s*\([^()]*[/_][^()]*\)(?=\.?$)", "", caption.strip())    # no file paths in the lists
    if not c.endswith("."):
        c += "."
    m = re.match(r"^(.+?\.)\s", c + " ")             # the first sentence
    first = m.group(1) if m else c
    first = first.rstrip(".")
    return first if len(first) <= 110 else first[:107].rsplit(" ", 1)[0] + "..."


def _est_lines(header, rows, widths):
    tot = sum(widths)
    lines = 0
    for r in [header] + rows:
        lines += max(math.ceil(max(1, len(str(c))) / max(4.0, 14.5 * 5.77 * w / tot)) for c, w in zip(r, widths))
    return lines


def code(t: str) -> str:
    out = []
    for i, ch in enumerate(t):
        out.append({"\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "$": r"\$", "&": r"\&", "#": r"\#",
                    "^": r"\textasciicircum{}", "_": r"\_", "%": r"\%", "~": r"\textasciitilde{}"}.get(ch, ch))
        if ch in "/\\._-:=," and i < len(t) - 1:
            out.append(r"\allowbreak{}")
    return "\\code{" + "".join(out) + "}"


def slug(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")[:40].rstrip("-")


def wrap(s: str, width: int = 110, indent: str = "") -> str:
    """Wrap long source lines at spaces (outside braces is not required for TeX; it only keeps diffs readable)."""
    words, lines, cur = s.split(" "), [], indent
    for w in words:
        if len(cur) + len(w) + 1 > width and cur.strip():
            lines.append(cur.rstrip())
            cur = indent + ("  " if indent else "") + w
        else:
            cur = (cur + " " + w) if cur.strip() else (cur + w)
    lines.append(cur.rstrip())
    return "\n".join(lines)


def copy_figure(path: str) -> str:
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
    base = os.path.basename(path)
    if rel.startswith("docs/project_report/figures/"):
        sub = "diagrams"
        pdf = os.path.splitext(path)[0] + ".pdf"
        if os.path.exists(pdf):                     # vector version of the drawn diagrams
            path, base = pdf, os.path.basename(pdf)
    elif rel.startswith("data/") or rel.startswith(".tools/"):
        sub = "screens"
    else:
        sub = "results"
        parts = rel.split("/")
        if "arch_compare" in parts:
            base = parts[parts.index("arch_compare") + 1] + "_" + base
    dst_dir = os.path.join(OUT, "figures", sub)
    os.makedirs(dst_dir, exist_ok=True)
    shutil.copy2(path, os.path.join(dst_dir, base))
    return f"figures/{sub}/{base}"


def write(rel: str, lines: list[str], banner: str, keep_existing: bool = False) -> None:
    path = os.path.join(OUT, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    head = []
    if os.path.exists(path):
        if keep_existing:
            return
        with open(path, encoding="utf-8") as fh:
            old = fh.read().splitlines()
        if len(old) >= 2 and old[0].startswith("% Elder Mind (c)") and re.search(r"Signature: EM\d-", old[1]):
            head = old[:2]                              # the authorship header depends only on the path
    text = "\n".join(head + [f"% {banner}", ""] + lines).rstrip() + "\n"
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


# ------------------------------------------------------------------ front matter
def front(ex: Exporter) -> dict[str, list[str]]:
    t = ex.tx
    files = {}
    files["frontmatter/title.tex"] = [
        r"\begin{titlepagelayout}",
        r"  {\normalsize\bfseries A PROJECT REPORT ON\par}",
        r"  \vspace{0.7cm}",
        r"  {\Large\bfseries\setstretch{1.25}\MakeUppercase{\ReportTitle}\par}",
        r"  \vfill",
        r"  {\small Submitted in partial fulfilment of the requirements for the award of the degree of\par}",
        r"  \vspace{0.3cm}",
        r"  {\large\bfseries BACHELOR OF TECHNOLOGY\par}",
        r"  \vspace{0.1cm}in\par\vspace{0.1cm}",
        r"  {\large\bfseries COMPUTER SCIENCE AND ENGINEERING\par}",
        r"  \vfill",
        r"  Submitted by\par\vspace{0.25cm}",
        r"  {\setstretch{1.25}\TeamMembersTable\par}",
        r"  \vfill",
        r"  Under the guidance of\par\vspace{0.15cm}",
        r"  {\bfseries \Supervisor\par}",
        r"  \vfill",
        r"  \IfFileExists{figures/logo.png}{\includegraphics[height=2.8cm]{figures/logo.png}}"
        r"{\fbox{\parbox[c][2.2cm][c]{4.5cm}{\centering\small [UNIVERSITY LOGO]\\ (put figures/logo.png)}}}\par",
        r"  \vspace{0.5cm}",
        r"  {\bfseries\MakeUppercase{\Department}\par}",
        r"  {\large\bfseries\MakeUppercase{\University}\par}",
        r"  \vspace{0.1cm}\SubmissionMonth\par",
        r"\end{titlepagelayout}",
    ]
    files["frontmatter/certificate.tex"] = [
        r"\frontchapter{Bonafide Certificate}",
        wrap(r"This is to certify that the project report titled \textbf{``\ReportTitle''} is a bonafide record of "
             r"the work done by \textbf{\TeamNames}, students of the Bachelor of Technology programme in Computer "
             r"Science and Engineering, \Department, \University, during the academic year \AcademicYear. The work "
             r"was carried out under my guidance in partial fulfilment of the requirements for the award of the "
             r"degree of Bachelor of Technology in Computer Science and Engineering of this university."),
        "",
        wrap(r"In my opinion the report meets the standard required by the regulations of the university for "
             r"submission. To the best of my knowledge, its contents have not been submitted, in part or in full, "
             r"for the award of any other degree or diploma of this or any other university."),
        "",
        r"{\itshape [If the university prescribes its own certificate format, use that wording instead.]\par}",
        "",
        r"\vspace{1.8cm}",
        r"\noindent\begin{tabularx}{\linewidth}{@{}XX@{}}",
        r"\rule{5.5cm}{0.4pt} & \rule{5.5cm}{0.4pt} \\",
        r"\textbf{Project Guide} & \textbf{Head of the Department} \\",
        r"\Supervisor & \HOD \\",
        r"\Department & \Department \\",
        r"\end{tabularx}",
        "",
        r"\vspace{1.2cm}",
        r"\noindent The report was submitted for the project viva-voce examination held on \rule{3.5cm}{0.4pt}.",
        "",
        r"\vspace{1.8cm}",
        r"\noindent\begin{tabularx}{\linewidth}{@{}XX@{}}",
        r"\rule{5.5cm}{0.4pt} & \rule{5.5cm}{0.4pt} \\",
        r"\textbf{Internal Examiner} & \textbf{External Examiner} \\",
        r"\end{tabularx}",
    ]
    files["frontmatter/declaration.tex"] = [
        r"\frontchapter{Declaration}",
        wrap(r"We, \textbf{\TeamNames}, hereby declare that the project report titled \textbf{``\ReportTitle''}, "
             r"submitted to \University{} in partial fulfilment of the requirements for the award of the degree of "
             r"Bachelor of Technology in Computer Science and Engineering, is a record of original work carried out by "
             r"us under the guidance of \Supervisor, \Department. The design, the source code, the experiments and "
             r"this report are our own work, except where other sources are acknowledged and cited. This work has not "
             r"been submitted, in part or in full, for the award of any other degree or diploma of this or any other "
             r"university."),
        "",
        wrap(r"Every source file of the project, including the \LaTeX{} sources of this report, carries an authorship "
             r"header with a keyed signature (Section~\ref{sec:5.10} and Appendix~\ref{app:G})."),
        "",
        r"\vspace{0.8cm}",
        r"\noindent Place: \Place\\",
        r"Date: \SubmissionDate",
        "",
        r"\vspace{1.6cm}",
        r"\noindent\TeamSignatures",
    ]
    files["frontmatter/acknowledgement.tex"] = [
        r"\frontchapter{Acknowledgement}",
        wrap(r"We thank our project guide, \Supervisor, for guidance throughout this project, and \HOD, Head of "
             r"the Department, for the support and facilities provided. We are grateful to \Dean, Dean of the "
             r"\Department, and to \University{} for the opportunity to carry out this work as part of our "
             r"Bachelor of Technology programme. We also thank the faculty members and staff of the department, and "
             r"the members of the project review panel for their feedback."),
        "",
        wrap(t("The project uses open-source software and freely licensed assets, and we acknowledge their authors: "
               "the Godot Engine, FastAPI, llama.cpp and llama-cpp-python, Colyseus, NumPy, the Qwen2.5 model family, "
               "Poly Haven (CC0 textures and models), Kenney (CC0 audio), and the authors of the DejaVu, Cinzel, "
               "Orbitron, Chakra Petch and Share Tech Mono fonts. Character models and animations come from Adobe "
               "Mixamo and are not redistributed with the project.")),
        "",
        r"{\itshape [The team may add personal acknowledgements here.]\par}",
        "",
        r"\vspace{1.5cm}",
        r"\hfill\begin{tabular}{@{}r@{}}Nirmit Srivastava\\ Tarun Kumar Jain\\ Paramjeet Singh\\ Aditya Pulyala"
        r"\end{tabular}",
    ]
    abstract = []
    for i, para in enumerate(ABSTRACT):
        body = para
        kw = ""
        if "**Keywords:**" in para:
            body, kw = para.split("**Keywords:**", 1)
        if body.strip():
            abstract += [wrap(t(body.strip())), ""]
        if kw:
            abstract += [r"\vspace{0.3cm}", r"\noindent\textbf{Keywords:} " + t(kw.strip()), ""]
    files["frontmatter/abstract.tex"] = [r"\frontchapter{Abstract}"] + abstract
    rows = [f"{t(a)} & {t(b)} \\\\" for a, b in ABBREV]
    files["frontmatter/abbreviations.tex"] = [
        r"\frontchapter{List of Abbreviations}",
        r"{\setstretch{1.15}",
        r"\begin{longtable}{@{}p{0.22\linewidth}p{0.74\linewidth}@{}}",
        r"\toprule \textbf{Abbreviation} & \textbf{Meaning} \\ \midrule \endfirsthead",
        r"\toprule \textbf{Abbreviation} & \textbf{Meaning} \\ \midrule \endhead",
        r"\bottomrule \endlastfoot",
    ] + rows + [r"\end{longtable}}"]
    return files


def config_lines() -> list[str]:
    def v(x):
        return x.replace("&", r"\&").replace("%", r"\%")
    rows = [f"    \\textbf{{{v(n)}}} & {v(r)} \\\\" for n, r in TEAM]
    sig = []
    for a, b in zip(TEAM[0::2], TEAM[1::2]):
        sig += [r"    \rule{5.5cm}{0.4pt} & \rule{5.5cm}{0.4pt} \\",
                f"    {v(a[0])} ({a[1]}) & {v(b[0])} ({b[1]}) \\\\[1.6cm]"]
    return [
        "% Team and university details: edit this file only; every page uses these macros.",
        "% A re-export never overwrites it.",
        f"\\newcommand{{\\ReportTitle}}{{{v(TITLE)}}}",
        r"\newcommand{\TeamMembersTable}{%",
        r"  \begin{tabular}{@{}l@{\hspace{1.2cm}}l@{}}"] + rows + [r"  \end{tabular}}",
        f"\\newcommand{{\\TeamNames}}{{{v(TEAM_TEXT)}}}",
        f"\\newcommand{{\\TeamShortNames}}{{{v(', '.join(n for n, _ in TEAM))}}}",
        r"\newcommand{\TeamSignatures}{%", r"  \begin{tabularx}{\linewidth}{@{}XX@{}}"] + sig + [
        r"  \end{tabularx}}",
        f"\\newcommand{{\\Supervisor}}{{{v(PH['sup'])}}}",
        f"\\newcommand{{\\HOD}}{{{v(PH['hod'])}}}",
        f"\\newcommand{{\\Department}}{{{v(PH['dept'])}}}",
        f"\\newcommand{{\\University}}{{{v(PH['uni'])}}}",
        r"\newcommand{\Dean}{[DEAN NAME]}",
        f"\\newcommand{{\\AcademicYear}}{{{v(PH['year'])}}}",
        r"\newcommand{\SubmissionMonth}{[MONTH YEAR OF SUBMISSION]}",
        f"\\newcommand{{\\SubmissionDate}}{{{v(PH['date'])}}}",
        f"\\newcommand{{\\Place}}{{{v(PH['place'])}}}",
        r"\AtBeginDocument{\hypersetup{pdfauthor={\TeamShortNames}}}",
    ]


def main_lines(chapters: list[str], appendices: list[str]) -> list[str]:
    return ([
        r"\documentclass[12pt,a4paper,oneside]{report}",
        r"\input{preamble}",
        r"\input{config}",
        "",
        r"\begin{document}",
        r"\bstctlcite{IEEEexample:BSTcontrol}",
        "",
        r"% ---------------------------------------------------------------- preliminary pages (i, ii, ...)",
        r"\pagenumbering{roman}",
        r"\input{frontmatter/title}",
        r"\input{frontmatter/certificate}",
        r"\input{frontmatter/declaration}",
        r"\input{frontmatter/acknowledgement}",
        r"\input{frontmatter/abstract}",
        r"\tableofcontents",
        r"\listoffigures",
        r"\listoftables",
        r"\input{frontmatter/abbreviations}",
        "",
        r"% ---------------------------------------------------------------- chapters (1, 2, ...)",
        r"\mainmatterstyle",
    ] + [f"\\input{{{c[:-4]}}}" for c in chapters] + [
        "",
        r"% ---------------------------------------------------------------- references (IEEE)",
        r"\bibliographystyle{IEEEtran}",
        r"\bibliography{IEEEcontrol,references}",
        "",
        r"% ---------------------------------------------------------------- appendices (A, B, ...)",
        r"\appendix",
    ] + [f"\\input{{{c[:-4]}}}" for c in appendices] + ["", r"\end{document}"])


def main() -> None:
    ex = Exporter()
    files = ex.render()
    banner = "Generated from tools/report/content_*.py by tools/report/latex_export.py."
    for rel, lines in files:
        write(rel, lines, banner)
    for rel, lines in front(ex).items():
        write(rel, lines, banner)
    write("config.tex", config_lines(), "Report configuration.", keep_existing=True)
    chapters = [f for f, _ in files if f.startswith("chapters/")]
    appendices = [f for f, _ in files if f.startswith("appendices/")]
    write("main.tex", main_lines(chapters, appendices), "Elder Mind project report: main file (XeLaTeX).",
          keep_existing=True)
    uncited = sorted(set(REFS) - ex.cited)
    print(f"wrote {len(files)} chapter/appendix files and the front matter to {OUT}; "
          f"{len(ex.cited)} references cited; uncited: {uncited}")


if __name__ == "__main__":
    main()
