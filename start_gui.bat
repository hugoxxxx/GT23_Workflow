@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set "PIP_CONFIG_FILE=NUL"
set "PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple"
set "PIP_EXTRA_INDEX_URL=https://mirrors.aliyun.com/pypi/simple/"
set "PIP_DISABLE_PIP_VERSION_CHECK=1"
chcp 65001 >nul
REM GT23 Film Workflow - GUI Launcher
REM EN: Quick launcher for GUI application
REM CN: GUI 应用快速启动脚本

echo ========================================
echo    GT23 Film Workflow - GUI Launcher
echo    GT23 胶片工作流 - GUI 启动器
echo ========================================
echo.

REM --- [NEW] EN: Check for local venv first / CN: 优先检查本地 venv ---
if exist "venv\Scripts\python.exe" (
    echo [*] Found local venv, checking dependencies... / 发现本地 venv，检查并补全依赖库...
    ".\venv\Scripts\python.exe" -m pip install -r requirements-gui.txt --quiet
    if errorlevel 1 exit /b 1
    echo [*] Starting GUI... / 正在启动 GUI...
    ".\venv\Scripts\pythonw.exe" main.py
    if errorlevel 1 (
        echo [ERROR] GUI failed to start using venv.
        echo [*] Trying with console for debugging...
        ".\venv\Scripts\python.exe" main.py
        pause
    )
    exit /b 0
)

REM --- [EXISTING] EN: Fallback to Conda / CN: 回退到 Conda ---
REM Check if gt23 environment exists
call conda info --envs | findstr /R /C:"^gt23  *" >nul 2>&1
if errorlevel 1 (
    echo [!] Environment 'gt23' not found / 未找到环境 'gt23'
    echo [*] Creating environment... / 正在创建环境...
    call conda create -n gt23 --override-channels -c https://mirrors.tuna.tsinghua.edu.cn/anaconda/cloud/conda-forge python=3.11 -y
    if errorlevel 1 (
        echo [ERROR] Failed to create environment / 创建环境失败
        echo [*] Please try running manually: .\venv\Scripts\pythonw.exe main.py
        pause
        exit /b 1
    )
    
)

REM Activate environment and run
echo [*] Starting GUI... / 正在启动 GUI...
call conda activate gt23
if errorlevel 1 exit /b 1
python -c "import piexif, ttkbootstrap, pillow_heif, exifread, fontTools, svgwrite, requests; from PIL import AvifImagePlugin, ImageCms" 2>nul
if errorlevel 1 (
    python -m pip install -r requirements-gui.txt
    if errorlevel 1 exit /b 1
)
pythonw main.py

if errorlevel 1 (
    echo.
    echo [ERROR] GUI failed to start / GUI 启动失败
    echo [*] Check the error messages above / 请查看上方错误信息
    pause
)
