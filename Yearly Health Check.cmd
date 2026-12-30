@echo off
title Library yearly health check - reads every file
set "PYTHONUTF8=1"
set "ROOT=%~dp0"
set "PY=%ROOT%_ai\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo This is not set up yet. Double-click "Set Up This Computer.cmd" first.
  pause
  exit /b 1
)
echo This reads every book and checks it for damage. It changes nothing.
echo It can take an hour or more with the full set. Keep the computer plugged in.
echo.
"%PY%" -X utf8 "%ROOT%_library\health_check.py"
echo.
echo The report is saved as "Last Health Check.txt" in this folder.
pause
