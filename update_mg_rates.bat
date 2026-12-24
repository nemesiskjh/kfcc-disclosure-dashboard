@echo off
setlocal
title KFCC MG Rate Crawler and Publisher
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"

echo ============================================================
echo  KFCC MG Rate Crawler + Dashboard Auto Publish
echo  Folder: %CD%
echo ============================================================
echo.

where git >nul 2>&1
if %ERRORLEVEL%==0 (
    echo [0/3] Syncing latest repository (git pull)...
    git pull --ff-only
    echo.
)

set PY_CMD=python
where python >nul 2>&1
if not %ERRORLEVEL%==0 (
    where py >nul 2>&1
    if %ERRORLEVEL%==0 (
        set PY_CMD=py
    ) else (
        echo [ERROR] Python is not installed or not in PATH.
        pause
        exit /b 1
    )
)

%PY_CMD% scripts\run_local_crawl_and_publish.py --push %*
set EXIT_CODE=%ERRORLEVEL%

echo.
if %EXIT_CODE%==0 (
    echo ============================================================
    echo  DONE! GitHub Pages will update in 1-2 minutes.
    echo  URL: https://nemesiskjh.github.io/kfcc-disclosure-dashboard/
    echo ============================================================
) else (
    echo [ERROR] Script exited with code %EXIT_CODE%.
)
echo.
pause
exit /b %EXIT_CODE%
