# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-fb0ea2fcfcb3907a2c35
# Runs the full simulation program and regenerates the report.
# Usage (from the repo root):  powershell -File tools\experiments\run_program.ps1
$ErrorActionPreference = "Stop"
$py = ".\.venv\Scripts\python.exe"
& $py -u -m tools.experiments.program fixed --workers 16
& $py -u -m tools.experiments.program screen --workers 16
& $py -u -m tools.experiments.program staged --workers 16
& $py -u -m tools.experiments.report
"PROGRAM COMPLETE $(Get-Date -Format s)" | Add-Content data\experiments_progress.log
