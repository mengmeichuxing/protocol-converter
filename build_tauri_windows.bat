@echo off
setlocal

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build_tauri_windows.ps1" %*
exit /b %ERRORLEVEL%
