@echo off
setlocal
cd /d "%~dp0"
python -X utf8 -B main.py --demo
pause
