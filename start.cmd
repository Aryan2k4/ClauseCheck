@echo off
setlocal
cd /d "%~dp0"
python configure.py || goto error
docker info >nul 2>nul
if errorlevel 1 goto portable
docker compose up -d --build --wait --wait-timeout 240 || goto error
if not exist runtime mkdir runtime
docker compose cp app:/data/local.crt runtime/viewer.crt || goto error
docker compose -f compose.yaml -f deploy/desktop.yaml up -d --no-deps --force-recreate --wait --wait-timeout 90 viewer || goto error
echo Open http://127.0.0.1:8772/ on this computer.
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
