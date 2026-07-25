@echo off
setlocal
cd /d "%~dp0"
set "PYTHONPATH="
set "AERO_V2=live"
set "AERO_PORT=18762"
".venv-v2\Scripts\python.exe" -m app.backup backup
if errorlevel 1 (
 echo Check local-data\server.log and local-data\worker.log.
 if not defined AERO_BATCH pause
 exit /b 1
)
