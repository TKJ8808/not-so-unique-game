# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-a21612875334b02a80c6
"""Export the project report in the VIT-AP capstone thesis format (docs/project_report/latex/).

The layout follows docs/project_report/CAPSTONE_THESIS_Sample_Format.docx:
  title page, certificate, acknowledgement, abstract, table of contents (a table), list of tables, list of
  figures; Chapter 1 Introduction (1.1 Objectives, 1.2 Background and Literature Survey, 1.3 Organization of
  the Report); Chapter 2 the project itself (2.1 Proposed System, 2.2 Working Methodology, 2.3 Standards,
  2.4 System Details: 2.4.1 Software, 2.4.2 Hardware); Chapter 3 Cost Analysis; Chapter 4 Results and
  Discussions; Chapter 5 Conclusion and Future Work; Chapter 6 Appendix; References; Biodata.

The text comes from the same checked content modules as before (tools/report/content_*.py). Each old
section is placed in the new outline below; its old label (sec:7.6, ...) moves with it, so every
cross-reference in the text still resolves and LaTeX prints the new number.

    .tools\\reportenv\\Scripts\\python.exe tools\\report\\thesis_export.py
    powershell -ExecutionPolicy Bypass -File docs\\project_report\\latex\\build.ps1

Never overwritten once they exist: config.tex (team, guide, HoD), preamble.tex, references.bib and
backmatter/biodata.tex (phone numbers, e-mail and addresses are filled in by hand).
"""
from __future__ import annotations

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from content_ch1_3 import ROOT  # noqa: E402
from content_front import ABSTRACT, TEAM, TITLE  # noqa: E402
from latex_export import (OUT, TABLE_WIDTHS, Exporter, _est_lines, _long_code, _short,  # noqa: E402
                          _split_number, code, wrap, write)
from refs import REFS  # noqa: E402

BANNER = "Generated from tools/report/content_*.py by tools/report/thesis_export.py."


def P(t):
    return ("p", (t,), {})


def BUL(items):
    return ("bullets", (items,), {})


def RAW(lines):
    return ("raw", (lines,), {})


# ------------------------------------------------------------------ new text (not in the old report)
CH2_INTRO = P("This chapter describes Elder Mind as built: the proposed system and its requirements, the working "
              "methodology of the commander and the fighters, the standards used, and the software and hardware "
              "details.")
STANDARDS = [
    P("The system follows these standards and formats:"),
    BUL(["**WebSocket (IETF RFC 6455).** The Commander protocol (`/v1/ws`) and the local fighter socket "
         "(`/local/fighter`) are WebSocket connections [@rfc6455]. A message may be at most 64 KB.",
         "**HTTP and JSON.** The other routes of the AI service are HTTP endpoints served by FastAPI [@fastapi]. "
         "Every message is a JSON object with a `type` field, and the Commander protocol's messages are "
         "validated with pydantic models (`brain/protocol.py`) before they are used.",
         "**JSON Schema.** The commander's answer format is a JSON Schema built for each request. `prefixItems` "
         "lists one order per living bot, `const` fixes each bot's id, and `enum` limits the action to those of "
         "the bot's role (`brain/llm/commander.py`; the function is listed in the appendix).",
         "**GBNF grammars.** For local models, llama.cpp turns that schema into a GBNF grammar, and the fighter's "
         "key answers follow a fixed GBNF grammar [@llamacpp].",
         "**HMAC with SHA-256 (IETF RFC 2104, NIST FIPS 180-4).** Session tokens, hashed IP addresses and the "
         "ownership signature in every source file are HMAC-SHA256 values. Tokens are compared in constant time.",
         "**SQLite with write-ahead logging.** The AI service stores its data in SQLite in WAL mode, and every "
         "query is parameterised.",
         "**GGUF.** Local models are GGUF files with 4-bit Q4_K_M quantisation [@qwen2024]."]),
]
SYS_DETAILS = P("This section describes the software and hardware details of the system.")
SW_INTRO = P("Table {tab:sw} lists the software stack with versions. The parts of the system are described below.")
HW_INTRO = P("All development, model inference and simulation ran on one laptop (Table {tab:hw}).")
COST = [
    P("Elder Mind was built with free and open-source software and freely licensed assets, and it runs on a "
      "single laptop. The costs of the components used in this project are given below in Table {tab:cost}."),
    ("table", ("cost", "List of components and their costs", ["Component", "Details", "Cost"],
               [["Development laptop", "NVIDIA GeForce RTX 4060 Laptop GPU (8 GB), Intel Core i9-13900H, 16 GB "
                 "RAM; used for development, local inference and simulation", "[to be filled by the team]"],
                ["Game engine", "Godot Engine 4.7.2 (MIT licence)", "₹ 0"],
                ["AI service", "Python 3.11, FastAPI, uvicorn, NumPy, pydantic (open source)", "₹ 0"],
                ["Local inference", "llama.cpp and llama-cpp-python (MIT); Qwen2.5 GGUF models (Apache 2.0 for "
                 "0.5B and 1.5B, Qwen Research licence for 3B)", "₹ 0"],
                ["Multiplayer relay", "Colyseus 0.18 on Node.js (MIT)", "₹ 0"],
                ["Assets", "Poly Haven and Kenney (CC0); Mixamo characters (free with an Adobe account); open "
                 "fonts", "₹ 0"],
                ["Cloud language models", "Gemini and OpenRouter free tiers, used only with the player's own key",
                 "₹ 0"],
                ["Report and test tooling", "LaTeX (Tectonic), matplotlib, pytest", "₹ 0"],
                ["**Total**", "", "**₹ 0** plus the laptop"]]), {"widths": [1.6, 3.6, 1.3], "fs": 10}),
    P("Local models cost nothing per request. A cloud model is optional and is paid for by the player's own API "
      "key at the provider's prices; the experiments in this report used free tiers only. LAN play needs no "
      "server other than the host's PC."),
]
CH4_INTRO = P("This chapter presents the testing carried out, the results obtained and a discussion of what they "
              "show. All learning results are from simulated players.")
CH6_INTRO = P("This chapter collects reference material: the protocol limits, the test commands, the database "
              "schema, the run instructions, a user manual, the documentation discrepancies, the authorship check "
              "and excerpts of the source code.")
ORG = [
    P("The remaining chapters of the project report are described as follows:"),
    BUL(["Chapter@2 describes the proposed system, the working methodology, the standards used, and the software "
         "and hardware details.",
         "Chapter@3 gives the cost of the project and the feasibility study.",
         "Chapter@4 presents the testing, the results and their discussion.",
         "Chapter@5 concludes the report and gives the future work.",
         "Chapter@6 is the appendix: protocol and database reference, test commands, run instructions, a user "
         "manual, the authorship check and source code excerpts.",
         "The references and the biodata of the team follow."]),
]

# Source code for the appendix: (label, caption, file, first line pattern, stop pattern or None for whole file)
CODE = [
    ("linucb", "The contextual bandit policy (brain/policy/linucb.py)", "brain/policy/linucb.py", None, None),
    ("reward", "The reward functions (brain/reward.py)", "brain/reward.py", None, None),
    ("schema", "The per-request answer schema of the commander (brain/llm/commander.py)", "brain/llm/commander.py",
     r"^def request_schema", r"^def "),
    ("hybrid", "The Hybrid answer base with shadow checks (client/answer_cache.py)", "client/answer_cache.py",
     r"^class HybridCache", r"^    def save"),
]


def code_blocks():
    out = [P("The listings below are copied unchanged from the repository. Each file starts with the project's "
             "ownership header (Appendix G).")]
    for label, cap, rel, start, stop in CODE:
        with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        if start:
            i = next(n for n, ln in enumerate(lines) if re.match(start, ln))
            j = next((n for n in range(i + 1, len(lines)) if re.match(stop, lines[n])), len(lines))
            lines = lines[i:j]
            while lines and not lines[-1].strip():
                lines.pop()
        cap = cap.replace("_", "\\_")
        out.append(RAW([f"\\begin{{lstlisting}}[caption={{{cap}}},label=lst:{label}]"] + lines + ["\\end{lstlisting}"]))
    return out


# ------------------------------------------------------------------ the outline (level, title, label, sources)
# sources: an old section number ("7.6"), "3.4#sw" (only that table of the section), or a list of new blocks.
OUTLINE = [
    (0, "Introduction", "ch:intro", ["1.1", "1.2", "1.3"]),
    (1, "Objectives", None, ["1.4"]),
    (2, "Scope and Limitations", None, ["1.5"]),
    (2, "Contributions", None, ["1.6"]),
    (1, "Background and Literature Survey", "newsec:lit", []),
    (2, "Scripted Game AI", None, ["2.1"]),
    (2, "Dynamic Difficulty Adjustment and Flow", None, ["2.2"]),
    (2, "Multi-Armed and Contextual Bandits", None, ["2.3"]),
    (2, "LLM Agents", None, ["2.4"]),
    (2, "Latency in Networked and Agentic Systems", None, ["2.5"]),
    (2, "Comparison of Existing Approaches", None, ["2.6"]),
    (2, "Research Gap", None, ["2.7"]),
    (1, "Organization of the Report", None, [ORG, "1.7!"]),

    (0, "Elder Mind: Adaptive Game AI with LLM Fighters", "ch:system", [[CH2_INTRO]]),
    (1, "Proposed System", None, ["4.1"]),
    (2, "Stakeholders", None, ["3.1"]),
    (2, "Functional Requirements", None, ["3.2"]),
    (2, "Non-Functional Requirements", None, ["3.3"]),
    (2, "Use Cases", None, ["3.5"]),
    (2, "Component Design of the Client", None, ["4.2"]),
    (2, "Data Design", None, ["4.3"]),
    (2, "Protocol Design", None, ["4.4"]),
    (1, "Working Methodology", None, ["4.5", "4.6"]),
    (2, "Behaviour Features", None, ["4.6.1"]),
    (2, "Archetype Labelling", None, ["4.6.2"]),
    (2, "LinUCB with Priors, Discounting and Softmax Selection", None, ["4.6.3"]),
    (2, "Reward: the HP-Race Advantage Band", None, ["4.6.4"]),
    (2, "Off-Policy Evaluation and Retrieval", None, ["4.6.5"]),
    (2, "LLM Commander", None, ["4.6.6"]),
    (2, "LLM Fighters, Aim and Delay Compensation", None, ["4.6.7"]),
    (2, "Hybrid Control", None, ["4.6.8"]),
    (2, "Interaction Design", None, ["4.7"]),
    (2, "Design Trade-offs", None, ["4.9"]),
    (1, "Standards", None, [STANDARDS]),
    (2, "Security Design", None, ["4.8"]),
    (1, "System Details", None, [[SYS_DETAILS]]),
    (2, "Software Details", None, [[SW_INTRO], "3.4#sw"]),
    (3, "Development Environment and Code Base", None, ["5.1"]),
    (3, "Game Client", None, ["5.2"]),
    (3, "AI Service", None, ["5.3"]),
    (3, "The Brain", None, ["5.4"]),
    (3, "LLM Commander", None, ["5.5"]),
    (3, "LLM Fighters", None, ["5.6"]),
    (3, "Answer Base and Hybrid Mode", None, ["5.7"]),
    (3, "LAN Multiplayer", None, ["5.8"]),
    (3, "Simulator and Experiment Tooling", None, ["5.9"]),
    (3, "Authorship and Provenance", None, ["5.10"]),
    (3, "Problems Encountered and Fixed", None, ["5.11"]),
    (2, "Hardware Details", None, [[HW_INTRO], "3.4#hw"]),

    (0, "Cost Analysis", "ch:cost", []),
    (1, "List of Components and their Cost", None, [COST]),
    (1, "Feasibility Study", None, ["3.6"]),
    (2, "Technical Feasibility", None, ["3.6.1"]),
    (2, "Economic Feasibility", None, ["3.6.2"]),
    (2, "Operational Feasibility", None, ["3.6.3"]),
    (2, "Legal and Ethical Feasibility", None, ["3.6.4"]),
    (2, "Schedule Feasibility", None, ["3.6.5"]),

    (0, "Results and Discussions", "ch:results", [[CH4_INTRO]]),
    (1, "Testing and Validation", None, []),
    (2, "Test Strategy", None, ["6.1"]),
    (2, "Unit and Integration Tests", None, ["6.2"]),
    (2, "Game Client Tests", None, ["6.3"]),
    (2, "Simulation Experiments", None, ["6.4"]),
    (2, "LLM Benchmarks", None, ["6.5"]),
    (2, "Latency Architecture Experiments", None, ["6.6"]),
    (2, "Validation Summary", None, ["6.7"]),
    (1, "The Running System", None, ["7.1"]),
    (1, "Commander Policy in Simulation", None, ["7.2"]),
    (1, "Player Modelling", None, ["7.3"]),
    (1, "LLM Commander", None, ["7.4"]),
    (1, "LLM Fighters", None, ["7.5"]),
    (1, "Latency Architectures", None, ["7.6"]),
    (1, "Batch-built Answer Cache", None, ["7.7"]),
    (1, "Hybrid", None, ["7.8"]),
    (1, "Discussion", None, ["7.9"]),
    (2, "What Worked", None, ["7.9.1"]),
    (2, "What Did Not Work", None, ["7.9.2"]),
    (2, "Threats to Validity", None, ["7.9.3"]),
    (2, "Documentation and Code Discrepancies", None, ["7.9.4"]),

    (0, "Conclusion and Future Work", "ch:conclusion", []),
    (1, "Conclusion", None, ["8.1"]),
    (1, "Future Work", None, ["8.2"]),

    (0, "Appendix", "ch:appendix", [[CH6_INTRO]]),
    (1, "Protocol and Endpoint Reference", "app:A", ["APPA"]),
    (1, "Test Inventory and Commands", "app:B", ["APPB"]),
    (1, "Database Schema", "app:C", ["APPC"]),
    (1, "Configuration and Run Instructions", "app:D", ["APPD"]),
    (1, "User Manual", "app:E", ["APPE"]),
    (1, "Discrepancies Between Documentation and Code", "app:F", ["APPF"]),
    (1, "Authorship Verification", "app:G", ["APPG"]),
    (1, "Source Code", None, ["CODE"]),
]
CHAPTER_FILES = ["01-introduction", "02-system", "03-cost-analysis", "04-results", "05-conclusion", "06-appendix"]

# Labels of the new chapters 1-6 (for new text that writes "Chapter@n").
NEW_CHAPTER = ["ch:intro", "ch:system", "ch:cost", "ch:results", "ch:conclusion", "ch:appendix"]
# Where the old report's chapter references now point.
OLD_CHAPTER = {"1": "Chapter~\\ref{ch:intro}", "2": "Section~\\ref{newsec:lit}", "3": "Chapter~\\ref{ch:system}",
               "4": "Chapter~\\ref{ch:system}", "5": "Chapter~\\ref{ch:system}", "6": "Chapter~\\ref{ch:results}",
               "7": "Chapter~\\ref{ch:results}", "8": "Chapter~\\ref{ch:conclusion}"}


class Thesis(Exporter):
    def __init__(self):
        super().__init__()
        self.figs: list[tuple[str, str]] = []
        self.tabs: list[tuple[str, str]] = []
        self.units = self._units()
        self.used: set[str] = set()
        self.labelled: set[str] = set()

    # ------------------------------------------------------------ text
    def tx(self, s: str) -> str:
        s = re.sub(r"\bChapter@(\d)\b", lambda m: f"ZZNEWCHAP{m.group(1)}ZZ", s)     # new text: new numbering
        s = re.sub(r"\bChapter (\d)\b", lambda m: f"ZZCHAPREF{m.group(1)}ZZ", s)
        s = re.sub(r"\bAppendix ([A-G])\b", lambda m: f"ZZAPPREF{m.group(1)}ZZ", s)
        s = super().tx(s)
        s = re.sub(r"ZZCHAPREF(\d)ZZ", lambda m: OLD_CHAPTER[m.group(1)], s)
        s = re.sub(r"ZZNEWCHAP(\d)ZZ", lambda m: "Chapter~\\ref{" + NEW_CHAPTER[int(m.group(1)) - 1] + "}", s)
        return re.sub(r"ZZAPPREF([A-G])ZZ", lambda m: f"Section~\\ref{{app:{m.group(1)}}}", s)

    @staticmethod
    def _cap(c: str) -> str:
        c = c.strip()
        return c[:-1] if c.endswith(".") and not c.endswith("...") else c

    # ------------------------------------------------------------ old sections as units
    def _units(self):
        units, cur, ch = {}, None, 0
        for kind, a, k in self.r.blocks:
            if kind == "chapter":
                ch += 1
                cur = f"CH{ch}"
                units[cur] = []
            elif kind == "appendix":
                cur = "APP" + "ABCDEFG"[a[0]]
                units[cur] = []
            elif kind == "references":
                cur = None
            elif kind in ("h2", "h3"):
                cur = _split_number(a[0])[0]
                units[cur] = []
            else:
                units[cur].append((kind, a, k))
        return units

    # ------------------------------------------------------------ floats in the thesis style
    def _table(self, label, caption, header, rows, widths=None, fs=10, source=None, here=False):
        n = len(header)
        widths = TABLE_WIDTHS.get(label) or widths or [1.0] * n
        tot = sum(widths)
        spec = "|" + "|".join(f">{{\\RaggedRight\\arraybackslash\\hsize={w * n / tot:.3f}\\hsize}}X"
                              for w in widths) + "|"
        size = "\\small" if fs >= 10 else "\\footnotesize"
        head = " & ".join(f"\\textbf{{{self.tx(h)}}}" for h in header) + r" \\ \hline"
        body = [" & ".join(self.tx(str(c)) for c in r) + r" \\ \hline" for r in rows]
        full, short = self.tx(self._cap(caption)), self.tx(self._cap(_short(caption)))
        self.tabs.append((label, short))
        note = [f"\\tablesource{{Source: {self.tx(source)}}}"] if source else []
        if _est_lines(header, rows, widths) > 30:
            return (["{" + size + "\\setstretch{1.0}", f"\\begin{{xltabular}}{{\\linewidth}}{{{spec}}}",
                     f"\\caption[{short}]{{{full}}}\\label{{tab:{label}}}\\\\", "\\hline", head, "\\endfirsthead",
                     f"\\multicolumn{{{n}}}{{l}}{{\\footnotesize\\itshape Table~\\thetable\\ (continued)}}\\\\",
                     "\\hline", head, "\\endhead"] + body + ["\\end{xltabular}}"] + note)
        return ([f"\\begin{{table}}[{'H' if here else '!htbp'}]", "\\centering",
                 f"\\caption[{short}]{{{full}}}\\label{{tab:{label}}}", size + "\\setstretch{1.0}",
                 f"\\begin{{tabularx}}{{\\linewidth}}{{{spec}}}", "\\hline", head] + body + ["\\end{tabularx}"]
                + note + ["\\end{table}"])

    def _fig(self, label, path, caption, width=6.0, source=None, here=False):
        self.figs.append((label, self.tx(self._cap(_short(caption)))))
        return super()._fig(label, path, self._cap(caption), width=width, source=source, here=here)

    # ------------------------------------------------------------ blocks
    def body(self, blocks, here):
        out, i = [], 0
        while i < len(blocks):
            kind, a, k = blocks[i]
            if kind == "p":
                text = a[0]
                if k.get("style") == "Source Note":
                    out += [f"\\sourcenote{{{self.tx(text)}}}", ""]
                elif k.get("left") or _long_code(text):
                    out += ["{\\RaggedRight " + wrap(self.tx(text)) + "\\par}", ""]
                else:
                    out += [wrap(self.tx(text)), ""]
            elif kind in ("bullets", "numbered"):
                env = "itemize" if kind == "bullets" else "enumerate"
                ragged = "\\RaggedRight" if any(_long_code(it) for it in a[0]) else ""
                out.append(f"\\begin{{{env}}}{ragged}")
                for it in a[0]:
                    out.append(wrap("\\item " + self.tx(it), indent="  "))
                out += [f"\\end{{{env}}}", ""]
            elif kind == "table":
                out += self._table(*a, **k, here=here) + [""]
            elif kind == "fig":
                out += self._fig(*a, **k, here=here) + [""]
            elif kind == "eq":
                out += self._eq(*a) + [""]
            elif kind == "raw":
                out += list(a[0]) + [""]
            elif kind == "code":
                nxt = blocks[i + 1] if i + 1 < len(blocks) else None
                opts = ""
                if nxt and nxt[0] == "p" and str(nxt[1][0]).startswith("Listing "):
                    num, cap = nxt[1][0].split(":", 1)
                    cap = cap.strip().rstrip(".")
                    opts = (f"[float=!htbp,caption={{{self.tx(cap[0].upper() + cap[1:])}}},"
                            f"label=lst:{num.split()[1]}]")
                    i += 1
                out += [f"\\begin{{lstlisting}}{opts}", a[0].strip("\n"), "\\end{lstlisting}", ""]
            elif kind == "pagebreak":
                out += ["\\clearpage", ""]
            here = False
            i += 1
        return out

    def source(self, src):
        """Blocks for one source of a heading, preceded by the old label so old references resolve."""
        if isinstance(src, list):
            return [], src
        if src == "CODE":
            return [], code_blocks()
        drop = src.endswith("!")                     # replaced by new text: consumed, not printed
        key, _, only = src.rstrip("!").partition("#")
        if key not in self.units:
            raise KeyError(f"outline names unknown section {key}")
        tag = key + ("#" + only if only else "")
        if tag in self.used:
            raise ValueError(f"section {tag} placed twice")
        self.used.add(tag)
        blocks = self.units[key]
        if only:
            blocks = [b for b in blocks if b[0] in ("table", "fig") and b[1][0] == only]
        labels = []
        if not key.startswith("APP") and key not in self.labelled:      # the label goes with the first use
            self.labelled.add(key)
            labels = [f"\\phantomsection\\label{{sec:{key}}}"]
        return labels, ([] if drop else blocks)

    def render(self):
        files, cur, toc, n = [], None, [], 0
        for level, title, label, sources in OUTLINE:
            n += 1
            tid = f"toc:{n}"
            labs = [f"\\label{{{label}}}"] if label else []
            if level == 0:
                cur = []
                files.append((f"chapters/{CHAPTER_FILES[len(files)]}.tex", cur))
                cur += [f"\\chapter{{{self.tx(title)}}}\\label{{{tid}}}" + "".join(labs), ""]
            else:
                cmd = {1: "section", 2: "subsection", 3: "subsubsection"}[level]
                cur += [f"\\{cmd}{{{self.tx(title)}}}\\label{{{tid}}}" + "".join(labs), ""]
            if level <= 2:
                toc.append((level, tid, self.tx(title)))
            here = True
            for src in sources:
                labels, blocks = self.source(src)
                cur += labels
                body = self.body(blocks, here)
                cur += body
                if body:
                    here = False
        missing = [k for k in self.units if k not in {u.split("#")[0] for u in self.used}
                   and not k.startswith("CH") and self.units[k]]
        missing += [f"3.4#{t}" for t in ("hw", "sw") if f"3.4#{t}" not in self.used]
        if missing:
            raise ValueError(f"old sections not placed in the outline: {missing}")
        return files, toc


# ------------------------------------------------------------------ front and back matter
def title_team():
    return "\\\\\n    ".join(f"{n.upper()} ({r})" for n, r in TEAM)


def cert_team():
    names = [f"{n.upper()} ({r})" for n, r in TEAM]
    return ", ".join(names[:-1]) + ", and " + names[-1]


def front(th: Thesis, toc) -> dict[str, list[str]]:
    t = th.tx
    files = {}
    files["frontmatter/title.tex"] = [
        r"\hypersetup{pageanchor=false}",
        r"\begin{titlepage}",
        r"\centering\setstretch{1.0}",
        r"\vspace*{0.2cm}",
        r"{\fontsize{16}{21}\selectfont\bfseries \MakeUppercase{\ReportTitle}\par}",
        r"\vspace{0.8cm}",
        r"{\bfseries A CAPSTONE PROJECT REPORT\par}",
        r"\vspace{0.9cm}",
        r"{\itshape Submitted in partial fulfillment of the\\ requirement for the award of the\\ Degree of\par}",
        r"\vspace{0.9cm}",
        r"{\bfseries BACHELOR OF TECHNOLOGY\\ IN\\ COMPUTER SCIENCE \& ENGINEERING\par}",
        r"\vspace{0.9cm}",
        r"{\itshape by\par}",
        r"\vspace{0.5cm}",
        r"{\fontsize{14}{18}\selectfont\bfseries",
        "    " + title_team() + r"\par}",
        r"\vspace{0.9cm}",
        r"{\itshape Under the Guidance of\par}",
        r"\vspace{0.3cm}",
        r"{\bfseries \MakeUppercase{\GuideName}\par}",
        r"\vfill",
        r"\includegraphics[width=5.2cm]{figures/vitap_logo.jpeg}\par",
        r"\vfill",
        r"{\fontsize{14}{18}\selectfont SCHOOL OF COMPUTER SCIENCE AND ENGINEERING\\",
        r"VIT-AP UNIVERSITY, AMARAVATI- 522237\par}",
        r"\vspace{0.9cm}",
        r"{\fontsize{14}{18}\selectfont \SubmissionMonth\par}",
        r"\end{titlepage}",
        r"\hypersetup{pageanchor=true}",
    ]
    files["frontmatter/certificate.tex"] = [
        r"\clearpage",
        r"\begin{center}{\verdana\bfseries CERTIFICATE}\end{center}",
        r"\vspace{0.2cm}",
        r"{\setstretch{1.0}\fontsize{14}{24}\selectfont\hyphenpenalty=10000\exhyphenpenalty=10000\sloppy",
        wrap(r"This is to certify that the Capstone Project work titled ``\textbf{\MakeUppercase{\ReportTitle}}'' that "
             r"is being submitted by \textbf{" + cert_team() + r"} is in partial fulfillment of the requirements for "
             r"the award of Bachelor of Technology, is a record of bonafide work done under my guidance. The contents "
             r"of this Project work, in full or in parts, have neither been taken from any other source nor have been "
             r"submitted to any other Institute or University for award of any degree or diploma and the same is "
             r"certified.\par}"),
        "",
        r"\vspace{1.0cm}",
        r"\begin{flushright}{\setstretch{1.0}\fontsize{14}{21}\selectfont \textit{\GuideName}\\ Guide\hspace*{1.2cm}\par}"
        r"\end{flushright}",
        r"\vspace{0.4cm}",
        r"\begin{center}{\verdana\bfseries The thesis is satisfactory / unsatisfactory}\end{center}",
        r"\vspace{1.6cm}",
        r"\noindent\hspace*{0.6cm}\textbf{Examiner 1}\hfill\textbf{Examiner 2}\hspace*{0.6cm}\par",
        r"\vspace{0.6cm}",
        r"\begin{center}{\verdana\bfseries Approved by}\end{center}",
        r"\vspace{1.4cm}",
        r"\begin{center}\setstretch{1.2}\verdana HoD, \HoDDepartment\\ School of Computer Science and Engineering\\",
        r"VIT-AP University, Amaravati, Andhra Pradesh\end{center}",
    ]
    members = "\n".join(f"\\hspace*{{0.6cm}}{n} -- {r}\\\\" for n, r in TEAM)
    files["frontmatter/acknowledgement.tex"] = [
        r"\frontchapter{Acknowledgement}{fm:ack}",
        r"\begingroup\setlength{\parindent}{0pt}\setlength{\parskip}{12pt}",
        wrap(r"We would like to express our sincere gratitude to VIT-AP University, Amaravati, Andhra Pradesh, for "
             r"providing us with the opportunity, infrastructure, and academic environment to undertake and "
             r"successfully complete our Capstone Project."),
        "",
        wrap(r"We are deeply grateful to Dr.\ G. Viswanathan, Chancellor, VIT-AP University, and Dr.\ P. "
             r"Arulmozhivarman, Vice-Chancellor, VIT-AP University, for their visionary leadership, encouragement, "
             r"and commitment to providing quality education and fostering innovation and research."),
        "",
        wrap(r"We express our sincere thanks to Dr.\ S. Sudhakar Ilango, Dean, SCOPE, Dr.\ Saroj Kumar Panigrahy, "
             r"Associate Dean, SCOPE, and \HoDName, HoD, \HoDDepartment{} for the continuous encouragement, academic "
             r"support, and facilities provided throughout the project."),
        "",
        wrap(r"We are profoundly grateful to \GuideName, our Project Supervisor/Guide, for the invaluable guidance, "
             r"constant support, constructive feedback, and encouragement extended to us at every stage of this "
             r"project. Their expertise and suggestions have been instrumental in the successful completion of our "
             r"work."),
        "",
        wrap(r"We would also like to extend our sincere appreciation to all the faculty members and staff of the "
             r"School of Computer Science and Engineering for their cooperation, valuable suggestions, and support "
             r"during the course of this project."),
        "",
        wrap(r"Finally, we express our heartfelt gratitude to our parents, family members, and friends for their "
             r"constant encouragement, patience, and support throughout our academic journey."),
        "",
        r"Project Team Members:\\",
        members,
        r"\par\endgroup",
    ]
    abstract = [r"\frontchapter[\normalsize]{Abstract}{fm:abs}", r"\vspace{0.6cm}", ""]
    for para in ABSTRACT:
        body, kw = (para.split("**Keywords:**", 1) + [""])[:2]
        if body.strip():
            abstract += [wrap(t(body.strip())), ""]
        if kw:
            abstract += [r"\vspace{0.3cm}", r"\noindent\textbf{Keywords:} " + t(kw.strip()), ""]
    files["frontmatter/abstract.tex"] = abstract

    rows, sno = [], 0
    for lab, title in (("fm:ack", "Acknowledgement"), ("fm:abs", "Abstract"), ("fm:lists", "List of Figures and Table")):
        sno += 1
        rows.append(f"{sno}. & & {title} & \\pageref{{{lab}}} \\\\")
    # As in the sample: chapters and sections, plus the subsections of System Details (Software, Hardware).
    parent = ""
    for level, tid, title in toc:
        if level == 1:
            parent = title
        if level >= 2 and not (level == 2 and parent == "System Details"):
            continue
        if level == 0:
            sno += 1
            rows.append(f"\\rule{{0pt}}{{16pt}}{sno}. & \\ref{{{tid}}} & {title} & \\pageref{{{tid}}} \\\\")
        else:
            pad = "" if level == 1 else "\\hspace*{0.6em}"
            rows.append(f" & {pad}\\ref{{{tid}}} & {pad}{title} & \\pageref{{{tid}}} \\\\")
    sno += 1
    rows.append(f"\\rule{{0pt}}{{16pt}}{sno}. & 7 & References & \\pageref{{fm:refs}} \\\\")
    lot = [f"\\ref{{tab:{lab}}} & {s} & \\pageref{{tab:{lab}}} \\\\" for lab, s in th.tabs]
    lof = [f"\\ref{{fig:{lab}}} & {s} & \\pageref{{fig:{lab}}} \\\\" for lab, s in th.figs]

    def table3(head, lines):
        return ([r"{\setstretch{1.25}",
                 r"\begin{longtable}{@{}>{\centering\arraybackslash}p{2.0cm}>{\RaggedRight\arraybackslash}p{10.0cm}"
                 r">{\centering\arraybackslash}p{2.1cm}@{}}",
                 head + r" \\[4pt] \endfirsthead", head + r" \\[4pt] \endhead"] + lines + [r"\end{longtable}}"])

    files["frontmatter/contents.tex"] = (
        [r"\frontchapter{Table of Contents}{fm:toc}", r"{\setstretch{1.2}",
         r"\begin{longtable}{@{}>{\RaggedRight\arraybackslash}p{1.2cm}>{\RaggedRight\arraybackslash}p{1.8cm}"
         r">{\RaggedRight\arraybackslash}p{8.4cm}>{\centering\arraybackslash}p{2.7cm}@{}}",
         r"\textbf{S.No.} & \textbf{Chapter} & \textbf{Title} & \textbf{Page Number} \\[4pt] \endfirsthead",
         r"\textbf{S.No.} & \textbf{Chapter} & \textbf{Title} & \textbf{Page Number} \\[4pt] \endhead"]
        + rows + [r"\end{longtable}}", r"\clearpage",
                  r"\begin{center}\phantomsection\label{fm:lists}{\fontsize{14}{18}\selectfont\bfseries List of Tables}"
                  r"\end{center}"]
        + table3(r"\textbf{Table No.} & \textbf{\hspace*{4cm}Title} & \textbf{Page No.}", lot)
        + [r"\vspace{0.6cm}", r"\begin{center}{\fontsize{14}{18}\selectfont\bfseries List of Figures}\end{center}"]
        + table3(r"\textbf{Figure No.} & \textbf{\hspace*{4cm}Title} & \textbf{Page No.}", lof))
    return files


def biodata() -> list[str]:
    out = [r"\frontchapter{Biodata}{fm:bio}", r"\vspace{0.4cm}"]
    for name, _reg in TEAM:
        out += [r"\noindent\begin{minipage}[t]{3.4cm}\vspace{0pt}\fbox{\parbox[t][3.6cm]{3.0cm}{\small Photo}}"
                r"\end{minipage}\hspace{1.2cm}%",
                r"\begin{minipage}[t]{10cm}\vspace{2pt}\setstretch{1.3}\begin{tabular}{@{}ll@{}}",
                f"Name & : {name} \\\\",
                r"Mobile Number & : [Mobile number] \\",
                r"E-mail & : [E-mail address] \\",
                r"Permanent Address & : [Permanent address] \\",
                r"\end{tabular}\end{minipage}", "", r"\vspace{1.0cm}", ""]
    return out


def config_lines() -> list[str]:
    return [
        "% Team, guide and department details: edit this file only; every page uses these macros.",
        "% A re-export never overwrites it.",
        f"\\newcommand{{\\ReportTitle}}{{{TITLE}}}",
        r"\newcommand{\GuideName}{[Name of the Guide]}                 % e.g. Dr. A. B. Name",
        r"\newcommand{\HoDName}{[Name of the HoD]}",
        r"\newcommand{\HoDDepartment}{Department of [AIML / Data Science and Engineering / Networking and Security /"
        r" Software and System Engineering, as per your specialization]}",
        r"\newcommand{\SubmissionMonth}{NOVEMBER 2026}",
        r"\AtBeginDocument{\hypersetup{pdfauthor={" + ", ".join(n for n, _ in TEAM) + "}}}",
    ]


def main_lines() -> list[str]:
    return ([r"\documentclass[12pt,letterpaper,oneside]{report}", r"\input{preamble}", r"\input{config}", "",
             r"\begin{document}", r"\bstctlcite{IEEEexample:BSTcontrol}", r"\pagestyle{plain}", "",
             r"% ---------------------------------------------------------------- front pages",
             r"\input{frontmatter/title}", r"\bodylayout", r"\input{frontmatter/certificate}", r"\input{frontmatter/acknowledgement}",
             r"\input{frontmatter/abstract}", r"\input{frontmatter/contents}", "",
             r"% ---------------------------------------------------------------- chapters", r"\clearpage"]
            + [f"\\input{{chapters/{c}}}" for c in CHAPTER_FILES]
            + ["", r"% ---------------------------------------------------------------- references and biodata",
               r"\bibliographystyle{IEEEtran}", r"\bibliography{IEEEcontrol,references}",
               r"\input{backmatter/biodata}", "", r"\end{document}"])


def main() -> None:
    th = Thesis()
    files, toc = th.render()
    for rel, lines in files:
        write(rel, lines, BANNER)
    for rel, lines in front(th, toc).items():
        write(rel, lines, BANNER)
    write("backmatter/biodata.tex", biodata(), "Biodata of the team: fill in the bracketed fields and the photos.",
          keep_existing=True)
    write("config.tex", config_lines(), "Report configuration.", keep_existing=True)
    write("main.tex", main_lines(), "Elder Mind capstone report (VIT-AP thesis format): main file (XeLaTeX).")
    uncited = sorted(set(REFS) - th.cited)
    print(f"wrote {len(files)} chapters, {len(th.figs)} figures, {len(th.tabs)} tables to {OUT}; "
          f"{len(th.cited)} references cited; uncited: {uncited}")


if __name__ == "__main__":
    main()
