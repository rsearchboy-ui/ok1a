@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (py -3 app.py --desktop) else (python app.py --desktop)
if errorlevel 1 (echo. & echo Startup failed. Run install.bat first. & pause)
