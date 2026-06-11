@echo off
cd /d "%~dp0"
echo Building R6DnsFinder.exe ...
py -m pip install pyinstaller --quiet
py -m PyInstaller build.spec --noconfirm
if errorlevel 1 (
    echo Build failed.
    pause
    exit /b 1
)
echo.
echo Done: dist\R6DnsFinder.exe
echo Upload dist\R6DnsFinder.exe to GitHub Releases.
pause
