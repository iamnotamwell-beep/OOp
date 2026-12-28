@echo off
setlocal
cd /d "%~dp0"
if exist "dist\EFUN.exe" (
  start "E FUN" "dist\EFUN.exe"
  exit /b 0
)
if exist "EFUN.exe" (
  start "E FUN" "%~dp0EFUN.exe"
  exit /b 0
)
if not exist ".venv\Scripts\python.exe" (
  echo Creating Python environment...
  py -3.12 -m venv .venv
  if errorlevel 1 goto no_python
)
call ".venv\Scripts\activate.bat"
python -c "import fastapi, uvicorn, multipart" >nul 2>nul
if errorlevel 1 (
  echo Installing application dependencies...
  python -m pip install -r requirements.txt
  if errorlevel 1 goto install_failed
)
python launcher.py
exit /b 0
:install_failed
echo Dependency installation failed.
pause
exit /b 1
:no_python
echo Python 3.12 was not found. To build the one-file executable, run Build_EFUN_EXE.bat after installing Python 3.12.
pause
exit /b 1
