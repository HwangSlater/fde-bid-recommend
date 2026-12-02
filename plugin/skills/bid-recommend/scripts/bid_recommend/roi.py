"""ROI(S-6) 산식(기준 A-5).

ROI = (예상 매출 − 수행 원가 − 제안 원가) ÷ (수행 원가 + 제안 원가)
값이 하나라도 없으면 계산하지 않고 「보류」로 둔다. 값을 지어내지 않는다(P-1).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .common import Score, to_num

# 설정 시트에서 와야 하는 값과 화면에 보일 이름
SETTING_LABELS = {
    "bid_ratio_default": "제안 금액 비율",
    "instructor_rate_per_hour": "강사 시간당 단가",
    "ops_allocation": "운영 투입률",
    "monthly_labor_cost": "월 인건비",
    "expense_rate": "경비율",
    "proposal_hours_std": "표준 제안 공수",
    "hourly_labor_cost": "시간당 인건비",
    "min_roi": "최소 ROI",
}
NOTICE_LABELS = {"budget_krw": "사업금액", "total_hours": "강의 시간", "months": "사업 기간(월)"}


@dataclass
class RoiResult:
    roi: float | None
    missing: list[str]
    steps: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)


def min_roi_from_margin(margin: float) -> float:
    """인터뷰에서 「매출 대비 이익률 m」으로 답을 받으면 원가 대비 ROI로 바꾼다. 20% → 25%."""
    return margin / (1 - margin)


def bid_ratio(settings_roi: dict, history: list[dict], project_type: str | None):
    """성과 문서에 같은 유형 이력이 있으면 그 평균, 없으면 설정값."""
    ratios = [h["bid_ratio"] for h in history if h.get("project_type") == project_type and h.get("bid_ratio")]
    if ratios:
        return sum(ratios) / len(ratios), f"성과 문서 같은 유형 {len(ratios)}건 평균"
    return settings_roi.get("bid_ratio_default"), "설정 시트"


def compute(notice: dict, settings_roi: dict, history: list[dict]) -> RoiResult:
    ratio, ratio_src = bid_ratio(settings_roi, history, notice.get("project_type"))
    values = {k: settings_roi.get(k) for k in SETTING_LABELS}
    values["bid_ratio_default"] = ratio
    missing = [SETTING_LABELS[k] for k, v in values.items() if v is None]
    nums = {k: to_num(notice.get(k)) for k in NOTICE_LABELS}   # 「1,000」 같은 글자도 숫자로
    missing += [NOTICE_LABELS[k] for k in NOTICE_LABELS if nums[k] is None]
    if missing:
        return RoiResult(None, missing)

    result = RoiResult(None, [])
    budget = nums["budget_krw"]
    vat = notice.get("budget_vat_included")
    supply = budget / 1.1 if vat == "Y" else budget
    if vat not in ("Y", "N"):
        result.assumptions.append("부가세 포함 여부 미확인 → 사업금액을 그대로 공급가액으로 씀")
    instructors = to_num(notice.get("instructors"))
    if not instructors:
        instructors = 1
        result.assumptions.append("강사 수 가정: 1명")

    revenue = supply * ratio
    instructor_cost = nums["total_hours"] * instructors * values["instructor_rate_per_hour"]
    ops_cost = nums["months"] * values["ops_allocation"] * values["monthly_labor_cost"]
    expense = supply * values["expense_rate"]
    run_cost = instructor_cost + ops_cost + expense
    proposal_cost = values["proposal_hours_std"] * values["hourly_labor_cost"]
    total_cost = run_cost + proposal_cost
    result.roi = (revenue - total_cost) / total_cost if total_cost else None
    result.steps = [
        f"공급가액 {supply:,.0f}원" + (" (사업금액 ÷ 1.1)" if vat == "Y" else ""),
        f"예상 매출 {revenue:,.0f}원 = 공급가액 × {ratio:.0%} ({ratio_src})",
        f"강사비 {instructor_cost:,.0f}원 = {nums['total_hours']:g}시간 × {instructors:g}명 × {values['instructor_rate_per_hour']:,}원",
        f"운영 인건비 {ops_cost:,.0f}원 = {nums['months']:g}개월 × {values['ops_allocation']} × {values['monthly_labor_cost']:,}원",
        f"경비 {expense:,.0f}원 = 공급가액 × {values['expense_rate']:.0%}",
        f"제안 원가 {proposal_cost:,.0f}원 = {values['proposal_hours_std']}시간 × {values['hourly_labor_cost']:,}원",
    ]
    return result


def score(notice: dict, settings_roi: dict, history: list[dict]) -> tuple[Score, RoiResult]:
    res = compute(notice, settings_roi, history)
    if res.roi is None:
        why = "산출 불가: " + (", ".join(res.missing) if res.missing else "원가 0") + " 미입력"
        return Score("S-6", "보류", 0.5, why), res
    min_roi = settings_roi["min_roi"]
    pct = f"ROI {res.roi:.1%}"
    if res.roi >= min_roi:
        return Score("S-6", "상", 1.0, f"{pct} ≥ 최소 {min_roi:.0%}"), res
    if res.roi >= 0:
        return Score("S-6", "중", 0.5, f"{pct}, 최소 {min_roi:.0%} 미만"), res
    return Score("S-6", "하", 0.0, f"{pct}, 마이너스"), res
