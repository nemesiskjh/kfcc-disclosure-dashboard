@echo off
setlocal
title KFCC MG Rate Crawler Setup
echo ============================================================
echo  KFCC MG Rate Crawler - Auto Setup and Live Crawl Test
echo ============================================================
echo.
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "try { $ProgressPreference='SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; $p=Join-Path $env:TEMP 'setup_home_pc.ps1'; $u='https://raw.githubusercontent.com/nemesiskjh/kfcc-disclosure-dashboard/main/scripts/setup_home_pc.ps1?ts='+(Get-Date -Format 'yyyyMMddHHmmss'); Write-Host ('Downloading setup script -> ' + $p); Invoke-WebRequest -UseBasicParsing -Uri $u -OutFile $p; $len=(Get-Item $p).Length; Write-Host ('Downloaded size: ' + $len + ' bytes'); if ($len -lt 500) { throw 'Downloaded setup script is too small.' }; & $p } catch { Write-Host ('[ERROR] ' + $_.Exception.Message) -ForegroundColor Red; exit 1 }"
echo.
echo ============================================================
echo  Finished (Exit Code: %ERRORLEVEL%)
echo ============================================================
pause
