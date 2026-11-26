# Research paper

`paper.pdf` is a 6-page IEEE conference paper (two columns, IEEEtran class, about 4,200 words without
references). It is written for submission to a conference or journal, separately from the B.Tech report.

> **Counter-Plan Bandits and Key-Streaming Language Models for Adaptive Opponents in a Real-Time 3D Shooter**
> Nirmit Srivastava, Tarun Kumar Jain, Paramjeet Singh, Aditya Pulyala

## Build

```powershell
powershell -ExecutionPolicy Bypass -File docs\research_paper\build.ps1
```

The build uses the same Tectonic (XeLaTeX) engine as the report. It copies `references.bib` from the report,
so both documents cite the same checked entries. Figures come from `tools/report/paper_figures.py`, which
redraws them from the stored results:
- `fig_overview`: the two AI roles;
- `fig_engines`: the shared-engine and per-fighter latency;
- `fig_gap_strategies`: the run-B control shares.

## Before submitting

1. **Fill in** the affiliation, city and e-mail of each author, and the guide's name in the Acknowledgment.
2. **Author order.** The paper uses the order of the team list. Change it in `paper.tex` if the team
   agrees on another order, for example by contribution.
3. **Venue template.** IEEE conferences accept this class as it is. Other venues (Springer LNCS, ACM, an
   Indian journal) need their own class. The text and tables move over unchanged.
4. **Originality.** See `docs/project_report/plagiarism_check.md`, section "Research paper". The paper was
   checked against 49 external sources, the project's documents and the team's own report:
   - 0% of its 8-word sequences match any external source;
   - 1.3% match the team's report, and that 1.3% is the shared keyword list.
   Run the venue's or university's checker as well, because it covers more sources.
5. **AI use.** The "Use of AI Tools" section says an AI assistant helped write the code and the manuscript.
   Keep it, or adapt it to the venue's policy. Most publishers now require such a statement.
6. **Overlap with the report.** If the university also publishes the report, cite it in the paper or
   mention it to the venue. Duplicate-publication rules concern the two documents together, not text
   matches alone.
