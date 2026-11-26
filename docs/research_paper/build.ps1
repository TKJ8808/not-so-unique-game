# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-3f10da922c6ef9aef08c
<#
Build the research paper (IEEE conference format) with XeLaTeX and BibTeX through Tectonic.

    powershell -ExecutionPolicy Bypass -File docs\research_paper\build.ps1

references.bib and IEEEcontrol.bib are copied from the project report (docs\project_report\latex\), so
both documents cite the same checked entries. Only the works cited in paper.tex are printed.
The PDF is written to docs\research_paper\paper.pdf.
#>
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = Resolve-Path (Join-Path $here "..\..")
$tectonic = Join-Path $root ".tools\tectonic\tectonic.exe"
if (-not (Test-Path $tectonic)) { $tectonic = "tectonic" }
$bib = Join-Path $root "docs\project_report\latex"
Copy-Item (Join-Path $bib "references.bib"), (Join-Path $bib "IEEEcontrol.bib") $here -Force
New-Item -ItemType Directory -Force (Join-Path $here "build") | Out-Null
Push-Location $here
try {
    & $tectonic -X compile paper.tex --outdir build --keep-logs
    if ($LASTEXITCODE -ne 0) { throw "LaTeX build failed (see build\paper.log)" }
} finally {
    Pop-Location
}
Copy-Item (Join-Path $here "build\paper.pdf") (Join-Path $here "paper.pdf") -Force
Write-Host "PDF written: docs\research_paper\paper.pdf"
