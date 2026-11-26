# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-6ac873bcc974d869f577
# Resume the staged search (grid24 -> halving -> confirm) and regenerate the report.
# Stored careers are skipped, so this is safe to re-run after an interruption.
# Usage (from the repo root):  powershell -ExecutionPolicy Bypass -File tools\experiments\run_staged.ps1
$ErrorActionPreference = "Stop"
$py = ".\.venv\Scripts\python.exe"
& $py -u -m tools.experiments.program staged --workers 16
& $py -u -m tools.experiments.report
"PROGRAM COMPLETE $(Get-Date -Format s)" | Add-Content data\experiments_progress.log
