"""공고 여러 건을 판정해 추천·보류·제외로 나눈다(기준 A-4, A-6).

공고 1건 판정 = Hard Gate + Soft Gate 점수 + 정량 점수 예상(더함) + 대표 확인 필요(더함) + 과거 이력(기준 C-8).
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date

from . import hard_gate, quant, review_flag, shape, soft_gate
from .common import CHECK, FAIL, PASS, Verdict, canon_types


@dataclass
class Evaluation:
    notice: dict
    verdicts: list
    scores: list
    total: float
    grade: str
    roi: object
    history: str
    days_left: int | None
    quant: quant.QuantResult
    quant_alert: bool
    review_reasons: list[str] = field(default_factory=list)
    needs_ceo: bool = False

    @property
    def fails(self):
        return [v for v in self.verdicts if v.result == FAIL]

    @property
    def checks(self):
        return [v for v in self.verdicts if v.result == CHECK]

    def gate_summary(self) -> str:
        n = Counter(v.result for v in self.verdicts)
        return f"PASS {n[PASS]} / CHECK {n[CHECK]} / FAIL {n[FAIL]}"


# 기준 C-8 조회 순서: 앞 단계에서 찾으면 거기서 멈춘다. 다른 유형 이력은 끌어오지 않는다.
HISTORY_LEVELS = [
    ("고객·사업 유형·스코프", lambda h, n: h.get("client_type") == n.get("client_type")
     and h.get("project_type") == n.get("project_type")
     and set(h.get("scope_tags") or []) == set(n.get("scope_tags") or []) and bool(n.get("scope_tags"))),
    ("고객·사업 유형", lambda h, n: h.get("client_type") == n.get("client_type")
     and h.get("project_type") == n.get("project_type")),
    ("사업 유형", lambda h, n: h.get("project_type") == n.get("project_type")),
]


def history_line(notice: dict, history: list[dict]) -> str:
    """같은 유형의 지난 제출 건수, 선정 건수, 가장 많은 탈락 사유(C-8)."""
    for label, same_kind in HISTORY_LEVELS:
        same = [h for h in history if same_kind(h, notice)]
        if not same:
            continue
        won = sum(1 for h in same if h.get("result") == "선정")
        tags = Counter(t for h in same if h.get("result") == "탈락" for t in (h.get("drop_tags") if isinstance(h.get("drop_tags"), list) else []))
        top = f", 최다 탈락 사유 「{tags.most_common(1)[0][0]}」" if tags else ""
        return f"같은 유형 제출 {len(same)}건, 선정 {won}건{top} (같은 {label} 기준)"
    return "유사 이력 없음"


def evaluate(notice, company, docs, perfs, settings, history, today: date) -> Evaluation:
    notice, fixed = shape.normalize(notice)   # 모양이 틀린 칸은 미확인(→ 확인 필요)으로
    company = company if isinstance(company, dict) else {}
    docs, perfs, history = shape.records(docs), shape.records(perfs), shape.records(history)
    # 05_성과문서 · 실적 Master · 공고 분류가 서로 다른 말을 써도 비교되게 기준 C-2 값으로 맞춘다
    notice = canon_types(notice, settings)
    perfs, history = [canon_types(p, settings) for p in perfs], [canon_types(h, settings) for h in history]
    verdicts = hard_gate.run(notice, company, docs, perfs, settings, today)
    if fixed:
        verdicts.append(Verdict("입력", CHECK, "칸 모양이 약속과 달라 미확인으로 봄: " + ", ".join(fixed)))
    if notice.get("rfp_pending"):   # 2단계 읽기: 공고문만 읽은 1차 판정(제안요청서는 점수 상위만 읽음)
        verdicts.append(Verdict("입력", CHECK, "제안요청서를 아직 읽지 않음 — 공고문만으로 1차 판정"))
    scores, total, grade, roi_res = soft_gate.run(notice, perfs, settings, history)
    q = quant.estimate(notice, company)
    q_alert = quant.alert(q, settings)
    why = review_flag.reasons(scores, verdicts, q, q_alert, settings)
    days_left = hard_gate.days_until(notice, today)
    return Evaluation(notice, verdicts, scores, total, grade, roi_res, history_line(notice, history), days_left,
                      q, q_alert, why, review_flag.needs_ceo(why, settings))


def rank(evals: list[Evaluation], settings: dict):
    """FAIL이 있으면 제외, 기준 점수 이상이면 후보, 후보 중 상위 N건을 추천."""
    excluded = [e for e in evals if e.fails]
    rest = [e for e in evals if not e.fails]
    far = 10**6
    # 동점이면 마감이 가까운 순, 그래도 같으면 공고번호 순(입력 순서와 상관없이 늘 같은 결과)
    rest.sort(key=lambda e: (-e.total, e.days_left if e.days_left is not None else far, str(e.notice.get("notice_id", ""))))
    # 제안요청서를 아직 안 읽은 공고(rfp_pending)는 추천에 올리지 않는다 — 과업 · 평가표를 모르고 추천하지 않게
    candidates = [e for e in rest if e.total >= settings["candidate_min_score"] and not e.notice.get("rfp_pending")]
    recommended = candidates[: settings["recommend_count"]]
    picked = {id(e) for e in recommended}   # 내용이 같은 두 줄을 하나로 보지 않게 객체로 비교
    held = [e for e in rest if id(e) not in picked]
    return recommended, held, excluded


RFP_ITEMS = ("S-2", "S-6")   # 제안요청서를 읽어야 정해지는 점수(차별화 근거, ROI의 강의 시간 · 기간 · 강사 수)


def _bounds(e: Evaluation, weights: dict) -> tuple[float, float]:
    """제안요청서를 읽은 뒤 점수가 될 수 있는 범위(최저, 최고). 읽어야 정해지는 항목만 0 ~ 만점으로 바꿔 본다."""
    now = {s.item_id: s.value for s in e.scores}
    known = e.total - sum(now.get(k, 0) * weights.get(k, 0) for k in RFP_ITEMS)
    return known, known + sum(weights.get(k, 0) for k in RFP_ITEMS)


def rfp_shortlist(evals: list[Evaluation], settings: dict) -> list[Evaluation]:
    """2단계 읽기: 공고문만 읽은 공고(rfp_pending) 가운데 제안요청서를 읽으면 추천에 들 수 있는 것만 고른다.
    40건 제안요청서를 다 읽으면 Desktop 한 대화로는 오래 걸려서(12/3 E2E) 넣었다. 1차 점수 순으로 자르면 제안요청서
    점수(차별화 · ROI)가 순위를 크게 바꿔 추천감을 놓치므로(시험에서 3건 놓침), 「최고로 받아도 추천에 못 드는」 공고만 뺀다:
    탈락(FAIL) 공고, 최고 점수가 후보 기준 점수 미만인 공고, 최고 점수가 추천 N번째 공고의 최저 점수보다 낮은 공고."""
    w, far = settings["weights"], 10**6
    alive = [e for e in evals if not e.fails]
    lows = sorted((_bounds(e, w)[0] for e in alive), reverse=True)
    k = settings["recommend_count"]
    bar = max(settings["candidate_min_score"], lows[k - 1] if len(lows) >= k else 0)
    out = [e for e in alive if e.notice.get("rfp_pending") and _bounds(e, w)[1] >= bar]
    out.sort(key=lambda e: (-_bounds(e, w)[1], e.days_left if e.days_left is not None else far, str(e.notice.get("notice_id", ""))))
    return out
