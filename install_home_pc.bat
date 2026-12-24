@echo off
chcp 65001 >nul
setlocal
echo ============================================================
echo  새마을금고 금리 크롤링 환경 1회 자동 설치 + 동작 테스트
echo ============================================================
echo.
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -UseBasicParsing -Uri 'https://raw.githubusercontent.com/nemesiskjh/kfcc-disclosure-dashboard/main/scripts/setup_home_pc.ps1' -OutFile \"$env:TEMP\setup_home_pc.ps1\"; & \"$env:TEMP\setup_home_pc.ps1\""
echo.
echo 창을 닫으려면 아무 키나 누르세요...
pause >nul
