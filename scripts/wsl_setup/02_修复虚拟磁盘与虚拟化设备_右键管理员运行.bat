@echo off
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Please right-click this file and select "Run as administrator".
    pause
    exit /b 1
)

echo ========================================================
echo   1. Clear Hardware Profile disable flags (CSConfigFlags=0)
echo ========================================================
for %%D in (VDRVROOT VID COMPOSITEBUS UMBUS NDISVIRTUALBUS) do (
    reg add "HKLM\SYSTEM\CurrentControlSet\Hardware Profiles\0001\System\CurrentControlSet\Enum\ROOT\%%D\0000" /v CSConfigFlags /t REG_DWORD /d 0 /f
    powershell -NoProfile -Command "Enable-PnpDevice -InstanceId 'ROOT\%%D\0000' -Confirm:$false -ErrorAction SilentlyContinue"
)
pnputil /scan-devices
sc.exe start vhdmp >nul 2>&1

echo.
echo ========================================================
echo   2. Check current VDRVROOT and VID status
echo ========================================================
powershell -NoProfile -Command "Get-PnpDevice | Where-Object { $_.InstanceId -match 'VDRVROOT|VID\\|COMPOSITEBUS|UMBUS|NDISVIRTUALBUS' } | Select-Object Status, Problem, FriendlyName | Format-Table -AutoSize"
echo.
echo If Status is now OK, tell the assistant to install Ubuntu-24.04 on E:\.
echo If Status is still Error, please reboot once or enable them in Device Manager (devmgmt.msc).
echo ========================================================
pause