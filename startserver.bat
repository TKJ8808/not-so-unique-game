@echo off
setlocal

cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo ERROR: Project virtual environment was not found.
    echo Expected: "%~dp0.venv\Scripts\python.exe"
    echo Create it and install dependencies with:
    echo   py -m venv .venv
    echo   .venv\Scripts\python.exe -m pip install -r requirements.txt
    pause
    exit /b 1
)

echo ============================================================
echo   Adaptive Arena Brain Server v2
echo ============================================================
echo.
echo  Protocol v1:  ws://127.0.0.1:8000/v1/ws   (docs\protocol_v1.md)
echo  Legacy UE5:   ws://127.0.0.1:8000/ws      (current NeuralAIComponent, localhost only)
echo  Dashboard:    http://127.0.0.1:8000/admin (key in data\admin.key)
echo  UE5 API key:  data\ue5_api_key
echo  Logs:         data\logs\server.jsonl
echo.
echo  The old server is kept as server\legacy_main.py
echo.

echo Starting Log Viewer window...
start "Brain Log Viewer" ".venv\Scripts\pythonw.exe" server\log_viewer.py
timeout /t 1 /nobreak >nul

echo Starting server... Press Ctrl+C to stop.
echo.

".venv\Scripts\python.exe" -m uvicorn server.app:app --host 127.0.0.1 --port 8000

if errorlevel 1 (
    echo.
    echo Server stopped because of an error.
    pause
)

endlocal
