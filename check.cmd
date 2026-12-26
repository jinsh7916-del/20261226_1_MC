@echo off
setlocal
python.exe -B -X utf8 -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
if errorlevel 1 goto missing
python.exe -B -X utf8 "%~dp0src\check.py"
set "result=%errorlevel%"
goto finish
:missing
echo Python 3.11+ required. See START.html.
set "result=2"
:finish
echo.
if /i not "%~1"=="--no-pause" pause
exit /b %result%
