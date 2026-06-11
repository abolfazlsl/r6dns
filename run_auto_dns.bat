@echo off
cd /d "%~dp0"

:: Request Administrator elevation (required for DNS apply)
net session >nul 2>&1
if %errorLevel% neq 0 (
    powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

py -m r6_dns.cli auto --apply --yes >> "%APPDATA%\R6DnsFinder\auto_run.log" 2>&1
exit /b %errorlevel%
