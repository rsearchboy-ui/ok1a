@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (set "PY=py -3") else (set "PY=python")
echo Using Python launcher: %PY%
%PY% --version
if errorlevel 1 goto :python_error
%PY% -m pip install --upgrade pip
if errorlevel 1 goto :install_error
%PY% -m pip install --upgrade -r requirements.txt
if errorlevel 1 goto :install_error
if not exist downloads mkdir downloads
if not exist data mkdir data
echo.
echo Installation complete. yt-dlp is installed in the same Python used by this launcher.
echo FFmpeg is optional but recommended for MP3 extraction and merging.
pause
exit /b 0
:python_error
echo Python 3 was not found. Install Python 3.10+ and enable Add Python to PATH.
pause
exit /b 1
:install_error
echo Dependency installation failed. Check internet connectivity and run this file again.
pause
exit /b 1
