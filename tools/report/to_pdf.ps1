# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-ea52836ca0e8fbaeb26e
# Open the generated report in Word, fill the table of contents and the lists of figures and tables,
# save the DOCX and export a PDF of the same document (docs/project_report/report_word.pdf). The main
# report.pdf is built from the LaTeX sources (docs/project_report/latex/build.ps1).
# Word runs in a background job with a time limit, so a hidden Word dialog can never hang the build.
#   powershell -ExecutionPolicy Bypass -File tools\report\to_pdf.ps1 [-LimitS 600]
param([int]$LimitS = 600)
$root = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$docx = Join-Path $root "docs\project_report\report.docx"
$pdf = Join-Path $root "docs\project_report\report_word.pdf"
$before = @(Get-Process -Name WINWORD -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
$job = Start-Job -ArgumentList $docx, $pdf -ScriptBlock {
    param($docx, $pdf)
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $word.Options.UpdateLinksAtOpen = $false
    try {
        $doc = $word.Documents.Open($docx, $false, $false, $false)
        foreach ($toc in $doc.TablesOfContents) { $toc.Update() }
        $doc.Repaginate()
        foreach ($toc in $doc.TablesOfContents) { $toc.UpdatePageNumbers() }
        foreach ($s in $doc.Sections) { foreach ($f in $s.Footers) { $f.Range.Fields.Update() | Out-Null } }
        $doc.Save()
        $doc.ExportAsFixedFormat($pdf, 17)              # 17 = wdExportFormatPDF
        $pages = $doc.ComputeStatistics(2)               # 2 = wdStatisticPages
        $words = $doc.ComputeStatistics(0)               # 0 = wdStatisticWords
        "PDF written: $pdf ($pages pages, $words words)"
        $doc.Close()
    } finally {
        $word.Quit()
    }
}
if (Wait-Job $job -Timeout $LimitS) {
    Receive-Job $job
} else {
    Write-Output "Word did not finish within $LimitS s; stopping it"
    Stop-Job $job
    Get-Process -Name WINWORD -ErrorAction SilentlyContinue | Where-Object { $before -notcontains $_.Id } | Stop-Process -Force
    exit 1
}
Remove-Job $job -Force
