# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-b8b3b8410e0cb7f1b3e8
# Start the brain server (if it is not running) and the 3D game.
#   powershell -ExecutionPolicy Bypass -File godot\play.ps1            # with the brain server
#   powershell -ExecutionPolicy Bypass -File godot\play.ps1 -Offline   # bots on their own, no server
param([switch]$Offline)
$root = Split-Path $PSScriptRoot -Parent
$godot = Join-Path $root ".tools\godot\Godot_v4.7.2-stable_win64.exe"
if (-not (Test-Path $godot)) { Write-Error "Godot not found at $godot (see godot/README.md)"; exit 1 }
$gameArgs = @("--path", $PSScriptRoot, "--")
if ($Offline) {
    $gameArgs += "--offline"
} else {
    $up = $false
    try { $up = (Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 http://127.0.0.1:8000/v1/health).StatusCode -eq 200 } catch {}
    if (-not $up) {
        Write-Host "starting the brain server on 127.0.0.1:8000 ..."
        Start-Process -FilePath (Join-Path $root ".venv\Scripts\python.exe") -WorkingDirectory $root `
            -ArgumentList "-m", "uvicorn", "server.app:app", "--host", "127.0.0.1", "--port", "8000" -WindowStyle Minimized
        for ($i = 0; $i -lt 30 -and -not $up; $i++) {
            Start-Sleep -Milliseconds 500
            try { $up = (Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 http://127.0.0.1:8000/v1/health).StatusCode -eq 200 } catch {}
        }
    }
}
& $godot @gameArgs
