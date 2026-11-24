@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "LOG=%~dp0start.log"
echo [%date% %time%] begin > "%LOG%"
set "PYW=D:\Deepseek Harness\resources\runtime\primary-runtime\dependencies\python\pythonw.exe"
if not exist "%PYW%" set "PYW=%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe"
if not exist "%PYW%" goto nopy
echo pythonw=%PYW%>> "%LOG%"
"%PYW%" "%~dp0launch.py"
if errorlevel 1 goto fail
exit /b 0

:fail
echo 启动失败，日志在 start.log
pause
exit /b 1

:nopy
echo 没找到 pythonw.exe
pause
exit /b 1
