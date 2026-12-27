@echo off
title jstMyRB
cd /d "%~dp0"
python -c "import fastapi, uvicorn, jinja2" 2>nul || python -m pip install -r requirements.txt
python run.py
if errorlevel 1 pause
