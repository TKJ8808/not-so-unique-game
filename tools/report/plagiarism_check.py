# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-f1025dbbcfc005310854
"""Quick text-overlap (plagiarism) check of the project report.

Compares the report's prose (references list and code listings removed) with:
  A. abstracts of every cited arXiv paper (arXiv API);
  B. Wikipedia articles on the topics the report explains (the most common source of copied definitions);
  C. the documentation and terms pages the report cites;
  D. the project's own earlier documents (docs/**/*.md), which the report was written from.
Run: .tools\reportenv\Scripts\python.exe tools\report\plagiarism_check.py
Overlap = share of the report's 8-word sequences (shingles) that also occur in the source, after lower-casing
and removing punctuation. Every shared run of 12 or more words is listed. Output: results.json + console.
"""
import glob
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

import fitz

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, ".tools", "plagiarism")          # downloaded sources (cache) and results.json
UA = {"User-Agent": "ElderMindReportCheck/1.0 (academic plagiarism self-check)"}
N, RUN = 8, 12

ARXIV = ["1909.09146", "2210.03629", "2303.11366", "2305.16291", "2204.01691", "2209.07753", "2511.08892",
         "2510.23691", "2510.04371", "2412.15115", "2402.03300", "1011.0686", "1910.07207"]
WIKI = ["Multi-armed bandit", "Dynamic game difficulty balancing", "Flow (psychology)",
        "Behavior tree (artificial intelligence, robotics and control)", "Goal Oriented Action Planning",
        "Left 4 Dead", "Lag (video games)", "Client-side prediction", "A* search algorithm",
        "Bootstrapping (statistics)", "Holm\u2013Bonferroni method", "Large language model", "Godot (game engine)",
        "FastAPI", "WebSocket", "Llama.cpp", "Inverse probability weighting", "Soft actor-critic",
        "Reinforcement learning", "K-nearest neighbors algorithm", "SQLite", "Exponential smoothing",
        "Softmax function", "Halo 2", "F.E.A.R.", "Imitation learning", "Speculative execution",
        "HMAC", "Rand index", "Silhouette (clustering)"]
PAGES = ["https://docs.godotengine.org/en/latest/tutorials/navigation/navigation_using_navigationmeshes.html",
         "https://ai.google.dev/gemini-api/docs/caching", "https://ai.google.dev/gemini-api/terms",
         "https://developers.google.com/terms", "https://polyhaven.com/license", "https://fastapi.tiangolo.com",
         "https://docs.colyseus.io/room", "https://github.com/ggml-org/llama.cpp/blob/master/grammars/README.md"]


def words(t):
    t = t.lower().replace("\u2019", "'").replace("\ufb01", "fi").replace("\ufb02", "fl")
    t = re.sub(r"-\s*\n\s*", "", t)                      # words hyphenated at line ends in the PDF
    return re.findall(r"[a-z0-9]+(?:'[a-z]+)?", t)


def shingles(w):
    return {" ".join(w[i:i + N]) for i in range(len(w) - N + 1)}


def runs(rep, src_set):
    """Maximal runs of report words where every 8-gram is in the source."""
    out, i = [], 0
    while i <= len(rep) - N:
        if " ".join(rep[i:i + N]) in src_set:
            j = i
            while j <= len(rep) - N and " ".join(rep[j:j + N]) in src_set:
                j += 1
            length = j - i + N - 1
            if length >= RUN:
                out.append(" ".join(rep[i:i + length]))
            i = j
        else:
            i += 1
    return out


def get(url, tries=5):
    import hashlib
    cache = os.path.join(OUT, "cache", hashlib.sha1(url.encode()).hexdigest() + ".txt")
    if os.path.exists(cache):
        with open(cache, encoding="utf-8") as fh:
            return fh.read()
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                text = r.read().decode("utf-8", "replace")
            os.makedirs(os.path.dirname(cache), exist_ok=True)
            with open(cache, "w", encoding="utf-8") as fh:
                fh.write(text)
            time.sleep(1.5)
            return text
        except Exception as e:  # noqa: BLE001
            err = e
            time.sleep(10 * (k + 1) if "429" in str(e) else 2 + 3 * k)
    raise err


def strip_html(h):
    h = re.sub(r"(?is)<(script|style|nav|header|footer)[^>]*>.*?</\1>", " ", h)
    return html.unescape(re.sub(r"(?s)<[^>]+>", " ", h))


def report_text():
    doc = fitz.open(os.path.join(ROOT, "docs", "project_report", "report.pdf"))
    pages = [p.get_text() for p in doc]
    # VIT-AP layout: Chapters 1-6 (the appendix is Chapter 6), then References and Biodata.
    start = next(i for i, t in enumerate(pages) if re.search(r"CHAPTER 1\s*\n\s*INTRODUCTION", t, re.I))
    refs = next(i for i, t in enumerate(pages) if re.search(r"(?m)^\s*REFERENCES\s*$", t) and i > start)
    front = pages[:start]
    body = "\n".join(pages[start:refs])
    body = re.split(r"\n6\.8\s+Source Code\s*\n", body)[0]          # the source-code listings are not prose
    body = body.split("\nREFERENCES\n")[0]                          # references may start mid-page
    return "\n".join(front), body


def paper_text():
    """The research paper without its reference list."""
    doc = fitz.open(os.path.join(ROOT, "docs", "research_paper", "paper.pdf"))
    text = "\n".join(p.get_text() for p in doc)
    parts = re.split(r"\n\s*R\s?E\s?F\s?E\s?R\s?E\s?N\s?C\s?E\s?S\s*\n", text, flags=re.I)
    if len(parts) < 2:
        raise SystemExit("could not find the reference list in the paper")
    return parts[0]


def main():
    global N
    paper = "--paper" in sys.argv
    if paper:
        rep = words(paper_text())
    else:
        front, body = report_text()
        rep = words(front + "\n" + body)
    rep_set = shingles(rep)
    print(f"{'paper' if paper else 'report'}: {len(rep):,} words, {len(rep_set):,} distinct {N}-grams")
    sources = {}
    if paper:                                       # the paper must not copy the team's own report either
        front, body = report_text()
        sources["E docs/project_report/report.pdf (the team's report)"] = front + "\n" + body
    for a in ARXIV:
        x = get(f"http://export.arxiv.org/api/query?id_list={a}")
        m = re.search(r"<entry>.*?<title>(.*?)</title>.*?<summary>(.*?)</summary>", x, re.S)
        sources[f"A arXiv:{a} " + " ".join(m.group(1).split()[:6])] = html.unescape(m.group(1) + " " + m.group(2))
    for t in WIKI:
        q = urllib.parse.urlencode({"action": "query", "prop": "extracts", "explaintext": 1, "redirects": 1,
                                    "titles": t, "format": "json"})
        js = json.loads(get("https://en.wikipedia.org/w/api.php?" + q))
        page = next(iter(js["query"]["pages"].values()))
        if "extract" in page:
            sources[f"B Wikipedia: {page['title']}"] = page["extract"]
        else:
            print("  (no Wikipedia page:", t, ")")
    for u in PAGES:
        try:
            sources[f"C {u}"] = strip_html(get(u))
        except Exception as e:  # noqa: BLE001
            print("  (could not fetch", u, e, ")")
    for p in sorted(glob.glob(os.path.join(ROOT, "docs", "**", "*.md"), recursive=True)):
        if "project_report" in p:
            continue
        with open(p, encoding="utf-8", errors="replace") as fh:
            sources["D " + os.path.relpath(p, ROOT).replace(os.sep, "/")] = fh.read()

    results = []
    union_ext, union_own = set(), set()
    for name, text in sources.items():
        s = shingles(words(text))
        common = rep_set & s
        (union_own if name[0] in "DE" else union_ext).update(common)
        results.append({"source": name, "source_words": len(words(text)), "shared_8grams": len(common),
                        "share_of_report": round(100 * len(common) / len(rep_set), 3),
                        "runs_12plus": runs(rep, s) if common else []})
    results.sort(key=lambda r: -r["shared_8grams"])
    summary = {"checked": "paper" if paper else "report", "words": len(rep), "distinct_8grams": len(rep_set),
               "sources": len(sources), "external_sources": sum(1 for k in sources if k[0] not in "DE"),
               "share_external_pct": round(100 * len(union_ext) / len(rep_set), 3),
               "share_own_work_pct": round(100 * len(union_own) / len(rep_set), 3)}
    # second, stricter pass: 6-word sequences shared with any external source
    n8, N = N, 6
    rep6 = shingles(rep)
    ext6 = set()
    for name, text in sources.items():
        if name[0] not in "DE":
            ext6 |= rep6 & shingles(words(text))
    N = n8
    summary["external_6grams"] = sorted(ext6)
    summary["share_external_6gram_pct"] = round(100 * len(ext6) / len(rep6), 3)
    with open(os.path.join(OUT, "results_paper.json" if paper else "results.json"), "w", encoding="utf-8") as fh:
        json.dump({"summary": summary, "results": results}, fh, indent=1, ensure_ascii=False)
    print(json.dumps(summary, indent=1))
    for r in results[:25]:
        print(f"{r['share_of_report']:7.3f}%  {r['shared_8grams']:5d}  runs>=12: {len(r['runs_12plus']):3d}  {r['source']}")


if __name__ == "__main__":
    sys.exit(main())
