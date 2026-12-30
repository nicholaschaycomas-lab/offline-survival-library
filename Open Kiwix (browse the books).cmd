@echo off
for /r "%~dp0Kiwix" %%F in (kiwix-desktop.exe) do if exist "%%F" (
  start "" "%%F"
  exit /b
)
echo Kiwix was not found. Double-click "Set Up This Computer.cmd" first.
pause
