@echo off
setlocal
cd /d "%~dp0"
python.exe -B -X utf8 src\tas\line.py %*
exit /b %ERRORLEVEL%
