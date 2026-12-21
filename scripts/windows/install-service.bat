@echo off
rem Installs Task Scheduler Dashboard as a startup task. Right-click and choose "Run as administrator".
net session >nul 2>&1
if errorlevel 1 (
    echo Run this file as administrator: right-click it and choose "Run as administrator".
    pause
    exit /b 1
)
powershell.exe -NoLogo -NoProfile -File "%~dp0install-service.ps1" %*
set "code=%errorlevel%"
pause
exit /b %code%
