@echo off
chcp 65001 >nul
cd /d "%~dp0"
if "%~1"=="" (
  set /p CSVFILE=Paste the path to the Maps CSV file: 
) else (
  set CSVFILE=%~1
)
set CSVFILE=%CSVFILE:"=%
py enrich.py "%CSVFILE%"
pause
