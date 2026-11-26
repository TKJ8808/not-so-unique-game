# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-4c4005dc493fadda7965
<#
Build the Elder Mind project report from its LaTeX sources (XeLaTeX via Tectonic).

    powershell -ExecutionPolicy Bypass -File docs\project_report\latex\build.ps1

Tectonic runs XeLaTeX and BibTeX as many times as needed and downloads the LaTeX packages it uses on
the first run (cached afterwards). The PDF is written to build\main.pdf and copied to
docs\project_report\report.pdf. Any LaTeX distribution also works: xelatex main, bibtex main,
xelatex main, xelatex main.
#>
param([string]$Tectonic = "")

$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = Resolve-Path (Join-Path $here "..\..\..")
if (-not $Tectonic) {
    $local = Join-Path $root ".tools\tectonic\tectonic.exe"
    $Tectonic = if (Test-Path $local) { $local } else { "tectonic" }
}
$build = Join-Path $here "build"
New-Item -ItemType Directory -Force $build | Out-Null

Push-Location $here
try {
    & $Tectonic -X compile main.tex --outdir build --keep-logs
    if ($LASTEXITCODE -ne 0) { throw "LaTeX build failed (see build\main.log)" }
} finally {
    Pop-Location
}
$pdf = Join-Path $build "main.pdf"
Copy-Item $pdf (Join-Path $here "..\report.pdf") -Force
Write-Host "PDF written: $pdf (copied to docs\project_report\report.pdf)"
