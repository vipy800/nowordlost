@echo off
chcp 65001 >nul
cd /d "%~dp0"

rem 找一个可用的无窗口 Python：便携版 → 虚拟环境 → 常见安装位置 → 系统 PATH
set "PYW="
if exist "%~dp0runtime\pythonw.exe" set "PYW=%~dp0runtime\pythonw.exe"
if not defined PYW if exist "%~dp0.venv\Scripts\pythonw.exe" set "PYW=%~dp0.venv\Scripts\pythonw.exe"
if not defined PYW if exist "C:\Python\pythonw.exe" set "PYW=C:\Python\pythonw.exe"
if not defined PYW if exist "%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe" set "PYW=%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe"
if not defined PYW if exist "%LOCALAPPDATA%\Programs\Python\Python311\pythonw.exe" set "PYW=%LOCALAPPDATA%\Programs\Python\Python311\pythonw.exe"
if not defined PYW for /f "delims=" %%I in ('where pythonw 2^>nul') do (
  echo %%I|findstr /i /c:"WindowsApps" /c:"sandbox_runtime" >nul
  if errorlevel 1 if not defined PYW set "PYW=%%I"
)
if not defined PYW for /f "delims=" %%I in ('where pyw 2^>nul') do (
  echo %%I|findstr /i /c:"WindowsApps" /c:"sandbox_runtime" >nul
  if errorlevel 1 if not defined PYW set "PYW=%%I"
)

if not defined PYW goto nopy
start "" "%PYW%" "%~dp0main.py"
exit /b 0

:nopy
echo.
echo 没有找到 Python。
echo 请先安装 Python 3.11 或 3.12，安装时务必勾选 "Add python.exe to PATH"：
echo   https://www.python.org/downloads/windows/
echo 装完再双击本文件；也可以先双击「安装依赖.bat」，它会给出更详细的提示。
echo.
start "" https://www.python.org/downloads/windows/
pause