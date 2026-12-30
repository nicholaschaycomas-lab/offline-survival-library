@echo off
title Library search - no AI, no internet
set "PYTHONUTF8=1"
set "ROOT=%~dp0"
set "PY=%ROOT%_ai\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo This is not set up yet. Double-click "Set Up This Computer.cmd" first.
  pause
  exit /b 1
)
"%PY%" -X utf8 "%ROOT%_library\library_search.py" %*
pause
