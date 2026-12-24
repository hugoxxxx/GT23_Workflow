@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set "PIP_CONFIG_FILE=NUL"
set "PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple"
set "PIP_EXTRA_INDEX_URL=https://mirrors.aliyun.com/pypi/simple/"
set "PIP_DISABLE_PIP_VERSION_CHECK=1"
chcp 65001 >nul
REM GT23 Film Workflow - Build (GUI)
REM EN: Build GUI executable using existing conda env
REM CN: 使用现有 conda 环境打包 GUI 可执行文件

echo ========================================
echo    GT23 Film Workflow - GUI Build
echo    GT23 胶片工作流 - GUI 打包
echo ========================================
echo.

REM Ensure env exists and activate
call conda info --envs | findstr /R /C:"^gt23  *" >nul 2>&1
if errorlevel 1 (
    echo [!] Environment 'gt23' not found / 未找到环境 'gt23'
    echo [*] Please run start_gui.bat once to create it
    echo [*] 请先运行 start_gui.bat 创建环境
    timeout /t 5 >nul
    exit /b 1
)

echo [*] Activating env 'gt23'...
call conda activate gt23
if errorlevel 1 (
    echo [ERROR] Failed to activate env / 激活环境失败
    timeout /t 5 >nul
    exit /b 1
)

echo [*] Installing/refreshing GUI deps...
python -m pip install -r requirements-gui.txt pyinstaller
if errorlevel 1 (
    echo [ERROR] Dependency installation failed / 依赖安装失败
    timeout /t 5 >nul
    exit /b 1
)

if /i "%~1"=="--native" set "GT23_BUILD_NATIVE=1"
if "%GT23_BUILD_NATIVE%"=="1" (
    python native\build.py
    if errorlevel 1 exit /b 1
)
echo [*] Building with PyInstaller...
set "VERSION="
for /f %%v in ('python -c "import version;print(version.get_version_string())"') do set "VERSION=%%v"
if not defined VERSION exit /b 1
python -m PyInstaller --distpath "dist\%VERSION%" --workpath "build\pack-%VERSION%" build.spec
if errorlevel 1 (
    echo [ERROR] Build failed / 打包失败
    timeout /t 5 >nul
    exit /b 1
)

echo.
echo [OK] Build completed. Output:
echo      dist\%VERSION%\GT23_Workflow_%VERSION%.exe
echo.
echo [Hint] Pin the new EXE to taskbar to update icon
echo [提示] 将新的 EXE 固定到任务栏以更新图标
timeout /t 3 >nul
exit /b 0
