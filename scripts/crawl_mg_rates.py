#!/usr/bin/env python3
"""
새마을금고 지점별 일반 정기예금 + 모바일 우대예금(MG더뱅킹정기예금) 12개월 금리 크롤러

※ 안내:
  - 새마을금고중앙회(kfcc.co.kr)는 해외/클라우드 IP 접속을 차단(400 Request Blocked)할 수 있으므로,
    한국 IP 환경(개인 PC 등)에서 실행하는 것을 권장합니다.
  - 실행 후 생성된 CSV 파일(mg_rates_YYYYMMDD.csv)을 대화창에 올려주시거나,
    import_kfcc_data.py --rates-csv 옵션으로 바로 구글 시트에 반영할 수 있습니다.

필수 패키지 설치:
  pip install requests beautifulsoup4 tqdm

사용 예:
  # 1) 서울·경기 지점만 빠르게 테스트 수집
  python3 crawl_mg_rates.py --regions 서울 경기

  # 2) 전국 전체 지점 수집 (약 15~25분 소요, 캐시 자동 저장으로 중단 후 이어받기 가능)
  python3 crawl_mg_rates.py

  # 3) 특정 금고명 키워드만 빠르게 수집
  python3 crawl_mg_rates.py --keywords 군자 원광 가재울 노원 길음중앙
"""

import argparse
import csv
import json
import os
import re
import time
from datetime import datetime
from urllib.parse import urlencode

import requests
from bs4 import BeautifulSoup

REGIONS = [
    ("서울", ["강남구", "강동구", "강북구", "강서구", "관악구", "광진구", "구로구", "금천구", "노원구",
             "도봉구", "동대문구", "동작구", "마포구", "서대문구", "서초구", "성동구", "성북구",
             "송파구", "양천구", "영등포구", "용산구", "은평구", "종로구", "중구", "중랑구"]),
    ("인천", ["강화군", "계양구", "남동구", "동구", "미추홀구", "부평구", "서구", "연수구", "중구"]),
    ("경기", ["가평군", "고양시", "과천시", "광명시", "광주시", "구리시", "군포시", "김포시", "남양주시",
             "동두천시", "부천시", "성남시", "수원시", "시흥시", "안산시", "안성시", "안양시", "양주시",
             "양평군", "여주시", "연천군", "오산시", "용인시", "의왕시", "의정부시", "이천시", "파주시",
             "평택시", "포천시", "하남시", "화성시"]),
    ("부산", ["강서구", "금정구", "기장군", "남구", "동구", "동래구", "부산진구", "북구", "사상구",
             "사하구", "서구", "수영구", "연제구", "영도구", "중구", "해운대구"]),
    ("대구", ["군위군", "남구", "달서구", "달성군", "동구", "북구", "서구", "수성구", "중구"]),
    ("대전", ["대덕구", "동구", "서구", "유성구", "중구"]),
    ("광주", ["광산구", "남구", "동구", "북구", "서구"]),
    ("울산", ["남구", "동구", "북구", "울주군", "중구"]),
    ("세종", [""]),
    ("강원", ["강릉시", "고성군", "동해시", "삼척시", "속초시", "양구군", "양양군", "영월군", "원주시",
             "인제군", "정선군", "철원군", "춘천시", "태백시", "평창군", "홍천군", "화천군", "횡성군"]),
    ("충북", ["괴산군", "단양군", "보은군", "영동군", "옥천군", "음성군", "제천시", "증평군", "진천군",
             "청주시", "충주시"]),
    ("충남", ["계룡시", "공주시", "금산군", "논산시", "당진시", "보령시", "부여군", "서산시", "서천군",
             "아산시", "예산군", "천안시", "청양군", "태안군", "홍성군"]),
    ("전북", ["고창군", "군산시", "김제시", "남원시", "무주군", "부안군", "순창군", "완주군", "익산시",
             "임실군", "장수군", "전주시", "정읍시", "진안군"]),
    ("전남", ["강진군", "고흥군", "곡성군", "광양시", "구례군", "나주시", "담양군", "목포시", "무안군",
             "보성군", "순천시", "신안군", "여수시", "영광군", "영암군", "완도군", "장성군", "장흥군",
             "진도군", "함평군", "해남군", "화순군"]),
    ("경북", ["경산시", "경주시", "고령군", "구미시", "김천시", "문경시", "봉화군", "상주시", "성주군",
             "안동시", "영덕군", "영양군", "영주시", "영천시", "예천군", "울릉군", "울진군", "의성군",
             "청도군", "청송군", "칠곡군", "포항시"]),
    ("경남", ["거제시", "거창군", "고성군", "김해시", "남해군", "밀양시", "사천시", "산청군", "양산시",
             "의령군", "진주시", "창녕군", "창원시", "통영시", "하동군", "함안군", "함양군", "합천군"]),
    ("제주", ["서귀포시", "제주시"]),
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
    "Referer": "https://www.kfcc.co.kr/map/main.do",
}


def http_get_retry(session, url, retries=3, delay=0.5):
    for attempt in range(1, retries + 1):
        try:
            resp = session.get(url, headers=HEADERS, timeout=15)
            if resp.status_code == 400 and "Request Blocked" in resp.text:
                raise RuntimeError(
                    "kfcc.co.kr에서 접속을 차단했습니다(400 Request Blocked). "
                    "해외/클라우드 IP가 아닌 한국 IP 환경(개인 PC 등)에서 실행해 주세요."
                )
            resp.raise_for_status()
            return resp.text
        except RuntimeError:
            raise
        except Exception as e:
            if attempt == retries:
                print(f"  [실패] {url} -> {e}")
                return None
            time.sleep(delay * attempt * 2)
    return None


def _parse_list_rows(html, fallback_r1, fallback_r2, branches):
    soup = BeautifulSoup(html, "html.parser")
    found = 0
    for tr in soup.select("tr[id]"):
        info = {}
        for sp in tr.select("td span[title]"):
            info[sp.get("title", "")] = sp.get_text(strip=True)
        code = info.get("gmgoCd", "").strip()
        name = info.get("gmgoNm", "").strip()
        if code and name:
            found += 1
            if code not in branches:
                r1_raw = (info.get("r1", "") or fallback_r1).strip()
                r1_norm = "전남" if r1_raw in ("전라남도", "전남") else r1_raw
                branches[code] = {
                    "code": code,
                    "branch": re.sub(r"\s*(새마을금고|금고)\s*$", "", name),
                    "branch_raw": name,
                    "r1": r1_norm,
                    "r2": (info.get("r2", "") or fallback_r2).strip(),
                }
    return found


def fetch_branch_list(session, target_regions=None, delay=0.4, cache_path="kfcc_branches_cache.json"):
    if os.path.exists(cache_path) and not target_regions:
        with open(cache_path, "r", encoding="utf-8") as f:
            cached = json.load(f)
        if cached:
            print(f"[캐시 로드] 기존 금고 목록 {len(cached)}개 사용 ({cache_path})")
            return cached

    branches = {}
    for r1, r2_list in REGIONS:
        if target_regions and r1 not in target_regions:
            continue
        for r2 in r2_list:
            # 1차: 기본 지역 파라미터 조회
            q = urlencode({"r1": r1, "r2": r2})
            url = f"https://www.kfcc.co.kr/map/list.do?{q}"
            html = http_get_retry(session, url, delay=delay)
            cnt = _parse_list_rows(html, r1, r2, branches) if html else 0

            # 2차: kfcc.co.kr에서 '전남'은 r1=전남이 누락되는 서버 버그가 있어
            #      r1=전라남도 및 주소검색(sel=2&key=...)으로 보완 조회
            if r1 == "전남" or cnt == 0:
                fallback_queries = []
                if r1 == "전남":
                    fallback_queries = [
                        {"r1": "전라남도", "r2": r2},
                        {"sel": "2", "key": f"전라남도 {r2}"},
                        {"sel": "2", "key": r2},
                    ]
                for fq in fallback_queries:
                    time.sleep(delay)
                    fhtml = http_get_retry(session, f"https://www.kfcc.co.kr/map/list.do?{urlencode(fq)}", delay=delay)
                    if fhtml:
                        fcnt = _parse_list_rows(fhtml, r1, r2, branches)
                        if fcnt > 0:
                            break
            time.sleep(delay)

    result = list(branches.values())
    if not target_regions and result:
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"[금고 목록 확보] 총 {len(result)}개 단위금고")
    return result


def parse_rate_number(text):
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*%", str(text or ""))
    return round(float(m.group(1)), 4) if m else ""


def parse_deposit_rates(html):
    """
    goods_19.do?OPEN_TRMID=XXXX&gubuncode=13 (거치식예탁금) HTML에서
    1) 일반 정기예탁금 12개월 금리
    2) 모바일 우대예금 (MG더뱅킹정기예금 / 상상모바일 / 비대면) 12개월 금리
    3) 조회기준일
    을 추출합니다.
    """
    soup = BeautifulSoup(html, "html.parser")

    base_date = ""
    bd_el = soup.select_one(".base-date")
    if bd_el:
        m = re.search(r"(\d{4}[./-]\d{2}[./-]\d{2})", bd_el.get_text())
        if m:
            base_date = m.group(1).replace("/", ".")

    normal_12m = ""
    mobile_12m = ""
    extra_products = []

    for wrap in soup.select(".tblWrap"):
        div1 = wrap.select_one("#divTmp1") or wrap
        tit_el = div1.select_one(".tbl-tit")
        if not tit_el:
            continue
        title = tit_el.get_text(strip=True)

        # 12개월(12월 이상) 행 탐색
        rate_12m = ""
        for tr in div1.select("tbody tr"):
            tds = [td.get_text(" ", strip=True) for td in tr.select("td")]
            if len(tds) < 2:
                continue
            dur_txt = tds[-2]
            rate_txt = tds[-1]
            if re.search(r"12\s*(개월|월)", dur_txt):
                rate_12m = parse_rate_number(rate_txt)
                break

        if rate_12m == "":
            continue

        if "MG더뱅킹정기예금" in title or "더뱅킹" in title or "모바일" in title or "비대면" in title:
            if mobile_12m == "" or rate_12m > mobile_12m:
                mobile_12m = rate_12m
        elif title.startswith("정기예탁금"):
            if normal_12m == "":
                normal_12m = rate_12m
        else:
            extra_products.append(f"{title}:{rate_12m}%")

    return base_date, normal_12m, mobile_12m, "; ".join(extra_products[:3])


def crawl_rates(branches, delay=0.5, output_csv="mg_rates_latest.csv"):
    session = requests.Session()
    results = []
    total = len(branches)
    for i, b in enumerate(branches, start=1):
        url = f"https://www.kfcc.co.kr/map/goods_19.do?OPEN_TRMID={b['code']}&gubuncode=13"
        html = http_get_retry(session, url, delay=delay)
        if not html or 'alert("' in html:
            continue
        base_date, normal_12m, mobile_12m, extra = parse_deposit_rates(html)
        results.append({
            "금고코드": b["code"],
            "지점이름": b["branch"],
            "지역1": b["r1"],
            "지역2": b["r2"],
            "일반 정기예금(12M,%)": normal_12m,
            "모바일 우대예금(MG더뱅킹,%)": mobile_12m,
            "공시기준일": base_date or datetime.now().strftime("%Y.%m.%d"),
            "기타예금참고": extra,
        })
        if i % 25 == 0 or i == total:
            print(f"  진행률: {i}/{total} ({b['r1']} {b['branch']} -> 일반:{normal_12m}% / 모바일:{mobile_12m}%)")
        time.sleep(delay)

    fieldnames = ["금고코드", "지점이름", "지역1", "지역2", "일반 정기예금(12M,%)", "모바일 우대예금(MG더뱅킹,%)", "공시기준일", "기타예금참고"]
    with open(output_csv, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(results)

    print(f"✅ 크롤링 완료! {len(results)}개 지점 저장 -> {output_csv}")
    return output_csv


def main():
    parser = argparse.ArgumentParser(description="새마을금고 모바일 우대 예금 이율 크롤러")
    parser.add_argument("--regions", nargs="*", help="수집할 시·도 제한 (예: --regions 서울 경기)")
    parser.add_argument("--keywords", nargs="*", help="특정 금고명 키워드만 수집 (예: --keywords 군자 원광)")
    parser.add_argument("--delay", type=float, default=0.5, help="요청 간 대기시간(초, 기본 0.5)")
    parser.add_argument("--out", default=f"mg_rates_{datetime.now().strftime('%Y%m%d')}.csv", help="출력 CSV 파일명")
    args = parser.parse_args()

    session = requests.Session()
    branches = fetch_branch_list(session, target_regions=args.regions, delay=args.delay)
    if args.keywords:
        branches = [b for b in branches if any(kw in b["branch"] for kw in args.keywords)]
        print(f"[키워드 필터링] {len(branches)}개 지점 대상")

    if not branches:
        print("수집할 대상 지점이 없습니다.")
        return

    crawl_rates(branches, delay=args.delay, output_csv=args.out)


if __name__ == "__main__":
    main()
