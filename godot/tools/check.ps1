# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-1e3b293338c48189ad07
# Compile every script and print the errors only (COMPILE_OK when all are fine). Runs inside the game
# (tools/compile_all.tscn), so scripts that use the autoloads (Session, Lan, Sfx) are checked too.
#   powershell -ExecutionPolicy Bypass -File godot\tools\check.ps1
$godot = Join-Path $PSScriptRoot "..\..\.tools\godot\Godot_v4.7.2-stable_win64_console.exe"
$project = Join-Path $PSScriptRoot ".."
& $godot --headless --path $project res://tools/compile_all.tscn -- --mute 2>&1 |
    Select-String -Pattern "SCRIPT ERROR|Parse Error|Compile Error|  at: GDScript|COMPILE_" | ForEach-Object { $_.Line }
