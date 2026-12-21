@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem pythonw keeps the console window out of the way; if the GUI cannot start,
rem the second line runs it again with python.exe so the error is visible.
pythonw gui.py
if errorlevel 1 (
    echo.
    echo The GUI did not start with pythonw. Running it with python.exe to show the error:
    echo.
    python gui.py
    pause
)
