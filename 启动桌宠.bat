@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PY=C:\Users\asdff\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\pythonw.exe
if not exist "%PY%" set PY=pythonw
start "" "%PY%" "%~dp0app.py"
