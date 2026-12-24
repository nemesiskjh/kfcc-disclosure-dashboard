#!/usr/bin/env python3
"""
Antigravity Remote(클라우드) 세션에서 실행하는 후처리 동기화 스크립트.
집 PC(home-pc)가 최신 금리를 크롤링하여 GitHub(main)에 푸시한 뒤,
이 스크립트를 클라우드 세션에서 실행하면:
  1) git pull --ff-only origin main 으로 최신 금리 CSV/JSON/HTML을 가져오고
  2) Google Sheet ('새마을금고 전국 경영공시·신용도 통합분석')를 최신 금리로 동기화하며
  3) Google Drive 폴더의 HTML 대시보드 및 통합 CSV 백업을 덮어쓰기(in-place update)합니다.
"""

import argparse
import glob
import os
import shutil
import subprocess
import sys

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(REPO_DIR, "data")
SCRIPTS_DIR = os.path.join(REPO_DIR, "scripts")

DRIVE_HTML_ID = "1ShUZ0co9ulfB_m8Vpe1gArOAKp4IMJND"
DRIVE_CSV_ID = "1P7wHnS0tPKesYGAWQWj7AHZ0lGoq4RWB"


def find_latest_rates_csv():
    candidates = sorted(glob.glob(os.path.join(DATA_DIR, "mg_rates_*.csv")))
    if not candidates:
        raise SystemExit("❌ data/ 폴더에 mg_rates_*.csv 파일이 없습니다.")
    # 파일 수정시각 및 파일명 기준 가장 최신 CSV 선택
    candidates.sort(key=lambda p: (os.path.basename(p), os.path.getmtime(p)))
    return candidates[-1]


def main():
    parser = argparse.ArgumentParser(description="GitHub 최신 금리 데이터를 클라우드 Google Sheet & Drive에 동기화")
    parser.add_argument("--rates-csv", default="", help="특정 CSV 경로를 지정할 때 사용 (미지정 시 최신 파일 자동 선택)")
    parser.add_argument("--incremental", action="store_true", help="부분 지역 CSV인 경우 기존 타 지역 금리 유지")
    parser.add_argument("--no-pull", action="store_true", help="git pull 생략")
    args = parser.parse_args()

    if not args.no_pull:
        print("1/3 GitHub 최신 데이터 동기화 (git pull)...")
        subprocess.run(["git", "pull", "--ff-only", "origin", "main"], cwd=REPO_DIR, check=True)

    rates_csv = os.path.abspath(args.rates_csv) if args.rates_csv else find_latest_rates_csv()
    print(f"2/3 Google Sheet 업데이트 대상 CSV: {os.path.basename(rates_csv)}")

    merge_cmd = [
        sys.executable,
        os.path.join(SCRIPTS_DIR, "merge_rates_and_update.py"),
        "--rates-csv",
        rates_csv,
    ]
    if args.incremental:
        merge_cmd.append("--incremental")
    subprocess.run(merge_cmd, cwd=REPO_DIR, check=True)

    if shutil.which("gdrive"):
        print("3/3 Google Drive 백업(HTML/CSV) 동기화...")
        html_path = os.path.join(REPO_DIR, "index.html")
        csv_path = os.path.join(DATA_DIR, "kfcc_202606_all.csv")
        subprocess.run(["gdrive", "mutate", "update", DRIVE_HTML_ID, html_path], check=True)
        subprocess.run(["gdrive", "mutate", "update", DRIVE_CSV_ID, csv_path], check=True)
        print("✅ Google Sheet + Google Drive 클라우드 동기화가 모두 완료되었습니다!")
    else:
        print("ℹ️ gdrive CLI가 없어 Drive 백업 업데이트를 생략했습니다.")


if __name__ == "__main__":
    main()
