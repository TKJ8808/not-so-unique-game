# Missing information: what the team must supply or confirm

The report (`report.pdf`) follows the VIT-AP capstone thesis sample
(`CAPSTONE_THESIS_Sample_Format.docx`) and is built from the LaTeX sources in `latex/`. It leaves the items
below as bracketed placeholders, or states them as open, because they cannot be verified from the
repository. Nothing below was guessed in the report.

## 1. Details for the preliminary pages and the back matter

| Placeholder | Where it appears | Where to fill it in |
|---|---|---|
| ~~Team members and registration numbers~~ | title page, certificate, acknowledgement, biodata | **Done:** Nirmit Srivastava (23BCE7062), Tarun Kumar Jain (23BCE7154), Paramjeet Singh (23BCE7647), Aditya Pulyala (23BCE7004) |
| ~~University, school, logo, month~~ | title page, certificate | **Done:** taken from the sample (VIT-AP logo, School of Computer Science and Engineering, Amaravati 522237); month NOVEMBER 2026 in `latex/config.tex` (`\SubmissionMonth`) |
| `[Name of the Guide]` | title page, certificate, acknowledgement | `\GuideName` in `latex/config.tex` |
| `[Name of the HoD]` | acknowledgement | `\HoDName` in `latex/config.tex` |
| `Department of [AIML / Data Science and Engineering / Networking and Security / Software and System Engineering, as per your specialization]` | certificate, acknowledgement | `\HoDDepartment` in `latex/config.tex`; keep only your specialization |
| Photo, mobile number, e-mail, permanent address of each member | Biodata page | `latex/backmatter/biodata.tex` (the exporter never overwrites it). Replace each `\fbox{...Photo}` with `\includegraphics[width=3cm]{figures/photo_name.jpg}` |
| Laptop cost | Table 3.1 (List of components and their costs) | `COST` in `tools/report/thesis_export.py`, then re-export. All other items are free software, and the table states that. |
| Each member's role | not in the report | Supply the roles if the department wants a contribution statement; it can go in Section 1.1.2. The repository cannot show who built what. |

After editing `config.tex` or `biodata.tex`, run `latex\build.ps1`. Every page that uses a value picks it up.

## 2. Facts the report states as open or unverified

| Item | Current status in the report | What would close it |
|---|---|---|
| Human-subject study | Not done; ethics approval pending (Abstract, 1.1.1, 3.2.4, 4.10.3, 5.2) | Ethics approval, a consent screen in the Godot client, then a player study. |
| Consent screen in Godot | Missing; `anon_id` is NULL for Godot matches (Section 6.6) | Implement the screen, or state in the viva that only the Pygame and web builds have it. |
| LAN play on two real PCs | Tested only with two game instances on one PC (4.1.7, 2.4.1(viii)) | One run on two PCs on the same Wi-Fi, with the score checked on both. |
| Hybrid mode inside Godot | Implemented, not measured (4.10.3, 5.2) | One Watch-mode run with Hybrid, reading the HYBRID/CACHED badges and the results table. |
| Duel setup screenshot | Taken before the Hybrid option existed (the Figure 12 caption says so) | Re-capture `tour3_setup_duel.png` if a current screenshot is wanted. |
| Free-for-all screenshot | Predates the current Open hills look (the Figure 18 caption says so) | Re-capture if wanted. |
| Project start date | Section 3.2.5 uses dates from the project's documents and git history | Confirm the official project start and milestone dates (synopsis, mid-term review). |

## 3. Licences to confirm

| Asset or component | Status |
|---|---|
| Mixamo characters and animations (Adobe) | Used under Adobe's Mixamo terms, not redistributed. Confirm the terms allow use in a submitted academic project. |
| Colyseus Godot SDK (`addons/colyseus`, GDExtension 0.18.9) | Licence file not checked in the report. Confirm it before redistributing the game. |
| Kenney audio, Poly Haven assets | CC0 (Poly Haven cited; Kenney states CC0 on its site). |
| DejaVu fonts | Licence file included (`client/assets/fonts/LICENSE_DEJAVU`). |
| Qwen2.5 model files | Qwen licence; the report uses them for local inference only. Confirm the licence of any model you distribute. |

## 4. Choices the team may want to revisit

- **Names of the experiment arms.** The latency experiments keep the names used in the logs and figures:
  "Panel plan", "Kiro plan" and "User plan". Section 4.1.6 explains that the Kiro plan was proposed by
  the AI coding assistant used in the project and the user plans by team member Tarun Kumar Jain. The VIT-AP sample has no
  declaration page. If the department requires a statement of AI-tool use, it can go in the
  acknowledgement or in Section 4.1.6.
- **Abstract length.** The abstract is about 300 words including keywords. Some templates limit it to 250.
- **Reference style.** IEEE numeric, numbered by first citation. The sample's reference page uses numbered
  entries as well.

## 5. Security reminder (not part of the report)

- The OpenRouter API key that was pasted into the chat during the experiments should be revoked in the
  OpenRouter dashboard. It was only used through the `OPENROUTER_API_KEY` environment variable and is not
  in any file.
