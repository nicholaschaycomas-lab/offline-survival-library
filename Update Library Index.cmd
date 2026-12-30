@echo off
title Updating the library index - safe to close, safe to run again
set "PYTHONUTF8=1"
set "ROOT=%~dp0"
set "PY=%ROOT%_ai\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo This is not set up yet. Double-click "Set Up This Computer.cmd" first.
  pause
  exit /b 1
)
rem Indexes only new or changed files, and skips downloads that are not finished.
"%PY%" -X utf8 "%ROOT%_library\update_index.py" %*
pause
