@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" host\ble_game.py %*
if errorlevel 1 pause
