@echo off
setlocal

set "ROOT_DIR=%~dp0"
set "APP_DIR=%ROOT_DIR%protocol-converter-desktop"
set "VENV_PYTHON=%ROOT_DIR%.venv\Scripts\python.exe"

if not exist "%APP_DIR%\" (
    echo 找不到桌面端目录: %APP_DIR%
    exit /b 1
)

where npm >nul 2>nul
if errorlevel 1 (
    echo 未找到 npm，请先安装 Node.js。
    exit /b 1
)

where cargo >nul 2>nul
if errorlevel 1 (
    echo 未找到 cargo，请先安装 Rust 工具链。
    exit /b 1
)

if not exist "%VENV_PYTHON%" (
    where python >nul 2>nul
    if errorlevel 1 (
        echo 未找到 Python。请先准备 .venv\Scripts\python.exe 或把 python 加入 PATH。
        exit /b 1
    )
)

pushd "%APP_DIR%"
if errorlevel 1 (
    echo 无法进入目录: %APP_DIR%
    exit /b 1
)

call npm install
if errorlevel 1 (
    popd
    exit /b 1
)

call npm run tauri dev
set "EXIT_CODE=%ERRORLEVEL%"

popd
exit /b %EXIT_CODE%
