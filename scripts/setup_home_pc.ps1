<#
.SYNOPSIS
  한국 Windows PC에 새마을금고 금리 크롤링 환경을 구축하고,
  PC가 켜져 있는 동안에만 Antigravity 웹/모바일(Remote Control)에 자동 연결되도록 1회 설정합니다.

.DESCRIPTION
  * PC를 24시간 켜둘 필요가 없습니다. 평소에는 꺼두셔도 되며,
    PC를 켜서 로그인하면 자동으로 백그라운드 연결되어 외부(antigravity.google.com)에서
    금리 크롤링을 실행할 수 있습니다. (PC 앞에서는 바탕화면 아이콘 더블클릭으로도 실행 가능)

  수행 단계:
  1) 작업 저장소(kfcc-disclosure-dashboard) 클론 또는 최신 pull
  2) Python 필수 패키지(requests, beautifulsoup4) 설치 + 1개 금고(세종 백제) 실시간 크롤링 동작 테스트
  3) 바탕화면 바로가기('새마을금고 금리 크롤링') 생성
  4) Antigravity CLI (agy) 설치 및 로그인
  5) PC 로그인 시 자동 연결되는 Remote Control 데몬 등록 (`home-pc`)
#>

param(
    [string]$DeviceName = "home-pc",
    [string]$WorkDir = "D:\work\kfcc-disclosure-dashboard",
    [string]$RepoUrl = "https://github.com/nemesiskjh/kfcc-disclosure-dashboard.git",
    [switch]$SkipRemoteControl,
    [switch]$SkipTestCrawl
)

# Windows PowerShell 5.1 호환: TLS 1.2 강제 및 native 명령 stderr 오탐 방지
try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 -bor [Net.ServicePointManager]::SecurityProtocol
} catch {}
$ErrorActionPreference = "Continue"

function Write-Step($msg) {
    Write-Host ""
    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host " $msg" -ForegroundColor Cyan
    Write-Host "============================================================" -ForegroundColor Cyan
}

function Assert-LastExit($stepName) {
    if ($LASTEXITCODE -ne 0) {
        throw "[$stepName] 실행 중 오류가 발생했습니다 (종료 코드: $LASTEXITCODE)."
    }
}

# 권한 상태 안내
$isAdmin = ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator
)
if ($isAdmin) {
    Write-Host "[권한 확인] 관리자 권한으로 실행 중입니다. (부팅 직후 로그인 전부터 자동 연결 가능)" -ForegroundColor Green
} else {
    Write-Host "[권한 확인] 일반 사용자 권한으로 실행 중입니다. (Windows 로그인 후 자동 연결 - PC를 수시로 끄고 켜는 환경에 적합)" -ForegroundColor Yellow
}

# 1. Git 저장소 클론 / 최신화
Write-Step "1/5 새마을금고 대시보드 저장소 준비 ($WorkDir)"
$parentDir = Split-Path -Parent $WorkDir
if (-not (Test-Path $parentDir)) {
    New-Item -ItemType Directory -Path $parentDir -Force | Out-Null
}

if (Get-Command git -ErrorAction SilentlyContinue) {
    if (Test-Path (Join-Path $WorkDir ".git")) {
        Write-Host "기존 저장소를 최신 상태로 업데이트합니다 (git pull)..."
        & git -C $WorkDir pull --ff-only
        Assert-LastExit "git pull"
    } else {
        Write-Host "저장소를 클론합니다: $RepoUrl -> $WorkDir"
        & git clone $RepoUrl $WorkDir
        Assert-LastExit "git clone"
    }
    Write-Host "작업 폴더 준비 완료: $WorkDir" -ForegroundColor Green
} else {
    Write-Host "[안내] git이 설치되어 있지 않습니다. GitHub ZIP을 내려받아 폴더를 구성합니다..." -ForegroundColor Yellow
    $zipPath = Join-Path $env:TEMP "kfcc-dashboard.zip"
    $extractDir = Join-Path $env:TEMP "kfcc-dashboard-extract"
    Invoke-WebRequest -UseBasicParsing -Uri "https://github.com/nemesiskjh/kfcc-disclosure-dashboard/archive/refs/heads/main.zip" -OutFile $zipPath
    if (Test-Path $extractDir) { Remove-Item $extractDir -Recurse -Force }
    Expand-Archive -Path $zipPath -DestinationPath $extractDir -Force
    if (-not (Test-Path $WorkDir)) { New-Item -ItemType Directory -Path $WorkDir -Force | Out-Null }
    Copy-Item -Path (Join-Path $extractDir "kfcc-disclosure-dashboard-main\*") -Destination $WorkDir -Recurse -Force
    Write-Host "ZIP 압축 해제 완료: $WorkDir" -ForegroundColor Green
    Write-Host "(참고: GitHub 자동 푸시(--push)를 쓰려면 Git for Windows 설치가 필요합니다: https://git-scm.com/download/win)" -ForegroundColor Yellow
}

# 2. Python 및 필수 패키지 설치 + 실시간 크롤링 테스트
Write-Step "2/5 Python 크롤러 패키지 설치 및 실시간 동작 테스트"
$pythonCandidates = @()
foreach ($cmdName in @("python", "py", "python3")) {
    Get-Command $cmdName -All -ErrorAction SilentlyContinue | ForEach-Object {
        if ($_.Source -and ($_.Source -notlike "*\WindowsApps\*")) {
            $pythonCandidates += $_.Source
        }
    }
}
$searchRoots = @(
    (Join-Path $env:LOCALAPPDATA "Programs\Python\Python*\python.exe"),
    "C:\Python*\python.exe",
    (Join-Path $env:USERPROFILE "anaconda3\python.exe"),
    (Join-Path $env:USERPROFILE "miniconda3\python.exe"),
    "C:\ProgramData\anaconda3\python.exe",
    "C:\ProgramData\miniconda3\python.exe"
)
foreach ($pattern in $searchRoots) {
    Get-Item $pattern -ErrorAction SilentlyContinue | ForEach-Object {
        $pythonCandidates += $_.FullName
    }
}

$pythonCmd = $null
foreach ($cand in ($pythonCandidates | Select-Object -Unique)) {
    & $cand -c "import sys; print(sys.executable)" *> $null
    if ($LASTEXITCODE -eq 0) {
        $pythonCmd = $cand
        break
    }
}
if (-not $pythonCmd) {
    throw "실행 가능한 Python을 찾지 못했습니다. (WindowsApps 스토어 더미 제외) Python 3.10+를 설치해 주세요."
}
Write-Host "사용할 Python: $pythonCmd" -ForegroundColor Green

& $pythonCmd -m pip install --upgrade requests beautifulsoup4
Assert-LastExit "pip install"
Write-Host "패키지 설치 완료 (requests, beautifulsoup4)" -ForegroundColor Green

if (-not $SkipTestCrawl) {
    Write-Host "이 PC에서 kfcc.co.kr 금리 크롤링이 정상 동작하는지 1개 금고(세종 백제)로 테스트합니다..."
    $env:PYTHONUTF8 = "1"
    $env:PYTHONIOENCODING = "utf-8"
    $testCsv = Join-Path $env:TEMP "mg_crawl_smoke_test.csv"
    if (Test-Path $testCsv) { Remove-Item $testCsv -Force }
    $crawlerScript = Join-Path $WorkDir "scripts\crawl_mg_rates.py"
    & $pythonCmd $crawlerScript --regions "세종" --keywords "백제" --delay 0.2 --out $testCsv
    Assert-LastExit "크롤링 동작 테스트"
    if ((Test-Path $testCsv) -and ((Get-Content $testCsv -Encoding UTF8).Count -ge 2)) {
        Write-Host "[OK] 크롤링 동작 테스트 통과! (실제 새마을금고 금리 수집 확인됨)" -ForegroundColor Green
        Get-Content $testCsv -Encoding UTF8 | Select-Object -First 2 | ForEach-Object { Write-Host "   $_" -ForegroundColor Gray }
        Remove-Item $testCsv -Force
    } else {
        Write-Host "[경고] 테스트 CSV가 비어 있습니다. 네트워크 연결 상태를 확인해 주세요." -ForegroundColor Yellow
    }
}

# 3. 바탕화면 더블클릭 바로가기 생성
Write-Step "3/5 바탕화면 바로가기 생성 (PC 앞 원클릭 실행용)"
try {
    $desktop = [Environment]::GetFolderPath("Desktop")
    $shortcutPath = Join-Path $desktop "새마을금고 금리 크롤링.lnk"
    $wsh = New-Object -ComObject WScript.Shell
    $sc = $wsh.CreateShortcut($shortcutPath)
    $sc.TargetPath = Join-Path $WorkDir "update_mg_rates.bat"
    $sc.WorkingDirectory = $WorkDir
    $sc.Description = "새마을금고 전국 예금이율 크롤링 및 GitHub 웹 대시보드 자동 갱신"
    $sc.Save()
    Write-Host "바탕화면 바로가기 생성 완료: $shortcutPath" -ForegroundColor Green
} catch {
    Write-Host "[참고] 바탕화면 바로가기 생성을 건너뛰었습니다. ($WorkDir\update_mg_rates.bat 직접 실행 가능)" -ForegroundColor Yellow
}

if (-not $SkipRemoteControl) {
    # 4. Antigravity CLI (agy) 설치 및 로그인
    Write-Step "4/5 Antigravity CLI (agy) 설치 및 계정 로그인"
    $agyBin = Join-Path $env:LOCALAPPDATA "agy\bin"
    if ((Test-Path $agyBin) -and ($env:Path -notlike "*$agyBin*")) {
        $env:Path = "$agyBin;$env:Path"
    }

    if (-not (Get-Command agy -ErrorAction SilentlyContinue)) {
        Write-Host "agy CLI 공식 설치 스크립트를 실행합니다..."
        irm https://antigravity.google/cli/install.ps1 | iex
        if ((Test-Path $agyBin) -and ($env:Path -notlike "*$agyBin*")) {
            $env:Path = "$agyBin;$env:Path"
        }
    }

    if (-not (Get-Command agy -ErrorAction SilentlyContinue)) {
        throw "agy 설치 후에도 PATH에서 찾을 수 없습니다. 새 PowerShell 창에서 다시 실행해 주세요."
    }
    Write-Host "agy 위치: $((Get-Command agy).Source)" -ForegroundColor Green

    & agy login --status *> $null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "브라우저가 열리면 Antigravity 웹앱과 동일한 구글 계정(nemesiskjh@gmail.com)으로 로그인해 주세요." -ForegroundColor Yellow
        & agy login
        Assert-LastExit "agy login"
    } else {
        Write-Host "이미 Antigravity 계정에 로그인되어 있습니다." -ForegroundColor Green
    }

    # 5. PC가 켜져 있을 때만 자동 연결되는 Remote Control 데몬 등록
    Write-Step "5/5 Remote Control 자동 연결 등록 (이름: $DeviceName)"
    & agy remote-control start --name $DeviceName
    Assert-LastExit "agy remote-control start"
    Start-Sleep -Seconds 2
    & agy remote-control status
} else {
    Write-Step "4~5/5 Remote Control 설정 생략 (-SkipRemoteControl 지정됨)"
}

Write-Host ""
Write-Host "============================================================" -ForegroundColor Green
Write-Host " 이 PC의 새마을금고 금리 크롤링 환경 설정 및 테스트 완료!" -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Green
Write-Host "평소에는 PC를 꺼두셔도 되며, 프로젝트/시트 대화는 기존 Remote(클라우드)에서 계속 사용하시면 됩니다."
Write-Host ""
Write-Host "[금리 업데이트 방법]" -ForegroundColor Cyan
Write-Host "  1) PC 앞에서: 바탕화면 [새마을금고 금리 크롤링] 아이콘 더블클릭"
Write-Host "  2) 외부 웹/모바일: https://antigravity.google.com -> [$DeviceName] 선택 -> '최신 금리 크롤링해줘'"
Write-Host "  3) 구글 시트 동기화: 기존 Remote(클라우드) 대화창에서 '최신 금리 구글 시트에도 반영해줘'"
Write-Host ""
