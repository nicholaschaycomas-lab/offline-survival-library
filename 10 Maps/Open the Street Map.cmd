@echo off
title Street map - close this window when done
set "PYTHONUTF8=1"
set "ROOT=%~dp0..\"
set "PY=%ROOT%_ai\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo This is not set up yet. Double-click "Set Up This Computer.cmd" first.
  pause
  exit /b 1
)
"%PY%" -X utf8 "%~dp0Street map\viewer\serve_map.py"
if errorlevel 1 pause
