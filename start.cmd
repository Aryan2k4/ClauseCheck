@echo off
setlocal
cd /d "%~dp0"
python configure.py || goto error
docker info >nul 2>nul
if errorlevel 1 goto portable
docker compose up -d --build --wait --wait-timeout 240 || goto error
echo Open the CC_ORIGIN from .env in your browser.
pause
exit /b 0
:portable
echo Starting the separate local SQLite edition.
if not exist .venv\Scripts\python.exe python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt || goto error
.venv\Scripts\python.exe fetch_models.py || goto error
.venv\Scripts\python.exe run_local.py || goto error
exit /b 0
:error
echo See README.md for setup help.
pause
exit /b 1
