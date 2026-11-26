# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-6f879e49efb8131958dc
"""Preliminary pages of the project report (written straight into the document)."""
from __future__ import annotations

from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.shared import Pt

from docx_engine import _runs, field

TITLE = "Elder Mind: An Adaptive Game AI with a Contextual-Bandit Commander and Low-Latency LLM Fighters"
STUDENT = "Tarun Kumar Jain"
TEAM = [("Nirmit Srivastava", "23BCE7062"), ("Tarun Kumar Jain", "23BCE7154"), ("Paramjeet Singh", "23BCE7647"),
        ("Aditya Pulyala", "23BCE7004")]
TEAM_TEXT = ", ".join(f"{n} ({r})" for n, r in TEAM[:-1]) + f" and {TEAM[-1][0]} ({TEAM[-1][1]})"
PH = {"reg": "23BCE7154", "sup": "[GUIDE NAME, DESIGNATION]", "dept": "[SCHOOL / DEPARTMENT NAME]",
      "uni": "[UNIVERSITY NAME]", "year": "[ACADEMIC YEAR, e.g. 2026-2027]", "date": "[DATE OF SUBMISSION]",
      "place": "[PLACE]", "hod": "[HEAD OF THE DEPARTMENT NAME]", "team": "[OTHER TEAM MEMBERS AND REGISTRATION NUMBERS, IF ANY]"}

ABSTRACT = [
    "Scripted opponents in action games are predictable and cannot adapt to the person playing. This project "
    "builds and evaluates **Elder Mind**, a 3D arena shooter with two kinds of artificial intelligence (AI). In the "
    "**Commander** mode, a contextual bandit (disjoint LinUCB over eight counter plans, with a 29-value context "
    "built from 22 behaviour features) picks a plan for a bot squad every 20 s, rewarded when the player's share "
    "of the HP race stays between 0.40 and 0.50. A local large language model (LLM), Qwen2.5-1.5B, then writes "
    "each bot's order within the plan under a per-request JSON grammar. In the **fighter** modes an LLM plays a "
    "fighter with the human's body, by choosing tactics or by streaming every key press.",
    "The system comprises a Godot 4.7 client, a FastAPI AI service and a Colyseus relay for LAN play. In 8,112 "
    "simulated careers (226,080 matches) against scripted player types, the learned policy kept fights closer "
    "than the designer's counter table by +0.088 match flow [95% CI 0.074, 0.102] (Holm-adjusted p < 0.001). It "
    "did not beat a random policy in every environment and stayed below an oracle. The roster grammar made 60 of "
    "60 commander answers valid (median 2.96 s). In key mode the local model sends its first key after about "
    "0.10 s; one engine per fighter cut the 95th-percentile first-key time with four fighters from 2.53 s to "
    "0.14 s. Five ways of covering a slow model's delay were compared in real-time duels. Under a limit of 14 "
    "requests per minute, a hybrid of glide, shadow-checked cached first actions and event-driven requests cut "
    "idle time from 52% to 29%, but did not improve the fighters' hit rate.",
    "All learning results come from simulated players; no human data was collected, as approval from the "
    "university's ethics committee is pending. "
    "**Keywords:** game AI, contextual bandits, LinUCB, dynamic difficulty adjustment, large language models, "
    "constrained decoding, latency, Godot.",
]

ABBREV = [("AI", "Artificial Intelligence"), ("API", "Application Programming Interface"),
          ("APM", "Actions Per Minute"), ("ARI", "Adjusted Rand Index"), ("AST", "Abstract Syntax Tree"),
          ("BFS", "Breadth-First Search"), ("CI", "Confidence Interval"), ("CORS", "Cross-Origin Resource Sharing"),
          ("CPU", "Central Processing Unit"), ("CUDA", "Compute Unified Device Architecture (NVIDIA)"),
          ("DDA", "Dynamic Difficulty Adjustment"), ("DFD", "Data Flow Diagram"),
          ("EMA", "Exponential Moving Average"), ("ER", "Entity-Relationship"), ("FFA", "Free-for-All"),
          ("FOV", "Field of View"), ("FR", "Functional Requirement"), ("FSM", "Finite-State Machine"),
          ("GBNF", "GGML Backus-Naur Form (llama.cpp grammar format)"), ("GGUF", "GGML Universal File (model format)"),
          ("GPU", "Graphics Processing Unit"), ("HMAC", "Hash-based Message Authentication Code"),
          ("HP", "Health Points"), ("HTTP(S)", "Hypertext Transfer Protocol (Secure)"), ("HUD", "Heads-Up Display"),
          ("IP", "Internet Protocol"), ("IPS", "Inverse Propensity Scoring"), ("JSON", "JavaScript Object Notation"),
          ("kNN", "k-Nearest Neighbours"), ("KV", "Key-Value (attention cache)"), ("LAN", "Local Area Network"),
          ("LinUCB", "Linear Upper Confidence Bound (contextual bandit)"), ("LLM", "Large Language Model"),
          ("LOS", "Line of Sight"), ("MSAA", "Multisample Anti-Aliasing"), ("NFR", "Non-Functional Requirement"),
          ("OS", "Operating System"), ("PC", "Personal Computer"), ("RAM", "Random-Access Memory"),
          ("RL", "Reinforcement Learning"), ("RRF", "Reciprocal Rank Fusion"),
          ("SNIPS", "Self-Normalised Inverse Propensity Scoring"), ("TTL", "Time To Live"),
          ("UC", "Use Case"), ("UCB", "Upper Confidence Bound"), ("UDP", "User Datagram Protocol"),
          ("UI", "User Interface"), ("VLM", "Vision-Language Model"), ("VRAM", "Video Random-Access Memory"),
          ("WAL", "Write-Ahead Logging"), ("WS", "WebSocket")]


def _center(doc, text, size=12, bold=False, space=6):
    p = doc.add_paragraph(style="Front Center")
    r = p.add_run(text)
    r.font.size = Pt(size)
    r.bold = bold
    p.paragraph_format.space_after = Pt(space)
    return p


def _heading(doc, text):
    p = doc.add_paragraph(text, style="Title")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    return p


def _para(doc, text):
    p = doc.add_paragraph()
    _runs(p, text)
    return p


def _break(doc):
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def prelims(rep, doc):
    # ------------------------------------------------------------ title page
    _center(doc, "A PROJECT REPORT ON", 12, True, 18)
    _center(doc, TITLE.upper(), 18, True, 24)
    _center(doc, "Submitted in partial fulfilment of the requirements for the award of the degree of", 12)
    _center(doc, "BACHELOR OF TECHNOLOGY", 14, True)
    _center(doc, "in", 12)
    _center(doc, "COMPUTER SCIENCE AND ENGINEERING", 14, True, 24)
    _center(doc, "Submitted by", 12)
    for i, (name, reg) in enumerate(TEAM):
        _center(doc, f"{name}  ({reg})", 13, True, 24 if i == len(TEAM) - 1 else 2)
    _center(doc, "Under the guidance of", 12)
    _center(doc, PH["sup"], 13, True, 30)
    _center(doc, "[UNIVERSITY LOGO]", 11, False, 30)
    _center(doc, PH["dept"].upper(), 12, True)
    _center(doc, PH["uni"].upper(), 13, True)
    _center(doc, PH["year"], 12)
    _break(doc)
    # ------------------------------------------------------------ certificate
    _heading(doc, "BONAFIDE CERTIFICATE")
    _para(doc, f"This is to certify that the project report entitled **\"{TITLE}\"** is a bona fide record of the work "
               f"carried out by **{TEAM_TEXT}** in partial fulfilment of the requirements for the award "
               f"of the degree of Bachelor of Technology in Computer Science and Engineering of {PH['uni']}, during "
               f"the academic year {PH['year']}, under my supervision and guidance.")
    _para(doc, "[This page is to be completed and signed by the supervisor and the head of department. The text above "
               "is a placeholder; replace it with the certificate format prescribed by the university, if it differs.]")
    doc.add_paragraph()
    t = doc.add_table(rows=3, cols=2)
    for i, (a, b) in enumerate((("Signature of the Project Guide", "Signature of the Head of the Department"),
                                (PH["sup"], PH["hod"]), (PH["dept"], PH["dept"]))):
        t.rows[i].cells[0].text, t.rows[i].cells[1].text = a, b
    doc.add_paragraph()
    _para(doc, f"Place: {PH['place']}        Date: {PH['date']}        Internal examiner: ______________   External examiner: ______________")
    _break(doc)
    # ------------------------------------------------------------ declaration
    _heading(doc, "DECLARATION")
    _para(doc, f"We, **{TEAM_TEXT}**, hereby declare that the project report entitled **\"{TITLE}\"**, submitted "
               f"to {PH['uni']} in partial fulfilment of the requirements for the award of the degree of Bachelor of "
               f"Technology in Computer Science and Engineering, is a record of original work carried out by us. "
               "The design, the source code, the experiments and this report are our own work, except where other "
               "sources are acknowledged and cited. This work has not been submitted, in part or in full, for the "
               "award of any other degree or diploma.")
    _para(doc, "Every source file of the project carries an authorship header with a keyed signature (Section 5.10 "
               "and Appendix G).")
    doc.add_paragraph()
    _para(doc, f"Place: {PH['place']}")
    _para(doc, f"Date: {PH['date']}")
    for name, reg in TEAM:
        _para(doc, f"Signature: ____________________        ({name}, {reg})")
    _break(doc)
    # ------------------------------------------------------------ acknowledgement
    _heading(doc, "ACKNOWLEDGEMENT")
    _para(doc, f"We thank our project guide, {PH['sup']}, for guidance throughout this project, and {PH['hod']}, Head "
               f"of the {PH['dept']}, for the facilities provided. We also thank the faculty and staff of the "
               "department.")
    _para(doc, "The project uses open-source software and freely licensed assets, and we acknowledge their authors: "
               "the Godot Engine, FastAPI, llama.cpp and llama-cpp-python, Colyseus, NumPy, the Qwen2.5 model family, "
               "Poly Haven (CC0 textures and models), Kenney (CC0 audio), and the authors of the DejaVu, Cinzel, "
               "Orbitron, Chakra Petch and Share Tech Mono fonts. Character models and animations come from Adobe "
               "Mixamo and are not redistributed with the project.")
    _para(doc, "[The team may add personal acknowledgements here.]")
    _para(doc, ", ".join(n for n, _ in TEAM))
    _break(doc)
    # ------------------------------------------------------------ abstract
    _heading(doc, "ABSTRACT")
    for a in ABSTRACT:
        _para(doc, rep.resolve(a))
    _break(doc)
    # ------------------------------------------------------------ contents and lists
    _heading(doc, "TABLE OF CONTENTS")
    field(doc.add_paragraph(), 'TOC \\o "1-3" \\h \\z \\u', "[Right-click and choose Update Field to build the table "
                                                            "of contents.]")
    _break(doc)
    _heading(doc, "LIST OF FIGURES")
    field(doc.add_paragraph(), 'TOC \\h \\z \\t "Figure Caption,1"', "[Update field to build the list of figures.]")
    _break(doc)
    _heading(doc, "LIST OF TABLES")
    field(doc.add_paragraph(), 'TOC \\h \\z \\t "Table Caption,1"', "[Update field to build the list of tables.]")
    _break(doc)
    _heading(doc, "LIST OF ABBREVIATIONS")
    t = doc.add_table(rows=1, cols=2)
    t.style = "Table Grid"
    t.rows[0].cells[0].text, t.rows[0].cells[1].text = "Abbreviation", "Meaning"
    for a, b in ABBREV:
        c = t.add_row().cells
        c[0].text, c[1].text = a, b
    for row in t.rows:
        for c in row.cells:
            for p in c.paragraphs:
                p.paragraph_format.line_spacing = 1.0
                p.paragraph_format.space_after = Pt(1)
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                for r in p.runs:
                    r.font.size = Pt(11)
