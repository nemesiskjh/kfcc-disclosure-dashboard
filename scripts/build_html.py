#!/usr/bin/env python3
"""
data/kfcc_202606_all.json (2025.12~2026.06 공시 + 크롤링 모바일 우대예금 이율 포함)
-> 완전 자립형 인터랙티브 웹 대시보드 index.html 생성
   - 금리는 모바일 우대예금(MG더뱅킹정기예금, 12개월)만 표시
   - 금고 신용자료 기준일 & 금리 업데이트 날짜 상단 배지 표시
   - 직장·단체금고 제외(추정) 기본값(default) 활성화
"""

import json
import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_JSON = os.path.join(REPO_DIR, "data", "kfcc_202606_all.json")
OUT_HTML = os.path.join(REPO_DIR, "index.html")

WORKPLACE_KEYWORDS = [
    "병원", "대학교", "대학", "공사", "공단", "시청", "구청", "군청", "도청", "경찰", "소방",
    "철도", "중공업", "자동차", "전자", "제철", "조선", "화학", "택시", "버스", "운수", "항공",
    "방송", "신문", "전력", "가스", "통신", "은행", "증권", "보험", "제약", "식품", "타이어",
    "코리아", "하이닉스", "삼성", "현대", "기아", "포스코", "한화", "두산", "효성", "롯데",
    "신세계", "이마트", "교직원", "공무원", "우체국", "농심", "오뚜기", "CJ", "LG", "SK", "GS",
    "KT", "HD", "LS", "(주)", "주식회사", "조합", "연구원", "의료원", "복지", "노조",
]


def is_likely_workplace(name, deposit_26, equity_26):
    if any(kw in name for kw in WORKPLACE_KEYWORDS):
        return True
    if deposit_26 is not None and equity_26 is not None and equity_26 > 0 and deposit_26 < equity_26 * 0.6:
        return True
    return False


def compact_records(records):
    # Fields:
    # 0:name, 1:r1, 2:r2, 3:status_op(1/0), 4:tier(S/A/B/C/D/X), 5:score, 6:alert
    # 7:asset26, 8:dep26, 9:eq26, 10:eqR26, 11:npl26, 12:lwr26, 13:liq26, 14:roa26, 15:ni26, 16:exp26, 17:fix26
    # 18:nplChg, 19:eqRChg, 20:roaChg, 21:astChgPct
    # 22:asset25, 23:eqR25, 24:npl25, 25:lwr25, 26:liq25, 27:roa25, 28:ni25
    # 29:isWP, 30:mobileRate, 31:rateDate, 32:extraProducts
    tier_map = {"최우수(S)": "S", "우수(A)": "A", "양호(B)": "B", "주의(C)": "C", "위험(D)": "D", "해산·미공시": "X"}
    out = []
    for r in records:
        wp = 1 if is_likely_workplace(r["name"], r["deposit_26"], r["equity_26"]) else 0
        out.append([
            r["name"], r["r1"], r["r2"],
            1 if r["status_op"] == "정상영업" else 0,
            tier_map.get(r["tier"], "X"),
            r["score"], r["alert"],
            r["asset_26"], r["deposit_26"], r["equity_26"], r["eq_ratio_26"],
            r["npl_26"], r["lwr_26"], r["liq_26"], r["roa_26"], r["ni_26"], r["exp_ratio_26"], r["fix_26"],
            r["npl_chg"], r["eq_ratio_chg"], r["roa_chg"], r["asset_chg_pct"],
            r["asset_25"], r["eq_ratio_25"], r["npl_25"], r["lwr_25"], r["liq_25"], r["roa_25"], r["ni_25"],
            wp,
            r.get("mobile_rate"),
            r.get("rate_date", ""),
            r.get("extra_products", ""),
        ])
    return out


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>새마을금고 전국 경영공시·신용도·모바일 우대금리 조회</title>
<meta name="description" content="전국 새마을금고 결산 건전성 신용도 + 모바일 우대예금(MG더뱅킹) 이율 통합 필터 대시보드" />
<style>
  :root {
    --bg: #f1f5f9;
    --card: #ffffff;
    --navy: #0f294a;
    --text: #0f172a;
    --muted: #64748b;
    --border: #e2e8f0;
    --primary: #2563eb;
    --primary-bg: #eff6ff;
    --s-bg: #d1fae5; --s-fg: #065f46; --s-bd: #6ee7b7;
    --a-bg: #dcfce7; --a-fg: #166534; --a-bd: #86efac;
    --b-bg: #dbeafe; --b-fg: #1e40af; --b-bd: #93c5fd;
    --c-bg: #fef3c7; --c-fg: #92400e; --c-bd: #fcd34d;
    --d-bg: #fee2e2; --d-fg: #991b1b; --d-bd: #fca5a5;
    --x-bg: #e2e8f0; --x-fg: #475569; --x-bd: #cbd5e1;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: "Pretendard", -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", "Noto Sans KR", "Malgun Gothic", sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.5;
    -webkit-font-smoothing: antialiased;
  }
  .header {
    background: linear-gradient(135deg, #0f294a 0%, #1d4ed8 100%);
    color: #fff;
    padding: 18px 16px 22px;
    box-shadow: 0 4px 16px rgba(15, 41, 74, 0.18);
  }
  .header-inner {
    max-width: 1400px;
    margin: 0 auto;
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
  }
  .header h1 { margin: 0; font-size: 1.32rem; font-weight: 800; letter-spacing: -0.02em; }
  .update-badges {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 8px;
  }
  .u-badge {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    background: rgba(255, 255, 255, 0.14);
    border: 1px solid rgba(255, 255, 255, 0.25);
    padding: 4px 10px;
    border-radius: 999px;
    font-size: 0.77rem;
    font-weight: 600;
    color: #f1f5f9;
  }
  .u-badge strong { color: #fef08a; font-weight: 800; }
  .header-actions { display: flex; gap: 8px; flex-wrap: wrap; }
  .btn-hdr {
    background: rgba(255,255,255,0.16);
    color: #fff;
    border: 1px solid rgba(255,255,255,0.28);
    padding: 7px 12px;
    border-radius: 8px;
    font-size: 0.82rem;
    font-weight: 600;
    cursor: pointer;
    text-decoration: none;
    display: inline-flex;
    align-items: center;
    gap: 5px;
    transition: background 0.15s;
  }
  .btn-hdr:hover { background: rgba(255,255,255,0.28); }
  .container { max-width: 1400px; margin: 0 auto; padding: 16px; }

  /* KPI Grid */
  .kpi-grid { display: grid; grid-template-columns: repeat(6, 1fr); gap: 10px; margin-bottom: 14px; }
  .kpi-card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 12px 14px;
    box-shadow: 0 1px 3px rgba(0,0,0,0.04);
  }
  .kpi-card.rate-card { background: linear-gradient(180deg, #eff6ff 0%, #ffffff 100%); border-color: #bfdbfe; }
  .kpi-label { font-size: 0.74rem; color: var(--muted); font-weight: 600; }
  .kpi-val { font-size: 1.3rem; font-weight: 800; margin-top: 2px; color: var(--navy); }
  .kpi-sub { font-size: 0.72rem; color: var(--muted); margin-top: 2px; }
  .kpi-good { color: #059669; }
  .kpi-bad { color: #dc2626; }
  .kpi-blue { color: #1d4ed8; }

  /* Tier Distribution Bar */
  .tier-bar-card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 12px 14px;
    margin-bottom: 14px;
  }
  .tier-bar-top { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 8px; }
  .tier-bar-title { font-size: 0.84rem; font-weight: 700; color: var(--navy); }
  .tier-bar { display: flex; height: 14px; border-radius: 999px; overflow: hidden; background: #e2e8f0; }
  .tier-seg { cursor: pointer; transition: opacity 0.15s; }
  .tier-seg:hover { opacity: 0.82; }
  .tier-legend { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 8px; font-size: 0.78rem; }
  .legend-item { display: inline-flex; align-items: center; gap: 5px; cursor: pointer; padding: 2px 6px; border-radius: 6px; }
  .legend-item:hover { background: #f1f5f9; }
  .dot { width: 10px; height: 10px; border-radius: 50%; display: inline-block; }

  /* Filter Card */
  .filter-card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 14px;
    margin-bottom: 14px;
    box-shadow: 0 2px 6px rgba(0,0,0,0.04);
  }
  .search-row { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 10px; }
  .search-wrap { flex: 1; min-width: 220px; position: relative; }
  .search-wrap input {
    width: 100%;
    padding: 10px 14px 10px 38px;
    border: 2px solid #cbd5e1;
    border-radius: 10px;
    font-size: 0.95rem;
    font-weight: 500;
    outline: none;
  }
  .search-wrap input:focus { border-color: var(--primary); }
  .search-icon { position: absolute; left: 12px; top: 50%; transform: translateY(-50%); font-size: 1rem; pointer-events: none; }
  .preset-row { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 12px; }
  .preset-btn {
    border: 1px solid var(--border);
    background: #f8fafc;
    color: var(--text);
    padding: 6px 11px;
    border-radius: 999px;
    font-size: 0.8rem;
    font-weight: 600;
    cursor: pointer;
    transition: all 0.15s;
  }
  .preset-btn:hover { background: var(--primary-bg); border-color: #93c5fd; color: var(--primary); }
  .preset-btn.active { background: var(--navy); color: #fff; border-color: var(--navy); }
  .preset-btn.hot { border-color: #93c5fd; background: #eff6ff; color: #1d4ed8; }
  .preset-btn.hot.active { background: #1d4ed8; color: #fff; border-color: #1d4ed8; }

  .filter-grid { display: grid; grid-template-columns: repeat(7, 1fr); gap: 8px; margin-bottom: 10px; }
  .f-group label { display: block; font-size: 0.72rem; font-weight: 700; color: var(--muted); margin-bottom: 3px; }
  .f-group select {
    width: 100%;
    padding: 7px 8px;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    background: #fff;
    font-size: 0.83rem;
    color: var(--text);
  }
  .tier-pills-row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding-top: 8px;
    border-top: 1px dashed var(--border);
  }
  .tier-pills, .toggles { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
  .tier-pill {
    padding: 5px 10px;
    border-radius: 8px;
    font-size: 0.78rem;
    font-weight: 700;
    cursor: pointer;
    border: 1.5px solid transparent;
    opacity: 0.42;
    user-select: none;
  }
  .tier-pill.on { opacity: 1; box-shadow: 0 1px 2px rgba(0,0,0,0.08); }
  .pill-S { background: var(--s-bg); color: var(--s-fg); border-color: var(--s-bd); }
  .pill-A { background: var(--a-bg); color: var(--a-fg); border-color: var(--a-bd); }
  .pill-B { background: var(--b-bg); color: var(--b-fg); border-color: var(--b-bd); }
  .pill-C { background: var(--c-bg); color: var(--c-fg); border-color: var(--c-bd); }
  .pill-D { background: var(--d-bg); color: var(--d-fg); border-color: var(--d-bd); }
  .chk-label {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 0.79rem;
    font-weight: 600;
    color: #334155;
    cursor: pointer;
    background: #f8fafc;
    border: 1px solid var(--border);
    padding: 4px 9px;
    border-radius: 8px;
  }
  .chk-label.default-on { background: #eff6ff; border-color: #bfdbfe; color: #1e3a8a; }
  .chk-label input { accent-color: var(--primary); cursor: pointer; }

  /* Table */
  .table-card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 14px;
    overflow: hidden;
    box-shadow: 0 2px 6px rgba(0,0,0,0.04);
  }
  .table-toolbar {
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    padding: 10px 14px;
    border-bottom: 1px solid var(--border);
    background: #f8fafc;
  }
  .result-info { font-size: 0.85rem; font-weight: 700; color: var(--navy); }
  .result-info span { color: var(--primary); }
  .btn-sm {
    padding: 6px 10px;
    border: 1px solid #cbd5e1;
    background: #fff;
    border-radius: 7px;
    font-size: 0.78rem;
    font-weight: 600;
    cursor: pointer;
    color: var(--text);
  }
  .btn-sm:hover { background: #f1f5f9; }
  .table-wrap { overflow-x: auto; }
  table { width: 100%; border-collapse: collapse; font-size: 0.83rem; min-width: 1060px; }
  thead th {
    background: #0f294a;
    color: #fff;
    padding: 10px 7px;
    text-align: center;
    font-weight: 700;
    font-size: 0.77rem;
    white-space: nowrap;
    cursor: pointer;
    user-select: none;
    position: sticky;
    top: 0;
  }
  thead th.rate-th { background: #1d4ed8; }
  thead th:hover { opacity: 0.92; }
  tbody tr { border-bottom: 1px solid #f1f5f9; cursor: pointer; transition: background 0.1s; }
  tbody tr:hover { background: #f8fafc; }
  tbody td { padding: 9px 7px; white-space: nowrap; text-align: right; }
  tbody td.left { text-align: left; }
  tbody td.center { text-align: center; }

  .badge {
    display: inline-block;
    padding: 3px 8px;
    border-radius: 999px;
    font-size: 0.73rem;
    font-weight: 800;
    border: 1px solid transparent;
  }
  .badge-S { background: var(--s-bg); color: var(--s-fg); border-color: var(--s-bd); }
  .badge-A { background: var(--a-bg); color: var(--a-fg); border-color: var(--a-bd); }
  .badge-B { background: var(--b-bg); color: var(--b-fg); border-color: var(--b-bd); }
  .badge-C { background: var(--c-bg); color: var(--c-fg); border-color: var(--c-bd); }
  .badge-D { background: var(--d-bg); color: var(--d-fg); border-color: var(--d-bd); }
  .badge-X { background: var(--x-bg); color: var(--x-fg); border-color: var(--x-bd); }
  .rate-pill {
    display: inline-block;
    padding: 2px 7px;
    border-radius: 6px;
    font-weight: 800;
    font-size: 0.82rem;
    background: #eff6ff;
    color: #1d4ed8;
  }
  .rate-pill.high { background: #dbeafe; color: #1e3a8a; border: 1px solid #93c5fd; }
  .rate-pill.top  { background: #e0e7ff; color: #312e81; border: 1px solid #818cf8; }
  .wp-tag {
    display: inline-block;
    margin-left: 4px;
    font-size: 0.65rem;
    padding: 1px 5px;
    border-radius: 4px;
    background: #f1f5f9;
    color: #64748b;
    border: 1px solid #cbd5e1;
    vertical-align: middle;
  }
  .star-btn { background: none; border: none; font-size: 1.05rem; cursor: pointer; padding: 2px 4px; color: #cbd5e1; }
  .star-btn.fav { color: #f59e0b; }

  .val-good { color: #047857; font-weight: 700; }
  .val-warn { color: #b45309; font-weight: 600; }
  .val-bad  { color: #dc2626; font-weight: 700; }
  .chg-up   { font-size: 0.73rem; color: #dc2626; }
  .chg-down { font-size: 0.73rem; color: #059669; }
  .chg-flat { font-size: 0.73rem; color: #94a3b8; }

  .pager {
    display: flex;
    justify-content: center;
    align-items: center;
    gap: 8px;
    padding: 12px;
    border-top: 1px solid var(--border);
    background: #f8fafc;
  }
  .pager button { padding: 6px 12px; border: 1px solid #cbd5e1; background: #fff; border-radius: 7px; font-weight: 600; cursor: pointer; }
  .pager button:disabled { opacity: 0.4; cursor: not-allowed; }
  .pager span { font-size: 0.84rem; font-weight: 600; color: var(--muted); }

  /* Mobile Cards */
  .mobile-cards { display: none; padding: 10px; gap: 10px; flex-direction: column; }
  .m-card {
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 12px;
    background: #fff;
    box-shadow: 0 1px 3px rgba(0,0,0,0.04);
    cursor: pointer;
  }
  .m-card-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 6px; margin-bottom: 8px; }
  .m-name { font-size: 1rem; font-weight: 800; color: var(--navy); }
  .m-region { font-size: 0.77rem; color: var(--muted); }
  .m-metrics { display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; margin-top: 8px; }
  .m-metric { background: #f8fafc; border-radius: 8px; padding: 6px; text-align: center; }
  .m-metric.rate-m { background: #eff6ff; border: 1px solid #bfdbfe; }
  .m-metric .ml { font-size: 0.65rem; color: var(--muted); }
  .m-metric .mv { font-size: 0.84rem; font-weight: 800; margin-top: 1px; }

  /* Modal */
  .modal-backdrop {
    display: none;
    position: fixed;
    inset: 0;
    background: rgba(15, 23, 42, 0.58);
    z-index: 1000;
    align-items: center;
    justify-content: center;
    padding: 14px;
  }
  .modal-backdrop.open { display: flex; }
  .modal { background: #fff; border-radius: 16px; max-width: 700px; width: 100%; max-height: 90vh; overflow-y: auto; box-shadow: 0 20px 50px rgba(0,0,0,0.25); }
  .modal-header {
    background: var(--navy);
    color: #fff;
    padding: 16px 20px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    position: sticky;
    top: 0;
  }
  .modal-header h2 { margin: 0; font-size: 1.12rem; }
  .modal-close { background: rgba(255,255,255,0.18); border: none; color: #fff; width: 32px; height: 32px; border-radius: 8px; font-size: 1.1rem; cursor: pointer; }
  .modal-body { padding: 18px 20px; }
  .rate-banner {
    background: linear-gradient(135deg, #eff6ff 0%, #eef2ff 100%);
    border: 1px solid #bfdbfe;
    border-radius: 12px;
    padding: 12px 14px;
    margin-bottom: 14px;
  }
  .rate-main-row {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 6px;
  }
  .rate-big { font-size: 1.5rem; font-weight: 900; color: #1d4ed8; }
  .summary-box { background: #f8fafc; border-left: 4px solid var(--primary); padding: 10px 14px; border-radius: 8px; font-size: 0.87rem; margin-bottom: 14px; }
  .score-bars { display: grid; gap: 7px; margin-bottom: 16px; }
  .sbar-row { display: grid; grid-template-columns: 125px 1fr 62px; align-items: center; gap: 8px; font-size: 0.8rem; }
  .sbar-track { height: 10px; background: #e2e8f0; border-radius: 999px; overflow: hidden; }
  .sbar-fill { height: 100%; border-radius: 999px; }
  .cmp-table { width: 100%; border-collapse: collapse; font-size: 0.82rem; min-width: 0; }
  .cmp-table th { background: #f1f5f9; color: #334155; padding: 7px 8px; border-bottom: 1px solid #cbd5e1; }
  .cmp-table td { padding: 7px 8px; border-bottom: 1px solid #f1f5f9; }
  .cmp-table td:first-child { text-align: left; font-weight: 600; color: #334155; }

  .toast {
    position: fixed;
    bottom: 22px;
    left: 50%;
    transform: translateX(-50%);
    background: #0f172a;
    color: #fff;
    padding: 10px 18px;
    border-radius: 999px;
    font-size: 0.84rem;
    font-weight: 600;
    opacity: 0;
    pointer-events: none;
    transition: opacity 0.2s;
    z-index: 2000;
  }
  .toast.show { opacity: 1; }
  .footer { text-align: center; padding: 20px 12px 30px; font-size: 0.76rem; color: var(--muted); }

  @media (max-width: 1080px) {
    .kpi-grid { grid-template-columns: repeat(3, 1fr); }
    .filter-grid { grid-template-columns: repeat(3, 1fr); }
  }
  @media (max-width: 720px) {
    .kpi-grid { grid-template-columns: repeat(2, 1fr); }
    .filter-grid { grid-template-columns: repeat(2, 1fr); }
    .table-wrap { display: none; }
    .mobile-cards { display: flex; }
    .header h1 { font-size: 1.12rem; }
  }
</style>
</head>
<body>

<div class="header">
  <div class="header-inner">
    <div>
      <h1>🏦 새마을금고 경영공시 · 신용도 · 모바일 우대금리 조회</h1>
      <div class="update-badges">
        <span class="u-badge">📊 금고 신용자료 업데이트: <strong>__CREDIT_DATE__</strong> (2026.06말 결산 기준)</span>
        <span class="u-badge">💰 모바일 우대금리 업데이트: <strong>__RATE_DATE__</strong> (MG더뱅킹 __MOBILE_RATE_COUNT__곳 반영)</span>
      </div>
    </div>
    <div class="header-actions">
      <button class="btn-hdr" onclick="copyShareUrl()">🔗 현재 필터 링크 공유</button>
      <button class="btn-hdr" onclick="exportCsv()">⬇️ 엑셀(CSV) 저장</button>
      <button class="btn-hdr" onclick="openGuide()">ℹ️ 판정기준 보기</button>
    </div>
  </div>
</div>

<div class="container">
  <!-- KPI Cards -->
  <div class="kpi-grid">
    <div class="kpi-card">
      <div class="kpi-label">검색된 금고 수</div>
      <div class="kpi-val" id="k-count">-</div>
      <div class="kpi-sub" id="k-sub">지역금고 기준</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">안정 우량 (S·A)</div>
      <div class="kpi-val kpi-good" id="k-safe">-</div>
      <div class="kpi-sub" id="k-safe-pct">비중 -</div>
    </div>
    <div class="kpi-card rate-card">
      <div class="kpi-label">📱 모바일 우대 평균 / 최고</div>
      <div class="kpi-val kpi-blue" id="k-rate">-</div>
      <div class="kpi-sub" id="k-rate-max">최고 - (MG더뱅킹 12M)</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">평균 자기자본비율</div>
      <div class="kpi-val" id="k-eq">-</div>
      <div class="kpi-sub">권장 7% 이상</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">평균 고정이하여신</div>
      <div class="kpi-val" id="k-npl">-</div>
      <div class="kpi-sub">권장 3~5% 이하</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">평균 ROA (수익성)</div>
      <div class="kpi-val" id="k-roa">-</div>
      <div class="kpi-sub">권장 0%↑ 흑자</div>
    </div>
  </div>

  <!-- Tier Distribution -->
  <div class="tier-bar-card">
    <div class="tier-bar-top">
      <div class="tier-bar-title">🛡️ 안정성·신용도 등급 분포 (클릭하면 해당 등급만 바로 필터링)</div>
      <div style="font-size:0.75rem;color:var(--muted);">행/카드를 누르면 모바일 우대금리 상세 + 2025.12 vs 2026.06 진단 팝업이 열립니다</div>
    </div>
    <div class="tier-bar" id="tier-bar"></div>
    <div class="tier-legend" id="tier-legend"></div>
  </div>

  <!-- Filters -->
  <div class="filter-card">
    <div class="search-row">
      <div class="search-wrap">
        <span class="search-icon">🔍</span>
        <input type="text" id="q" placeholder="금고명 또는 시/군/구 검색 (예: 강남, 군자, 원광, 성북구, 제주...)" oninput="applyFilters()" />
      </div>
      <button class="btn-sm" onclick="resetFilters()" style="padding:0 14px;">🔄 초기화</button>
    </div>

    <div class="preset-row">
      <button class="preset-btn hot" id="pre-hot" onclick="applyPreset('highrate_safe')">💰 모바일 고금리 + 안정 우량 (S·A)</button>
      <button class="preset-btn" id="pre-rec" onclick="applyPreset('recommended')">✨ 추천 대형우량 (S·A + 1,000억↑ + 흑자)</button>
      <button class="preset-btn" id="pre-s" onclick="applyPreset('S')">🏆 최우수(S)만</button>
      <button class="preset-btn" id="pre-sa" onclick="applyPreset('SA')">🛡️ 안정(S·A) 전체</button>
      <button class="preset-btn" id="pre-imp" onclick="applyPreset('improving')">📈 6개월 건전성 개선 우량</button>
      <button class="preset-btn" id="pre-fav" onclick="applyPreset('fav')">⭐ 내 관심금고 (<span id="fav-cnt">0</span>)</button>
      <button class="preset-btn" id="pre-danger" onclick="applyPreset('danger')">🚨 위험(D)·자본잠식 경보</button>
    </div>

    <div class="filter-grid">
      <div class="f-group">
        <label>지역1 (시/도)</label>
        <select id="f-r1" onchange="onRegion1Change()">
          <option value="">전국 전체</option>
        </select>
      </div>
      <div class="f-group">
        <label>지역2 (시/군/구)</label>
        <select id="f-r2" onchange="applyFilters()">
          <option value="">전체 시/군/구</option>
        </select>
      </div>
      <div class="f-group">
        <label>📱 최소 모바일 우대금리</label>
        <select id="f-rate" onchange="applyFilters()">
          <option value="0">전체 (미확인 포함)</option>
          <option value="0.01">모바일 우대 확인된 금고만</option>
          <option value="3.3">3.3% 이상</option>
          <option value="3.5">3.5% 이상</option>
          <option value="3.7">3.7% 이상 (고금리)</option>
          <option value="3.9">3.9% 이상 (초고금리)</option>
          <option value="4.0">4.0% 이상 (TOP)</option>
        </select>
      </div>
      <div class="f-group">
        <label>최소 자산규모</label>
        <select id="f-asset" onchange="applyFilters()">
          <option value="0">전체</option>
          <option value="500">500억 이상</option>
          <option value="1000">1,000억 이상</option>
          <option value="2000">2,000억 이상</option>
          <option value="3000">3,000억 이상 (대형)</option>
          <option value="5000">5,000억 이상</option>
        </select>
      </div>
      <div class="f-group">
        <label>자기자본비율 하한</label>
        <select id="f-eq" onchange="applyFilters()">
          <option value="-999">전체</option>
          <option value="5">5% 이상</option>
          <option value="7">7% 이상 (양호)</option>
          <option value="9">9% 이상 (우수)</option>
          <option value="12">12% 이상 (초우량)</option>
        </select>
      </div>
      <div class="f-group">
        <label>고정이하여신 상한</label>
        <select id="f-npl" onchange="applyFilters()">
          <option value="999">전체</option>
          <option value="2">2% 이하</option>
          <option value="3">3% 이하 (우수)</option>
          <option value="5">5% 이하 (양호)</option>
          <option value="8">8% 이하 (보통)</option>
        </select>
      </div>
      <div class="f-group">
        <label>정렬 기준</label>
        <select id="f-sort" onchange="applyFilters()">
          <option value="score_desc">안정성 점수 높은순</option>
          <option value="rate_desc">📱 모바일 우대금리 높은순</option>
          <option value="asset_desc">자산총계 큰순</option>
          <option value="eq_desc">자기자본비율 높은순</option>
          <option value="npl_asc">고정이하여신 낮은순</option>
          <option value="liq_desc">유동성비율 높은순</option>
          <option value="roa_desc">ROA(수익성) 높은순</option>
          <option value="npl_imp">6개월 고정이하 개선순</option>
          <option value="name_asc">금고명 가나다순</option>
        </select>
      </div>
    </div>

    <div class="tier-pills-row">
      <div class="tier-pills">
        <span style="font-size:0.76rem;font-weight:700;color:var(--muted);">등급 선택:</span>
        <span class="tier-pill pill-S on" data-tier="S" onclick="toggleTier('S')">최우수(S)</span>
        <span class="tier-pill pill-A on" data-tier="A" onclick="toggleTier('A')">우수(A)</span>
        <span class="tier-pill pill-B on" data-tier="B" onclick="toggleTier('B')">양호(B)</span>
        <span class="tier-pill pill-C on" data-tier="C" onclick="toggleTier('C')">주의(C)</span>
        <span class="tier-pill pill-D on" data-tier="D" onclick="toggleTier('D')">위험(D)</span>
      </div>
      <div class="toggles">
        <label class="chk-label default-on"><input type="checkbox" id="chk-no-wp" checked onchange="applyFilters()" /> 직장·단체 제외 (기본)</label>
        <label class="chk-label"><input type="checkbox" id="chk-profit" onchange="applyFilters()" /> 흑자(ROA≥0)만</label>
        <label class="chk-label"><input type="checkbox" id="chk-liq" onchange="applyFilters()" /> 유동성 100%↑</label>
        <label class="chk-label"><input type="checkbox" id="chk-dissolved" onchange="applyFilters()" /> 해산·미공시 포함</label>
      </div>
    </div>
  </div>

  <!-- Results -->
  <div class="table-card">
    <div class="table-toolbar">
      <div class="result-info">조회 결과 <span id="res-cnt">0</span>개 금고</div>
      <div style="display:flex;gap:6px;align-items:center;">
        <select id="page-size" class="btn-sm" onchange="page=1;render();">
          <option value="50">50개씩 보기</option>
          <option value="100">100개씩 보기</option>
          <option value="200">200개씩 보기</option>
        </select>
      </div>
    </div>

    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th style="width:36px;">⭐</th>
            <th onclick="setSort('name_asc')">금고명</th>
            <th>지역</th>
            <th onclick="setSort('score_desc')">안정성 판정</th>
            <th onclick="setSort('score_desc')">점수</th>
            <th class="rate-th" onclick="setSort('rate_desc')">📱 모바일 우대(12M)</th>
            <th onclick="setSort('asset_desc')">자산총계(억)</th>
            <th onclick="setSort('eq_desc')">자기자본비율</th>
            <th onclick="setSort('npl_asc')">고정이하여신</th>
            <th>손실위험가중</th>
            <th onclick="setSort('liq_desc')">유동성비율</th>
            <th onclick="setSort('roa_desc')">ROA(%)</th>
            <th onclick="setSort('npl_imp')">고정이하 6M증감</th>
            <th>경보</th>
          </tr>
        </thead>
        <tbody id="tbody"></tbody>
      </table>
    </div>

    <div class="mobile-cards" id="mobile-cards"></div>

    <div class="pager">
      <button id="btn-prev" onclick="changePage(-1)">◀ 이전</button>
      <span id="page-info">1 / 1</span>
      <button id="btn-next" onclick="changePage(1)">다음 ▶</button>
    </div>
  </div>

  <div class="footer">
    금고 신용자료 업데이트: __CREDIT_DATE__ (새마을금고중앙회 통합재무정보시스템 2025.12말 · 2026.06말 결산) · 모바일 우대금리 업데이트: __RATE_DATE__ (MG더뱅킹정기예금 12개월)<br/>
    본 페이지의 안정성 점수(100점) 및 S~D 판정은 공식 재무제표 기반 참고 지표이며, 가입 전 해당 금고의 최신 공시와 우대조건을 함께 확인하세요.
  </div>
</div>

<!-- Detail Modal -->
<div class="modal-backdrop" id="modal-bg" onclick="if(event.target===this)closeModal()">
  <div class="modal">
    <div class="modal-header">
      <h2 id="m-title">금고 상세 진단</h2>
      <button class="modal-close" onclick="closeModal()">✕</button>
    </div>
    <div class="modal-body" id="m-body"></div>
  </div>
</div>

<div class="toast" id="toast"></div>

<script>
// Schema:
// [0:name, 1:r1, 2:r2, 3:op(1/0), 4:tier(S/A/B/C/D/X), 5:score, 6:alert,
//  7:asset26, 8:dep26, 9:eq26, 10:eqR26, 11:npl26, 12:lwr26, 13:liq26, 14:roa26, 15:ni26, 16:exp26, 17:fix26,
//  18:nplChg, 19:eqRChg, 20:roaChg, 21:astChgPct,
//  22:asset25, 23:eqR25, 24:npl25, 25:lwr25, 26:liq25, 27:roa25, 28:ni25,
//  29:isWP, 30:mobileRate, 31:rateDate, 32:extraProducts]
const RAW_DATA = __COMPACT_JSON__;

const TIER_META = {
  S: { label: "최우수(S)", color: "#10b981" },
  A: { label: "우수(A)",   color: "#22c55e" },
  B: { label: "양호(B)",   color: "#3b82f6" },
  C: { label: "주의(C)",   color: "#f59e0b" },
  D: { label: "위험(D)",   color: "#ef4444" },
  X: { label: "해산·미공시", color: "#94a3b8" },
};
const REGION_ORDER = ["서울","경기","인천","부산","대구","대전","광주","울산","세종","강원","충북","충남","전북","전남","경북","경남","제주"];

let activeTiers = new Set(["S","A","B","C","D"]);
let onlyFav = false;
let onlyImproving = false;
let filtered = [];
let page = 1;
let favs = new Set(JSON.parse(localStorage.getItem("kfcc_favs_v1") || "[]"));

function branchKey(r) { return r[1] + "|" + r[2] + "|" + r[0]; }
function fmtNum(v, d=1) { return v === null || v === undefined ? "-" : Number(v).toLocaleString("ko-KR", {minimumFractionDigits:d, maximumFractionDigits:d}); }
function fmtPct(v) { return v === null || v === undefined ? "-" : Number(v).toFixed(2) + "%"; }
function fmtRateBadge(r) {
  const v = r[30];
  if (v === null || v === undefined) return '<span style="color:#cbd5e1;">-</span>';
  const cls = v >= 3.9 ? "rate-pill top" : (v >= 3.6 ? "rate-pill high" : "rate-pill");
  return `<span class="${cls}">${v.toFixed(2)}%</span>`;
}
function fmtChg(v, invertGood=false) {
  if (v === null || v === undefined) return '<span class="chg-flat">-</span>';
  const sign = v > 0 ? "+" : "";
  const cls = Math.abs(v) < 0.01 ? "chg-flat" : ((invertGood ? v < 0 : v > 0) ? "chg-down" : "chg-up");
  return `<span class="${cls}">${sign}${v.toFixed(2)}%p</span>`;
}
function showToast(msg) {
  const t = document.getElementById("toast");
  t.textContent = msg;
  t.classList.add("show");
  setTimeout(() => t.classList.remove("show"), 2200);
}

function initFilters() {
  const r1Sel = document.getElementById("f-r1");
  const r1Counts = {};
  RAW_DATA.forEach(r => { if (r[3]===1 && r[29]===0) r1Counts[r[1]] = (r1Counts[r[1]]||0)+1; });
  REGION_ORDER.forEach(reg => {
    if (r1Counts[reg]) {
      const opt = document.createElement("option");
      opt.value = reg;
      opt.textContent = `${reg} (${r1Counts[reg]})`;
      r1Sel.appendChild(opt);
    }
  });
  updateFavCount();
  loadUrlParams();
  applyFilters();
}

function onRegion1Change() {
  const r1 = document.getElementById("f-r1").value;
  const r2Sel = document.getElementById("f-r2");
  r2Sel.innerHTML = '<option value="">전체 시/군/구</option>';
  if (r1) {
    const r2Set = new Set();
    RAW_DATA.forEach(r => { if (r[1] === r1 && r[3] === 1) r2Set.add(r[2]); });
    Array.from(r2Set).sort().forEach(r2 => {
      const opt = document.createElement("option");
      opt.value = r2;
      opt.textContent = r2;
      r2Sel.appendChild(opt);
    });
  }
  applyFilters();
}

function toggleTier(t) {
  clearPresetHighlight();
  onlyFav = false;
  onlyImproving = false;
  if (activeTiers.has(t)) activeTiers.delete(t);
  else activeTiers.add(t);
  syncTierPills();
  applyFilters();
}

function selectOnlyTier(t) {
  clearPresetHighlight();
  onlyFav = false;
  onlyImproving = false;
  if (activeTiers.size === 1 && activeTiers.has(t)) activeTiers = new Set(["S","A","B","C","D"]);
  else activeTiers = new Set([t]);
  syncTierPills();
  applyFilters();
}

function syncTierPills() {
  document.querySelectorAll(".tier-pill").forEach(el => el.classList.toggle("on", activeTiers.has(el.dataset.tier)));
}
function clearPresetHighlight() {
  document.querySelectorAll(".preset-btn").forEach(b => b.classList.remove("active"));
}

function applyPreset(name) {
  resetFilters(false);
  const btnMap = { highrate_safe:"pre-hot", recommended:"pre-rec", S:"pre-s", SA:"pre-sa", improving:"pre-imp", fav:"pre-fav", danger:"pre-danger" };
  if (btnMap[name]) document.getElementById(btnMap[name]).classList.add("active");
  if (name === "highrate_safe") {
    activeTiers = new Set(["S","A"]);
    document.getElementById("f-rate").value = "0.01";
    document.getElementById("f-sort").value = "rate_desc";
  } else if (name === "recommended") {
    activeTiers = new Set(["S","A"]);
    document.getElementById("f-asset").value = "1000";
    document.getElementById("chk-profit").checked = true;
  } else if (name === "S") {
    activeTiers = new Set(["S"]);
  } else if (name === "SA") {
    activeTiers = new Set(["S","A"]);
  } else if (name === "improving") {
    activeTiers = new Set(["S","A"]);
    onlyImproving = true;
    document.getElementById("f-sort").value = "npl_imp";
  } else if (name === "fav") {
    onlyFav = true;
    document.getElementById("chk-no-wp").checked = false;
  } else if (name === "danger") {
    activeTiers = new Set(["D"]);
    document.getElementById("f-sort").value = "eq_desc";
  }
  syncTierPills();
  applyFilters();
}

function resetFilters(runApply=true) {
  clearPresetHighlight();
  document.getElementById("q").value = "";
  document.getElementById("f-r1").value = "";
  document.getElementById("f-r2").innerHTML = '<option value="">전체 시/군/구</option>';
  document.getElementById("f-rate").value = "0";
  document.getElementById("f-asset").value = "0";
  document.getElementById("f-eq").value = "-999";
  document.getElementById("f-npl").value = "999";
  document.getElementById("f-sort").value = "score_desc";
  document.getElementById("chk-no-wp").checked = true;   // 직장·단체 기본 제외
  document.getElementById("chk-profit").checked = false;
  document.getElementById("chk-liq").checked = false;
  document.getElementById("chk-dissolved").checked = false;
  activeTiers = new Set(["S","A","B","C","D"]);
  onlyFav = false;
  onlyImproving = false;
  syncTierPills();
  if (runApply) applyFilters();
}

function setSort(val) {
  document.getElementById("f-sort").value = val;
  applyFilters();
}

function applyFilters() {
  const q = document.getElementById("q").value.trim().toLowerCase();
  const r1 = document.getElementById("f-r1").value;
  const r2 = document.getElementById("f-r2").value;
  const minRate = parseFloat(document.getElementById("f-rate").value);
  const minAsset = parseFloat(document.getElementById("f-asset").value);
  const minEq = parseFloat(document.getElementById("f-eq").value);
  const maxNpl = parseFloat(document.getElementById("f-npl").value);
  const noWp = document.getElementById("chk-no-wp").checked;
  const onlyProfit = document.getElementById("chk-profit").checked;
  const onlyLiq = document.getElementById("chk-liq").checked;
  const incDis = document.getElementById("chk-dissolved").checked;
  const sortBy = document.getElementById("f-sort").value;

  filtered = RAW_DATA.filter(r => {
    if (!incDis && r[3] !== 1) return false;
    if (r[3] === 1 && !activeTiers.has(r[4])) return false;
    if (onlyFav && !favs.has(branchKey(r))) return false;
    if (onlyImproving && (r[18] === null || r[18] >= 0)) return false;
    if (noWp && r[29] === 1) return false;
    if (r1 && r[1] !== r1) return false;
    if (r2 && r[2] !== r2) return false;
    if (q && !(r[0].toLowerCase().includes(q) || r[1].toLowerCase().includes(q) || r[2].toLowerCase().includes(q))) return false;
    if (minRate > 0 && (r[30] === null || r[30] < minRate)) return false;
    if (minAsset > 0 && (r[7] === null || r[7] < minAsset)) return false;
    if (minEq > -900 && (r[10] === null || r[10] < minEq)) return false;
    if (maxNpl < 900 && (r[11] === null || r[11] > maxNpl)) return false;
    if (onlyProfit && (r[14] === null || r[14] < 0)) return false;
    if (onlyLiq && (r[13] === null || r[13] < 100)) return false;
    return true;
  });

  const numCmp = (a, b, asc=false) => {
    if (a === null && b === null) return 0;
    if (a === null) return 1;
    if (b === null) return -1;
    return asc ? a - b : b - a;
  };
  filtered.sort((a, b) => {
    if (a[3] !== b[3]) return b[3] - a[3];
    switch (sortBy) {
      case "rate_desc":  return numCmp(a[30], b[30], false) || numCmp(a[5], b[5], false);
      case "asset_desc": return numCmp(a[7], b[7], false);
      case "eq_desc":    return numCmp(a[10], b[10], false);
      case "npl_asc":    return numCmp(a[11], b[11], true);
      case "liq_desc":   return numCmp(a[13], b[13], false);
      case "roa_desc":   return numCmp(a[14], b[14], false);
      case "npl_imp":    return numCmp(a[18], b[18], true);
      case "name_asc":   return a[0].localeCompare(b[0], "ko");
      default:           return numCmp(a[5], b[5], false) || numCmp(a[30], b[30], false) || numCmp(a[7], b[7], false);
    }
  });

  page = 1;
  updateKpis();
  renderTierBar();
  render();
}

function updateKpis() {
  const act = filtered.filter(r => r[3] === 1);
  const n = filtered.length;
  const safeN = act.filter(r => r[4] === "S" || r[4] === "A").length;
  const noWp = document.getElementById("chk-no-wp").checked;
  const avg = idx => {
    const vals = act.map(r => r[idx]).filter(v => v !== null);
    return vals.length ? vals.reduce((a,b)=>a+b,0)/vals.length : null;
  };
  const rateVals = act.map(r => r[30]).filter(v => v !== null);
  const avgRate = rateVals.length ? rateVals.reduce((a,b)=>a+b,0)/rateVals.length : null;
  const maxRate = rateVals.length ? Math.max(...rateVals) : null;

  document.getElementById("k-count").textContent = n.toLocaleString() + "개";
  document.getElementById("k-sub").textContent = noWp ? `직장·단체 제외 지역금고` : `직장·단체 포함 전체`;
  document.getElementById("k-safe").textContent = safeN.toLocaleString() + "개";
  document.getElementById("k-safe-pct").textContent = act.length ? `필터 내 비중 ${(safeN/act.length*100).toFixed(1)}%` : "-";
  document.getElementById("k-rate").textContent = fmtPct(avgRate);
  document.getElementById("k-rate-max").textContent = maxRate !== null ? `최고 ${maxRate.toFixed(2)}% (${rateVals.length}곳)` : "모바일 우대 미확인";
  document.getElementById("k-eq").textContent = fmtPct(avg(10));
  document.getElementById("k-npl").textContent = fmtPct(avg(11));
  const avgRoa = avg(14);
  const roaEl = document.getElementById("k-roa");
  roaEl.textContent = fmtPct(avgRoa);
  roaEl.className = "kpi-val " + (avgRoa !== null ? (avgRoa >= 0 ? "kpi-good" : "kpi-bad") : "");
}

function renderTierBar() {
  const counts = { S:0, A:0, B:0, C:0, D:0 };
  const noWp = document.getElementById("chk-no-wp").checked;
  const r1 = document.getElementById("f-r1").value;
  const base = RAW_DATA.filter(r => {
    if (r[3] !== 1) return false;
    if (noWp && r[29] === 1) return false;
    if (r1 && r[1] !== r1) return false;
    return true;
  });
  base.forEach(r => { if (counts[r[4]] !== undefined) counts[r[4]]++; });
  const total = base.length || 1;
  const bar = document.getElementById("tier-bar");
  const leg = document.getElementById("tier-legend");
  bar.innerHTML = "";
  leg.innerHTML = "";
  ["S","A","B","C","D"].forEach(t => {
    const pct = counts[t] / total * 100;
    const seg = document.createElement("div");
    seg.className = "tier-seg";
    seg.style.width = pct + "%";
    seg.style.background = TIER_META[t].color;
    seg.title = `${TIER_META[t].label}: ${counts[t]}개 (${pct.toFixed(1)}%)`;
    seg.onclick = () => selectOnlyTier(t);
    bar.appendChild(seg);

    const item = document.createElement("div");
    item.className = "legend-item";
    item.onclick = () => selectOnlyTier(t);
    item.innerHTML = `<span class="dot" style="background:${TIER_META[t].color}"></span><b>${TIER_META[t].label}</b> ${counts[t]}개 (${pct.toFixed(1)}%)`;
    leg.appendChild(item);
  });
}

function render() {
  const ps = parseInt(document.getElementById("page-size").value, 10);
  const totalPages = Math.max(1, Math.ceil(filtered.length / ps));
  if (page > totalPages) page = totalPages;
  const slice = filtered.slice((page - 1) * ps, page * ps);

  document.getElementById("res-cnt").textContent = filtered.length.toLocaleString();
  document.getElementById("page-info").textContent = `${page} / ${totalPages} 페이지`;
  document.getElementById("btn-prev").disabled = page <= 1;
  document.getElementById("btn-next").disabled = page >= totalPages;

  const tbody = document.getElementById("tbody");
  if (!slice.length) {
    tbody.innerHTML = `<tr><td colspan="14" class="center" style="padding:36px;color:var(--muted);">조건에 맞는 새마을금고가 없습니다. 필터를 완화하거나 초기화해 보세요.</td></tr>`;
  } else {
    tbody.innerHTML = slice.map((r, i) => {
      const idx = (page - 1) * ps + i;
      const isFav = favs.has(branchKey(r));
      const eqCls = r[10]===null ? "" : (r[10]<=0 ? "val-bad" : (r[10]>=7 ? "val-good" : (r[10]<4 ? "val-warn" : "")));
      const nplCls = r[11]===null ? "" : (r[11]>10 ? "val-bad" : (r[11]<=3 ? "val-good" : (r[11]>6 ? "val-warn" : "")));
      const roaCls = r[14]===null ? "" : (r[14]<0 ? "val-bad" : (r[14]>=0.4 ? "val-good" : ""));
      const liqCls = r[13]===null ? "" : (r[13]<80 ? "val-bad" : (r[13]>=120 ? "val-good" : ""));
      const alertHtml = r[6] === "정상" ? '<span style="color:#94a3b8;font-size:0.75rem;">정상</span>' : `<span class="val-bad" style="font-size:0.74rem;">${r[6]}</span>`;
      return `<tr onclick="openDetail(${idx})">
        <td class="center" onclick="event.stopPropagation();toggleFav(${idx})"><button class="star-btn ${isFav?'fav':''}">${isFav?'★':'☆'}</button></td>
        <td class="left"><b>${r[0]}</b>${r[29]?'<span class="wp-tag">직장·단체</span>':''}</td>
        <td class="left" style="color:var(--muted);">${r[1]} ${r[2]}</td>
        <td class="center"><span class="badge badge-${r[4]}">${TIER_META[r[4]].label}</span></td>
        <td><b>${r[5]!==null?r[5].toFixed(1):'-'}</b></td>
        <td class="center">${fmtRateBadge(r)}</td>
        <td>${fmtNum(r[7], 1)}</td>
        <td class="${eqCls}">${fmtPct(r[10])}</td>
        <td class="${nplCls}">${fmtPct(r[11])}</td>
        <td class="${r[12]!==null&&(r[12]<0||r[12]>30)?'val-bad':''}">${fmtPct(r[12])}</td>
        <td class="${liqCls}">${fmtPct(r[13])}</td>
        <td class="${roaCls}">${fmtPct(r[14])}</td>
        <td>${fmtChg(r[18], true)}</td>
        <td class="center">${alertHtml}</td>
      </tr>`;
    }).join("");
  }

  const mc = document.getElementById("mobile-cards");
  if (!slice.length) {
    mc.innerHTML = `<div style="text-align:center;padding:30px;color:var(--muted);">조건에 맞는 새마을금고가 없습니다.</div>`;
  } else {
    mc.innerHTML = slice.map((r, i) => {
      const idx = (page - 1) * ps + i;
      const isFav = favs.has(branchKey(r));
      return `<div class="m-card" onclick="openDetail(${idx})">
        <div class="m-card-head">
          <div>
            <span class="m-name">${r[0]}</span>${r[29]?'<span class="wp-tag">직장·단체</span>':''}
            <div class="m-region">${r[1]} ${r[2]} · 자산 ${fmtNum(r[7],0)}억</div>
          </div>
          <div style="display:flex;align-items:center;gap:5px;">
            <span class="badge badge-${r[4]}">${TIER_META[r[4]].label} ${r[5]!==null?r[5].toFixed(0)+'점':''}</span>
            <button class="star-btn ${isFav?'fav':''}" onclick="event.stopPropagation();toggleFav(${idx})">${isFav?'★':'☆'}</button>
          </div>
        </div>
        ${r[6]!=='정상'?`<div style="font-size:0.75rem;color:#dc2626;font-weight:700;margin-bottom:6px;">⚠️ 경보: ${r[6]}</div>`:''}
        <div class="m-metrics">
          <div class="m-metric rate-m"><div class="ml">모바일 우대</div><div class="mv kpi-blue">${fmtPct(r[30])}</div></div>
          <div class="m-metric"><div class="ml">자기자본</div><div class="mv ${r[10]<=0?'val-bad':(r[10]>=7?'val-good':'')}">${fmtPct(r[10])}</div></div>
          <div class="m-metric"><div class="ml">고정이하</div><div class="mv ${r[11]>10?'val-bad':(r[11]<=3?'val-good':'')}">${fmtPct(r[11])}</div></div>
          <div class="m-metric"><div class="ml">ROA</div><div class="mv ${r[14]<0?'val-bad':'val-good'}">${fmtPct(r[14])}</div></div>
        </div>
      </div>`;
    }).join("");
  }
}

function changePage(d) { page += d; render(); window.scrollTo({ top: 0, behavior: "smooth" }); }

function toggleFav(idx) {
  const k = branchKey(filtered[idx]);
  if (favs.has(k)) favs.delete(k); else favs.add(k);
  localStorage.setItem("kfcc_favs_v1", JSON.stringify(Array.from(favs)));
  updateFavCount();
  render();
}
function updateFavCount() { document.getElementById("fav-cnt").textContent = favs.size; }

function calcBreakdown(r) {
  const eq = r[10], npl = r[11], lwr = r[12], roa = r[14], liq = r[13], ast = r[7], exp = r[16];
  const pEq = eq===null?0:(eq>=9?25:(eq>=7?21:(eq>=5?15:(eq>=3?8:(eq>0?3:0)))));
  const pNpl = npl===null?0:(npl<=2.5?25:(npl<=4.5?20:(npl<=6.5?14:(npl<=9?7:0))));
  const pLwr = lwr===null?0:(lwr<0?0:(lwr<=7?15:(lwr<=13?11:(lwr<=22?6:0))));
  const pRoa = roa===null?0:(roa>=0.6?15:(roa>=0.25?12:(roa>=0?8:(roa>=-0.5?3:0))));
  const pLiq = liq===null?0:(liq>=150?12:(liq>=110?9:(liq>=100?6:(liq>=80?3:0))));
  const pSz = (ast===null?0:(ast>=3000?5:(ast>=1500?4:(ast>=800?3:1)))) + (exp===null?0:(exp<=95?3:(exp<=100?2:0)));
  return [
    ["자기자본비율", pEq, 25], ["고정이하여신비율", pNpl, 25], ["손실위험도가중", pLwr, 15],
    ["수익성 (ROA)", pRoa, 15], ["유동성비율", pLiq, 12], ["규모·영업효율", pSz, 8],
  ];
}

function buildComment(r) {
  if (r[3] !== 1) return "2026년 6월말 기준 해산·합병되었거나 공시가 존재하지 않는 금고입니다.";
  if (r[6] !== "정상") return `⚠️ 주의: [${r[6]}] 위험 기준에 해당하여 자동 위험(D) 판정을 받았습니다. 예치 전 반드시 최신 공시를 확인하세요.`;
  const rateNote = r[30] !== null ? ` (모바일 우대 12개월 ${r[30].toFixed(2)}%)` : "";
  if (r[4] === "S") return `✅ 전국 최상위권 초우량 금고입니다${rateNote}. 자기자본비율(${fmtPct(r[10])})과 부실여신 관리(${fmtPct(r[11])})가 매우 탄탄합니다.`;
  if (r[4] === "A") return `🟢 재무 건전성이 우수한 안정 금고입니다${rateNote}. 6개월 고정이하여신 변화(${r[18]!==null?(r[18]>0?'+':'')+r[18].toFixed(2)+'%p':'-'})도 함께 확인하세요.`;
  if (r[4] === "B") return `🔵 평균 이상의 무난한 금고입니다${rateNote}. 수익성(ROA ${fmtPct(r[14])})과 연체 추이를 보며 활용하세요.`;
  return `🟡 일부 건전성·수익성 지표가 다소 약화되어 있습니다${rateNote}. 예금자보호 한도 내 분산 예치를 권장합니다.`;
}

function openDetail(idx) {
  const r = filtered[idx];
  document.getElementById("m-title").innerHTML = `${r[0]} <span style="font-size:0.84rem;font-weight:500;opacity:0.85;">(${r[1]} ${r[2]})</span>`;
  const bars = calcBreakdown(r).map(([lbl, pt, mx]) => {
    const pct = Math.round(pt / mx * 100);
    const col = pct >= 80 ? "#10b981" : (pct >= 55 ? "#3b82f6" : (pct >= 35 ? "#f59e0b" : "#ef4444"));
    return `<div class="sbar-row"><span>${lbl}</span><div class="sbar-track"><div class="sbar-fill" style="width:${pct}%;background:${col}"></div></div><span style="text-align:right;font-weight:700;">${pt} / ${mx}</span></div>`;
  }).join("");

  const rateBanner = `
    <div class="rate-banner">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px;">
        <b style="font-size:0.86rem;color:#1e3a8a;">📱 모바일 우대예금 (MG더뱅킹정기예금 · 12개월)</b>
        <span style="font-size:0.74rem;color:var(--muted);">금리 업데이트: ${r[31] || "미수집"}</span>
      </div>
      <div class="rate-main-row">
        <div class="rate-big">${r[30] !== null ? "연 " + r[30].toFixed(2) + "%" : "미확인"}</div>
        <span style="font-size:0.76rem;color:var(--muted);">신용자료 기준일: __CREDIT_DATE__ (2026.06말 결산)</span>
      </div>
      ${r[32] ? `<div style="margin-top:8px;font-size:0.75rem;color:#334155;"><b>기타 상품 참고:</b> ${r[32]}</div>` : ""}
    </div>`;

  document.getElementById("m-body").innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:12px;">
      <div style="display:flex;align-items:center;gap:8px;">
        <span class="badge badge-${r[4]}" style="font-size:0.95rem;padding:5px 12px;">${TIER_META[r[4]].label}</span>
        <span style="font-size:1.3rem;font-weight:800;color:var(--navy);">${r[5]!==null?r[5].toFixed(1)+'점':'-'} <span style="font-size:0.8rem;color:var(--muted);font-weight:500;">/ 100점</span></span>
      </div>
      <a href="https://www.kfcc.co.kr/gumgo/regulardisclosure.do" target="_blank" rel="noopener" class="btn-sm" style="text-decoration:none;color:var(--primary);border-color:#93c5fd;">새마을금고 정기공시 열기 ↗</a>
    </div>
    ${rateBanner}
    <div class="summary-box">${buildComment(r)}</div>
    <div style="font-size:0.84rem;font-weight:700;color:var(--navy);margin-bottom:8px;">📊 항목별 안정성 점수 세부 내역</div>
    <div class="score-bars">${bars}</div>
    <div style="font-size:0.84rem;font-weight:700;color:var(--navy);margin-bottom:8px;">📈 2025.12말 vs 2026.06말 주요 지표 비교</div>
    <table class="cmp-table">
      <thead><tr><th style="text-align:left;">재무·건전성 지표</th><th>2025.12말</th><th>2026.06말</th><th>6개월 변화</th></tr></thead>
      <tbody>
        <tr><td>자산총계 (억원)</td><td>${fmtNum(r[22],1)}</td><td><b>${fmtNum(r[7],1)}</b></td><td>${r[21]!==null?(r[21]>0?'+':'')+r[21].toFixed(1)+'%':'-'}</td></tr>
        <tr><td>예수부채 / 고객예금 (억원)</td><td>-</td><td>${fmtNum(r[8],1)}</td><td>-</td></tr>
        <tr><td>자본총계 (억원)</td><td>-</td><td class="${r[9]<=0?'val-bad':''}"><b>${fmtNum(r[9],1)}</b></td><td>-</td></tr>
        <tr><td>자기자본비율 (자본/자산)</td><td>${fmtPct(r[23])}</td><td class="${r[10]<=0?'val-bad':(r[10]>=7?'val-good':'')}"><b>${fmtPct(r[10])}</b></td><td>${fmtChg(r[19], false)}</td></tr>
        <tr><td>고정이하여신비율 (부실여신)</td><td>${fmtPct(r[24])}</td><td class="${r[11]>10?'val-bad':(r[11]<=3?'val-good':'')}"><b>${fmtPct(r[11])}</b></td><td>${fmtChg(r[18], true)}</td></tr>
        <tr><td>손실위험도가중여신비율</td><td>${fmtPct(r[25])}</td><td class="${r[12]<0||r[12]>30?'val-bad':''}"><b>${fmtPct(r[12])}</b></td><td>-</td></tr>
        <tr><td>유동성비율 (100%↑ 권장)</td><td>${fmtPct(r[26])}</td><td class="${r[13]<80?'val-bad':(r[13]>=120?'val-good':'')}"><b>${fmtPct(r[13])}</b></td><td>-</td></tr>
        <tr><td>총자산순이익률 (ROA)</td><td>${fmtPct(r[27])}</td><td class="${r[14]<0?'val-bad':(r[14]>=0.4?'val-good':'')}"><b>${fmtPct(r[14])}</b></td><td>${fmtChg(r[20], false)}</td></tr>
        <tr><td>당기순손익 (억원)</td><td>${fmtNum(r[28],1)}</td><td class="${r[15]<0?'val-bad':''}"><b>${fmtNum(r[15],1)}</b></td><td>-</td></tr>
        <tr><td>수지비율 (100%↓ 흑자)</td><td>-</td><td>${fmtPct(r[16])}</td><td>-</td></tr>
        <tr><td>고정자산비율</td><td>-</td><td>${fmtPct(r[17])}</td><td>-</td></tr>
      </tbody>
    </table>
  `;
  document.getElementById("modal-bg").classList.add("open");
}

function openGuide() {
  document.getElementById("m-title").textContent = "🛡️ 안정성·신용도 자동 판정 기준";
  document.getElementById("m-body").innerHTML = `
    <div class="summary-box">
      • <b>금고 신용자료 업데이트:</b> __CREDIT_DATE__ (통합재무정보시스템 2025.12~2026.06 결산 6종)<br/>
      • <b>모바일 우대금리 업데이트:</b> __RATE_DATE__ (MG더뱅킹정기예금 12개월 전용)<br/>
      • <b>기본 필터:</b> 일반 가입이 제한되는 직장·단체금고(추정)는 기본 제외되어 있습니다.
    </div>
    <table class="cmp-table" style="margin-bottom:14px;">
      <thead><tr><th style="text-align:left;">평가 항목</th><th>배점</th><th style="text-align:left;">우수 / 위험 기준</th></tr></thead>
      <tbody>
        <tr><td>자기자본비율 (자본/자산)</td><td>25점</td><td style="text-align:left;">9%↑ 만점 / 7%↑ 우수 / <b>0%↓ 완전자본잠식(즉시 위험D)</b></td></tr>
        <tr><td>고정이하여신비율</td><td>25점</td><td style="text-align:left;">2.5%↓ 만점 / 4.5%↓ 우수 / <b>12%↑ 즉시 위험D</b></td></tr>
        <tr><td>손실위험도가중여신비율</td><td>15점</td><td style="text-align:left;">7%↓ 만점 / 13%↓ 우수 / <b>35%↑ 또는 음수(-) 즉시 위험D</b></td></tr>
        <tr><td>총자산순이익률 (ROA)</td><td>15점</td><td style="text-align:left;">0.6%↑ 만점 / 0%↑ 흑자 / 마이너스(-) 감점</td></tr>
        <tr><td>유동성비율</td><td>12점</td><td style="text-align:left;">150%↑ 만점 / 100%↑ 안전 / <b>80%↓ 즉시 위험D</b></td></tr>
        <tr><td>자산규모 + 수지비율</td><td>8점</td><td style="text-align:left;">자산 3,000억↑(5점) + 수지비율 95%↓(3점)</td></tr>
      </tbody>
    </table>
    <div style="font-size:0.83rem;color:#334155;line-height:1.7;">
      • <span class="badge badge-S">최우수(S)</span> 85점 이상 & 위험경보 없음<br/>
      • <span class="badge badge-A">우수(A)</span> 70~84.9점 & 위험경보 없음<br/>
      • <span class="badge badge-B">양호(B)</span> 55~69.9점<br/>
      • <span class="badge badge-C">주의(C)</span> 40~54.9점<br/>
      • <span class="badge badge-D">위험(D)</span> 40점 미만 또는 4대 하드 위험선 해당
    </div>
  `;
  document.getElementById("modal-bg").classList.add("open");
}

function closeModal() { document.getElementById("modal-bg").classList.remove("open"); }

function copyShareUrl() {
  const params = new URLSearchParams();
  const q = document.getElementById("q").value.trim();
  const r1 = document.getElementById("f-r1").value;
  const r2 = document.getElementById("f-r2").value;
  const rate = document.getElementById("f-rate").value;
  const asset = document.getElementById("f-asset").value;
  const npl = document.getElementById("f-npl").value;
  const sort = document.getElementById("f-sort").value;
  const noWp = document.getElementById("chk-no-wp").checked;
  if (q) params.set("q", q);
  if (r1) params.set("r1", r1);
  if (r2) params.set("r2", r2);
  if (rate !== "0") params.set("rate", rate);
  if (asset !== "0") params.set("asset", asset);
  if (npl !== "999") params.set("npl", npl);
  if (sort !== "score_desc") params.set("sort", sort);
  if (!noWp) params.set("wp", "1");
  if (activeTiers.size < 5) params.set("tiers", Array.from(activeTiers).join(","));
  const url = window.location.origin + window.location.pathname + (params.toString() ? "?" + params.toString() : "");
  navigator.clipboard.writeText(url).then(() => showToast("🔗 현재 필터가 적용된 공유 링크를 복사했습니다!")).catch(() => prompt("아래 링크를 복사하세요:", url));
}

function loadUrlParams() {
  const p = new URLSearchParams(window.location.search);
  if (p.get("q")) document.getElementById("q").value = p.get("q");
  if (p.get("r1")) {
    document.getElementById("f-r1").value = p.get("r1");
    onRegion1Change();
    if (p.get("r2")) document.getElementById("f-r2").value = p.get("r2");
  }
  if (p.get("rate")) document.getElementById("f-rate").value = p.get("rate");
  if (p.get("asset")) document.getElementById("f-asset").value = p.get("asset");
  if (p.get("npl")) document.getElementById("f-npl").value = p.get("npl");
  if (p.get("sort")) document.getElementById("f-sort").value = p.get("sort");
  if (p.get("wp") === "1") document.getElementById("chk-no-wp").checked = false;
  if (p.get("tiers")) {
    activeTiers = new Set(p.get("tiers").split(","));
    syncTierPills();
  }
}

function exportCsv() {
  const hdr = ["금고명","시/도","군/구","안정성판정","점수","위험경보","모바일우대금리(MG더뱅킹,%)","금리업데이트일","자산총계(억)","자기자본비율(%)","고정이하여신(%)","유동성비율(%)","ROA(%)","당기순손익(억)","고정이하6M증감(%p)","기타예금참고"];
  const lines = [hdr.join(",")];
  filtered.forEach(r => {
    const row = [r[0], r[1], r[2], TIER_META[r[4]].label, r[5]??"", r[6], r[30]??"", r[31]||"", r[7]??"", r[10]??"", r[11]??"", r[13]??"", r[14]??"", r[15]??"", r[18]??"", r[32]||""];
    lines.push(row.map(v => `"${String(v).replace(/"/g,'""')}"`).join(","));
  });
  const blob = new Blob(["\uFEFF" + lines.join("\n")], { type: "text/csv;charset=utf-8;" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `새마을금고_모바일우대_필터결과_${filtered.length}개.csv`;
  a.click();
  showToast(`⬇️ ${filtered.length}개 금고 CSV 저장 완료!`);
}

window.addEventListener("keydown", e => { if (e.key === "Escape") closeModal(); });
initFilters();
</script>
</body>
</html>
"""


def main():
    with open(DATA_JSON, "r", encoding="utf-8") as f:
        meta = json.load(f)
    compact = compact_records(meta["records"])
    mobile_rate_cnt = sum(1 for r in meta["records"] if r["status_op"] == "정상영업" and r.get("mobile_rate") is not None)
    credit_dt = meta.get("credit_updated_at") or meta.get("generated_at", "2026-12-22")[:10].replace("-", ".")
    rate_dt = meta.get("rate_updated_at", "2026.12.22")
    compact_str = json.dumps(compact, ensure_ascii=False, separators=(",", ":"))
    html = (
        HTML_TEMPLATE
        .replace("__COMPACT_JSON__", compact_str)
        .replace("__CREDIT_DATE__", credit_dt)
        .replace("__RATE_DATE__", rate_dt)
        .replace("__MOBILE_RATE_COUNT__", f"{mobile_rate_cnt:,}")
    )
    with open(OUT_HTML, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"✅ Generated {OUT_HTML} ({os.path.getsize(OUT_HTML)//1024} KB, mobile rates: {mobile_rate_cnt})")


if __name__ == "__main__":
    main()
