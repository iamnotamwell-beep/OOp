@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title E FUN - Build Windows executable

echo ============================================================
echo   E FUN - BUILD WINDOWS EXE
echo ============================================================
echo.
where py >nul 2>nul
if errorlevel 1 (
  echo Python Launcher was not found.
  echo Install Python 3.12 from https://www.python.org/downloads/windows/
  echo Make sure the Python Launcher is selected during installation.
  pause
  exit /b 1
)

if not exist ".build-venv\Scripts\python.exe" (
  echo Creating build environment...
  py -3.12 -m venv .build-venv
  if errorlevel 1 goto failed
)
call ".build-venv\Scripts\activate.bat"
echo Installing dependencies and PyInstaller...
python -m pip install --upgrade pip
if errorlevel 1 goto failed
python -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto failed

echo Building a single-file E FUN.exe...
python -m PyInstaller --noconfirm --clean --onefile --console --name EFUN ^
  --add-data "frontend;frontend" ^
  --collect-all uvicorn ^
  --collect-all fastapi ^
  --collect-all starlette ^
  --collect-all pydantic ^
  --collect-all multipart ^
  --collect-all httptools ^
  --collect-all websockets ^
  --collect-all watchfiles ^
  --hidden-import uvicorn.logging ^
  --hidden-import uvicorn.loops.auto ^
  --hidden-import uvicorn.protocols.http.auto ^
  --hidden-import uvicorn.lifespan.on ^
  launcher.py
if errorlevel 1 goto failed

echo.
echo BUILD COMPLETE!
echo Your executable is: dist\EFUN.exe
echo Copy EFUN.exe to a folder and double-click it to launch E FUN.
echo The database and uploads are stored in %%LOCALAPPDATA%%\EFUN.
pause
exit /b 0

:failed
echo.
echo BUILD FAILED. Check the error messages above.
pause
exit /b 1
