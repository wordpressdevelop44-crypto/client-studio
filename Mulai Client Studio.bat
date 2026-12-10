@echo off
title Client Studio
cd /d "%~dp0"
start "" http://127.0.0.1:3838
python server.py
pause
