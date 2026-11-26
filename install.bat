@echo off
chcp 65001 >nul
title Maps Leads Scraper - Installer
cd /d "%~dp0"
echo ==============================================
echo   Installing everything needed - one time only
echo ==============================================
echo.
py --version >nul 2>&1
if errorlevel 1 goto nopython

echo [1/4] Upgrading pip...
py -m pip install -q --upgrade pip --no-warn-script-location
echo.
echo [2/4] Installing the scraping engine and its modules...
py -m pip install -q -U -r requirements.txt --no-warn-script-location
if errorlevel 1 goto failed
echo.
echo [3/4] Downloading the browser Chromium...
py -m playwright install chromium
if errorlevel 1 goto failed
echo.
echo [4/4] Checking the installation...
py -c "import crawl4ai, playwright, tkinter; print('All modules are OK')"
if errorlevel 1 goto failed
echo.
echo ==============================================
echo   Installation complete.
echo ==============================================
set /p RUN=Start the GUI now? Type y or n: 
if /i "%RUN%"=="y" py gui.py
goto end

:nopython
echo Python was not found.
echo Install Python 3.10 or newer from https://www.python.org/downloads/
echo During setup tick "Add Python to PATH", then run this file again.
goto end

:failed
echo.
echo Something went wrong. Check your internet connection and run this file again.
echo If it still fails, send a screenshot of this window.

:end
echo.
pause
