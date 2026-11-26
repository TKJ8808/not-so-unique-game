# Ownership signature (always applies)

This project is solely owned by **Tarun Kumar Jain**. Keep his ownership signature in place.

- **New source files** (`.py`, `.gd`, `.gdshader`, `.js`, `.ps1`, `.tex`, `.sty`, `.bib`): after creating one, run `python -m tools.authorship stamp`. It adds the two-line header with the keyed signature.
  - The header is `# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.` followed by `# Original work of Tarun Kumar Jain. Signature: EM3-...`.
  - It uses `//` comments for `.gdshader` and `.js`, and `%` comments for `.tex`, `.sty` and `.bib`.
  - Never write a signature value by hand. Only `tools/authorship.py` can compute it, and it needs the key in the OS keyring.
- **Existing headers:** never remove or edit the header lines in existing files. When a file is moved or renamed, run `stamp` again; the signature depends on the path. `stamp` also replaces old EM1/EM2 headers with EM3 headers.
- **Before reporting work as done:** run `python -m tools.authorship check`, or the test suite, which includes `tests/test_authorship.py`.
- **Other places the owner appears:** keep these lines naming the owner:
  - the README and `AUTHORS.md`;
  - the game menu footer ("BY TARUN KUMAR JAIN");
  - the AI service's `/v1/health` (`author`, `fingerprint`);
  - generated reports (`brain/provenance.py` NOTICE and FINGERPRINT).
- **Report authors:** the project report and the research paper have four authors (Nirmit Srivastava, Tarun Kumar Jain, Paramjeet Singh, Aditya Pulyala). That is separate from ownership. Do not change either without being asked.
- **The signing key:** never print it, log it, or commit it. Only the owner exports it (`python -m tools.authorship export`) or imports it (`python -m tools.authorship import`).
