# 새마을금고 경영공시 · 모바일 우대금리 대시보드 (로컬 에이전트 지침)

이 저장소는 한국 PC(`home-pc`)에서 새마을금고중앙회(`kfcc.co.kr`)의 최신 정기예금 및 모바일 우대예금(`MG더뱅킹정기예금`, 12개월) 금리를 크롤링하고, 경영공시 지표와 결합해 웹 대시보드(`index.html`)를 자동 갱신·배포하기 위한 프로젝트입니다.

## 원격 요청 시 표준 실행 절차

사용자가 Antigravity 웹앱/모바일에서 이 PC(`home-pc`)에 연결해 **"금리 크롤링해줘"**, **"최신 금리 업데이트해줘"**, **"대시보드 갱신해줘"** 등을 요청하면 아래 명령을 실행하세요.

### 1. 전국 전체 금리 크롤링 + 대시보드 갱신 + GitHub Pages 배포 (기본)
```bash
python scripts/run_local_crawl_and_publish.py --push
```
- 약 15~25분 소요됩니다 (전국 17개 시·도, 약 1,200개 단위금고 조회, 요청 간 0.5초 대기).
- 완료 시 자동으로 다음을 수행합니다:
  1. `data/mg_rates_YYYYMMDD.csv` 저장
  2. `data/kfcc_202606_all.json` 및 `data/kfcc_202606_all.csv` 병합
  3. `index.html` 재생성 (모바일 우대금리 전용 표시, 금리/신용자료 업데이트 날짜 배지, `직장·단체` 기본 제외 유지)
  4. `git add index.html data/` → `git commit` → `git push origin main` (GitHub Pages 1~2분 내 자동 반영)

### 2. 특정 지역만 빠르게 부분 크롤링 + 배포
```bash
python scripts/run_local_crawl_and_publish.py --regions 서울 경기 --push
```
- `--regions` 또는 `--keywords`를 지정하면 자동으로 `--incremental` 모드가 활성화되어 기존 다른 지역의 금리 데이터는 보존됩니다.

### 3. 금고 목록 캐시를 무시하고 새로 전체 조회할 때
```bash
python scripts/run_local_crawl_and_publish.py --refresh-cache --push
```

## 주의사항 및 규칙
- **한국 IP 필수**: `kfcc.co.kr`는 해외/클라우드 IP에서 `400 Request Blocked`를 반환하므로 반드시 이 로컬 한국 PC에서 크롤링을 실행해야 합니다.
- **Google Sheet 동기화**: 이 PC에 `gsheets` CLI가 없으면 자동으로 Google Sheet 단계만 건너뛰고 JSON/CSV/HTML과 GitHub 푸시까지 정상 완료됩니다. Google Sheet까지 반영하려면 Antigravity 클라우드 세션(Google Workspace 연결됨)에서 최신 GitHub 데이터를 받아 `python3 scripts/merge_rates_and_update.py --rates-csv data/mg_rates_YYYYMMDD.csv`를 실행하면 됩니다.
- **대시보드 표시 정책 (유지 필수)**:
  - 금리는 **모바일 우대금리(`MG더뱅킹정기예금`, 12개월)만** 표시합니다.
  - 상단에 **금고 신용자료 업데이트 날짜**와 **모바일 우대금리 업데이트 날짜**를 함께 표시합니다.
  - **`직장·단체` 금고 제외** 체크박스는 기본 체크 상태입니다.
- **공개 링크**:
  - 웹 대시보드: https://nemesiskjh.github.io/kfcc-disclosure-dashboard/
  - 고금리·우량금고 프리셋: https://nemesiskjh.github.io/kfcc-disclosure-dashboard/?tier=SA&rate=1
  - Google Sheet: https://docs.google.com/spreadsheets/d/1CI3wjwVAmCYbhlBrnrOGY0GIB7jPXUOJu5H3Cz8GQJ8/edit
  - GitHub 저장소: https://github.com/nemesiskjh/kfcc-disclosure-dashboard
