# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-9bc24127b73e6d318c3a
# Run the game with arguments, stop it after a time limit, and print script errors and the
# AA_ARENA / AA_SUMMARY line (tests).
#   powershell -ExecutionPolicy Bypass -File godot\tools\run.ps1 -Limit 60 -Log run.log -GodotArgs "res://scenes/arena.tscn -- --mode duel ..."
param([int]$Limit = 90, [string]$Log = "run.log", [switch]$Window, [string]$GodotArgs = "")
$root = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$godot = Join-Path $root ".tools\godot\Godot_v4.7.2-stable_win64_console.exe"
$logPath = Join-Path $root ".tools\$Log"
$argLine = "--path `"$(Join-Path $root 'godot')`" " + $(if ($Window) { "" } else { "--headless " }) + $GodotArgs
$p = Start-Process -PassThru -NoNewWindow -FilePath $godot -ArgumentList $argLine -RedirectStandardOutput $logPath -RedirectStandardError "$logPath.err"
if (-not $p.WaitForExit($Limit * 1000)) { Stop-Process -Id $p.Id -Force; Write-Output "STOPPED after $Limit s" }
Get-Content $logPath, "$logPath.err" | Select-String -Pattern "SCRIPT ERROR|Parse Error|   at: GDScript|AA_ARENA|AA_SUMMARY|TOUR_|MP_" | ForEach-Object { $_.Line.Substring(0, [Math]::Min(600, $_.Line.Length)) }
