<#
.SYNOPSIS
  한국 Windows PC를 부팅 시 Antigravity Remote Control에 자동 연결하고,
  외부 웹/모바일(antigravity.google.com)에서 새마을금고 금리 크롤링을 실행할 수 있도록 1회 설정합니다.

.DESCRIPTION
  1) Antigravity CLI (agy) 설치 확인 및 자동 설치
  2) Python 필수 패키지(requests, beautifulsoup4) 설치
  3) 작업 저장소(kfcc-disclosure-dashboard) 클론 또는 최신 pull
  4) Antigravity 계정 로그인 (agy login)
  5) 부팅 시 자동 실행되는 Windows 예약 작업(Scheduled Task)으로 Remote Control 데몬 등록
     (`agy remote-control start --name "home-pc"`)

.NOTES
  * Windows 로그인 전(부팅 직후)에도 자동 연결되려면 반드시 [관리자 권한 PowerShell]에서 실행하세요.
  * 실행 예:
      Set-ExecutionPolicy -Scope Process Bypass -Force
      .\setup_home_pc.ps1
#>

param(
    [string]$DeviceName = "home-pc",
    [string]$WorkDir = "D:\work\kfcc-disclosure-dashboard",
    [string]$RepoUrl = "https://github.com/nemesiskjh/kfcc-disclosure-dashboard.git"
)

$ErrorActionPreference = "Stop"

function Write-Step($msg) {
    Write-Host ""
    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host " $msg" -ForegroundColor Cyan
    Write-Host "============================================================" -ForegroundColor Cyan
}

# 0. 관리자 권한 확인
$isAdmin = ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator
)
if (-not $isAdmin) {
    Write-Host ""
    Write-Host "[경고] 현재 일반 권한 PowerShell에서 실행 중입니다." -ForegroundColor Yellow
    Write-Host "       부팅 직후(Windows 로그인 전)에도 자동 연결되려면" -ForegroundColor Yellow
    Write-Host "       PowerShell을 '관리자 권한으로 실행' 후 다시 실행하는 것을 강력히 권장합니다." -ForegroundColor Yellow
    Write-Host "       (일반 권한으로 진행하면 Windows 로그인 후에만 자동 연결됩니다.)" -ForegroundColor Yellow
    $ans = Read-Host "그대로 계속 진행하시겠습니까? (y/N)"
    if ($ans -notin @("y", "Y")) {
        Write-Host "중단되었습니다. 관리자 권한 PowerShell에서 다시 실행해 주세요."
        exit 1
    }
}

# 1. Antigravity CLI (agy) 설치
Write-Step "1/5 Antigravity CLI (agy) 확인 및 설치"
$agyBin = Join-Path $env:LOCALAPPDATA "agy\bin"
if (Test-Path $agyBin) {
    if ($env:Path -notlike "*$agyBin*") {
        $env:Path = "$agyBin;$env:Path"
    }
}

if (-not (Get-Command agy -ErrorAction SilentlyContinue)) {
    Write-Host "agy CLI가 설치되어 있지 않습니다. 공식 설치 스크립트를 실행합니다..."
    irm https://antigravity.google/cli/install.ps1 | iex
    if ((Test-Path $agyBin) -and ($env:Path -notlike "*$agyBin*")) {
        $env:Path = "$agyBin;$env:Path"
    }
}

if (-not (Get-Command agy -ErrorAction SilentlyContinue)) {
    throw "agy 설치 후에도 PATH에서 찾을 수 없습니다. PowerShell 창을 새로 연 뒤 다시 실행해 주세요."
}
Write-Host "agy 위치: $((Get-Command agy).Source)" -ForegroundColor Green

# 2. Python 및 필수 패키지 설치
Write-Step "2/5 Python 크롤러 필수 패키지 설치 (requests, beautifulsoup4)"
$pythonCmd = $null
if (Get-Command python -ErrorAction SilentlyContinue) {
    $pythonCmd = "python"
} elseif (Get-Command py -ErrorAction SilentlyContinue) {
    $pythonCmd = "py"
} else {
    Write-Host "[경고] Python이 PATH에서 발견되지 않았습니다. Python 3.10+ 설치 후 'pip install requests beautifulsoup4'를 실행해 주세요." -ForegroundColor Yellow
}

if ($pythonCmd) {
    & $pythonCmd -m pip install --upgrade requests beautifulsoup4
    Write-Host "Python 패키지 설치 완료!" -ForegroundColor Green
}

# 3. Git 저장소 클론 / 최신화
Write-Step "3/5 새마을금고 대시보드 저장소 준비 ($WorkDir)"
$parentDir = Split-Path -Parent $WorkDir
if (-not (Test-Path $parentDir)) {
    New-Item -ItemType Directory -Path $parentDir -Force | Out-Null
}

if (Get-Command git -ErrorAction SilentlyContinue) {
    if (Test-Path (Join-Path $WorkDir ".git")) {
        Write-Host "기존 저장소를 최신 상태로 업데이트합니다 (git pull)..."
        git -C $WorkDir pull --ff-only
    } else {
        Write-Host "저장소를 클론합니다: $RepoUrl -> $WorkDir"
        git clone $RepoUrl $WorkDir
    }
    Write-Host "작업 폴더 준비 완료: $WorkDir" -ForegroundColor Green
} else {
    Write-Host "[경고] git이 설치되어 있지 않습니다. GitHub 자동 푸시를 쓰려면 Git for Windows(https://git-scm.com/download/win)를 설치해 주세요." -ForegroundColor Yellow
}

# 4. Antigravity 로그인 확인
Write-Step "4/5 Antigravity 계정 로그인 확인"
$loggedIn = $false
try {
    & agy login --status | Out-Null
    if ($LASTEXITCODE -eq 0) { $loggedIn = $true }
} catch {
    $loggedIn = $false
}

if (-not $loggedIn) {
    Write-Host "브라우저가 열리면 antigravity.google.com과 동일한 구글 계정(nemesiskjh@gmail.com)으로 로그인해 주세요." -ForegroundColor Yellow
    & agy login
} else {
    Write-Host "이미 Antigravity에 로그인되어 있습니다." -ForegroundColor Green
}

# 5. Remote Control 백그라운드 데몬 등록 (부팅 시 자동 시작)
Write-Step "5/5 Remote Control 부팅 자동 연결 등록 (이름: $DeviceName)"
& agy remote-control start --name $DeviceName
Start-Sleep -Seconds 2
& agy remote-control status

Write-Host ""
Write-Host "============================================================" -ForegroundColor Green
Write-Host " 설정이 완료되었습니다!" -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Green
Write-Host "1) 이 PC가 켜지면 별도 창 없이 백그라운드에서 Antigravity에 자동 연결됩니다."
Write-Host "2) 외부 PC/모바일에서 https://antigravity.google.com 접속 후:"
Write-Host "   - 좌측 사이드바 하단(또는 모바일 상단) 인스턴스 전환기에서 [$DeviceName] 선택"
Write-Host "   - 작업 폴더 [$WorkDir] 열기"
Write-Host "   - '최신 금리 크롤링해서 대시보드 업데이트해줘' 라고 입력!"
Write-Host ""
Write-Host "[권장 추가 설정]" -ForegroundColor Yellow
Write-Host " - PC가 절전 모드로 들어가면 연결이 끊깁니다."
Write-Host "   Windows 설정 > 시스템 > 전원 및 배터리 > 절전: '안 함'으로 설정해 두세요."
Write-Host " - GitHub 자동 푸시(--push)를 처음 쓰실 때 Git 자격 증명(GitHub 로그인)을 1회 완료해 두세요."
Write-Host "   (명령어: cd $WorkDir ; git push --dry-run)"
Write-Host ""
