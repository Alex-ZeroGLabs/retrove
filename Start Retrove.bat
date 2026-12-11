@echo off
rem Retrove for Windows: double-click this file to start.
cd /d "%~dp0"
where py >nul 2>nul && (py -3 retrove.py %* & goto :eof)
where python >nul 2>nul && (python retrove.py %* & goto :eof)
echo Retrove needs Python 3. Opening the download page...
start "" "https://www.python.org/downloads/windows/"
pause
