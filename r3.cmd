@echo off
setlocal
cd /d "%~dp0"
if /I "%~1"=="suite" (
    python.exe -B -X utf8 src\runner\suite.py %2
    exit /b
)
if /I "%~1"=="build" (
    python.exe -B -X utf8 src\runner\build.py
    exit /b
)
if /I "%~1"=="review" (
    python.exe -B -X utf8 src\runner\review.py
    exit /b
)
if /I "%~1"=="test" (
    python.exe -B -X utf8 -m unittest discover -s tests -v
    exit /b
)
if "%~1"=="" (
    python.exe -B -X utf8 src\runner\run.py west west-deflect north north-deflect
) else (
    python.exe -B -X utf8 src\runner\run.py %*
)
exit /b %ERRORLEVEL%
