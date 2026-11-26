# Ownership and authorship

**Elder Mind** is solely owned by **Tarun Kumar Jain**. This covers the name, the
Godot game, the AI service, the brain, the simulator, the tools, the documents and the other assets in this
repository.

Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.

Third-party parts keep their own licences. They are listed in `godot/README.md`:
- Poly Haven and Kenney assets (CC0);
- the DejaVu, Cinzel, Orbitron, Chakra Petch and Share Tech Mono fonts (their own licences);
- the Mixamo characters (not redistributed);
- the Colyseus SDK.

The B.Tech project report built on this work has four authors: Nirmit Srivastava (23BCE7062), Tarun Kumar
Jain (23BCE7154), Paramjeet Singh (23BCE7647) and Aditya Pulyala (23BCE7004). See
`docs/project_report/latex/config.tex`. The ownership above concerns the code, the name and the other assets.
It does not change who wrote the report.

## How ownership can be checked

1. **Visible notice.** Every source file (`.py`, `.gd`, `.gdshader`, `.js`, `.ps1`, `.tex`, `.sty`, `.bib`)
   starts with two lines:

   ```
   # Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
   # Original work of Tarun Kumar Jain. Signature: EM3-<20 hex digits>
   ```

   Two places in the running software also show it:
   - the game's main menu shows "BY TARUN KUMAR JAIN";
   - the AI service reports `"author": "Tarun Kumar Jain"` on `GET /v1/health`.

2. **Keyed signature.** The signature in each header is
   `HMAC-SHA256(secret key, "Tarun Kumar Jain|EM3|<file path>")`, cut to 20 hex digits.
   - Only the holder of the secret key (Tarun Kumar Jain) can produce these values or check them.
   - A copied file that still carries a matching signature therefore traces back to this work.
   - The key is not in the repository. It is kept in the operating system's keyring (service
     `elder-mind-authorship`) under user `Tarun Kumar Jain` and in an offline backup.

3. **Public commitment to the key.** The fingerprint below was committed to this repository with the code. It
   shows that the holder of the key held it at that time. It is derived from the key, but it does not reveal the key.

   | Item | Value |
   |---|---|
   | Key fingerprint, current (`sha256("EM1-commit\|" + key)`, first 32 hex) | `5dc7333a83364dfc76361170fbbc7bed` |
   | Key fingerprint, earlier (`EM1`/`EM2`) | `7526f884da2de72a904a661b094c6c42` |
   | Project fingerprint, current (`brain/provenance.py`, EM3: sole owner Tarun Kumar Jain) | `EM3-79701483BADA1778` |
   | Project fingerprint, earlier (`EM2`, 2026-11-15 to 2026-11-26) | `EM2-573226FF20968358` |
   | Project fingerprint, earlier (`EM1`: Tarun Kumar Jain alone, until 2026-11-15) | `EM1-C64E863DA2D3A9DF` |

4. **History.** The git history of this repository records who committed what and when.

## Commands (owner only)

```
python -m tools.authorship verify    # every header present and current, every signature valid (needs the key)
python -m tools.authorship check     # every header present and current (no key needed; also run by the tests)
python -m tools.authorship stamp     # add the header to new files, refresh moved ones, replace older headers (needs the key)
python -m tools.authorship export    # print the key, to back it up offline (owner only)
python -m tools.authorship import    # store a backed-up key in this PC's keyring
```

`tests/test_authorship.py` fails if a source file is missing its header or still has an EM1/EM2 header. Every new
file must be stamped.

**Note.** A copyright notice and these signatures are evidence of authorship and ownership. They are not a
registered trademark. Registering "Elder Mind" as a trademark would need a separate application. If the
university has an intellectual-property policy for student projects, that policy may also apply.
