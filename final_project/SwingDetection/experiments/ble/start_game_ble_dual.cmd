@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" host\ble_game.py --dual %*
if errorlevel 1 pause
