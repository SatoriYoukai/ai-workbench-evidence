@echo off
chcp 65001 >nul
cd /d "%~dp0"
python -IB -X utf8 "%~dp0verify_pairs.py"
set status=%errorlevel%
pause
exit /b %status%
