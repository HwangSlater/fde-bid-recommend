"""정량 점수 예상(더함). 제안요청서 정량 평가표를 회사 값과 맞춰 예상 감점을 낸다.

평가표 한 항목: {name, max, company_key, scale: [{조건, 점수}], evidence}
- 조건은 「A- 이상」「CCC 미만」(신용등급)이나 「6건 이상」「10억 이상」(숫자)처럼 적힌 것을 읽는다.
- 회사 값이 없거나 조건을 읽을 수 없으면 그 항목은 「미확인」. 감점에 넣지 않고 따로 센다(짐작하지 않음).
- 점수(가중치 합)에는 넣지 않는다. 감점이 설정 quant_loss_alert 이상이면 경고만 한다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .common import UNKNOWN, credit_rank, is_unknown, to_num

UNITS = {"억": 100_000_000, "천만": 10_000_000, "만": 10_000, "원": 1, "건": 1, "명": 1, "개": 1, "%": 1, "": 1}
CMP = r"(이상|이하|미만|초과)"


@dataclass
class QuantResult:
    status: str                      # 계산 / 평가표 미확인 / 정량 항목 없음
    max_total: float = 0
    loss: float = 0
    unknown: int = 0
    lines: list[str] = field(default_factory=list)
    price_weight: object = UNKNOWN   # 가격 배점(제안요청서 평가표). 점수에는 안 쓰고 대표 판단용으로 보여 준다

    def summary(self) -> str:
        if self.status != "계산":
            return self.status
        expected = self.max_total - self.loss
        if self.unknown:   # 모르는 항목이 있으면 만점처럼 보이지 않게 「최대」로(12/2 E2E)
            return f"정량 예상 최대 {expected:g} / {self.max_total:g} (확인된 감점 {self.loss:g}, 미확인 {self.unknown}항목)"
        return f"정량 예상 {expected:g} / {self.max_total:g} (감점 {self.loss:g})"


def _cmp(a: float, op: str, b: float) -> bool:
    return {"이상": a >= b, "이하": a <= b, "미만": a < b, "초과": a > b}[op]


def _grade_match(company_grade, cond: str):
    m = re.fullmatch(rf"\s*([A-D][A-D]*\s*[+\-0]?)\s*{CMP}\s*", cond.replace(" ", ""))
    if not m:
        return None
    have, need = credit_rank(company_grade), credit_rank(m.group(1))
    if have is None or need is None:
        return None
    # 등급은 높을수록 순위 숫자가 작다. 「이상」 = 순위가 같거나 작음.
    return _cmp(-have, m.group(2), -need)


def _number_match(value, cond: str):
    m = re.fullmatch(rf"\s*([\d.,]+)\s*(억|천만|만|원|건|명|개|%)?\s*원?\s*{CMP}\s*", cond)   # 「10억원 이상」도 읽는다
    if not m or to_num(value) is None:
        return None
    need = float(m.group(1).replace(",", "")) * UNITS[m.group(2) or ""]
    return _cmp(float(to_num(value)), m.group(3), need)


def _match(value, cond) -> bool | None:
    if not isinstance(cond, str) or not cond.strip():
        return None   # 조건 글이 없거나 글자가 아니면 읽을 수 없음 → 미확인
    if isinstance(value, str) and to_num(value) is None:
        return _grade_match(value, cond)
    return _number_match(value, cond)


def _company_value(company: dict, key: str):
    item = company.get(key)
    return item.get("value") if isinstance(item, dict) else item


def estimate(notice: dict, company: dict) -> QuantResult:
    table = notice.get("quant_eval")
    price = notice.get("price_weight", UNKNOWN)
    if table == UNKNOWN or table is None:
        return QuantResult("정량 평가표 미확인", price_weight=price)
    if not table:
        return QuantResult("정량 항목 없음", price_weight=price)
    res = QuantResult("계산", price_weight=price)
    for item in table:
        top = float(to_num(item.get("max")) or 0)
        res.max_total += top
        value = _company_value(company, item.get("company_key", ""))
        if is_unknown(value):
            res.unknown += 1
            res.lines.append(f"{item.get('name')}: 회사 값 미확인")
            continue
        # 맞는 구간이 여럿이면(「1건 이상」 「6건 이상」) 가장 높은 점수. 평가표에 적힌 순서와 상관없게
        hits = [to_num(s.get("점수")) for s in item.get("scale", []) if _match(value, s.get("조건", ""))]
        hits = [h for h in hits if h is not None]
        score = max(hits) if hits else None
        if score is None:
            res.unknown += 1
            res.lines.append(f"{item.get('name')}: 회사 값 {value}에 맞는 구간을 평가표에서 찾지 못함")
            continue
        res.loss += top - float(score)
        res.lines.append(f"{item.get('name')}: 회사 값 {value} → {score:g}/{top:g}점")
    return res


def alert(result: QuantResult, settings: dict) -> bool:
    return result.status == "계산" and result.loss >= settings["quant_loss_alert"]
