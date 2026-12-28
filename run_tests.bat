@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Creating Python environment...
  py -3.12 -m venv .venv
  if errorlevel 1 goto failed
)
call ".venv\Scripts\activate.bat"
python -c "import pytest, httpx, fastapi, uvicorn, multipart" >nul 2>nul
if errorlevel 1 (
  echo Installing test dependencies...
  python -m pip install -r requirements-dev.txt
  if errorlevel 1 goto failed
)
python -m pytest -q
if errorlevel 1 goto failed
pause
exit /b 0
:failed
echo Test setup or execution failed.
pause
exit /b 1
