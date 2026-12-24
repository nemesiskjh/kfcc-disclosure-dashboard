@echo off
setlocal
title KFCC MG Rate Crawler Setup
echo ============================================================
echo  KFCC MG Rate Crawler - Auto Setup and Live Crawl Test
echo ============================================================
echo.
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "try { $ProgressPreference='SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; $p=Join-Path $env:TEMP 'setup_home_pc.ps1'; Write-Host ('Downloading setup script -> ' + $p); Invoke-WebRequest -UseBasicParsing -Uri 'https://raw.githubusercontent.com/nemesiskjh/kfcc-disclosure-dashboard/main/scripts/setup_home_pc.ps1' -OutFile $p; & $p } catch { Write-Host ('[ERROR] ' + $_.Exception.Message) -ForegroundColor Red; exit 1 }"
echo.
echo ============================================================
echo  Finished (Exit Code: %ERRORLEVEL%)
echo ============================================================
pause
