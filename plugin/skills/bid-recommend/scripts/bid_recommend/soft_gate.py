"""Soft Gate(기준 A-3, A-4). 항목마다 상 1.0 / 중 0.5 / 하 0으로 정하고 가중치를 곱해 더한다.

판정마다 한 줄 근거를 남긴다. 차별화(S-2)는 공고 원문 인용이 있어야 상·중을 준다.
"""
from __future__ import annotations

from . import roi as roi_mod
from .common import Score, to_num
from .track_record import count_for_s1

LEVEL = {"상": 1.0, "중": 0.5, "하": 0.0}


def s1(notice, perfs, settings) -> Score:
    gate = settings["hard_gate"]
    with_cert, same = count_for_s1(perfs, notice, gate["outlier_amount_krw"], gate["dup_amount_gap"])
    if with_cert >= 2:
        return Score("S-1", "상", 1.0, f"동일 실적 {same}건 중 증명서 보유 {with_cert}건")
    if same >= 1:
        return Score("S-1", "중", 0.5, f"동일 실적 {same}건(증명서 보유 {with_cert}건)")
    return Score("S-1", "하", 0.0, "동일 실적 없음")


def _quoted(flag) -> tuple[bool, str]:
    """{value, quote} 모양. 인용이 없으면 근거가 없는 것으로 본다."""
    if isinstance(flag, dict) and flag.get("value") and flag.get("quote"):
        return True, flag["quote"]
    return False, ""


def s2(notice) -> Score:
    diff = notice.get("differentiation")
    if not isinstance(diff, dict):   # 「미확인」이나 빈 값: 인용이 없으니 근거 없음
        diff = {}
    ok, quote = _quoted(diff.get("pre_post_diagnosis"))
    if ok:
        return Score("S-2", "상", 1.0, f"과업에 사전·사후 역량진단 명시: {quote}")
    ok, quote = _quoted(diff.get("platform_ax"))
    if ok:
        return Score("S-2", "중", 0.5, f"자사 학습 플랫폼·AX 컨설팅으로 대응 가능: {quote}")
    return Score("S-2", "하", 0.0, "과업에서 차별화 근거를 찾지 못함")


def _eok(krw: int) -> str:
    """1억 단위 금액을 「3억」처럼 쓴다."""
    return f"{krw / 100_000_000:g}억"


def s3(notice, settings) -> Score:
    bands = settings["size_bands_krw"]
    budget = to_num(notice.get("budget_krw"))
    if budget is None:
        return Score("S-3", "보류", 0.5, "사업금액 미확인")
    won = f"{budget:,.0f}원"
    lo, hi, low_from = bands["best_min"], bands["best_max"], bands["low_from"]
    if budget >= low_from:
        return Score("S-3", "하", 0.0, f"{won}, {_eok(low_from)} 이상이라 대형사 경쟁 예상")
    if lo <= budget <= hi:
        return Score("S-3", "상", 1.0, f"{won}, 표준 구간 {_eok(lo)}～{_eok(hi)}")
    return Score("S-3", "중", 0.5, f"{won}, 표준 구간 {_eok(lo)}～{_eok(hi)} 밖")


def s4(notice, settings) -> Score:
    ptype, ctype = notice.get("project_type"), notice.get("client_type")
    if ptype in settings["reusable_project_types"] and ctype in settings["cert_issuer_client_types"]:
        return Score("S-4", "상", 1.0, f"{ptype}, {ctype} 발주라 실적증명서 발급 가능")
    line = notice.get("business_line")
    if line in settings["company_business_lines"]:
        return Score("S-4", "중", 0.5, f"교육 용역은 아니나 회사 사업({line})에 해당")
    return Score("S-4", "하", 0.0, "회사 3대 사업 밖")


def s5(notice, settings) -> Score:
    cls = notice.get("agency_class")
    brand = settings["agency_brand"]
    if cls in brand["high"]:
        return Score("S-5", "상", 1.0, f"발주처 구분: {cls}")
    if cls in brand["medium"]:
        return Score("S-5", "중", 0.5, f"발주처 구분: {cls}")
    return Score("S-5", "하", 0.0, f"발주처 구분: {cls or '미확인'}")


def grade_of(total: float, settings) -> str:
    bands = settings["grade_bands"]
    if total >= bands["high_min"]:
        return "높음"
    if total >= bands["normal_min"]:
        return "보통"
    return "낮음"


def run(notice, perfs, settings, history):
    s6, roi_res = roi_mod.score(notice, settings["roi"], history)
    scores = [s1(notice, perfs, settings), s2(notice), s3(notice, settings),
              s4(notice, settings), s5(notice, settings), s6]
    weights = settings["weights"]
    total = round(sum(s.value * weights[s.item_id] for s in scores), 1)
    return scores, total, grade_of(total, settings), roi_res
