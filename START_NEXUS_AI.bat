@echo off
setlocal
cd /d "%~dp0"
title NEXUS AI Enterprise v2.5.6

echo.
echo  =========================================================
echo     NEXUS AI  -  INTELLIGENT SUPPORT OPERATIONS
echo     ENTERPRISE BUILD v2.5.6  ^|  13 NAVIGATION MODULES
echo  =========================================================
echo.
echo  Project folder: %CD%
echo.
if not exist "app.py" (
    echo [ERROR] app.py was not found. Extract the complete ZIP first.
    pause
    exit /b 1
)
findstr /C:"Enterprise build" app.py >nul
if errorlevel 1 (
    echo [WARNING] This does not appear to be the latest NEXUS AI build.
    echo Please run START_NEXUS_AI.bat from the NEXUS AI v2.5.6 project folder.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [NEXUS AI] Creating an isolated Python environment...
    py -3.12 -m venv .venv 2>nul
    if errorlevel 1 py -3.13 -m venv .venv 2>nul
    if errorlevel 1 python -m venv .venv
)
if not exist ".venv\Scripts\python.exe" (
    echo Could not create the Python environment.
    echo Install Python 3.12 or 3.13 from https://www.python.org/downloads/ and try again.
    pause
    exit /b 1
)

echo [NEXUS AI] Installing or checking project dependencies...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo Dependency installation failed. Check your internet connection and Python version.
    pause
    exit /b 1
)

echo.
echo [NEXUS AI] Starting Enterprise Command Centre...
echo [NEXUS AI] You should see "Enterprise build v2.5.6" in the sidebar.
echo.
".venv\Scripts\python.exe" -m streamlit run app.py
pause
