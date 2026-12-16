@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
  echo Najpierw wykonaj kroki instalacji opisane w README.md.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" run_demo.py gui %*
if errorlevel 1 (
  pause
  exit /b 1
)
