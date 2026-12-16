@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" live_plot.py --hand left --port 8003
if errorlevel 1 pause
