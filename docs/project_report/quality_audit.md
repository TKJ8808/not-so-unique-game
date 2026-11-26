# Quality audit of the project report

Report: `docs/project_report/report.pdf`, 73 pages, in the VIT-AP capstone thesis format
(`CAPSTONE_THESIS_Sample_Format.docx`). It is built from the LaTeX sources in `docs/project_report/latex/`
with XeLaTeX and BibTeX (IEEEtran) by `tools/report/thesis_export.py`. It has 30 figures, 31 tables,
18 equations and 6 captioned code listings, and cites all 41 IEEE references. The LaTeX build leaves 0
undefined references, 0 missing glyphs and 1 overfull line under 1 pt. `report.docx` is a Word copy in the
earlier layout and does not follow the VIT-AP format. The format audit (Audit F) was done on 29 October 2026.

Audits A to E were done on the earlier eight-chapter layout, so the section, table and figure numbers in
them are the old ones. Their fixes are in the content modules and carried over to the new layout.

Method: the content modules in `tools/report/` were checked claim by claim against the code and the
measured results in `docs/report/`. Three independent read-only reviews covered the front matter and
Chapters 1–3, Chapters 4–5, and Chapters 6–8 with the appendices. Then the PDF was checked page by page as
rendered images. Every issue below was fixed and the report was rebuilt, unless it is marked open.

## Audit A: technical accuracy (claims against code and data)

| # | Issue found | Evidence | Fix |
|---|---|---|---|
| A1 | The aim equation used a fixed 1.5°, but the angle depends on skill | `fighter_ai.gd`: `aim_sigma_deg = 1.4 * (1.8 - 1.2 * skill)` | Equation 4.15 now gives θ_s = 1.4°(1.8 − 1.2s) |
| A2 | Reaction 0.34 s and turn 440°/s were given as constants | `reaction = 0.55 - 0.35*skill`, `turn_rate = 200 + 400*skill` | Table 5.2 gives the formulas and the values at s = 0.6 |
| A3 | A "discrepancy" between the LinUCB docstring and code did not exist | the docstring and code both use `b <- gamma b` | Rewritten as a design note; the Appendix F row was removed |
| A4 | Policy snapshots were named `policy_vNNN.npz` | `server/policy_store.py`: `v{version:05d}` | Corrected (`v00001.npz`) |
| A5 | The admin routes were described as including a "snapshot" action | only freeze, unfreeze and rollback exist | Table 5.3 lists the real routes |
| A6 | The scheduler was said to run "four matches at a time" | 4 is `max_active`; workers are 1 (local model), 4 (remote) or 8 (player keys) | Section 5.5 corrected |
| A7 | It claimed two stream parsers, one in `fighter_ai.gd` | parsing runs in the service (`local_fighters.py`); Godot queues parsed keys | Section 5.6 corrected |
| A8 | The Godot LAN was described with inputs and `extra_step` replay, which belong to the Pygame UDP LAN | `lan.gd`, `arena.gd` send position, aim and shots about 30/s | Sections 4.1 and 5.8, UC3, Table 6.4 and Figures 4.1/4.9 corrected |
| A9 | "28 doctrine rules" in the prompt | `matching_doctrine(limit=3)` | "up to three rules, from a playbook of 28" |
| A10 | The Hybrid ω divided by d | the code uses `max(d, 1 m)` | Equation 4.17 corrected |
| A11 | Prompt size of "1,686 tokens" and "106 situation tokens" had no source | not in any document | Replaced by the measured 1,925 prompt tokens (key-mode bench) |
| A12 | VRAM "1.1 GB per 1.5B model" and simulator time "0.1–0.5 s per match" | `docs/deployment.md` (about 2 GB); `simulation_results.md` (3.095 s per match) | Section 3.6.1 corrected |
| A13 | "60 real game states" in the commander benchmark | `llm_bench.md`: states from simulated matches with random plans | Corrected |
| A14 | The aim hint was followed "11–13 of 30" | Qwen2.5-3B: 8/30 | "8–13 of 30" |
| A15 | AI reaction range of 0.45–1.76 s stated for all arms | holds for local models only (Gemini arms reached 4.4 s) | Qualified "with local models" |
| A16 | Counter-effect window counts given as 86 and 34 | `brain.db` query: 29 and 12 windows have a measure | Table 7.4 corrected |
| A17 | The Commander exit test was said to exit with code 1 | re-run: 13 PASS lines, `COMMANDER_EXIT_OK`, exit code 0 | Corrected |
| A18 | 249/249 signed files | `verify` now reports 260/260, after the report tooling was stamped | Updated everywhere |
| A19 | Code-size table out of date | `.tools/loc.py` re-run | Table 5.1 re-measured |
| A20 | 12 and 13 kills were assigned to specific maps | the changelog does not say which map had which | The assignment was removed |
| A21 | "Fighters per hello: 16" | `MAX_ROSTER = 16` caps the `match_start` roster | Appendix A corrected; the simulator rate limit was added |
| A22 | Hardware placeholders | `Win32_Processor`: i9-13900H; 16 GB RAM; disk 350 GB with 114 GB free | Table 3.3 filled in |
| A23 | "Original game built by 2026-08-31" had no stated source | `docs/history/dev_diary.md` and git history | Section 3.6.5 now cites both |

Checked and correct (no change needed), each against its source:

- Every value in the stage table, the Gate 2 table, the off-policy table, archetype accuracy, ARI and
  silhouette, and the main effects (`simulation_results.md`).
- LLM benchmark and load-test numbers; the key-mode bench; tactics-mode duels (12/32, p = 0.22).
- Run r1 (control shares, latencies, slot bench), run r2 (coverage and batch table) and run r3 (all five arms
  and the soft votes).
- Protocol limits, the schema, the plans table, the reward band and the LinUCB defaults.

## Audit B: completeness against the requested structure

| Required part | Status |
|---|---|
| Title page, certificate, acknowledgement, abstract, table of contents, list of tables, list of figures (VIT-AP order) | Present. Guide, HoD and department are placeholders (`missing_information.md`) |
| Chapters 1–6 (VIT-AP outline) | Present: Introduction (objectives, background and literature survey, organization), Elder Mind (proposed system, working methodology, standards, software and hardware details), Cost Analysis, Results and Discussions, Conclusion and Future Work, Appendix |
| Biodata | Present; photos and contact details are placeholders |
| IEEE references | 41, numbered by first citation, all cited; locators in `references.md` |
| Appendix (Chapter 6) | 6.1 protocol limits, 6.2 tests, 6.3 schema, 6.4 run instructions, 6.5 user manual, 6.6 doc/code discrepancies, 6.7 authorship, 6.8 source code |
| Editable diagrams | `figures/` (PNG and SVG) and `figures/src/*.mmd` (Mermaid) for all 11 drawn figures |
| Experiment arms defined before their results | **Was missing** (the arm names were used without definition). Added as Table 6.3 |

## Audit C: originality and references

- Citations whose context did not match the source were fixed:
  - `llamacpp` now cites the repository, which covers prefix KV reuse and GBNF, not only the grammar page.
  - `godotnav` is now cited for navigation only.
  - `polyhaven` is now cited for Poly Haven assets only; the other assets are named with their own licences.
  - `ross2011` is now cited for DAgger imitation, not for a "hint-following baseline".
- Google APIs Terms §2(d) was checked on the live page: it is "API Limitations" (no circumventing limits).
  The report now states that reason.
- Lumine and Game-TARS entries now name their first authors (checked on arXiv). The Speculative Actions
  entry has no authors, because the arXiv page did not show them; it is cited by title and arXiv id.
- Every result is the project's own. Negative results are reported: the learned policy did not beat random in
  BFS environments, the cache agreement was low, the Hybrid hit rate was 0%, and fighter skill was low.

## Audit D: presentation and formatting

| Issue found in the rendered PDF | Fix |
|---|---|
| The Objectives list was numbered from 3 (it continued the Motivation list) | Every numbered list now restarts at 1 (`_restart_numbering`) |
| Code blocks ran into the next paragraph | Space added before and after code blocks |
| Justified lines containing long inline code had wide gaps | Such paragraphs and list items are left-aligned |
| Equation numbers (4.8), (4.15) wrapped onto a second line | Wide equations are scaled to fit their cell |
| Appendix B commands wrapped mid-command | Comments moved to their own lines; the long command is split with a PowerShell continuation |
| Abstract of 406 words | Shortened to about 300 words including keywords, with every key number kept |
| Unused and missing abbreviations | Removed FPS, OPE, RPM, SQL, TPS; added 17 terms used in the text (BFS, CORS, FSM, VLM, ...) |

The page-format checks of the earlier layout (A4, 3.81 cm margins, Roman page numbers) no longer apply.
Audit F replaces them.

## Audit F: conformance with the VIT-AP thesis sample

The sample was rendered to PDF (53 pages), and its page setup and paragraph formats were read from the
`.docx`. The report was then compared with it page by page as rendered images.

| Item | Sample | Report |
|---|---|---|
| Page size, font | US Letter; Times New Roman 12 pt | Same |
| Line spacing | Word "1.5 lines" (about 20.7 pt) | Same (`\setstretch{1.43}`) |
| Margins | title page L/R 3.17 cm; other pages L 3.00 cm, R 1.91 cm | Same |
| Title page | title, "A CAPSTONE PROJECT REPORT", degree, members with registration numbers, guide, VIT-AP logo, school, month | Same wording; logo taken from the sample |
| Certificate | sample wording in 14 pt, Verdana headings, guide, examiners, HoD | Same wording and blocks |
| Acknowledgement | sample text naming the Chancellor, Vice-Chancellor, Dean, Associate Dean, HoD and guide, then the team | Same text, with the four members |
| Table of contents | a table (S.No., Chapter, Title, Page Number) with chapters, sections, and 2.4.1/2.4.2 | Same columns and depth |
| Lists of tables and figures | tables (No., Title, Page No.) | Same |
| Headings | "CHAPTER n" and the title centred, bold 14 pt; sections 14 pt; subsections 13 pt | Same |
| Captions | figures numbered 1, 2, ...; tables numbered by chapter | Same |
| Page numbers | centred footer; none on the title page; the certificate is page 1 | Same |
| Back matter | References, Biodata | Same |

Problems found in the rendered pages and fixed:

| Issue | Fix |
|---|---|
| The title page spilled onto a second page | Line spacing and gaps reduced; it fits one page |
| The certificate's line spacing was too wide (the global spacing multiplied the 14 pt leading) and it ran onto two pages | Local single stretch with 24 pt leading, no hyphenation (as in Word); it fits one page |
| The certificate and later front pages used the title-page margins | Body margins start at the certificate, as in the sample |
| The abstract and the first paragraph after each heading were not indented | `indentfirst`; the acknowledgement keeps unindented paragraphs, as in the sample |
| The acknowledgement's zero indent leaked into the abstract | Scoped to the acknowledgement |
| The table of contents listed every subsection (3 pages) | Limited to the sample's depth (2 pages) |
| The "Page Number" header wrapped | Column widened |
| Truncated list titles ended in ".." | They end in "..." |
| "Section∼2.4.1(x)" (and 12 other references) printed a tilde for the non-breaking space | Fixed in the shared text converter |
| Section 1.3 pointed "Chapter 2" to Section 1.2 and "Chapter 3" to Chapter 2 (the old-number mapping) | New text uses the new chapter numbers |
| The signed-file count (294) was out of date | `verify` re-run: 286/286; updated |

## Audit E: consistency (the same number everywhere)

| Item | Before | After |
|---|---|---|
| Abstract CI [0.074, 0.102] | shown only in the abstract | also in Table 7.1, which now gives the CI of every row's comparison with the designer table, source line 324 of `simulation_results.md` |
| Number of latency approaches | "four ways" (abstract) against "five approaches" (Section 7.8) | "five ways" everywhere, defined in Table 6.3 |
| Arm names | "latency plan" (abstract, 1.6) against "Kiro plan" (Chapter 7) | descriptive names in the abstract; log names defined in Section 6.6 |
| 14–53% cache agreement (Table 4.5) | no source in the report | the r1 shadow-check counts are now in Section 7.6 |
| Career length | "30 matches" against 1,152 careers / 17,280 matches | the fixed sweep's 15-match careers are stated |
| Test count | "118 Python tests" against "118 passed, 1 skipped" | "118 pass (1 opt-in skipped)" everywhere |

## Final validation

- `python -m pytest -q`: 118 passed, 1 skipped.
- `godot/tools/check.ps1`: COMPILE_OK.
- `test_commander_exit.gd`: 13/13 PASS, COMMANDER_EXIT_OK.
- `python -m tools.authorship verify`: 286/286 files signed (EM2), signatures checked.

## Rubric scores (honest assessment)

| Criterion | Max | Score | Why not higher |
|---|---|---|---|
| Technical accuracy | 20 | 18 | Every claim is now traceable. Two items rest on a screenshot or a code comment only (the Figure 7.13 caption; the flash-attention note in 5.5) |
| Completeness | 15 | 12 | Institutional details are placeholders. No human study. Hybrid not measured in Godot. LAN not tested on two PCs |
| Writing quality | 15 | 13 | Plain and direct. Some sections are dense with numbers, and Chapter 5 reads partly like a code tour |
| Originality and references | 15 | 13 | Original system and experiments with 41 checked references. The literature review is short for a 70-page report |
| Methodology | 10 | 9 | Paired seeds, bootstrap CIs and Holm correction in simulation. The latency runs have only 3–4 seeds per arm |
| Architecture and visuals | 10 | 9 | 11 drawn diagrams (architecture, components, ER, DFD, use cases, sequences, activity, deployment) and 19 result figures and screenshots. Two screenshots predate the final UI |
| Testing and results | 10 | 8 | Strong in simulation and benchmarks. No real players; fighter skill results are weak (hit rate 0% in r3) |
| Formatting | 5 | 5 | Follows the VIT-AP thesis sample (Audit F) |
| **Total** | **100** | **87** | |

The score is below the 90 target. The gap comes from work that cannot be written into the report without
doing it first. In rough order of value:

1. Fill in the guide, HoD, department and biodata (+1, completeness). The university template is now applied.
2. Measure the Hybrid in the Godot game and run LAN on two PCs (+1 to +2, completeness and testing).
3. Run a small consented player study after ethics approval (+2 to +3, completeness, testing and methodology).
4. Expand the literature review with 5–10 more checked sources on DDA and LLM game agents (+1, originality).
5. Re-capture the two dated screenshots (+0.5, visuals).
