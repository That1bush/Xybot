@echo off
title Xybot
cd /d "%~dp0"
if not exist .venv (
    py -m venv .venv
)
call .venv\Scripts\activate
py -m pip install --upgrade pip
py -m pip install -r requirements.txt
echo.
echo Starting Xybot...
echo Open http://127.0.0.1:5000 in your browser.
echo Keep this window open while using Xybot.
echo.
py app.py
pause
