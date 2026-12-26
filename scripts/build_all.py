#!/usr/bin/env python3
"""
새마을금고 통합재무정보시스템 공식 Excel(6종: 자산/부채/자본/자산건전성/유동성/수익성) 파싱
-> 1) 구조화 JSON/CSV 생성 (data/kfcc_202606_all.json, .csv)
-> 2) 신규 Google Sheet ('새마을금고 전국 경영공시·신용도 통합분석 (2025.12~2026.06)') 전체 구축·스타일링
"""

import argparse
import csv
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime

import openpyxl

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(REPO_DIR, "data")
CACHE_DIR = os.path.join(REPO_DIR, ".cache")
DRIVE_RAW_FOLDER_ID = "1PKp0X5W-Nuf05ytSBUbfV3vYU34FOgjV"  # 새마을금고_공시데이터

DEFAULT_RAW_CANDIDATES = [
    os.path.join(DATA_DIR, "raw_xlsx"),
    os.path.join(CACHE_DIR, "raw_xlsx"),
    "/home/antigravity/kfcc_project/raw_xlsx",
]
RAW_DIR = next((p for p in DEFAULT_RAW_CANDIDATES if os.path.isdir(p)), DEFAULT_RAW_CANDIDATES[1])

SPREADSHEET_ID = "1CI3wjwVAmCYbhlBrnrOGY0GIB7jPXUOJu5H3Cz8GQJ8"
SHEET_IDS = {
    "요약 대시보드": 0,
    "지점별 공시·신용도": 387491610,
    "반기추이 비교(25.12 vs 26.06)": 1181894517,
    "판정기준 및 가이드": 1980866911,
}

REGION_ORDER = [
    "서울", "경기", "인천", "부산", "대구", "대전", "광주", "울산", "세종",
    "강원", "충북", "충남", "전북", "전남", "경북", "경남", "제주",
]

REGION_NORM = {
    "서울시": "서울",
    "경기도": "경기",
    "인천광역시": "인천",
    "인천": "인천",
    "부산광역시": "부산",
    "대구광역시": "대구",
    "대전광역시": "대전",
    "광주광역시": "광주",
    "울산광역시": "울산",
    "세종특별자치시": "세종",
    "강원": "강원",
    "충북": "충북",
    "충남": "충남",
    "전북": "전북",
    "전남": "전남",
    "경북": "경북",
    "경남": "경남",
    "창원시": "경남",
    "제주도": "제주",
}


def pf(v):
    if v is None:
        return None
    s = str(v).strip().replace(",", "")
    if s in ("", "-"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def resolve_excel_path(raw_dir, short_name, keywords):
    direct = os.path.join(raw_dir, short_name)
    if os.path.isfile(direct):
        return direct
    matches = []
    for path in sorted(glob.glob(os.path.join(raw_dir, "*.xlsx"))):
        base = os.path.basename(path)
        if any(kw in base for kw in keywords):
            matches.append(path)
    if matches:
        # 최신 파일명/수정시각 우선 선택
        matches.sort(key=lambda p: (os.path.basename(p), os.path.getmtime(p)))
        return matches[-1]
    raise FileNotFoundError(
        f"'{raw_dir}' 폴더에서 '{short_name}' (또는 키워드 {keywords}) Excel 파일을 찾지 못했습니다. "
        f"--raw-dir <폴더경로> 또는 --download-drive 옵션을 사용해 주세요."
    )


def download_raw_excels_from_drive(dest_dir, folder_id=DRIVE_RAW_FOLDER_ID):
    if not shutil.which("gdrive"):
        raise RuntimeError("gdrive CLI가 설치되어 있지 않아 Google Drive에서 공시 Excel을 내려받을 수 없습니다.")
    os.makedirs(dest_dir, exist_ok=True)
    res = subprocess.run(
        ["gdrive", "readonly", "ls", folder_id, "--json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    items = json.loads(res.stdout or "[]")
    xlsx_items = [it for it in items if str(it.get("name", "")).lower().endswith(".xlsx")]
    if not xlsx_items:
        raise RuntimeError(f"Google Drive 폴더({folder_id})에서 .xlsx 공시 파일을 찾지 못했습니다.")
    print(f"Google Drive에서 공시 Excel {len(xlsx_items)}종 다운로드 -> {dest_dir}")
    for it in xlsx_items:
        out_path = os.path.join(dest_dir, it["name"])
        subprocess.run(["gdrive", "readonly", "download", it["id"], "--out", out_path], check=True)
        print(f"  - {it['name']}")
    return dest_dir


def load_excel(path, two_col_item):
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.active
    data = {}
    cur_r1 = cur_r2 = cur_nm = None
    for idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
        if idx < 5:
            continue
        if row[0]:
            cur_r1 = str(row[0]).strip()
        if row[1]:
            cur_r2 = str(row[1]).strip()
        if row[2]:
            cur_nm = str(row[2]).strip()
        if not cur_nm:
            continue
        key = (cur_r1, cur_r2, cur_nm)
        if two_col_item:
            item = str(row[4]).strip() if row[4] else ""
            v25, v26 = pf(row[5]), pf(row[6])
        else:
            item = str(row[3]).strip() if row[3] else ""
            v25, v26 = pf(row[4]), pf(row[5])
        if item:
            data.setdefault(key, {})[item] = (v25, v26)
    wb.close()
    return data


def score_and_tier(rec):
    """Python 측 계산 (JSON/HTML용 — Google Sheet는 동일 로직의 실시간 수식 사용)"""
    if rec["status_op"] != "정상영업":
        return None, "해산·미공시", "해산·합병 또는 미공시"

    eq_r = rec["eq_ratio_26"]
    npl = rec["npl_26"]
    lwr = rec["lwr_26"]
    roa = rec["roa_26"]
    liq = rec["liq_26"]
    ast = rec["asset_26"]
    exp_r = rec["exp_ratio_26"]

    s = 0.0
    if eq_r is not None:
        s += 25 if eq_r >= 9 else (21 if eq_r >= 7 else (15 if eq_r >= 5 else (8 if eq_r >= 3 else (3 if eq_r > 0 else 0))))
    if npl is not None:
        s += 25 if npl <= 2.5 else (20 if npl <= 4.5 else (14 if npl <= 6.5 else (7 if npl <= 9 else 0)))
    if lwr is not None:
        s += 0 if lwr < 0 else (15 if lwr <= 7 else (11 if lwr <= 13 else (6 if lwr <= 22 else 0)))
    if roa is not None:
        s += 15 if roa >= 0.6 else (12 if roa >= 0.25 else (8 if roa >= 0 else (3 if roa >= -0.5 else 0)))
    if liq is not None:
        s += 12 if liq >= 150 else (9 if liq >= 110 else (6 if liq >= 100 else (3 if liq >= 80 else 0)))
    if ast is not None:
        s += 5 if ast >= 3000 else (4 if ast >= 1500 else (3 if ast >= 800 else 1))
    if exp_r is not None:
        s += 3 if exp_r <= 95 else (2 if exp_r <= 100 else 0)

    alerts = []
    if eq_r is not None and eq_r <= 0:
        alerts.append("완전자본잠식")
    if npl is not None and npl > 12:
        alerts.append("고정이하>12%")
    if lwr is not None and (lwr < 0 or lwr > 35):
        alerts.append("손실위험>35%(또는자본잠식)")
    if liq is not None and liq < 80:
        alerts.append("유동성<80%")

    if alerts or s < 40:
        tier = "위험(D)"
    elif s >= 85:
        tier = "최우수(S)"
    elif s >= 70:
        tier = "우수(A)"
    elif s >= 55:
        tier = "양호(B)"
    else:
        tier = "주의(C)"

    alert_str = ", ".join(alerts) if alerts else ("점수미달(<40)" if s < 40 else "정상")
    return round(s, 1), tier, alert_str


def parse_all_excels(raw_dir=None):
    src_dir = raw_dir or RAW_DIR
    d_asset = load_excel(resolve_excel_path(src_dir, "자산.xlsx", ["(자산)", "_자산"]), False)
    d_liab = load_excel(resolve_excel_path(src_dir, "부채.xlsx", ["(부채)", "_부채"]), False)
    d_eq = load_excel(resolve_excel_path(src_dir, "자본.xlsx", ["(자본)", "_자본"]), False)
    d_aq = load_excel(resolve_excel_path(src_dir, "자산건전성.xlsx", ["자산건전성"]), True)
    d_liq = load_excel(resolve_excel_path(src_dir, "유동성.xlsx", ["유동성"]), True)
    d_prof = load_excel(resolve_excel_path(src_dir, "수익성.xlsx", ["수익성"]), True)

    all_keys = sorted(set(d_asset) | set(d_liab) | set(d_eq) | set(d_aq) | set(d_liq) | set(d_prof))
    records = []
    for raw_r1, raw_r2, name in all_keys:
        k = (raw_r1, raw_r2, name)
        r1 = REGION_NORM.get(raw_r1, raw_r1)
        r2 = f"창원시 {raw_r2}" if raw_r1 == "창원시" else raw_r2

        def g(src, item):
            return src.get(k, {}).get(item, (None, None))

        ast25, ast26 = g(d_asset, "자산총계")
        cash25, cash26 = g(d_asset, "현금 및 예치금")
        dep25, dep26 = g(d_liab, "예수부채")
        bor25, bor26 = g(d_liab, "차입부채")
        liab25, liab26 = g(d_liab, "부채총계")
        eq25, eq26 = g(d_eq, "자본총계")
        cap25, cap26 = g(d_eq, "자본금")
        ni25, ni26 = g(d_eq, "당기순손익")
        npl25, npl26 = g(d_aq, "고정이하여신비율")
        lwr25, lwr26 = g(d_aq, "손실위험도가중여신비율")
        liq25, liq26 = g(d_liq, "유동성비율")
        fix25, fix26 = g(d_liq, "고정자산비율")
        roa25, roa26 = g(d_prof, "총자산순이익률")
        cost25, cost26 = g(d_prof, "총자산경비율")
        exp25, exp26 = g(d_prof, "수지비율")

        def to_eok(v):
            return round(v / 100.0, 2) if v is not None else None

        ast25_e, ast26_e = to_eok(ast25), to_eok(ast26)
        dep25_e, dep26_e = to_eok(dep25), to_eok(dep26)
        eq25_e, eq26_e = to_eok(eq25), to_eok(eq26)
        ni25_e, ni26_e = to_eok(ni25), to_eok(ni26)
        cash26_e = to_eok(cash26)
        bor26_e = to_eok(bor26)

        eq_r25 = round(eq25 / ast25 * 100.0, 2) if (eq25 is not None and ast25 and ast25 > 0) else None
        eq_r26 = round(eq26 / ast26 * 100.0, 2) if (eq26 is not None and ast26 and ast26 > 0) else None

        is_dissolved = ("(해산)" in name) or (ast26 is None)
        status_op = "해산·미공시" if is_dissolved else "정상영업"

        npl_chg = round(npl26 - npl25, 2) if (npl26 is not None and npl25 is not None) else None
        eq_r_chg = round(eq_r26 - eq_r25, 2) if (eq_r26 is not None and eq_r25 is not None) else None
        roa_chg = round(roa26 - roa25, 2) if (roa26 is not None and roa25 is not None) else None
        ast_chg_pct = round((ast26 - ast25) / ast25 * 100.0, 2) if (ast26 is not None and ast25 and ast25 > 0) else None

        rec = {
            "status_op": status_op,
            "name": name,
            "r1": r1,
            "r2": r2,
            "asset_26": ast26_e,
            "asset_25": ast25_e,
            "asset_chg_pct": ast_chg_pct,
            "cash_26": cash26_e,
            "deposit_26": dep26_e,
            "deposit_25": dep25_e,
            "borrow_26": bor26_e,
            "equity_26": eq26_e,
            "equity_25": eq25_e,
            "eq_ratio_26": eq_r26,
            "eq_ratio_25": eq_r25,
            "eq_ratio_chg": eq_r_chg,
            "npl_26": npl26,
            "npl_25": npl25,
            "npl_chg": npl_chg,
            "lwr_26": lwr26,
            "lwr_25": lwr25,
            "liq_26": liq26,
            "liq_25": liq25,
            "fix_26": fix26,
            "roa_26": roa26,
            "roa_25": roa25,
            "roa_chg": roa_chg,
            "ni_26": ni26_e,
            "ni_25": ni25_e,
            "cost_26": cost26,
            "exp_ratio_26": exp26,
            "normal_rate": None,
            "mobile_rate": None,
            "bonus_rate": None,
        }
        sc, tr, al = score_and_tier(rec)
        rec["score"] = sc
        rec["tier"] = tr
        rec["alert"] = al
        records.append(rec)

    # Sort: 정상영업 first, score descending, asset descending
    tier_order = {"최우수(S)": 0, "우수(A)": 1, "양호(B)": 2, "주의(C)": 3, "위험(D)": 4, "해산·미공시": 5}
    records.sort(key=lambda r: (
        0 if r["status_op"] == "정상영업" else 1,
        tier_order.get(r["tier"], 9),
        -(r["score"] if r["score"] is not None else -999),
        -(r["asset_26"] if r["asset_26"] is not None else -1),
    ))
    return records


def save_structured_data(records, latest_period="2026.06", prev_period="2025.12", preserve_rates=True):
    os.makedirs(DATA_DIR, exist_ok=True)
    json_path = os.path.join(DATA_DIR, "kfcc_202606_all.json")
    prev_meta = {}
    if preserve_rates and os.path.isfile(json_path):
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                prev_meta = json.load(f)
            prev_rates = {}
            for pr in prev_meta.get("records", []):
                prev_rates[(pr.get("r1"), pr.get("r2"), pr.get("name"))] = pr
            for r in records:
                old = prev_rates.get((r["r1"], r["r2"], r["name"]))
                if old and r["status_op"] == "정상영업":
                    for k in ("normal_rate", "mobile_rate", "best_rate", "rate_date", "extra_products", "code"):
                        if k in old:
                            r[k] = old[k]
        except Exception as e:
            print(f"⚠️ 기존 금리 정보 보존 중 예외 발생 (무시하고 진행): {e}")

    with_rate = sum(1 for r in records if r["status_op"] == "정상영업" and r.get("best_rate") is not None)
    with_mobile = sum(1 for r in records if r["status_op"] == "정상영업" and r.get("mobile_rate") is not None)
    meta = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "latest_period": latest_period,
        "prev_period": prev_period,
        "source": "새마을금고 통합재무정보시스템 (자산/부채/자본/자산건전성/유동성/수익성 6종)",
        "total_count": len(records),
        "active_count": sum(1 for r in records if r["status_op"] == "정상영업"),
        "credit_updated_at": datetime.now().strftime("%Y.%m.%d"),
        "rate_updated_at": prev_meta.get("rate_updated_at", ""),
        "rate_matched_count": with_rate,
        "mobile_rate_count": with_mobile,
        "records": records,
    }
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, separators=(",", ":"))

    csv_path = os.path.join(DATA_DIR, "kfcc_202606_all.csv")
    fields = [
        "status_op", "name", "r1", "r2", "tier", "score", "alert",
        "asset_26", "deposit_26", "equity_26", "eq_ratio_26",
        "npl_26", "lwr_26", "liq_26", "roa_26", "ni_26", "exp_ratio_26", "fix_26",
        "npl_chg", "eq_ratio_chg", "roa_chg",
        "normal_rate", "mobile_rate", "best_rate", "rate_date", "extra_products",
        "asset_25", "eq_ratio_25", "npl_25", "lwr_25", "liq_25", "roa_25", "ni_25",
    ]
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(records)

    print(f"Saved JSON ({os.path.getsize(json_path)//1024} KB) and CSV ({len(records)} rows, preserved mobile rates: {with_mobile})")
    return json_path, csv_path


# ========================
# Google Sheet Formulas
# ========================
def g_score_formula(r):
    # A=운영상태, H=자산, K=자기자본비율, L=고정이하, M=손실위험도가중, N=유동성, O=ROA, Q=수지비율
    pts = (
        f"IF(ISNUMBER(K{r}),IF(K{r}>=9,25,IF(K{r}>=7,21,IF(K{r}>=5,15,IF(K{r}>=3,8,IF(K{r}>0,3,0))))),0)"
        f"+IF(ISNUMBER(L{r}),IF(L{r}<=2.5,25,IF(L{r}<=4.5,20,IF(L{r}<=6.5,14,IF(L{r}<=9,7,0)))),0)"
        f"+IF(ISNUMBER(M{r}),IF(M{r}<0,0,IF(M{r}<=7,15,IF(M{r}<=13,11,IF(M{r}<=22,6,0)))),0)"
        f"+IF(ISNUMBER(O{r}),IF(O{r}>=0.6,15,IF(O{r}>=0.25,12,IF(O{r}>=0,8,IF(O{r}>=-0.5,3,0)))),0)"
        f"+IF(ISNUMBER(N{r}),IF(N{r}>=150,12,IF(N{r}>=110,9,IF(N{r}>=100,6,IF(N{r}>=80,3,0)))),0)"
        f"+IF(ISNUMBER(H{r}),IF(H{r}>=3000,5,IF(H{r}>=1500,4,IF(H{r}>=800,3,1))),0)"
        f"+IF(ISNUMBER(Q{r}),IF(Q{r}<=95,3,IF(Q{r}<=100,2,0)),0)"
    )
    return f'=IF(A{r}<>"정상영업","",ROUND({pts},1))'


def g_alert_formula(r):
    return (
        f'=IF(A{r}<>"정상영업","해산·미공시",'
        f'IF(AND(ISNUMBER(K{r}),K{r}<=0),"완전자본잠식",'
        f'IF(AND(ISNUMBER(L{r}),L{r}>12),"고정이하>12%",'
        f'IF(AND(ISNUMBER(M{r}),OR(M{r}<0,M{r}>35)),"손실위험>35%",'
        f'IF(AND(ISNUMBER(N{r}),N{r}<80),"유동성<80%",'
        f'IF(AND(ISNUMBER(F{r}),F{r}<40),"점수미달(<40)","정상"))))))'
    )


def g_tier_formula(r):
    return (
        f'=IF(A{r}<>"정상영업","해산·미공시",'
        f'IF(OR(G{r}<>"정상",AND(ISNUMBER(F{r}),F{r}<40)),"위험(D)",'
        f'IF(F{r}>=85,"최우수(S)",IF(F{r}>=70,"우수(A)",IF(F{r}>=55,"양호(B)","주의(C)")))))'
    )


def g_eq_ratio_formula(r):
    return f'=IF(AND(ISNUMBER(H{r}),H{r}>0,ISNUMBER(J{r})),ROUND(J{r}/H{r}*100,2),"")'


def g_final_rate_formula(r):
    return (
        f'=IF(AND(U{r}="",V{r}="",W{r}=""),"",'
        f'IF(ISNUMBER(V{r}),V{r},IF(ISNUMBER(U{r}),U{r},0))+IF(ISNUMBER(W{r}),W{r},0))'
    )


def v_or_empty(v):
    return "" if v is None else v


def build_sheet_payloads(records):
    # 1. 지점별 공시·신용도 (24 columns A..X)
    main_header = [
        "운영상태", "금고명", "지역1(시/도)", "지역2(군/구)",
        "안정성 판정", "안정성 점수", "위험경보 사유",
        "자산총계(억원)", "예수부채(억원)", "자본총계(억원)", "자기자본비율(%)",
        "고정이하여신비율(%)", "손실위험도가중(%)", "유동성비율(%)",
        "총자산순이익률(ROA,%)", "당기순손익(억원)", "수지비율(%)", "고정자산비율(%)",
        "고정이하 증감(%p)", "자기자본비율 증감(%p)",
        "일반 정기예금(12M,%)", "모바일 우대예금(12M,%)", "추가 우대(%p)", "최종 예상금리(%)",
    ]
    main_data = [main_header]
    for idx, r in enumerate(records, start=2):
        main_data.append([
            r["status_op"], r["name"], r["r1"], r["r2"],
            g_tier_formula(idx), g_score_formula(idx), g_alert_formula(idx),
            v_or_empty(r["asset_26"]), v_or_empty(r["deposit_26"]), v_or_empty(r["equity_26"]),
            g_eq_ratio_formula(idx),
            v_or_empty(r["npl_26"]), v_or_empty(r["lwr_26"]), v_or_empty(r["liq_26"]),
            v_or_empty(r["roa_26"]), v_or_empty(r["ni_26"]), v_or_empty(r["exp_ratio_26"]), v_or_empty(r["fix_26"]),
            v_or_empty(r["npl_chg"]), v_or_empty(r["eq_ratio_chg"]),
            "", "", "", g_final_rate_formula(idx),
        ])

    # 2. 반기추이 비교(25.12 vs 26.06)
    trend_header = [
        "운영상태", "금고명", "지역1", "지역2", "안정성 판정(26.06)",
        "자산(25.12,억)", "자산(26.06,억)", "자산증감(%)",
        "자기자본비율(25.12,%)", "자기자본비율(26.06,%)", "자기자본 증감(%p)",
        "고정이하(25.12,%)", "고정이하(26.06,%)", "고정이하 증감(%p)",
        "유동성(25.12,%)", "유동성(26.06,%)",
        "ROA(25.12,%)", "ROA(26.06,%)", "ROA 증감(%p)",
        "당기순손익(25.12,억)", "당기순손익(26.06,억)",
    ]
    trend_data = [trend_header]
    for r in records:
        trend_data.append([
            r["status_op"], r["name"], r["r1"], r["r2"], r["tier"],
            v_or_empty(r["asset_25"]), v_or_empty(r["asset_26"]), v_or_empty(r["asset_chg_pct"]),
            v_or_empty(r["eq_ratio_25"]), v_or_empty(r["eq_ratio_26"]), v_or_empty(r["eq_ratio_chg"]),
            v_or_empty(r["npl_25"]), v_or_empty(r["npl_26"]), v_or_empty(r["npl_chg"]),
            v_or_empty(r["liq_25"]), v_or_empty(r["liq_26"]),
            v_or_empty(r["roa_25"]), v_or_empty(r["roa_26"]), v_or_empty(r["roa_chg"]),
            v_or_empty(r["ni_25"]), v_or_empty(r["ni_26"]),
        ])

    # 3. 요약 대시보드
    today = datetime.now().strftime("%Y-%m-%d")
    S = "'지점별 공시·신용도'"
    dash = [
        ["새마을금고 전국 경영공시 · 신용도 통합분석 대시보드 (2025.12 ~ 2026.06)", "", "", "", "", "", "", "", "", "", "", f"공시기준: 2026.06말 ({today})"],
        ["아래 [금고명 검색] 칸에 금고명 일부(예: 군자, 원광, 강남, 삼성)를 입력하면 2026.06 최신 결산 기준 신용도·건전성·6개월 추이가 즉시 조회됩니다.", "", "", "", "", "", "", "", "", "", "", ""],
        [],
        ["🔍 금고명 빠른 검색", "군자", "← 찾으려는 금고명을 입력하세요 (부분 일치 지원, 정상영업 우선 표시)", "", "", "", "", "", "", "", "", ""],
        ["금고명", "지역1", "지역2", "안정성 판정", "안정성 점수", "위험경보", "자산(억원)", "자기자본비율(%)", "고정이하(%)", "손실위험(%)", "유동성(%)", "ROA(%)"],
        [
            f'=IF($B$4="","금고명을 입력하세요",IFERROR(FILTER({{{S}!B2:B,{S}!C2:C,{S}!D2:D,{S}!E2:E,{S}!F2:F,{S}!G2:G,{S}!H2:H,{S}!K2:K,{S}!L2:L,{S}!M2:M,{S}!N2:N,{S}!O2:O}},ISNUMBER(SEARCH($B$4,{S}!B2:B))),"일치하는 금고가 없습니다."))',
            "", "", "", "", "", "", "", "", "", "", ""
        ],
    ]
    for _ in range(10):
        dash.append([""] * 12)

    dash.append([""] * 12)
    dash.append(["📊 전국 새마을금고 핵심 현황 요약 (2026.06 결산 기준, 정상영업 금고 대상)", "", "", "", "", "", "", "", "", "", "", ""])
    dash.append([
        "정상영업 금고", "최우수(S)", "우수(A)", "양호(B)", "주의(C)", "위험(D)",
        "완전자본잠식", "해산·미공시", "평균 자기자본비율", "평균 고정이하", "평균 유동성비율", "평균 ROA",
    ])
    dash.append([
        f'=COUNTIF({S}!A2:A,"정상영업")',
        f'=COUNTIF({S}!E2:E,"최우수(S)")',
        f'=COUNTIF({S}!E2:E,"우수(A)")',
        f'=COUNTIF({S}!E2:E,"양호(B)")',
        f'=COUNTIF({S}!E2:E,"주의(C)")',
        f'=COUNTIF({S}!E2:E,"위험(D)")',
        f'=COUNTIF({S}!G2:G,"완전자본잠식")',
        f'=COUNTIF({S}!A2:A,"해산·미공시")',
        f'=IFERROR(AVERAGEIFS({S}!K2:K,{S}!A2:A,"정상영업"),"")',
        f'=IFERROR(AVERAGEIFS({S}!L2:L,{S}!A2:A,"정상영업"),"")',
        f'=IFERROR(AVERAGEIFS({S}!N2:N,{S}!A2:A,"정상영업",{S}!N2:N,"<5000"),"")',
        f'=IFERROR(AVERAGEIFS({S}!O2:O,{S}!A2:A,"정상영업"),"")',
    ])
    dash.append([""] * 12)

    dash.append(["🛡️ 안정성·신용도 등급별 분포 및 평균 재무지표 (정상영업 기준)", "", "", "", "", "", "", "", "", "", "", ""])
    dash.append([
        "안정성 판정", "금고 수", "비중(%)", "평균 점수", "평균 자기자본(%)",
        "평균 고정이하(%)", "평균 손실위험(%)", "평균 ROA(%)", "판정 의미 및 예치 가이드", "", "", ""
    ])
    tiers_desc = [
        ("최우수(S)", "85점 이상 & 위험경보 없음 — 전국 상위 ~16% 초우량 금고 (최우선 예치 추천)"),
        ("우수(A)", "70~84.9점 & 위험경보 없음 — 재무·건전성 우수 (안정적 예치 적합)"),
        ("양호(B)", "55~69.9점 & 위험경보 없음 — 평균 이상이나 6개월 추이(고정이하 증감) 함께 확인"),
        ("주의(C)", "40~54.9점 — 건전성·수익성 저하 신호, 예금자보호 한도 내 신중 예치"),
        ("위험(D)", "40점 미만 또는 자본잠식·고정이하>12%·손실위험>35%·유동성<80% — 예치 비권장"),
    ]
    for i, (t_lbl, t_desc) in enumerate(tiers_desc):
        rr = 24 + i
        dash.append([
            t_lbl,
            f'=COUNTIF({S}!$E$2:$E,A{rr})',
            f'=IFERROR(B{rr}/$A$20,0)',
            f'=IFERROR(AVERAGEIF({S}!$E$2:$E,A{rr},{S}!$F$2:$F),"")',
            f'=IFERROR(AVERAGEIF({S}!$E$2:$E,A{rr},{S}!$K$2:$K),"")',
            f'=IFERROR(AVERAGEIF({S}!$E$2:$E,A{rr},{S}!$L$2:$L),"")',
            f'=IFERROR(AVERAGEIF({S}!$E$2:$E,A{rr},{S}!$M$2:$M),"")',
            f'=IFERROR(AVERAGEIF({S}!$E$2:$E,A{rr},{S}!$O$2:$O),"")',
            t_desc, "", "", ""
        ])

    dash.append([""] * 12)
    dash.append(["🗺️ 17개 시·도별 안정 금고 현황 (정상영업 기준)", "", "", "", "", "", "", "", "", "", "", ""])
    dash.append([
        "시/도", "정상영업 수", "최우수(S)", "우수(A)", "안정(S+A) 비중",
        "양호(B)", "주의(C)", "위험(D)", "평균 자기자본(%)", "평균 고정이하(%)",
        "평균 ROA(%)", "총자산 합계(조원)",
    ])
    for i, reg in enumerate(REGION_ORDER):
        rr = 32 + i
        dash.append([
            reg,
            f'=COUNTIFS({S}!$C$2:$C,A{rr},{S}!$A$2:$A,"정상영업")',
            f'=COUNTIFS({S}!$C$2:$C,A{rr},{S}!$E$2:$E,"최우수(S)")',
            f'=COUNTIFS({S}!$C$2:$C,A{rr},{S}!$E$2:$E,"우수(A)")',
            f'=IFERROR((C{rr}+D{rr})/B{rr},0)',
            f'=COUNTIFS({S}!$C$2:$C,A{rr},{S}!$E$2:$E,"양호(B)")',
            f'=COUNTIFS({S}!$C$2:$C,A{rr},{S}!$E$2:$E,"주의(C)")',
            f'=COUNTIFS({S}!$C$2:$C,A{rr},{S}!$E$2:$E,"위험(D)")',
            f'=IFERROR(AVERAGEIFS({S}!$K$2:$K,{S}!$C$2:$C,A{rr},{S}!$A$2:$A,"정상영업"),"")',
            f'=IFERROR(AVERAGEIFS({S}!$L$2:$L,{S}!$C$2:$C,A{rr},{S}!$A$2:$A,"정상영업"),"")',
            f'=IFERROR(AVERAGEIFS({S}!$O$2:$O,{S}!$C$2:$C,A{rr},{S}!$A$2:$A,"정상영업"),"")',
            f'=IFERROR(SUMIFS({S}!$H$2:$H,{S}!$C$2:$C,A{rr},{S}!$A$2:$A,"정상영업")/10000,0)',
        ])

    # 4. 판정기준 및 가이드
    guide = [
        ["새마을금고 전국 경영공시·신용도 자동 판정 기준 및 활용 가이드 (2026.06 결산)", "", "", "", ""],
        ["", "", "", "", ""],
        ["1. 100점 만점 안정성 점수 산정 기준 (통합재무정보시스템 공식 6종 재무데이터 기반)", "", "", "", ""],
        ["평가 항목", "열 위치", "배점", "점수 구간 기준", "지표 해석 및 활용 포인트"],
        ["자기자본비율 (자본총계/자산총계)", "K열", "25점", "9%↑(25) / 7%↑(21) / 5%↑(15) / 3%↑(8) / 0%↑(3) / 0%↓(0·위험)", "단순 자본비율(레버리지). 높을수록 손실 흡수력 우수. 0% 이하는 완전자본잠식!"],
        ["고정이하여신비율 (NPL)", "L열", "25점", "2.5%↓(25) / 4.5%↓(20) / 6.5%↓(14) / 9%↓(7) / 9%↑(0)", "부실채권(연체·회수의문) 비중. 낮을수록 자산 깨끗. 12% 초과 시 즉시 [위험(D)]"],
        ["손실위험도가중여신비율", "M열", "15점", "7%↓(15) / 13%↓(11) / 22%↓(6) / 22%↑·음수(0)", "자기자본+충당금 대비 부실여신 위험도. 음수(-)는 자본잠식으로 분모가 마이너스인 위험 신호!"],
        ["총자산순이익률 (ROA)", "O열", "15점", "0.6%↑(15) / 0.25%↑(12) / 0%↑(8) / -0.5%↑(3) / -0.5%↓(0)", "수익성 지표. 흑자(+) 유지 및 전기 대비 개선 여부 확인"],
        ["유동성비율", "N열", "12점", "150%↑(12) / 110%↑(9) / 100%↑(6) / 80%↑(3) / 80%↓(0)", "예금 인출 대응 여력. 100% 이상 안전, 80% 미만 시 즉시 [위험(D)]"],
        ["자산규모 + 영업수지비율", "H·Q열", "8점", "자산 3,000억↑(5)·1,500억↑(4)·800억↑(3) + 수지비율 95%↓(3)·100%↓(2)", "중대형 규모 및 영업비용 효율성 반영"],
        ["하드 위험선 (강제 경보)", "G열", "자동차단", "① 완전자본잠식 ② 고정이하>12% ③ 손실위험>35%·음수 ④ 유동성<80%", "점수가 높아도 4대 위험선 중 하나라도 해당되면 무조건 [위험(D)]으로 분류"],
        ["", "", "", "", ""],
        ["2. 최종 안정성 판정 등급 및 신호등 색상 구분", "", "", "", ""],
        ["판정 등급", "색상", "점수 기준", "권장 활용", "2026.06 전국 분포"],
        ["최우수(S)", "진한 초록", "85점 이상 (위험선 미해당)", "최우선 예치 추천 (전국 최상위권)", "약 15~16%"],
        ["우수(A)", "연한 초록", "70~84.9점 (위험선 미해당)", "안정적 예치 적합 (우량 금고)", "약 19~20%"],
        ["양호(B)", "하늘색", "55~69.9점 (위험선 미해당)", "무난 — 6개월 추이(S·T열 증감) 확인", "약 18~19%"],
        ["주의(C)", "노랑", "40~54.9점 (위험선 미해당)", "예금자보호 한도 내 신중 검토", "약 15~16%"],
        ["위험(D)", "빨강", "40점 미만 또는 하드 위험선 해당", "예치 비권장 (자본잠식·부실 주의)", "약 26~27%"],
        ["해산·미공시", "회색", "(해산) 표기 또는 2026.06 미공시", "합병·해산 금고 (필터에서 제외 권장)", "약 70곳"],
        ["", "", "", "", ""],
        ["3. 필터 보기 & 이율 업데이트 안내", "", "", "", ""],
        ["항목", "사용 방법", "", "", ""],
        ["저장된 필터 보기", "구글 시트 상단 메뉴 [데이터] → [필터 보기]에서 '✅ 안정 금고만 보기 (S·A)', '🏆 최우수(S) TOP 금고', '📈 건전성 개선 우량금고', '🏢 대형 우량금고(3,000억↑)'를 원클릭으로 켜고 끌 수 있습니다.", "", "", ""],
        ["웹 HTML 대시보드", "GitHub Pages 공개 링크를 통해 스마트폰/PC 어디서나 지역·등급·자산·건전성 슬라이더 필터로 간편하게 검색하고 와이프 분과 공유할 수 있습니다.", "", "", ""],
        ["모바일 예금이율 반영", "한국 PC에서 crawl_mg_rates.py 실행 후 생성된 CSV를 반영하면 U~X열(일반/모바일 우대예금/최종금리)과 HTML 페이지가 최신 금리로 자동 업데이트됩니다.", "", "", ""],
    ]

    return main_data, trend_data, dash, guide


def rgb(hex_c):
    h = hex_c.lstrip("#")
    return {"red": int(h[0:2], 16) / 255.0, "green": int(h[2:4], 16) / 255.0, "blue": int(h[4:6], 16) / 255.0}


def cf_text(sid, r0, r1, c0, c1, ctype, val, bg, fg, bold=False):
    return {
        "addConditionalFormatRule": {
            "rule": {
                "ranges": [{"sheetId": sid, "startRowIndex": r0, "endRowIndex": r1, "startColumnIndex": c0, "endColumnIndex": c1}],
                "booleanRule": {
                    "condition": {"type": ctype, "values": [{"userEnteredValue": val}]},
                    "format": {"backgroundColor": rgb(bg), "textFormat": {"foregroundColor": rgb(fg), "bold": bold}},
                },
            },
            "index": 0,
        }
    }


def cf_num(sid, r0, r1, c0, c1, ctype, vals, bg, fg, bold=False):
    return {
        "addConditionalFormatRule": {
            "rule": {
                "ranges": [{"sheetId": sid, "startRowIndex": r0, "endRowIndex": r1, "startColumnIndex": c0, "endColumnIndex": c1}],
                "booleanRule": {
                    "condition": {"type": ctype, "values": [{"userEnteredValue": str(v)} for v in vals]},
                    "format": {"backgroundColor": rgb(bg), "textFormat": {"foregroundColor": rgb(fg), "bold": bold}},
                },
            },
            "index": 0,
        }
    }


def build_raw_format(total_rows):
    reqs = []
    dash_id = SHEET_IDS["요약 대시보드"]
    main_id = SHEET_IDS["지점별 공시·신용도"]
    trend_id = SHEET_IDS["반기추이 비교(25.12 vs 26.06)"]
    guide_id = SHEET_IDS["판정기준 및 가이드"]
    max_r = max(total_rows + 100, 1400)

    def rep(sid, r0, r1, c0, c1, fmt, fields):
        reqs.append({
            "repeatCell": {
                "range": {"sheetId": sid, "startRowIndex": r0, "endRowIndex": r1, "startColumnIndex": c0, "endColumnIndex": c1},
                "cell": {"userEnteredFormat": fmt},
                "fields": fields,
            }
        })

    def colw(sid, c0, c1, px):
        reqs.append({
            "updateDimensionProperties": {
                "range": {"sheetId": sid, "dimension": "COLUMNS", "startIndex": c0, "endIndex": c1},
                "properties": {"pixelSize": px}, "fields": "pixelSize",
            }
        })

    def rowh(sid, r0, r1, px):
        reqs.append({
            "updateDimensionProperties": {
                "range": {"sheetId": sid, "dimension": "ROWS", "startIndex": r0, "endIndex": r1},
                "properties": {"pixelSize": px}, "fields": "pixelSize",
            }
        })

    def grid(sid, rc, cc, fr, fc, hex_tab):
        reqs.append({
            "updateSheetProperties": {
                "properties": {
                    "sheetId": sid,
                    "gridProperties": {"rowCount": rc, "columnCount": cc, "frozenRowCount": fr, "frozenColumnCount": fc},
                    "tabColor": rgb(hex_tab),
                },
                "fields": "gridProperties.rowCount,gridProperties.columnCount,gridProperties.frozenRowCount,gridProperties.frozenColumnCount,tabColor",
            }
        })

    grid(dash_id, 55, 12, 2, 0, "#0B8043")
    grid(main_id, max_r, 24, 1, 4, "#1B365D")
    grid(trend_id, max_r, 21, 1, 4, "#1565C0")
    grid(guide_id, 35, 6, 1, 0, "#674EA7")

    # === 1. Main sheet ===
    rep(main_id, 0, 1, 0, 24, {
        "backgroundColor": rgb("#1B365D"),
        "textFormat": {"foregroundColor": rgb("#FFFFFF"), "bold": True, "fontSize": 10},
        "horizontalAlignment": "CENTER", "verticalAlignment": "MIDDLE", "wrapStrategy": "WRAP",
    }, "userEnteredFormat(backgroundColor,textFormat,horizontalAlignment,verticalAlignment,wrapStrategy)")
    rep(main_id, 0, 1, 4, 7, {"backgroundColor": rgb("#0F5132")}, "userEnteredFormat.backgroundColor")
    rep(main_id, 0, 1, 18, 20, {"backgroundColor": rgb("#374151")}, "userEnteredFormat.backgroundColor")
    rep(main_id, 0, 1, 20, 24, {"backgroundColor": rgb("#1D4ED8")}, "userEnteredFormat.backgroundColor")
    rowh(main_id, 0, 1, 42)

    rep(main_id, 1, max_r, 0, 24, {"verticalAlignment": "MIDDLE", "textFormat": {"fontSize": 10}}, "userEnteredFormat(verticalAlignment,textFormat.fontSize)")
    rep(main_id, 1, max_r, 0, 1, {"horizontalAlignment": "CENTER"}, "userEnteredFormat.horizontalAlignment")
    rep(main_id, 1, max_r, 2, 7, {"horizontalAlignment": "CENTER"}, "userEnteredFormat.horizontalAlignment")
    rep(main_id, 1, max_r, 5, 6, {"numberFormat": {"type": "NUMBER", "pattern": "0.0"}, "horizontalAlignment": "RIGHT"}, "userEnteredFormat(numberFormat,horizontalAlignment)")
    rep(main_id, 1, max_r, 7, 10, {"numberFormat": {"type": "NUMBER", "pattern": "#,##0.0"}, "horizontalAlignment": "RIGHT"}, "userEnteredFormat(numberFormat,horizontalAlignment)")
    rep(main_id, 1, max_r, 10, 15, {"numberFormat": {"type": "NUMBER", "pattern": "0.00"}, "horizontalAlignment": "RIGHT"}, "userEnteredFormat(numberFormat,horizontalAlignment)")
    rep(main_id, 1, max_r, 15, 16, {"numberFormat": {"type": "NUMBER", "pattern": "#,##0.0"}, "horizontalAlignment": "RIGHT"}, "userEnteredFormat(numberFormat,horizontalAlignment)")
    rep(main_id, 1, max_r, 16, 18, {"numberFormat": {"type": "NUMBER", "pattern": "0.00"}, "horizontalAlignment": "RIGHT"}, "userEnteredFormat(numberFormat,horizontalAlignment)")
    rep(main_id, 1, max_r, 18, 20, {"numberFormat": {"type": "NUMBER", "pattern": "+0.00;-0.00;0.00"}, "horizontalAlignment": "RIGHT"}, "userEnteredFormat(numberFormat,horizontalAlignment)")
    rep(main_id, 1, max_r, 20, 24, {"numberFormat": {"type": "NUMBER", "pattern": "0.00\"%\""}, "horizontalAlignment": "RIGHT"}, "userEnteredFormat(numberFormat,horizontalAlignment)")

    mw = [82, 130, 68, 115, 98, 82, 115, 105, 105, 100, 98, 105, 105, 92, 105, 95, 88, 95, 100, 105, 100, 110, 85, 105]
    for ci, w in enumerate(mw):
        colw(main_id, ci, ci + 1, w)

    # BasicFilter & 5 Filter Views
    full_range = {"sheetId": main_id, "startRowIndex": 0, "endRowIndex": max_r, "startColumnIndex": 0, "endColumnIndex": 24}
    reqs.append({"setBasicFilter": {"filter": {"range": full_range}}})
    fvs = [
        ("✅ 안정 금고만 보기 (최우수 S · 우수 A)", {"4": {"condition": {"type": "CUSTOM_FORMULA", "values": [{"userEnteredValue": '=OR(E2="최우수(S)",E2="우수(A)")'}]}}}, [{"dimensionIndex": 5, "sortOrder": "DESCENDING"}]),
        ("🏆 최우수(S) TOP 우량금고", {"4": {"condition": {"type": "TEXT_EQ", "values": [{"userEnteredValue": "최우수(S)"}]}}}, [{"dimensionIndex": 5, "sortOrder": "DESCENDING"}]),
        ("🏢 대형 우량금고 (자산 3,000억↑ + S·A)", {"4": {"condition": {"type": "CUSTOM_FORMULA", "values": [{"userEnteredValue": '=AND(OR(E2="최우수(S)",E2="우수(A)"),H2>=3000)'}]}}}, [{"dimensionIndex": 7, "sortOrder": "DESCENDING"}]),
        ("📈 건전성 개선 우량금고 (S·A + 고정이하 감소)", {"4": {"condition": {"type": "CUSTOM_FORMULA", "values": [{"userEnteredValue": '=AND(OR(E2="최우수(S)",E2="우수(A)"),S2<0)'}]}}}, [{"dimensionIndex": 18, "sortOrder": "ASCENDING"}]),
        ("🚨 위험(D)·자본잠식 집중 모니터링", {"4": {"condition": {"type": "TEXT_EQ", "values": [{"userEnteredValue": "위험(D)"}]}}}, [{"dimensionIndex": 10, "sortOrder": "ASCENDING"}]),
    ]
    for title, crit, sort_specs in fvs:
        reqs.append({"addFilterView": {"filter": {"title": title, "range": full_range, "criteria": crit, "sortSpecs": sort_specs}}})

    # Conditional formatting on main sheet
    # E (col 4): Tier
    reqs.append(cf_text(main_id, 1, max_r, 4, 5, "TEXT_EQ", "해산·미공시", "#E5E7EB", "#4B5563", False))
    reqs.append(cf_text(main_id, 1, max_r, 4, 5, "TEXT_EQ", "위험(D)", "#F4CCCC", "#990000", True))
    reqs.append(cf_text(main_id, 1, max_r, 4, 5, "TEXT_EQ", "주의(C)", "#FFF2CC", "#7F6000", True))
    reqs.append(cf_text(main_id, 1, max_r, 4, 5, "TEXT_EQ", "양호(B)", "#CFE2F3", "#1C4587", True))
    reqs.append(cf_text(main_id, 1, max_r, 4, 5, "TEXT_EQ", "우수(A)", "#D9EAD3", "#274E13", True))
    reqs.append(cf_text(main_id, 1, max_r, 4, 5, "TEXT_EQ", "최우수(S)", "#B7E1CD", "#0B532F", True))
    # G (col 6): Alert
    reqs.append(cf_text(main_id, 1, max_r, 6, 7, "TEXT_CONTAINS", "자본잠식", "#EA9999", "#660000", True))
    reqs.append(cf_text(main_id, 1, max_r, 6, 7, "TEXT_CONTAINS", ">", "#F4CCCC", "#990000", True))
    reqs.append(cf_text(main_id, 1, max_r, 6, 7, "TEXT_CONTAINS", "<", "#F4CCCC", "#990000", True))
    # K (col 10): 자기자본비율
    reqs.append(cf_num(main_id, 1, max_r, 10, 11, "NUMBER_LESS_THAN_EQ", [0], "#EA9999", "#660000", True))
    reqs.append(cf_num(main_id, 1, max_r, 10, 11, "NUMBER_BETWEEN", [0.001, 3.999], "#FFF2CC", "#7F6000", False))
    reqs.append(cf_num(main_id, 1, max_r, 10, 11, "NUMBER_GREATER_THAN_EQ", [7], "#D9EAD3", "#274E13", True))
    # L (col 11): 고정이하여신
    reqs.append(cf_num(main_id, 1, max_r, 11, 12, "NUMBER_GREATER", [10], "#F4CCCC", "#990000", True))
    reqs.append(cf_num(main_id, 1, max_r, 11, 12, "NUMBER_BETWEEN", [5.001, 10], "#FFF2CC", "#7F6000", False))
    reqs.append(cf_num(main_id, 1, max_r, 11, 12, "NUMBER_LESS_THAN_EQ", [3], "#D9EAD3", "#274E13", True))
    # M (col 12): 손실위험도가중
    reqs.append(cf_num(main_id, 1, max_r, 12, 13, "NUMBER_LESS", [0], "#EA9999", "#660000", True))
    reqs.append(cf_num(main_id, 1, max_r, 12, 13, "NUMBER_GREATER", [30], "#F4CCCC", "#990000", True))
    reqs.append(cf_num(main_id, 1, max_r, 12, 13, "NUMBER_BETWEEN", [0, 10], "#D9EAD3", "#274E13", False))
    # N (col 13): 유동성비율
    reqs.append(cf_num(main_id, 1, max_r, 13, 14, "NUMBER_LESS", [80], "#F4CCCC", "#990000", True))
    reqs.append(cf_num(main_id, 1, max_r, 13, 14, "NUMBER_GREATER_THAN_EQ", [120], "#D9EAD3", "#274E13", False))
    # O (col 14): ROA
    reqs.append(cf_num(main_id, 1, max_r, 14, 15, "NUMBER_LESS", [0], "#F4CCCC", "#990000", True))
    reqs.append(cf_num(main_id, 1, max_r, 14, 15, "NUMBER_GREATER_THAN_EQ", [0.4], "#D9EAD3", "#274E13", True))
    # S (col 18): 고정이하 증감 (감소=초록, 증가>=1%p=빨강)
    reqs.append(cf_num(main_id, 1, max_r, 18, 19, "NUMBER_GREATER_THAN_EQ", [1.0], "#F4CCCC", "#990000", False))
    reqs.append(cf_num(main_id, 1, max_r, 18, 19, "NUMBER_LESS_THAN_EQ", [-0.5], "#D9EAD3", "#274E13", False))

    # === 2. Trend sheet ===
    rep(trend_id, 0, 1, 0, 21, {
        "backgroundColor": rgb("#1565C0"),
        "textFormat": {"foregroundColor": rgb("#FFFFFF"), "bold": True, "fontSize": 10},
        "horizontalAlignment": "CENTER", "verticalAlignment": "MIDDLE", "wrapStrategy": "WRAP",
    }, "userEnteredFormat(backgroundColor,textFormat,horizontalAlignment,verticalAlignment,wrapStrategy)")
    rowh(trend_id, 0, 1, 38)
    rep(trend_id, 1, max_r, 5, 8, {"numberFormat": {"type": "NUMBER", "pattern": "#,##0.0"}, "horizontalAlignment": "RIGHT"}, "userEnteredFormat(numberFormat,horizontalAlignment)")
    rep(trend_id, 1, max_r, 8, 19, {"numberFormat": {"type": "NUMBER", "pattern": "0.00"}, "horizontalAlignment": "RIGHT"}, "userEnteredFormat(numberFormat,horizontalAlignment)")
    rep(trend_id, 1, max_r, 19, 21, {"numberFormat": {"type": "NUMBER", "pattern": "#,##0.0"}, "horizontalAlignment": "RIGHT"}, "userEnteredFormat(numberFormat,horizontalAlignment)")
    reqs.append({"setBasicFilter": {"filter": {"range": {"sheetId": trend_id, "startRowIndex": 0, "endRowIndex": max_r, "startColumnIndex": 0, "endColumnIndex": 21}}}})
    reqs.append(cf_text(trend_id, 1, max_r, 4, 5, "TEXT_EQ", "위험(D)", "#F4CCCC", "#990000", True))
    reqs.append(cf_text(trend_id, 1, max_r, 4, 5, "TEXT_EQ", "주의(C)", "#FFF2CC", "#7F6000", True))
    reqs.append(cf_text(trend_id, 1, max_r, 4, 5, "TEXT_EQ", "양호(B)", "#CFE2F3", "#1C4587", True))
    reqs.append(cf_text(trend_id, 1, max_r, 4, 5, "TEXT_EQ", "우수(A)", "#D9EAD3", "#274E13", True))
    reqs.append(cf_text(trend_id, 1, max_r, 4, 5, "TEXT_EQ", "최우수(S)", "#B7E1CD", "#0B532F", True))

    # === 3. Dashboard ===
    reqs.append({"mergeCells": {"range": {"sheetId": dash_id, "startRowIndex": 0, "endRowIndex": 1, "startColumnIndex": 0, "endColumnIndex": 10}, "mergeType": "MERGE_ALL"}})
    reqs.append({"mergeCells": {"range": {"sheetId": dash_id, "startRowIndex": 0, "endRowIndex": 1, "startColumnIndex": 10, "endColumnIndex": 12}, "mergeType": "MERGE_ALL"}})
    reqs.append({"mergeCells": {"range": {"sheetId": dash_id, "startRowIndex": 1, "endRowIndex": 2, "startColumnIndex": 0, "endColumnIndex": 12}, "mergeType": "MERGE_ALL"}})
    rep(dash_id, 0, 1, 0, 12, {"backgroundColor": rgb("#1B365D"), "textFormat": {"foregroundColor": rgb("#FFFFFF"), "bold": True, "fontSize": 13}, "verticalAlignment": "MIDDLE"}, "userEnteredFormat(backgroundColor,textFormat,verticalAlignment)")
    rep(dash_id, 0, 1, 10, 12, {"textFormat": {"foregroundColor": rgb("#CBD5E1"), "fontSize": 9, "bold": False}, "horizontalAlignment": "RIGHT"}, "userEnteredFormat(textFormat,horizontalAlignment)")
    rep(dash_id, 1, 2, 0, 12, {"backgroundColor": rgb("#EAF0F7"), "textFormat": {"foregroundColor": rgb("#334155"), "fontSize": 10}, "verticalAlignment": "MIDDLE"}, "userEnteredFormat(backgroundColor,textFormat,verticalAlignment)")
    rowh(dash_id, 0, 1, 42)
    rowh(dash_id, 1, 2, 26)

    # Search input
    rep(dash_id, 3, 4, 0, 1, {"backgroundColor": rgb("#1B365D"), "textFormat": {"foregroundColor": rgb("#FFFFFF"), "bold": True, "fontSize": 11}, "horizontalAlignment": "CENTER", "verticalAlignment": "MIDDLE"}, "userEnteredFormat(backgroundColor,textFormat,horizontalAlignment,verticalAlignment)")
    rep(dash_id, 3, 4, 1, 2, {
        "backgroundColor": rgb("#FFF9C4"), "textFormat": {"foregroundColor": rgb("#0F172A"), "bold": True, "fontSize": 12},
        "horizontalAlignment": "CENTER", "verticalAlignment": "MIDDLE",
        "borders": {k: {"style": "SOLID_MEDIUM", "color": rgb("#1D4ED8")} for k in ("top", "bottom", "left", "right")},
    }, "userEnteredFormat(backgroundColor,textFormat,horizontalAlignment,verticalAlignment,borders)")
    reqs.append({"mergeCells": {"range": {"sheetId": dash_id, "startRowIndex": 3, "endRowIndex": 4, "startColumnIndex": 2, "endColumnIndex": 8}, "mergeType": "MERGE_ALL"}})
    rep(dash_id, 3, 4, 2, 8, {"textFormat": {"foregroundColor": rgb("#475569"), "italic": True, "fontSize": 9}, "verticalAlignment": "MIDDLE"}, "userEnteredFormat(textFormat,verticalAlignment)")
    rowh(dash_id, 3, 4, 34)

    rep(dash_id, 4, 5, 0, 12, {"backgroundColor": rgb("#334E68"), "textFormat": {"foregroundColor": rgb("#FFFFFF"), "bold": True, "fontSize": 10}, "horizontalAlignment": "CENTER", "verticalAlignment": "MIDDLE"}, "userEnteredFormat(backgroundColor,textFormat,horizontalAlignment,verticalAlignment)")
    rowh(dash_id, 4, 5, 30)
    rep(dash_id, 5, 16, 3, 6, {"horizontalAlignment": "CENTER"}, "userEnteredFormat.horizontalAlignment")
    rep(dash_id, 5, 16, 4, 5, {"numberFormat": {"type": "NUMBER", "pattern": "0.0"}}, "userEnteredFormat.numberFormat")
    rep(dash_id, 5, 16, 6, 7, {"numberFormat": {"type": "NUMBER", "pattern": "#,##0.0"}}, "userEnteredFormat.numberFormat")
    rep(dash_id, 5, 16, 7, 12, {"numberFormat": {"type": "NUMBER", "pattern": "0.00"}}, "userEnteredFormat.numberFormat")

    # Section banners (rows 17, 21, 29)
    for sec in [17, 21, 29]:
        reqs.append({"mergeCells": {"range": {"sheetId": dash_id, "startRowIndex": sec, "endRowIndex": sec + 1, "startColumnIndex": 0, "endColumnIndex": 12}, "mergeType": "MERGE_ALL"}})
        rep(dash_id, sec, sec + 1, 0, 12, {"backgroundColor": rgb("#E2E8F0"), "textFormat": {"foregroundColor": rgb("#0F172A"), "bold": True, "fontSize": 11}, "verticalAlignment": "MIDDLE"}, "userEnteredFormat(backgroundColor,textFormat,verticalAlignment)")
        rowh(dash_id, sec, sec + 1, 30)

    # KPI table (rows 18-19)
    rep(dash_id, 18, 19, 0, 12, {"backgroundColor": rgb("#334E68"), "textFormat": {"foregroundColor": rgb("#FFFFFF"), "bold": True, "fontSize": 9}, "horizontalAlignment": "CENTER", "verticalAlignment": "MIDDLE", "wrapStrategy": "WRAP"}, "userEnteredFormat(backgroundColor,textFormat,horizontalAlignment,verticalAlignment,wrapStrategy)")
    rep(dash_id, 19, 20, 0, 12, {"backgroundColor": rgb("#F8FAFC"), "textFormat": {"bold": True, "fontSize": 12}, "horizontalAlignment": "CENTER", "verticalAlignment": "MIDDLE"}, "userEnteredFormat(backgroundColor,textFormat,horizontalAlignment,verticalAlignment)")
    rep(dash_id, 19, 20, 1, 3, {"backgroundColor": rgb("#D9EAD3"), "textFormat": {"foregroundColor": rgb("#0B532F"), "bold": True, "fontSize": 12}}, "userEnteredFormat(backgroundColor,textFormat)")
    rep(dash_id, 19, 20, 5, 7, {"backgroundColor": rgb("#F4CCCC"), "textFormat": {"foregroundColor": rgb("#990000"), "bold": True, "fontSize": 12}}, "userEnteredFormat(backgroundColor,textFormat)")
    rep(dash_id, 19, 20, 0, 8, {"numberFormat": {"type": "NUMBER", "pattern": "#,##0\"개\""}}, "userEnteredFormat.numberFormat")
    rep(dash_id, 19, 20, 8, 12, {"numberFormat": {"type": "NUMBER", "pattern": "0.00\"%\""}}, "userEnteredFormat.numberFormat")
    rowh(dash_id, 18, 19, 32)
    rowh(dash_id, 19, 20, 36)

    # Distribution table (rows 22..28)
    for rr in range(22, 28):
        reqs.append({"mergeCells": {"range": {"sheetId": dash_id, "startRowIndex": rr, "endRowIndex": rr + 1, "startColumnIndex": 8, "endColumnIndex": 12}, "mergeType": "MERGE_ALL"}})
    rep(dash_id, 22, 23, 0, 12, {"backgroundColor": rgb("#334E68"), "textFormat": {"foregroundColor": rgb("#FFFFFF"), "bold": True, "fontSize": 10}, "horizontalAlignment": "CENTER", "verticalAlignment": "MIDDLE"}, "userEnteredFormat(backgroundColor,textFormat,horizontalAlignment,verticalAlignment)")
    rep(dash_id, 23, 28, 0, 1, {"horizontalAlignment": "CENTER"}, "userEnteredFormat.horizontalAlignment")
    rep(dash_id, 23, 28, 1, 2, {"numberFormat": {"type": "NUMBER", "pattern": "#,##0"}, "horizontalAlignment": "RIGHT"}, "userEnteredFormat(numberFormat,horizontalAlignment)")
    rep(dash_id, 23, 28, 2, 3, {"numberFormat": {"type": "PERCENT", "pattern": "0.0%"}, "horizontalAlignment": "RIGHT"}, "userEnteredFormat(numberFormat,horizontalAlignment)")
    rep(dash_id, 23, 28, 3, 4, {"numberFormat": {"type": "NUMBER", "pattern": "0.0"}, "horizontalAlignment": "RIGHT"}, "userEnteredFormat(numberFormat,horizontalAlignment)")
    rep(dash_id, 23, 28, 4, 8, {"numberFormat": {"type": "NUMBER", "pattern": "0.00"}, "horizontalAlignment": "RIGHT"}, "userEnteredFormat(numberFormat,horizontalAlignment)")

    # CF on Search col D (col 3) & Dist col A (col 0)
    for (r0, r1, c0) in [(5, 16, 3), (23, 28, 0)]:
        reqs.append(cf_text(dash_id, r0, r1, c0, c0 + 1, "TEXT_EQ", "위험(D)", "#F4CCCC", "#990000", True))
        reqs.append(cf_text(dash_id, r0, r1, c0, c0 + 1, "TEXT_EQ", "주의(C)", "#FFF2CC", "#7F6000", True))
        reqs.append(cf_text(dash_id, r0, r1, c0, c0 + 1, "TEXT_EQ", "양호(B)", "#CFE2F3", "#1C4587", True))
        reqs.append(cf_text(dash_id, r0, r1, c0, c0 + 1, "TEXT_EQ", "우수(A)", "#D9EAD3", "#274E13", True))
        reqs.append(cf_text(dash_id, r0, r1, c0, c0 + 1, "TEXT_EQ", "최우수(S)", "#B7E1CD", "#0B532F", True))

    # Regional table (rows 30..48)
    rep(dash_id, 30, 31, 0, 12, {"backgroundColor": rgb("#334E68"), "textFormat": {"foregroundColor": rgb("#FFFFFF"), "bold": True, "fontSize": 10}, "horizontalAlignment": "CENTER", "verticalAlignment": "MIDDLE"}, "userEnteredFormat(backgroundColor,textFormat,horizontalAlignment,verticalAlignment)")
    rep(dash_id, 31, 48, 0, 1, {"horizontalAlignment": "CENTER", "textFormat": {"bold": True}}, "userEnteredFormat(horizontalAlignment,textFormat)")
    rep(dash_id, 31, 48, 1, 4, {"numberFormat": {"type": "NUMBER", "pattern": "#,##0"}, "horizontalAlignment": "RIGHT"}, "userEnteredFormat(numberFormat,horizontalAlignment)")
    rep(dash_id, 31, 48, 4, 5, {"numberFormat": {"type": "PERCENT", "pattern": "0.0%"}, "horizontalAlignment": "RIGHT"}, "userEnteredFormat(numberFormat,horizontalAlignment)")
    rep(dash_id, 31, 48, 5, 8, {"numberFormat": {"type": "NUMBER", "pattern": "#,##0"}, "horizontalAlignment": "RIGHT"}, "userEnteredFormat(numberFormat,horizontalAlignment)")
    rep(dash_id, 31, 48, 8, 12, {"numberFormat": {"type": "NUMBER", "pattern": "0.00"}, "horizontalAlignment": "RIGHT"}, "userEnteredFormat(numberFormat,horizontalAlignment)")

    bs = {"style": "SOLID", "color": rgb("#CBD5E1")}
    for (r0, r1) in [(4, 16), (18, 20), (22, 28), (30, 48)]:
        reqs.append({"updateBorders": {
            "range": {"sheetId": dash_id, "startRowIndex": r0, "endRowIndex": r1, "startColumnIndex": 0, "endColumnIndex": 12},
            "top": bs, "bottom": bs, "left": bs, "right": bs, "innerHorizontal": bs, "innerVertical": bs,
        }})

    dw = [130, 105, 95, 100, 95, 110, 105, 105, 105, 105, 105, 115]
    for ci, w in enumerate(dw):
        colw(dash_id, ci, ci + 1, w)

    # === 4. Guide ===
    reqs.append({"mergeCells": {"range": {"sheetId": guide_id, "startRowIndex": 0, "endRowIndex": 1, "startColumnIndex": 0, "endColumnIndex": 5}, "mergeType": "MERGE_ALL"}})
    rep(guide_id, 0, 1, 0, 5, {"backgroundColor": rgb("#4A148C"), "textFormat": {"foregroundColor": rgb("#FFFFFF"), "bold": True, "fontSize": 13}, "verticalAlignment": "MIDDLE"}, "userEnteredFormat(backgroundColor,textFormat,verticalAlignment)")
    rowh(guide_id, 0, 1, 38)
    for sec in [2, 12, 21]:
        reqs.append({"mergeCells": {"range": {"sheetId": guide_id, "startRowIndex": sec, "endRowIndex": sec + 1, "startColumnIndex": 0, "endColumnIndex": 5}, "mergeType": "MERGE_ALL"}})
        rep(guide_id, sec, sec + 1, 0, 5, {"backgroundColor": rgb("#EDE7F6"), "textFormat": {"foregroundColor": rgb("#311B92"), "bold": True, "fontSize": 11}}, "userEnteredFormat(backgroundColor,textFormat)")
    for hdr in [3, 13, 22]:
        rep(guide_id, hdr, hdr + 1, 0, 5, {"backgroundColor": rgb("#334E68"), "textFormat": {"foregroundColor": rgb("#FFFFFF"), "bold": True, "fontSize": 10}, "horizontalAlignment": "CENTER"}, "userEnteredFormat(backgroundColor,textFormat,horizontalAlignment)")
    for rr in [23, 24, 25]:
        reqs.append({"mergeCells": {"range": {"sheetId": guide_id, "startRowIndex": rr, "endRowIndex": rr + 1, "startColumnIndex": 1, "endColumnIndex": 5}, "mergeType": "MERGE_ALL"}})
    rep(guide_id, 1, 30, 0, 5, {"wrapStrategy": "WRAP", "verticalAlignment": "MIDDLE"}, "userEnteredFormat(wrapStrategy,verticalAlignment)")
    for rr, bg, fg in [(14, "#B7E1CD", "#0B532F"), (15, "#D9EAD3", "#274E13"), (16, "#CFE2F3", "#1C4587"), (17, "#FFF2CC", "#7F6000"), (18, "#F4CCCC", "#990000"), (19, "#E5E7EB", "#4B5563")]:
        rep(guide_id, rr, rr + 1, 0, 2, {"backgroundColor": rgb(bg), "textFormat": {"foregroundColor": rgb(fg), "bold": True}, "horizontalAlignment": "CENTER"}, "userEnteredFormat(backgroundColor,textFormat,horizontalAlignment)")
    for ci, w in enumerate([195, 95, 105, 340, 340]):
        colw(guide_id, ci, ci + 1, w)

    return {"requests": reqs}


def run_gsheets(args):
    print("Running:", " ".join(args))
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode != 0:
        print("STDOUT:", r.stdout)
        print("STDERR:", r.stderr)
        raise RuntimeError(f"Failed: {' '.join(args)}")
    print(r.stdout.strip()[:300])


def main():
    parser = argparse.ArgumentParser(description="새마을금고 통합재무정보시스템 6종 Excel 파싱 → JSON/CSV & Google Sheet 갱신")
    parser.add_argument("--raw-dir", default="", help="공시 Excel 6종이 들어 있는 폴더 경로 (미지정 시 자동 탐색)")
    parser.add_argument("--download-drive", action="store_true", help="Google Drive '새마을금고_공시데이터' 폴더에서 6종 Excel을 자동 다운로드")
    parser.add_argument("--drive-folder-id", default=DRIVE_RAW_FOLDER_ID, help="--download-drive 시 사용할 Drive 폴더 ID")
    parser.add_argument("--latest-period", default="2026.06", help="최신 결산 기준월 표기 (예: 2026.06)")
    parser.add_argument("--prev-period", default="2025.12", help="전기 결산 기준월 표기 (예: 2025.12)")
    parser.add_argument("--no-preserve-rates", action="store_true", help="기존 JSON의 금리 정보를 보존하지 않고 초기화")
    parser.add_argument("--skip-sheet", action="store_true", help="Google Sheet 갱신을 생략하고 JSON/CSV만 생성")
    args = parser.parse_args()

    raw_dir = os.path.abspath(args.raw_dir) if args.raw_dir else RAW_DIR
    if args.download_drive:
        target_dir = os.path.abspath(args.raw_dir) if args.raw_dir else os.path.join(CACHE_DIR, "raw_xlsx")
        raw_dir = download_raw_excels_from_drive(target_dir, folder_id=args.drive_folder_id)

    records = parse_all_excels(raw_dir=raw_dir)
    save_structured_data(
        records,
        latest_period=args.latest_period,
        prev_period=args.prev_period,
        preserve_rates=not args.no_preserve_rates,
    )

    if args.skip_sheet:
        print("ℹ️ --skip-sheet 옵션으로 Google Sheet 업데이트를 생략했습니다.")
        return
    if not shutil.which("gsheets"):
        print("ℹ️ 이 환경에 gsheets CLI가 없어 Google Sheet 업데이트를 생략했습니다. (JSON/CSV 생성 완료)")
        return

    main_data, trend_data, dash, guide = build_sheet_payloads(records)
    print(f"Sheet rows -> main:{len(main_data)}, trend:{len(trend_data)}, dash:{len(dash)}, guide:{len(guide)}")

    tmp_dir = tempfile.gettempdir()
    raw_fmt = build_raw_format(len(main_data))
    raw_path = os.path.join(tmp_dir, "kfcc_v2_raw_fmt.json")
    with open(raw_path, "w", encoding="utf-8") as f:
        json.dump(raw_fmt, f, ensure_ascii=False)
    run_gsheets(["gsheets", "mutate", "raw-batch", SPREADSHEET_ID, "-f", raw_path])

    # Write tabs in 3 clean batch calls so payload stays super snappy
    b1 = [
        {"op": "write", "range": "'요약 대시보드'!A1", "data": dash},
        {"op": "write", "range": "'판정기준 및 가이드'!A1", "data": guide},
    ]
    b1_path = os.path.join(tmp_dir, "kfcc_v2_b1.json")
    with open(b1_path, "w", encoding="utf-8") as f:
        json.dump(b1, f, ensure_ascii=False)
    run_gsheets(["gsheets", "mutate", "batch", SPREADSHEET_ID, "-f", b1_path])

    b2 = [{"op": "write", "range": "'지점별 공시·신용도'!A1", "data": main_data}]
    b2_path = os.path.join(tmp_dir, "kfcc_v2_b2.json")
    with open(b2_path, "w", encoding="utf-8") as f:
        json.dump(b2, f, ensure_ascii=False)
    run_gsheets(["gsheets", "mutate", "batch", SPREADSHEET_ID, "-f", b2_path])

    b3 = [{"op": "write", "range": "'반기추이 비교(25.12 vs 26.06)'!A1", "data": trend_data}]
    b3_path = os.path.join(tmp_dir, "kfcc_v2_b3.json")
    with open(b3_path, "w", encoding="utf-8") as f:
        json.dump(b3, f, ensure_ascii=False)
    run_gsheets(["gsheets", "mutate", "batch", SPREADSHEET_ID, "-f", b3_path])
    print("✅ ALL DONE!")


if __name__ == "__main__":
    main()
