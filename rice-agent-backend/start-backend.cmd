@echo off
cd /d "%~dp0"
".venv-baseline\Scripts\python.exe" -m uvicorn app.main:app --reload --host 127.0.0.1 --port 57194
