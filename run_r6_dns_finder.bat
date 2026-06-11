@echo off
cd /d "%~dp0"
if exist "dist\R6DnsFinder.exe" (
    powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%~dp0dist\R6DnsFinder.exe' -Verb RunAs"
) else if exist "R6DnsFinder.exe" (
    powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%~dp0R6DnsFinder.exe' -Verb RunAs"
) else (
    echo R6DnsFinder.exe not found. Run build.bat first or download from Releases.
    pause
)
