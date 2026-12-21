@echo off
rem Stops and removes the Task Scheduler Dashboard startup task. Right-click and choose "Run as administrator".
net session >nul 2>&1
if errorlevel 1 (
    echo Run this file as administrator: right-click it and choose "Run as administrator".
    pause
    exit /b 1
)
powershell.exe -NoLogo -NoProfile -File "%~dp0uninstall-service.ps1"
set "code=%errorlevel%"
pause
exit /b %code%
