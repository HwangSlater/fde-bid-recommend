"""판정 결과를 추천 테이블 한 줄로 바꾼다(기준 A-6). 엑셀과 html이 같은 줄을 쓴다."""
from __future__ import annotations

from .common import parse_date

# 사람이 채우는 칸(노란 칸). 스크립트는 비워 둔다.
HUMAN_COLUMNS = ["서하늘 선별", "메모", "대표 결정"]

COLUMNS = [
    "순위", "공고번호", "공고명", "수요기관", "프로젝트 유형", "고객 유형",
    "예산(원)", "예산 기준", "입찰마감", "D-day", "공고 요약", "Hard Gate", "확인 필요 항목",
    "적합도 점수", "등급", "점수 근거", "ROI", "정량 점수 예상", "가격 배점", "대표 확인 필요", "과거 이력", "공고상세URL",
] + HUMAN_COLUMNS

EXCLUDED_COLUMNS = ["공고번호", "공고명", "수요기관", "입찰마감", "FAIL 항목", "근거"]
DETAIL_COLUMNS = ["공고번호", "항목", "판정", "근거", "대조한 자료"]


def _eok(won: int) -> str:
    return f"{won // 100_000_000}억" if won % 100_000_000 == 0 else f"{won // 10_000_000}천만"


def budget_band(won, edges: list[int]) -> str:
    """예산을 구간 이름으로(통합본 4.5). 채팅방에는 금액 대신 이것만 쓴다."""
    if not isinstance(won, (int, float)) or won <= 0:
        return "미확인"
    names = [f"{_eok(edges[0])} 미만"] + [f"{_eok(a)}~{_eok(b)}" for a, b in zip(edges, edges[1:])] + [f"{_eok(edges[-1])} 이상"]
    return names[sum(won >= e for e in edges)]


def _dday(ev) -> str:
    if ev.days_left is None:
        return "미확인"
    return "마감" if ev.days_left < 0 else f"D-{ev.days_left}"


def _roi_text(ev) -> str:
    s6 = next(s for s in ev.scores if s.item_id == "S-6")
    res = ev.roi
    if res.roi is None:
        return f"{s6.level}\n{s6.reason}"
    lines = [f"{res.roi:.1%} ({s6.level})"] + res.steps + res.assumptions
    return "\n".join(lines)


def _quant_text(ev) -> str:
    q = ev.quant
    head = q.summary() + (" · 경고" if ev.quant_alert else "")
    return "\n".join([head] + q.lines)


def _review_text(ev) -> str:
    if ev.review_reasons:
        return "필요\n" + "\n".join(ev.review_reasons)
    return "필요(모든 공고 확인 설정)" if ev.needs_ceo else "아님"


def recommend_row(rank: int | str, ev) -> dict:
    n = ev.notice
    deadline = parse_date(n.get("deadline_at"))
    return {
        "순위": rank,
        "공고번호": n.get("notice_id", ""),
        "공고명": n.get("title", ""),
        "수요기관": n.get("agency", ""),
        "프로젝트 유형": n.get("project_type", ""),
        "고객 유형": n.get("client_type", ""),
        "예산(원)": n.get("budget_krw"),
        "예산 기준": n.get("budget_source", ""),  # 배정예산 · 기초금액은 부가세 포함, 추정가격은 별도
        "입찰마감": deadline.isoformat() if deadline else "미확인",
        "D-day": _dday(ev),
        "공고 요약": n.get("scope_summary", ""),
        "Hard Gate": ev.gate_summary(),
        "확인 필요 항목": "\n".join(f"{v.item_id} {v.reason}" for v in ev.checks) or "없음",
        "적합도 점수": ev.total,
        "등급": ev.grade,
        "점수 근거": "\n".join(f"{s.item_id} {s.level}: {s.reason}" for s in ev.scores),
        "ROI": _roi_text(ev),
        "정량 점수 예상": _quant_text(ev),
        "가격 배점": ev.notice.get("price_weight", "미확인"),
        "대표 확인 필요": _review_text(ev),
        "과거 이력": ev.history,
        "공고상세URL": n.get("url", ""),
        **{c: "" for c in HUMAN_COLUMNS},
    }


def excluded_row(ev) -> dict:
    n = ev.notice
    deadline = parse_date(n.get("deadline_at"))
    return {
        "공고번호": n.get("notice_id", ""),
        "공고명": n.get("title", ""),
        "수요기관": n.get("agency", ""),
        "입찰마감": deadline.isoformat() if deadline else "미확인",
        "FAIL 항목": ", ".join(v.item_id for v in ev.fails),
        "근거": "\n".join(f"{v.item_id} {v.reason}" for v in ev.fails),
    }


def detail_rows(ev) -> list[dict]:
    nid = ev.notice.get("notice_id", "")
    return [
        {"공고번호": nid, "항목": v.item_id, "판정": v.result, "근거": v.reason, "대조한 자료": ", ".join(v.asset_ids)}
        for v in ev.verdicts
    ]


# 드라이브 시트로 올리는 짧은 표(CSV 한 번에 올려 구글 시트로 바꿈). 칸이 많고 긴 엑셀 표를 커넥터로 칸마다 쓰면
# 공고 40건에 40분이 넘게 걸려서(12/3 E2E) 판단에 필요한 칸만 남긴다. 자세한 근거는 엑셀 · html 파일에 그대로 있다.
SHEET_COLUMNS = ["구분", "순위", "공고번호", "공고명", "수요기관", "입찰마감", "D-day", "예산(원)", "적합도 점수", "등급",
                 "Hard Gate", "탈락 · 확인할 것", "대표 확인 필요", "과거 이력", "공고상세URL"] + HUMAN_COLUMNS
SHEET_TEXT_MAX = 160


def _short(text: str) -> str:
    text = " · ".join(x.strip() for x in str(text).splitlines() if x.strip())
    return text if len(text) <= SHEET_TEXT_MAX else text[: SHEET_TEXT_MAX - 1] + "…"


def sheet_row(kind: str, rank, ev) -> dict:
    n = ev.notice
    deadline = parse_date(n.get("deadline_at"))
    issues = ev.fails if ev.fails else ev.checks
    return {
        "구분": kind, "순위": rank, "공고번호": n.get("notice_id", ""), "공고명": n.get("title", ""),
        "수요기관": n.get("agency", ""), "입찰마감": deadline.isoformat() if deadline else "미확인", "D-day": _dday(ev),
        "예산(원)": n.get("budget_krw"), "적합도 점수": ev.total, "등급": ev.grade, "Hard Gate": ev.gate_summary(),
        "탈락 · 확인할 것": _short(chr(10).join(f"{v.item_id} {v.reason}" for v in issues)) or "없음",
        "대표 확인 필요": _short(_review_text(ev)), "과거 이력": _short(ev.history), "공고상세URL": n.get("url", ""),
        **{c: "" for c in HUMAN_COLUMNS},
    }
