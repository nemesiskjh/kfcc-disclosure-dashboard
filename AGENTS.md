# 새마을금고 경영공시 · 모바일 우대금리 대시보드 (에이전트 지침)

이 저장소는 **하이브리드 워크플로우**로 운영됩니다:
- **평소 작업 (프로젝트·구글 시트·드라이브·대시보드 수정)**: Antigravity **Remote(클라우드) 세션**에서 진행 (집 PC가 꺼져 있어도 무관).
- **금리 크롤링 (`kfcc.co.kr`)**: 해외/클라우드 IP가 차단되므로 **집 PC(`home-pc`, 한국 IP)가 켜져 있을 때만** 실행하고 결과를 GitHub `main`에 푸시합니다.

---

## 1. 로컬 한국 PC (`home-pc`)에서 실행할 때

사용자가 **"금리 크롤링해줘"**, **"최신 금리 업데이트해줘"**, **"대시보드 갱신해줘"** 등을 요청하면 아래 명령을 실행하세요.

### 전국 전체 금리 크롤링 + 대시보드 재생성 + GitHub Pages (+ 시트/드라이브) 원스톱 배포 (기본)
```bash
python scripts/run_local_crawl_and_publish.py --push
```
- 약 12~25분 소요됩니다 (전국 17개 시·도, 약 1,200개 단위금고 조회, 요청 간 0.5초 대기).
- 자동 수행 내역:
  0. `git pull --ff-only origin main` (클라우드에서 갱신된 최신 경영공시/건전성 데이터 사전 반영)
  1. `data/mg_rates_YYYYMMDD.csv` 저장
  2. `data/kfcc_202606_all.json` 및 `data/kfcc_202606_all.csv` 병합
  3. `index.html` 재생성 (모바일 우대금리 전용 표시, 금리/신용자료 업데이트 날짜 배지, `직장·단체` 기본 제외 유지)
  4. `git add index.html data/` → `git commit` → `git push origin main` (GitHub Pages 1~2분 내 자동 반영)
  5. `gsheets` / `gdrive` CLI가 사용 가능한 셸에서는 Google Sheet와 Google Drive 백업까지 자동 동기화
- **참고 (샌드박스 환경)**: 크롤링·푸시를 샌드박스 밖에서 실행해 `gsheets`/`gdrive` CLI가 경로에 없었다면, 푸시 직후 샌드박스 안에서 아래 한 줄을 이어서 실행해 Google Sheet·Drive까지 한 번에 완료하세요:
```bash
python scripts/sync_cloud_from_github.py --no-pull
```

### 특정 지역만 빠르게 부분 크롤링 + 배포
```bash
python scripts/run_local_crawl_and_publish.py --regions 서울 경기 --push
```
- `--regions` 또는 `--keywords`를 지정하면 자동으로 `--incremental` 모드가 활성화되어 기존 다른 지역의 금리 데이터는 보존됩니다.

### 금고 목록 캐시를 무시하고 새로 전체 조회할 때
```bash
python scripts/run_local_crawl_and_publish.py --refresh-cache --push
```

---

## 2. Remote(클라우드) 세션에서 Google Sheet·Drive 동기화 또는 반기 공시 갱신할 때

### 최신 금리를 Google Sheet·Drive에 반영할 때
집 PC에서 크롤링·푸시가 완료된 뒤(바탕화면 `update_mg_rates.bat` 실행 등), 클라우드 세션에서 **"GitHub 최신 금리를 구글 시트와 드라이브에도 반영해줘"** 라고 요청하면 아래 명령 한 줄로 동기화합니다:

```bash
python3 scripts/sync_cloud_from_github.py
```
- 기본 실행 시 이미 병합된 `data/kfcc_202606_all.json`을 그대로 읽어 시트·드라이브만 동기화하므로 git 워킹트리가 깨끗하게 유지됩니다.
- 특정 부분 CSV를 다시 병합해야 할 때만 `--rates-csv <경로> --incremental` 옵션을 추가합니다.

### 새 반기 경영공시(건전성 6종 Excel)를 반영할 때 (로컬·클라우드 겸용)
Google Drive `새마을금고_공시데이터` 폴더에 새 결산 Excel 6종을 올린 뒤:
```bash
python scripts/build_all.py --download-drive
python scripts/build_html.py
```
- 기존 `data/kfcc_202606_all.json`에 수집돼 있던 금리 데이터는 자동으로 보존됩니다.

---

## 유지해야 할 대시보드 표시 정책
- 금리는 **모바일 우대금리(`MG더뱅킹정기예금`, 12개월)만** 표시합니다.
- 상단에 **금고 신용자료 업데이트 날짜**와 **모바일 우대금리 업데이트 날짜**를 함께 표시합니다.
- **`직장·단체` 금고 제외** 체크박스는 기본 체크 상태입니다.

## 주요 공개 링크
- 웹 대시보드: https://nemesiskjh.github.io/kfcc-disclosure-dashboard/
- 고금리·우량금고 프리셋: https://nemesiskjh.github.io/kfcc-disclosure-dashboard/?tier=SA&rate=1
- Google Sheet: https://docs.google.com/spreadsheets/d/1CI3wjwVAmCYbhlBrnrOGY0GIB7jPXUOJu5H3Cz8GQJ8/edit
- GitHub 저장소: https://github.com/nemesiskjh/kfcc-disclosure-dashboard
