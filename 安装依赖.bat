@echo off
chcp 65001 >nul
cd /d "%~dp0"
setlocal enabledelayedexpansion

rem 找一个可用的 Python（便携版 → 虚拟环境 → 常见安装位置 → 系统 PATH）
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

rem 已内置便携运行时（runtime 目录）：依赖齐了就不用再装，直接体检
if exist "%~dp0runtime\python.exe" (
  echo 检测到内置 Python 运行环境，无需安装依赖，直接做一次体检。
  goto doctor
)

echo 使用的 Python：!PY!
!PY! -V
echo.
echo [1/3] 升级 pip ...
!PY! -m pip install --upgrade pip -i https://pypi.tuna.tsinghua.edu.cn/simple --disable-pip-version-check

echo.
echo [2/3] 安装运行依赖（约 300 MB，首次需要几分钟）...
!PY! -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple --disable-pip-version-check
if errorlevel 1 (
  echo 清华镜像失败，改用阿里云镜像重试 ...
  !PY! -m pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple --disable-pip-version-check
)

echo.
echo [3/3] 安装 CUDA 运行库（有 NVIDIA 显卡才需要，失败可忽略，会以 CPU 运行）...
!PY! -m pip install nvidia-cublas-cu12 "nvidia-cudnn-cu12==9.*" -i https://pypi.tuna.tsinghua.edu.cn/simple --disable-pip-version-check

:doctor
echo.
echo ================= 环境自检 =================
!PY! "%~dp0main.py" --doctor
echo ============================================
echo.
echo 全部完成。双击「启动.bat」即可使用；有问题先看上面的自检结果。
pause
exit /b 0

:nopy
echo.
echo 没有找到 Python。
echo 请先安装 Python 3.11 或 3.12，安装时务必勾选 "Add python.exe to PATH"：
echo   https://www.python.org/downloads/windows/
start "" https://www.python.org/downloads/windows/
pause