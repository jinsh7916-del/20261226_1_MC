@echo off
setlocal
cd /d "%~dp0"
if /I "%~1"=="replay" (
    python.exe -B -X utf8 src\tas\main.py run
    exit /b
)
if /I "%~1"=="shore" (
    python.exe -B -X utf8 src\tas\main.py run --file tas\shore.json --label shore
    exit /b
)
if /I "%~1"=="edit" (
    python.exe -B -X utf8 src\tas\edit.py %2 %3 %4 %5 %6 %7
    exit /b
)
if /I "%~1"=="verify" (
    python.exe -B -X utf8 src\tas\verify_run.py %2 --file tas\main.json --full
    exit /b
)
python.exe -B -X utf8 src\tas\desk.py %*
exit /b %ERRORLEVEL%
