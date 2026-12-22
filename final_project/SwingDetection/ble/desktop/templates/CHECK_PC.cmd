@echo off
setlocal
cd /d "%~dp0"
"%~dp0runtime\python.exe" -X utf8 -B "%~dp0check_pc.py" %*
pause
