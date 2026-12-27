@echo off
cd /d "%~dp0"
python -c "import numpy" >nul 2>nul
if errorlevel 1 (
  echo Python 3 and NumPy are required. Install with: python -m pip install numpy
  pause
  exit /b 1
)
python -B PenetratorBot.py
if errorlevel 1 pause
