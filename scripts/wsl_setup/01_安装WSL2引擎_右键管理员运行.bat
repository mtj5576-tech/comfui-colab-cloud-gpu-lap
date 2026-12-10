@echo off
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Please right-click this file and select "Run as administrator".
    pause
    exit /b 1
)

echo ========================================================
echo   Step 1: Install / Upgrade WSL 2 Engine (Web Download)
echo ========================================================
wsl --install --no-distribution --web-download
set "RC=%errorlevel%"
echo.
echo Exit code: %RC%
echo If Windows asks to reboot, please restart your PC now.
echo After reboot, tell the assistant to install Ubuntu-24.04 on E:\.
echo ========================================================
pause