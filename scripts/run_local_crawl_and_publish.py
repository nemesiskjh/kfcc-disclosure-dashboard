#!/usr/bin/env python3
"""
한국 PC(로컬 환경)에서 한 번에 실행하는 올인원 금리 크롤링 · 병합 · 대시보드 갱신 · GitHub/Google 배포 스크립트.

Antigravity Remote Control로 집 PC(home-pc)에 원격 접속했을 때 이 스크립트 하나만 실행하면:
  0) (--no-pull 미지정 시) git pull --ff-only origin main 으로 최신 경영공시(건전성) 데이터를 먼저 동기화하고
  1) 새마을금고중앙회(kfcc.co.kr)에서 최신 정기예금/모바일 우대예금 금리를 크롤링하고
  2) data/kfcc_202606_all.json & data/kfcc_202606_all.csv 에 병합하며
  3) index.html 웹 대시보드를 재생성하고
  4) (--push 옵션 시) GitHub main 브랜치에 커밋/푸시하여 GitHub Pages 공개 링크를 자동 갱신하며
  5) gsheets / gdrive CLI가 사용 가능한 환경에서는 Google Sheet와 Google Drive 백업까지 한 번에 동기화합니다.

사용 예:
  # 전국 전체 크롤링 + 대시보드 재생성 + GitHub Pages (+ 시트/드라이브) 원스톱 배포
  python scripts/run_local_crawl_and_publish.py --push

  # 특정 지역만 빠르게 부분 업데이트 (기존 타 지역 금리 유지)
  python scripts/run_local_crawl_and_publish.py --regions 서울 경기 --push

  # 이미 수집된 CSV로 대시보드 재생성 + 배포만 실행
  python scripts/run_local_crawl_and_publish.py --skip-crawl --rates-csv data/mg_rates_20261222.csv --push
"""

import argparse
import os
import shutil
import subprocess
import sys
from datetime import datetime

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS_DIR = os.path.join(REPO_DIR, "scripts")
DATA_DIR = os.path.join(REPO_DIR, "data")
CACHE_DIR = os.path.join(REPO_DIR, ".cache")
PAGES_URL = "https://nemesiskjh.github.io/kfcc-disclosure-dashboard/"
DRIVE_HTML_ID = "1ShUZ0co9ulfB_m8Vpe1gArOAKp4IMJND"
DRIVE_CSV_ID = "1P7wHnS0tPKesYGAWQWj7AHZ0lGoq4RWB"


def run_step(title, cmd, cwd=REPO_DIR):
    print(f"\n{'=' * 60}")
    print(f"[STEP] {title}")
    print(f"  cmd: {' '.join(cmd)}")
    print(f"{'=' * 60}", flush=True)
    subprocess.run(cmd, cwd=cwd, check=True)


def git_pull_latest():
    if not shutil.which("git") or not os.path.isdir(os.path.join(REPO_DIR, ".git")):
        print("ℹ️ git 저장소가 아니거나 git이 없어 사전 pull을 건너뜁니다.")
        return
    dirty = subprocess.run(
        ["git", "status", "--porcelain", "index.html", "data"],
        cwd=REPO_DIR,
        capture_output=True,
        text=True,
    )
    if dirty.returncode == 0 and dirty.stdout.strip():
        print("⚠️ index.html 또는 data/에 커밋되지 않은 변경 사항이 있어 사전 git pull을 건너뜁니다.")
        return
    try:
        run_step("0/4 GitHub 최신 경영공시 데이터 동기화 (git pull)", ["git", "pull", "--ff-only", "origin", "main"])
    except subprocess.CalledProcessError as e:
        print(f"⚠️ 사전 git pull 실패 (종료 코드 {e.returncode}) — 로컬 최신 파일 기준으로 계속 진행합니다.")


def git_push_changes(today_dash, regions=None):
    if not shutil.which("git"):
        print("⚠️ git이 설치되어 있지 않아 GitHub 자동 푸시를 건너뜁니다.")
        return False

    status = subprocess.run(
        ["git", "status", "--porcelain", "index.html", "data"],
        cwd=REPO_DIR,
        capture_output=True,
        text=True,
        check=True,
    )
    if not status.stdout.strip():
        print("ℹ️ index.html 및 data/에 변경 사항이 없어 커밋/푸시를 생략합니다.")
        return False

    run_step("Git 스테이징 (index.html, data/)", ["git", "add", "index.html", "data"])
    scope = f" ({','.join(regions)})" if regions else " (전국)"
    msg = f"chore: update MG deposit rates {today_dash}{scope}"
    run_step("Git 커밋", ["git", "commit", "-m", msg])
    run_step("GitHub 원격 푸시 (GitHub Pages 자동 배포)", ["git", "push", "origin", "main"])
    print(f"\n🎉 GitHub Pages 자동 배포가 시작되었습니다! (약 1~2분 후 반영)")
    print(f"   공개 대시보드: {PAGES_URL}")
    return True


def sync_google_services(skip_sheet=False, skip_drive=False):
    sheet_done = False
    drive_done = False

    if not skip_sheet:
        if shutil.which("gsheets"):
            try:
                run_step(
                    "Google Sheet 동기화 (지점별 공시·신용도 & 요약 대시보드)",
                    [sys.executable, os.path.join(SCRIPTS_DIR, "merge_rates_and_update.py"), "--sheet-only"],
                )
                sheet_done = True
            except subprocess.CalledProcessError as e:
                print(f"⚠️ Google Sheet 동기화 실패 (종료 코드 {e.returncode}) — 웹 대시보드 배포는 정상 완료되었습니다.")
                print("   후속 동기화 명령: python scripts/sync_cloud_from_github.py --no-pull")
        else:
            print("ℹ️ 현재 셸에 gsheets CLI가 없어 Google Sheet 동기화를 건너뛰었습니다.")

    if not skip_drive:
        if shutil.which("gdrive"):
            try:
                html_path = os.path.join(REPO_DIR, "index.html")
                csv_path = os.path.join(DATA_DIR, "kfcc_202606_all.csv")
                run_step(
                    "Google Drive 백업 동기화 (HTML 대시보드)",
                    ["gdrive", "mutate", "update", DRIVE_HTML_ID, html_path],
                )
                run_step(
                    "Google Drive 백업 동기화 (통합 CSV)",
                    ["gdrive", "mutate", "update", DRIVE_CSV_ID, csv_path],
                )
                drive_done = True
            except subprocess.CalledProcessError as e:
                print(f"⚠️ Google Drive 백업 동기화 실패 (종료 코드 {e.returncode}) — 웹 대시보드 배포는 정상 완료되었습니다.")
                print("   후속 동기화 명령: python scripts/sync_cloud_from_github.py --no-pull --skip-sheet")
        else:
            print("ℹ️ 현재 셸에 gdrive CLI가 없어 Google Drive 백업 동기화를 건너뛰었습니다.")

    if (not skip_sheet and not sheet_done) or (not skip_drive and not drive_done):
        print("💡 시트/드라이브까지 반영하려면 Antigravity 대화창에서 다음을 실행하세요:")
        print("   python scripts/sync_cloud_from_github.py --no-pull")


def main():
    parser = argparse.ArgumentParser(description="새마을금고 금리 크롤링 → 병합 → 대시보드 빌드 → GitHub/Google 원스톱 배포 러너")
    parser.add_argument("--regions", nargs="*", help="특정 시·도만 부분 크롤링 (예: --regions 서울 경기)")
    parser.add_argument("--keywords", nargs="*", help="특정 금고명 키워드만 크롤링")
    parser.add_argument("--delay", type=float, default=0.5, help="크롤링 요청 간 대기시간(초, 기본 0.5)")
    parser.add_argument("--refresh-cache", action="store_true", help="금고 목록 캐시를 삭제하고 새로 조회")
    parser.add_argument("--skip-crawl", action="store_true", help="크롤링을 건너뛰고 --rates-csv 파일로 병합·빌드만 실행")
    parser.add_argument("--rates-csv", default="", help="--skip-crawl 시 사용할 기존 CSV 경로")
    parser.add_argument("--incremental", action="store_true", help="기존 타 지역 금리를 유지한 채 부분 병합")
    parser.add_argument("--no-pull", action="store_true", help="실행 전 자동 git pull 생략")
    parser.add_argument("--skip-sheet", action="store_true", help="Google Sheet 동기화 생략")
    parser.add_argument("--skip-drive", action="store_true", help="Google Drive 백업 동기화 생략")
    parser.add_argument("--push", action="store_true", help="빌드 후 GitHub main 브랜치에 자동 커밋·푸시")
    args = parser.parse_args()

    today_compact = datetime.now().strftime("%Y%m%d")
    today_dash = datetime.now().strftime("%Y-%m-%d")
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(CACHE_DIR, exist_ok=True)

    is_partial = bool(args.regions or args.keywords or args.incremental)

    if not args.no_pull:
        git_pull_latest()

    if args.skip_crawl:
        if not args.rates_csv:
            raise SystemExit("❌ --skip-crawl 사용 시 --rates-csv <경로>를 함께 지정해 주세요.")
        rates_csv = os.path.abspath(args.rates_csv)
    else:
        suffix = ""
        if args.regions:
            suffix = "_" + "_".join(args.regions[:3])
        elif args.keywords:
            suffix = "_kw"
        rates_csv = os.path.join(DATA_DIR, f"mg_rates_{today_compact}{suffix}.csv")

        cache_file = os.path.join(CACHE_DIR, "kfcc_branches_cache.json")
        if args.refresh_cache and os.path.exists(cache_file):
            os.remove(cache_file)
            print(f"🧹 금고 목록 캐시 삭제 완료: {cache_file}")

        crawl_cmd = [
            sys.executable,
            os.path.join(SCRIPTS_DIR, "crawl_mg_rates.py"),
            "--delay",
            str(args.delay),
            "--out",
            rates_csv,
        ]
        if args.regions:
            crawl_cmd.extend(["--regions", *args.regions])
        if args.keywords:
            crawl_cmd.extend(["--keywords", *args.keywords])

        # 캐시 파일이 repo 루트를 어지럽히지 않도록 .cache 디렉터리에서 크롤러 실행
        run_step("1/4 새마을금고 예금이율 크롤링 (kfcc.co.kr)", crawl_cmd, cwd=CACHE_DIR)

    # 로컬 JSON/CSV 병합은 외부 CLI(gsheets)와 분리해 항상 안전하게 먼저 완료
    merge_cmd = [
        sys.executable,
        os.path.join(SCRIPTS_DIR, "merge_rates_and_update.py"),
        "--rates-csv",
        rates_csv,
        "--skip-sheet",
    ]
    if is_partial:
        merge_cmd.append("--incremental")
    run_step("2/4 경영공시 데이터 병합 (JSON/CSV)", merge_cmd)

    build_cmd = [sys.executable, os.path.join(SCRIPTS_DIR, "build_html.py")]
    run_step("3/4 웹 대시보드(index.html) 재생성", build_cmd)

    if args.push:
        git_push_changes(today_dash, regions=args.regions)
    else:
        print("\n✅ 로컬 크롤링 및 index.html 재생성이 완료되었습니다.")
        print("   GitHub Pages까지 바로 배포하려면 --push 옵션을 붙여 실행하세요.")

    if not args.skip_sheet or not args.skip_drive:
        sync_google_services(skip_sheet=args.skip_sheet, skip_drive=args.skip_drive)


if __name__ == "__main__":
    main()
