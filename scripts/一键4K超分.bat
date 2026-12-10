@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
cd /d "%~dp0"

set "PY=%~dp0.venv\Scripts\python.exe"
set "SCRIPT=%~dp0upscale_4k.py"

if "%~1"=="" (
    echo ============================================
    echo   4x_NMKD-Siax_200k 本地 4K 超分工具
    echo   提示：也可以直接把视频/图片拖到本脚本上运行
    echo ============================================
    set /p "TARGET=请拖入视频或图片文件后按回车: "
    if "!TARGET!"=="" goto :eof
    set "MODE_CHOICE=1"
    echo.
    echo 请选择超分模式：
    echo   [1] 均衡4K模式（推荐，2K输入自动720p->5K->4K，速度快且锐利）
    echo   [2] 原图直推模式（不做预缩放，保留全部输入像素直接4倍超分后定格4K）
    set /p "MODE_CHOICE=输入 1 或 2（默认 1）: "
    if "!MODE_CHOICE!"=="2" (
        "%PY%" "%SCRIPT%" --mode native !TARGET!
    ) else (
        "%PY%" "%SCRIPT%" --mode balanced !TARGET!
    )
) else (
    "%PY%" "%SCRIPT%" --mode balanced %*
)

echo.
pause
