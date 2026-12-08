@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================
echo   一字不落 NoWordLost - 上传到 GitHub
echo ============================================
echo.

where git >nul 2>nul
if errorlevel 1 (
    echo [X] 没找到 git，请先安装 https://git-scm.com/download/win
    pause
    exit /b 1
)

git remote get-url origin >nul 2>nul
if errorlevel 1 (
    git remote add origin https://github.com/vipy800/nowordlost.git
)

echo 正在连接 GitHub，第一次会弹出登录窗口，
echo 在浏览器里点「Authorize / 授权」即可，之后就不用再登了。
echo.
git push -u origin main
if errorlevel 1 (
    echo.
    echo [X] 上传失败。常见原因：
    echo     1. 没登录成功 - 重新双击本脚本再试一次
    echo     2. 分支名不一致 - 执行 git branch -M main 后重试
    echo     3. 仓库里已有文件 - 执行 git pull --rebase origin main 后重试
    pause
    exit /b 1
)
echo.
echo [OK] 上传完成：https://github.com/vipy800/nowordlost
pause