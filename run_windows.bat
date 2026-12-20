@echo off
setlocal
cd /d "%~dp0"
title E FUN - Local server
if exist "dist\EFUN.exe" (
  start "E FUN" "dist\EFUN.exe"
  exit /b 0
)
if exist "EFUN.exe" (
  start "E FUN" "%~dp0EFUN.exe"
  exit /b 0
)
if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment...
  py -3.12 -m venv .venv
  if errorlevel 1 goto no_python
)
call ".venv\Scripts\activate.bat"
python -m pip install -r requirements.txt
if errorlevel 1 goto failed
python launcher.py
exit /b 0
:no_python
echo Python 3.12 was not found. Run Build_EFUN_EXE.bat on a Windows machine with Python 3.12 installed to create EFUN.exe.
pause
exit /b 1
:failed
echo Could not install dependencies or start E FUN.
pause
exit /b 1
