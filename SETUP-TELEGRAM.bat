@echo off
set PYTHONUTF8=1
cd /d "%~dp0"
py -3 --version >nul 2>&1
if not errorlevel 1 (
  py -3 quick-demo\setup_telegram.py
) else (
  python quick-demo\setup_telegram.py
)
pause
