@echo off
title Library search - battery saver, no AI, no internet
set "PYTHONUTF8=1"
set "ROOT=%~dp0"
set "PY=%ROOT%_ai\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo This is not set up yet. Double-click "Set Up This Computer.cmd" first.
  pause
  exit /b 1
)
rem If the AI is loaded on the graphics card, unload it so the card can sleep. Starts nothing.
powershell -NoProfile -Command "try { (Invoke-RestMethod http://127.0.0.1:11434/api/ps -TimeoutSec 3).models | ForEach-Object { Invoke-RestMethod http://127.0.0.1:11434/api/generate -Method Post -TimeoutSec 30 -Body (@{model=$_.name; keep_alive=0} | ConvertTo-Json) | Out-Null; Write-Host ('Unloaded the AI (' + $_.name + ') to save power.') } } catch {}"
echo.
echo BATTERY SAVER. To make the battery last:
echo  - Turn the screen down as far as you can still read it.
echo  - Close Kiwix, web browsers and the AI window when you are not using them.
echo  - Shut the computer down when you are done. Do not leave it asleep.
echo.
"%PY%" -X utf8 "%ROOT%_library\library_search.py" --low-power %*
pause
