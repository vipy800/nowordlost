@echo off
chcp 65001 >nul
cd /d "%~dp0"

set "PY="
if exist "%~dp0runtime\python.exe" set "PY=%~dp0runtime\python.exe"
if not defined PY if exist "%~dp0.venv\Scripts\python.exe" set "PY=%~dp0.venv\Scripts\python.exe"
if not defined PY if exist "C:\Python\python.exe" set "PY=C:\Python\python.exe"
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
if not defined PY for /f "delims=" %%I in ('where python 2^>nul') do (
  echo %%I|findstr /i /c:"WindowsApps" /c:"sandbox_runtime" >nul
  if errorlevel 1 if not defined PY set "PY=%%I"
)
if not defined PY goto nopy

"%PY%" "%~dp0main.py" --cli %*
echo.
pause
exit /b 0

:nopy
echo 没有找到 Python，请先双击「安装依赖.bat」按提示操作。
pause