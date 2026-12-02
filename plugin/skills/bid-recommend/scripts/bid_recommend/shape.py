"""판정 전에 공고 칸 모양을 맞춘다.

Claude가 채운 값이 약속한 모양(references/input-schema.md)과 다르면 판정기가 멈추거나 엉뚱하게 통과시킬 수 있다.
모양이 틀린 칸은 「미확인」으로 바꾸고 어느 칸인지 적어 둔다. 미확인은 판정에서 확인 필요(CHECK)가 되므로
모르는 것을 탈락시키지도, 몰래 통과시키지도 않는다.
"""
from __future__ import annotations

from .common import UNKNOWN, to_krw

# 목록이어야 하는 칸과, 목록 한 칸의 모양
LIST_OF_DICT = ("required_cert", "required_docs", "quant_eval")
LIST_OF_STR = ("required_biz_codes", "applicant_types", "scope_tags")
# 묶음(dict)이거나 없음(None)인 칸
DICT_OR_NONE = ("track_record_req", "credit_req", "differentiation")
# 글자여야 하는 칸
TEXT = ("title", "agency", "region_limit", "consortium", "eligibility_text", "project_type", "client_type",
        "agency_class", "business_line", "deadline_at", "base_date", "scope_summary", "url")


def _ok_list(value, item_type) -> bool:
    return isinstance(value, list) and all(isinstance(x, item_type) for x in value)


def records(rows) -> list[dict]:
    """회사 자료 목록(자료 리스트 · 실적 · 성과 이력)에서 한 줄 모양(dict)이 아닌 것은 뺀다."""
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def normalize(notice: dict) -> tuple[dict, list[str]]:
    """(모양을 맞춘 사본, 미확인으로 바꾼 칸 이름 목록)."""
    n = dict(notice)
    fixed: list[str] = []

    def unknown(key):
        n[key] = UNKNOWN
        fixed.append(key)

    budget = n.get("budget_krw")
    if isinstance(budget, str) and budget != UNKNOWN:
        won = to_krw(budget)       # 「1억 5천만원」처럼 글자로 적힌 금액은 숫자로 바꿔 판정에 씀
        if won is None:
            unknown("budget_krw")
        else:
            n["budget_krw"] = int(won)
    if not isinstance(n.get("notice_id"), str):
        n["notice_id"] = "" if n.get("notice_id") is None else str(n["notice_id"])
    for key in LIST_OF_DICT:
        v = n.get(key)
        if key in n and v not in (None, UNKNOWN) and not _ok_list(v, dict):
            unknown(key)
    if _ok_list(n.get("quant_eval"), dict) and not all(isinstance(i.get("scale", []), list) for i in n["quant_eval"]):
        unknown("quant_eval")
    for key in LIST_OF_STR:
        v = n.get(key)
        if key in n and v not in (None, UNKNOWN) and not _ok_list(v, str):
            unknown(key)
    for key in DICT_OR_NONE:
        v = n.get(key)
        if key in n and v not in (None, UNKNOWN) and not isinstance(v, dict):
            unknown(key)
    for key in TEXT:
        v = n.get(key)
        if key in n and v is not None and not isinstance(v, str):
            unknown(key)
    return n, fixed
