@echo off
cd /d "%~dp0"
"CameraManager\CameraManager.exe"
if errorlevel 1 pause
