@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (set "PY=py -3") else (set "PY=python")
%PY% -m pip install --upgrade yt-dlp
%PY% -c "import yt_dlp; print('yt-dlp:', yt_dlp.version.__version__)"
pause
