@echo off
chcp 65001 >nul
cd /d "%~dp0"
python -IB -X utf8 "%~dp0recheck.py"
set status=%errorlevel%
pause
exit /b %status%
