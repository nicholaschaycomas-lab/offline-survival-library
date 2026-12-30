@echo off
title Sorting new library files into their subject folders
set "PYTHONUTF8=1"
set "ROOT=%~dp0"
set "PY=%ROOT%_ai\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo This is not set up yet. Double-click "Set Up This Computer.cmd" first.
  pause
  exit /b 1
)
rem Close Kiwix first, once its downloads are done. Skips unfinished downloads and files that are open.
"%PY%" -X utf8 "%ROOT%_library\organize.py" --go
pause
