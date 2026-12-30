@echo off
title Setting up the library programs - no internet needed
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0..\setup.ps1" -Offline %*
pause
