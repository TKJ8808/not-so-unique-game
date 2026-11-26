# Plagiarism self-check of the project report

Checked file: `docs/project_report/report.pdf` (VIT-AP thesis format, 73 pages, 16,609 words; re-checked on
29 October 2026 after the format change, with the same results). The source-code listings of Section 6.8
are not prose and were excluded. The check covered the
front matter, all chapters and the appendices. The reference list was excluded.

Tool: `tools/report/plagiarism_check.py`. The downloaded sources are cached in
`.tools/plagiarism/`.

> **This is a self-check, not a Turnitin report.** It compares the report with 49 external sources and the
> project's own 34 documents, and it ran web searches for 8 sentences. Turnitin and similar services
> compare against far larger databases: journals, other students' submissions and the whole web. Run the
> university's own checker before submitting.

## Result

| Comparison | Shared text |
|---|---|
| 49 external sources, 8-word sequences | **0%** of the report |
| 49 external sources, 6-word sequences | 3 sequences (0.02%), all non-prose: a URL fragment (`http 127.0.0.1 8000`) and the title "the Google APIs Terms of Service" |
| 8 sentences searched on the web, quoted exactly | **no copies found**; each sentence returned only the cited original source |
| The project's own documents (`docs/**/*.md`), 8-word sequences | 0.9% of the report |

**There is no copied text from outside sources.** The literature review restates each cited work in its
own words and cites it. The only overlap is with the project's own earlier documents, and it consists of:
- table rows of numbers, such as the off-policy table and the r3 arm results;
- one run command (`python -m uvicorn server.app:app --host 127.0.0.1 --port 8000`);
- two short factual phrases. These are "the counter table matched the measured best plan for 0 of 6
  archetypes" and "a persistent policy facing 10 simulated players for 3 levels each (30 matches)".

Reusing the team's own measured results is expected and is not plagiarism. The report already names the
source document for each such table.

## What was compared

**A. Abstracts of every cited arXiv paper (13).** Russac 2019, ReAct, Reflexion, Voyager, SayCan, Code as
Policies, Lumine, Game-TARS, Speculative Actions, Qwen2.5, DeepSeekMath (GRPO), DAgger and discrete SAC.

**B. Wikipedia articles (28) on the topics the report explains.** Student reports most often copy
definitions from these:
- bandits and learning: multi-armed bandit, inverse probability weighting, reinforcement learning,
  k-nearest neighbours, imitation learning;
- games: dynamic difficulty adjustment, flow, behaviour trees, Left 4 Dead, Halo 2, F.E.A.R., lag and
  client-side prediction;
- algorithms and statistics: A*, bootstrapping, the Holm–Bonferroni method, the Rand index, silhouette,
  exponential smoothing, softmax, speculative execution, HMAC;
- software: LLMs, Godot, FastAPI, WebSocket, llama.cpp, SQLite.

There are no Wikipedia pages for GOAP and SAC under the titles tried, so those two were not compared.

**C. Cited documentation and terms pages (8).** Godot navigation meshes, Gemini context caching, Gemini API
terms, Google APIs terms, Poly Haven licence, FastAPI, Colyseus rooms and the llama.cpp GBNF README.

**D. The project's own documents (34).** Everything under `docs/`, except the report folder itself.

**Web searches.** Exact quoted searches for 8 sentences from Chapter 2, the part of a report most likely to
match published text. The sentences were about UCB1, LinUCB, Halo 2, Left 4 Dead, Reflexion, lag
compensation, speculative actions and flow. None returned a copy.

**Method.** Text was lower-cased and punctuation removed. Every 8-word sequence (and, in a second pass,
every 6-word sequence) of the report was looked up in each source. The tool lists every run of 12 or more
shared words. As a control, a sentence copied from the Wikipedia bandit article was planted in the report,
and the tool detected it.

## Limits of this check

- **Full texts of paywalled papers** were not compared, only their arXiv abstracts. This covers the cited
  ACM, IEEE, Springer and NeurIPS papers, such as Li 2010, Auer 2002 and Hunicke 2005. The report
  paraphrases them in one or two sentences each, so a large match is unlikely, but this check cannot rule
  it out.
- **Close paraphrase** is the remaining risk. The closest one is the description of speculative actions in
  Section 2.5, which follows the paper's abstract closely in meaning but not in wording. It is cited. You
  may reword it further if your checker flags it.
- **Other students' work and the rest of the web** are not covered. Only the university's checker can
  check those.

## Two issues that are not plagiarism but may come up

1. **AI-assisted writing.** The report text was drafted with an AI coding assistant (Kiro) from the
   project's code and results, and the team reviewed it. Many checkers, including Turnitin, also show an
   "AI writing" score, and that score is likely to be high here. The declaration says the report is the
   team's own work.
   - Check the university's policy on AI tools.
   - If the policy requires it, add a sentence to the declaration saying which tools were used and for what.
   - Section 6.6 already names Kiro as the source of one experiment arm.
2. **Authorship signatures.** Every source file, including the LaTeX sources, carries the header
   "Original work of Tarun Kumar Jain". The PDF metadata does too. The report now lists four team
   members, so the headers and the team declaration say different things. The team should agree on
   this before submission. Options:
   - keep the headers as they are;
   - change the notice to name the team. This needs `brain/provenance.py` and a re-stamp with the
     signing key.

## Research paper (`docs/research_paper/paper.pdf`)

Checked with `tools/report/plagiarism_check.py --paper`. The check covered 4,225 words,
references excluded. The paper was compared with the same 49 external sources as the report, the project's
own documents, and the team's report (`report.pdf`), so that the paper does not copy the report either.

| Comparison | Shared text |
|---|---|
| 49 external sources, 8-word sequences | **0%** |
| 49 external sources, 6-word sequences | 1 sequence (0.02%): "a 1.5-billion-parameter model" |
| The team's report, 8-word sequences | 1.3%: the keyword list (the same index terms in both documents) |
| The project's documents, 8-word sequences | 0.1%, no run of 12 or more words |
| 3 sentences searched on the web, quoted exactly | no copies found |

The paper was written separately from the report, not condensed from it.
- **First check:** five passages repeated the report's wording at 12 words or more, such as the
  covering-array sentence and the shadow-check sentence. They were reworded, and the check was run again.
- **Second check:** the only match of 12 or more words left is the keyword list.
- **First check, external sources:** it also matched the titles of three cited works, because the
  reference list had not been fully excluded. The tool now cuts the text at the "References" heading, and
  the second check shows 0% external overlap.

The same limits apply as for the report:
- only the abstracts of paywalled papers were compared;
- the AI-writing detection of a submission system is a separate check;
- the paper's "Use of AI Tools" statement discloses AI assistance.
