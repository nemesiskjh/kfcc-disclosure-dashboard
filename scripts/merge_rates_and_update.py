#!/usr/bin/env python3
"""
크롤링한 새마을금고 예금이율 CSV(mg_rates_YYYYMMDD.csv)를
1) data/kfcc_202606_all.json & data/kfcc_202606_all.csv 에 병합하고
2) Google Sheet ('새마을금고 전국 경영공시·신용도 통합분석 (2025.12~2026.06)') 의
   - '지점별 공시·신용도' U~Y열 (일반 정기예금, 모바일 우대예금, 추가우대, 최종예상금리, 이율기준일/기타예금)
   - 고금리 조건부 서식 + '💰 고금리 + 안정 우량금고 (S·A + 금리순)' 필터 보기
   - '요약 대시보드' 빠른 검색 / KPI / 등급별 평균금리 / 지역별 최고금리
   를 자동으로 업데이트합니다.
"""

import argparse
import csv
import json
import os
import re
import subprocess
from datetime import datetime

REPO_DIR = "/home/antigravity/nemesiskjh/kfcc-disclosure-dashboard"
DATA_JSON = os.path.join(REPO_DIR, "data", "kfcc_202606_all.json")
DATA_CSV = os.path.join(REPO_DIR, "data", "kfcc_202606_all.csv")
DEFAULT_RATES_CSV = os.path.join(REPO_DIR, "data", "mg_rates_20261222.csv")

SPREADSHEET_ID = "1CI3wjwVAmCYbhlBrnrOGY0GIB7jPXUOJu5H3Cz8GQJ8"
MAIN_SHEET_ID = 387491610
DASH_SHEET_ID = 0

REGION_ORDER = [
    "서울", "경기", "인천", "부산", "대구", "대전", "광주", "울산", "세종",
    "강원", "충북", "충남", "전북", "전남", "경북", "경남", "제주",
]


def clean_nm(s):
    s = re.sub(r"\s*(새마을금고|금고)\s*$", "", str(s or "").strip())
    return re.sub(r"[\s.,·ㆍ()-]", "", s).lower()


def clean_r2(s):
    s = str(s or "").strip()
    return s.split()[0] if s else ""


def pf(v):
    s = str(v or "").strip().replace("%", "").replace(",", "")
    if not s or s == "-":
        return None
    try:
        return round(float(s), 4)
    except ValueError:
        return None


def rgb(hex_c):
    h = hex_c.lstrip("#")
    return {"red": int(h[0:2], 16) / 255.0, "green": int(h[2:4], 16) / 255.0, "blue": int(h[4:6], 16) / 255.0}


def merge_rates(rates_csv, incremental=False):
    with open(DATA_JSON, "r", encoding="utf-8") as f:
        meta = json.load(f)
    recs = meta["records"]

    with open(rates_csv, "r", encoding="utf-8-sig") as f:
        rate_rows = list(csv.DictReader(f))

    by_exact = {}
    by_r1_r20 = {}
    by_r1_nm = {}
    rate_date = ""
    for row in rate_rows:
        r1 = row.get("지역1", "").strip()
        r2 = row.get("지역2", "").strip()
        nm = clean_nm(row.get("지점이름", ""))
        if not rate_date and row.get("공시기준일", "").strip():
            rate_date = row["공시기준일"].strip()
        by_exact[(r1, r2, nm)] = row
        by_r1_r20[(r1, clean_r2(r2), nm)] = row
        by_r1_nm.setdefault((r1, nm), []).append(row)

    matched = 0
    for r in recs:
        if r["status_op"] != "정상영업":
            r["normal_rate"] = None
            r["mobile_rate"] = None
            r["best_rate"] = None
            r["rate_date"] = ""
            r["extra_products"] = ""
            r["code"] = ""
            continue

        nm = clean_nm(r["name"])
        hit = by_exact.get((r["r1"], r["r2"], nm))
        if not hit:
            hit = by_r1_r20.get((r["r1"], clean_r2(r["r2"]), nm))
        if not hit:
            cands = by_r1_nm.get((r["r1"], nm), [])
            if len(cands) == 1:
                hit = cands[0]
            elif len(cands) > 1:
                for c in cands:
                    if c["지역2"] in r["r2"] or r["r2"] in c["지역2"]:
                        hit = c
                        break
        if hit:
            matched += 1
            nr = pf(hit.get("일반 정기예금(12M,%)"))
            mr = pf(hit.get("모바일 우대예금(MG더뱅킹,%)"))
            vals = [x for x in (nr, mr) if x is not None]
            best = max(vals) if vals else None
            r["normal_rate"] = nr
            r["mobile_rate"] = mr
            r["best_rate"] = best
            r["rate_date"] = hit.get("공시기준일", "").strip() or rate_date
            r["extra_products"] = hit.get("기타예금참고", "").strip()
            r["code"] = hit.get("금고코드", "").strip()
        elif not incremental:
            r["normal_rate"] = None
            r["mobile_rate"] = None
            r["best_rate"] = None
            r["rate_date"] = ""
            r["extra_products"] = ""
            r["code"] = ""

    with_rate = sum(1 for r in recs if r["status_op"] == "정상영업" and r.get("best_rate") is not None)
    with_mobile = sum(1 for r in recs if r["status_op"] == "정상영업" and r.get("mobile_rate") is not None)
    meta["rate_updated_at"] = rate_date or meta.get("rate_updated_at") or datetime.now().strftime("%Y.%m.%d")
    meta.setdefault("credit_updated_at", "2026.12.22")
    meta["rate_matched_count"] = with_rate
    meta["mobile_rate_count"] = with_mobile
    meta["generated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")

    with open(DATA_JSON, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, separators=(",", ":"))

    fields = [
        "status_op", "name", "r1", "r2", "tier", "score", "alert",
        "asset_26", "deposit_26", "equity_26", "eq_ratio_26",
        "npl_26", "lwr_26", "liq_26", "roa_26", "ni_26", "exp_ratio_26", "fix_26",
        "npl_chg", "eq_ratio_chg", "roa_chg",
        "normal_rate", "mobile_rate", "best_rate", "rate_date", "extra_products",
        "asset_25", "eq_ratio_25", "npl_25", "lwr_25", "liq_25", "roa_25", "ni_25",
    ]
    with open(DATA_CSV, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(recs)

    print(f"✅ JSON/CSV 병합 완료 (incremental={incremental}): 이번 매칭 {matched}개 / 전체 유효금리 {with_rate}개 (모바일우대 {with_mobile}개, 기준일: {meta['rate_updated_at']})")
    return meta


def update_google_sheet(meta):
    recs = meta["records"]
    rate_dt = meta["rate_updated_at"]
    max_r = max(len(recs) + 100, 1400)

    # 1. Expand main sheet to 25 cols (A..Y) and add formatting + high-rate CF + 6th Filter View
    raw_reqs = [
        {
            "updateSheetProperties": {
                "properties": {"sheetId": MAIN_SHEET_ID, "gridProperties": {"columnCount": 25}},
                "fields": "gridProperties.columnCount",
            }
        },
        {
            "repeatCell": {
                "range": {"sheetId": MAIN_SHEET_ID, "startRowIndex": 0, "endRowIndex": 1, "startColumnIndex": 24, "endColumnIndex": 25},
                "cell": {
                    "userEnteredFormat": {
                        "backgroundColor": rgb("#1D4ED8"),
                        "textFormat": {"foregroundColor": rgb("#FFFFFF"), "bold": True, "fontSize": 10},
                        "horizontalAlignment": "CENTER", "verticalAlignment": "MIDDLE", "wrapStrategy": "WRAP",
                    }
                },
                "fields": "userEnteredFormat(backgroundColor,textFormat,horizontalAlignment,verticalAlignment,wrapStrategy)",
            }
        },
        {
            "updateDimensionProperties": {
                "range": {"sheetId": MAIN_SHEET_ID, "dimension": "COLUMNS", "startIndex": 24, "endIndex": 25},
                "properties": {"pixelSize": 260}, "fields": "pixelSize",
            }
        },
        # Update BasicFilter to include col Y (25 cols)
        {
            "setBasicFilter": {
                "filter": {
                    "range": {"sheetId": MAIN_SHEET_ID, "startRowIndex": 0, "endRowIndex": max_r, "startColumnIndex": 0, "endColumnIndex": 25}
                }
            }
        },
        # Add 6th Filter View: 💰 고금리 + 안정 우량금고 (S·A + 금리순)
        {
            "addFilterView": {
                "filter": {
                    "title": "💰 고금리 + 안정 우량금고 (S·A + 금리 높은순)",
                    "range": {"sheetId": MAIN_SHEET_ID, "startRowIndex": 0, "endRowIndex": max_r, "startColumnIndex": 0, "endColumnIndex": 25},
                    "criteria": {
                        "4": {"condition": {"type": "CUSTOM_FORMULA", "values": [{"userEnteredValue": '=AND(OR(E2="최우수(S)",E2="우수(A)"),ISNUMBER(X2))'}]}}
                    },
                    "sortSpecs": [
                        {"dimensionIndex": 23, "sortOrder": "DESCENDING"},
                        {"dimensionIndex": 5, "sortOrder": "DESCENDING"},
                    ],
                }
            }
        },
        # Conditional formatting for high rates on col X (idx 23)
        {
            "addConditionalFormatRule": {
                "rule": {
                    "ranges": [{"sheetId": MAIN_SHEET_ID, "startRowIndex": 1, "endRowIndex": max_r, "startColumnIndex": 23, "endColumnIndex": 24}],
                    "booleanRule": {
                        "condition": {"type": "NUMBER_GREATER_THAN_EQ", "values": [{"userEnteredValue": "3.5"}]},
                        "format": {"backgroundColor": rgb("#DBEAFE"), "textFormat": {"foregroundColor": rgb("#1E40AF"), "bold": True}},
                    },
                },
                "index": 0,
            }
        },
        {
            "addConditionalFormatRule": {
                "rule": {
                    "ranges": [{"sheetId": MAIN_SHEET_ID, "startRowIndex": 1, "endRowIndex": max_r, "startColumnIndex": 23, "endColumnIndex": 24}],
                    "booleanRule": {
                        "condition": {"type": "NUMBER_GREATER_THAN_EQ", "values": [{"userEnteredValue": "3.8"}]},
                        "format": {"backgroundColor": rgb("#C7D2FE"), "textFormat": {"foregroundColor": rgb("#312E81"), "bold": True}},
                    },
                },
                "index": 0,
            }
        },
        # Format Dashboard col L (11) in search table (rows 5..15) as rate %
        {
            "repeatCell": {
                "range": {"sheetId": DASH_SHEET_ID, "startRowIndex": 5, "endRowIndex": 16, "startColumnIndex": 11, "endColumnIndex": 12},
                "cell": {"userEnteredFormat": {"numberFormat": {"type": "NUMBER", "pattern": "0.00\"%\""}, "textFormat": {"foregroundColor": rgb("#1D4ED8"), "bold": True}}},
                "fields": "userEnteredFormat(numberFormat,textFormat)",
            }
        },
    ]

    raw_path = "/tmp/kfcc_rates_raw.json"
    with open(raw_path, "w", encoding="utf-8") as f:
        json.dump({"requests": raw_reqs}, f, ensure_ascii=False)
    subprocess.run(["gsheets", "mutate", "raw-batch", SPREADSHEET_ID, "-f", raw_path], check=True)

    # 2. Write columns U..Y for all 1,262 rows + update Dashboard formulas to include live deposit rates!
    rate_cols = [[
        "일반 정기예금(12M,%)",
        "모바일 우대예금(MG더뱅킹,%)",
        "추가 우대(%p)",
        "최종 예상금리(%)",
        f"이율기준일({rate_dt}) / 기타예금참고",
    ]]
    for idx, r in enumerate(recs, start=2):
        nr = "" if r["normal_rate"] is None else r["normal_rate"]
        mr = "" if r["mobile_rate"] is None else r["mobile_rate"]
        # Final rate = MAX(일반, 모바일) + 추가우대
        f_final = f'=IF(AND(U{idx}="",V{idx}="",W{idx}=""),"",MAX(IF(ISNUMBER(U{idx}),U{idx},0),IF(ISNUMBER(V{idx}),V{idx},0))+IF(ISNUMBER(W{idx}),W{idx},0))'
        info = ""
        if r["rate_date"] or r["extra_products"]:
            parts = []
            if r["code"]:
                parts.append(f"[{r['code']}]")
            if r["rate_date"]:
                parts.append(r["rate_date"])
            if r["extra_products"]:
                parts.append(r["extra_products"])
            info = " ".join(parts)
        rate_cols.append([nr, mr, "", f_final, info])

    S = "'지점별 공시·신용도'"
    # Update Dashboard:
    # - L1 header timestamp
    # - Search table header col L -> "최종 예상금리(%)" & FILTER formula pulls col X instead of O (or replace M with X)
    dash_search_hdr = [["금고명", "지역1", "지역2", "안정성 판정", "안정성 점수", "위험경보", "자산(억원)", "자기자본비율(%)", "고정이하(%)", "유동성(%)", "ROA(%)", "최종 예상금리(%)"]]
    dash_search_formula = [[
        f'=IF($B$4="","금고명을 입력하세요",IFERROR(FILTER({{{S}!B2:B,{S}!C2:C,{S}!D2:D,{S}!E2:E,{S}!F2:F,{S}!G2:G,{S}!H2:H,{S}!K2:K,{S}!L2:L,{S}!N2:N,{S}!O2:O,{S}!X2:X}},ISNUMBER(SEARCH($B$4,{S}!B2:B))),"일치하는 금고가 없습니다."))'
    ]]
    # KPI row col K, L -> 평균 예금이율, 최고 예금이율 (keep ROA in J or swap K/L cleanly)
    dash_kpi_hdr = [[
        "정상영업 금고", "최우수(S)", "우수(A)", "양호(B)", "주의(C)", "위험(D)",
        "완전자본잠식", "평균 자기자본", "평균 고정이하", "평균 ROA", "평균 예금이율", "최고 예금이율",
    ]]
    dash_kpi_val = [[
        f'=COUNTIF({S}!A2:A,"정상영업")',
        f'=COUNTIF({S}!E2:E,"최우수(S)")',
        f'=COUNTIF({S}!E2:E,"우수(A)")',
        f'=COUNTIF({S}!E2:E,"양호(B)")',
        f'=COUNTIF({S}!E2:E,"주의(C)")',
        f'=COUNTIF({S}!E2:E,"위험(D)")',
        f'=COUNTIF({S}!G2:G,"완전자본잠식")',
        f'=IFERROR(AVERAGEIFS({S}!K2:K,{S}!A2:A,"정상영업"),"")',
        f'=IFERROR(AVERAGEIFS({S}!L2:L,{S}!A2:A,"정상영업"),"")',
        f'=IFERROR(AVERAGEIFS({S}!O2:O,{S}!A2:A,"정상영업"),"")',
        f'=IFERROR(AVERAGEIFS({S}!X2:X,{S}!A2:A,"정상영업",{S}!X2:X,">0"),"")',
        f'=IFERROR(MAXIFS({S}!X2:X,{S}!A2:A,"정상영업"),"")',
    ]]

    # Also update KPI number formats: col 7 (H) was 개, now H..L (cols 7..11) are %
    kpi_fmt_reqs = {
        "requests": [
            {
                "repeatCell": {
                    "range": {"sheetId": DASH_SHEET_ID, "startRowIndex": 19, "endRowIndex": 20, "startColumnIndex": 7, "endColumnIndex": 12},
                    "cell": {"userEnteredFormat": {"numberFormat": {"type": "NUMBER", "pattern": "0.00\"%\""}}},
                    "fields": "userEnteredFormat.numberFormat",
                }
            },
            {
                "repeatCell": {
                    "range": {"sheetId": DASH_SHEET_ID, "startRowIndex": 19, "endRowIndex": 20, "startColumnIndex": 10, "endColumnIndex": 12},
                    "cell": {"userEnteredFormat": {"backgroundColor": rgb("#DBEAFE"), "textFormat": {"foregroundColor": rgb("#1E3A8A"), "bold": True, "fontSize": 12}}},
                    "fields": "userEnteredFormat(backgroundColor,textFormat)",
                }
            },
        ]
    }
    kpi_fmt_path = "/tmp/kfcc_kpi_fmt.json"
    with open(kpi_fmt_path, "w", encoding="utf-8") as f:
        json.dump(kpi_fmt_reqs, f)
    subprocess.run(["gsheets", "mutate", "raw-batch", SPREADSHEET_ID, "-f", kpi_fmt_path], check=True)

    batch_ops = [
        {"op": "write", "range": f"{S}!U1", "data": rate_cols},
        {"op": "write", "range": "'요약 대시보드'!K1", "data": [[f"공시:2026.06 | 이율:{rate_dt}"]]},
        {"op": "write", "range": "'요약 대시보드'!A5", "data": dash_search_hdr},
        {"op": "write", "range": "'요약 대시보드'!A6", "data": dash_search_formula},
        {"op": "write", "range": "'요약 대시보드'!A19", "data": dash_kpi_hdr},
        {"op": "write", "range": "'요약 대시보드'!A20", "data": dash_kpi_val},
    ]
    batch_path = "/tmp/kfcc_rates_batch.json"
    with open(batch_path, "w", encoding="utf-8") as f:
        json.dump(batch_ops, f, ensure_ascii=False)
    subprocess.run(["gsheets", "mutate", "batch", SPREADSHEET_ID, "-f", batch_path], check=True)
    print("✅ Google Sheet 이율 반영 완료!")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rates-csv", default=DEFAULT_RATES_CSV)
    parser.add_argument("--incremental", action="store_true", help="부분 지역 CSV 병합 시 기존 타 지역 금리 유지")
    args = parser.parse_args()
    meta = merge_rates(args.rates_csv, incremental=args.incremental)
    update_google_sheet(meta)


if __name__ == "__main__":
    main()
