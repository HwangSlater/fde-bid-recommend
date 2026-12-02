"""유사 실적 인정 규칙(기준 A-2)과 H-08 판정.

실적 Master 한 줄: perf_id, client, client_type, project_name, project_type,
start_ym, end_ym, amount_krw, cert_asset_id, dup_of(선택).
금액은 원 단위로 통일된 값이 들어온다고 본다(실적엑셀 시트별 단위 차이는 Skill B가 맞춘다).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from .common import CHECK, FAIL, PASS, Verdict, is_unknown, months_between, parse_date, said_unknown, to_num

SAME, NEAR, NONE = "동일", "인접", "무관"


@dataclass
class Record:
    raw: dict
    level: str
    has_cert: bool
    amount: int | None


def match_level(perf: dict, notice: dict) -> str:
    """프로젝트 유형과 고객 유형이 둘 다 같으면 동일, 하나만 같으면 인접. 어느 쪽이든 모르는 값은 같다고 보지 않는다."""
    def same(key):
        a, b = perf.get(key), notice.get(key)
        if key == "client_type" and perf.get("_client_group") and notice.get("_client_group"):
            a, b = perf["_client_group"], notice["_client_group"]     # 실적 Master는 공공 · 기업 · 대학으로 적음
        return not is_unknown(a) and not is_unknown(b) and a == b
    same_type, same_client = same("project_type"), same("client_type")
    if same_type and same_client:
        return SAME
    if same_type or same_client:
        return NEAR
    return NONE


def _norm(name: str) -> str:
    return "".join(str(name or "").split())


def dedupe(perfs: list[dict], gap: float) -> tuple[list[dict], list[str]]:
    """같은 실적이 두 번 올라간 줄을 하나로 합친다. 증명서가 붙은 줄을 남긴다.

    - dup_of가 적힌 줄은 뺀다.
    - 발주처가 같고 금액 차이가 gap(설정, 기본 10%) 이내이면 같은 실적 후보로 본다(산업 협회 F 사례).
    """
    notes: list[str] = []
    kept: list[dict] = []
    for perf in perfs:
        if perf.get("dup_of"):
            notes.append(f"{perf.get('perf_id')}: {perf['dup_of']}와 같은 실적이라 1건으로 셈")
            continue
        twin = next((k for k in kept if _is_twin(k, perf, gap)), None)
        if twin is None:
            kept.append(perf)
            continue
        winner = perf if perf.get("cert_asset_id") and not twin.get("cert_asset_id") else twin
        loser = twin if winner is perf else perf
        if winner is perf:
            kept[kept.index(twin)] = perf
        notes.append(f"{loser.get('perf_id')}: {winner.get('perf_id')}와 같은 실적 후보라 1건으로 셈")
    return kept, notes


def _is_twin(a: dict, b: dict, gap: float) -> bool:
    if _norm(a.get("client")) != _norm(b.get("client")):
        return False
    x, y = to_num(a.get("amount_krw")), to_num(b.get("amount_krw"))
    if not x or not y:
        return False
    return abs(x - y) / max(x, y) <= gap


def in_window(perf: dict, base: date | None, years) -> bool | None:
    """「최근 N년」은 기준일에서 역산하고, 끝난 날이 그 안에 있으면 넣는다. 끝난 날을 못 읽으면 None(모름)."""
    n = to_num(years)
    if not n or base is None:
        return True
    end = parse_date(perf.get("end_ym"))
    if end is None:
        return None
    return months_between(end, base) < int(n) * 12


def collect(perfs: list[dict], notice: dict, base: date | None, outlier_krw: int, gap: float):
    """판정에 쓸 실적과 이상치·중복 메모를 모은다."""
    req = notice.get("track_record_req") or {}
    kept, notes = dedupe(perfs, gap)
    records, outliers, undated = [], [], []
    for perf in kept:
        inside = in_window(perf, base, req.get("years"))
        if inside is None:
            undated.append(perf)
            continue
        if not inside:
            continue
        amount = to_num(perf.get("amount_krw"))
        if amount is not None and amount < outlier_krw:
            outliers.append(perf)
            notes.append(f"{perf.get('perf_id')}: 금액 {amount:,}원이 너무 작아 이상치로 보고 사람 확인으로 넘김")
            continue
        records.append(Record(perf, match_level(perf, notice), bool(perf.get("cert_asset_id")), amount))
    if undated:
        notes.append("끝난 날을 못 읽은 실적: " + ", ".join(str(p.get("perf_id")) for p in undated))
    return records, outliers, undated, notes


def _meets(records: list[Record], req: dict) -> bool:
    need_count = int(to_num(req.get("count")) or 1)
    amount = to_num(req.get("amount_krw"))
    if not amount:
        return len(records) >= need_count
    if req.get("basis") == "sum":
        return sum(r.amount or 0 for r in records) >= amount
    return sum(1 for r in records if (r.amount or 0) >= amount) >= need_count


def judge_h08(perfs: list[dict], notice: dict, base: date | None, outlier_krw: int, gap: float) -> Verdict:
    req = notice.get("track_record_req")
    if said_unknown(req):
        return Verdict("H-08", CHECK, "실적 요건을 공고에서 확인하지 못함")
    if not req:
        return Verdict("H-08", PASS, "실적 요건 없음")
    if not perfs:
        return Verdict("H-08", CHECK, "실적 요건이 있으나 실적 Master가 비어 있음. 회사 실적 확인 필요")
    records, outliers, undated, notes = collect(perfs, notice, base, outlier_krw, gap)
    memo = (" / " + "; ".join(notes)) if notes else ""
    if req.get("joint_issue"):
        return Verdict("H-08", CHECK, "공동수급 실적 인정 여부가 쟁점" + memo)
    if req.get("amount_krw") and is_unknown(req.get("basis")):
        return Verdict("H-08", CHECK, "단일 건 기준인지 합산 기준인지 원문이 불명확" + memo)

    same_cert = [r for r in records if r.level == SAME and r.has_cert]
    same_all = [r for r in records if r.level == SAME]
    similar = [r for r in records if r.level in (SAME, NEAR)]
    ids = lambda rs: [r.raw.get("perf_id", "") for r in rs]  # noqa: E731

    if _meets(same_cert, req):
        if said_unknown(req.get("years")):
            return Verdict("H-08", CHECK, "동일 실적으로 충족하나 「최근 몇 년」 조건을 확인하지 못함" + memo, ids(same_cert))
        return Verdict("H-08", PASS, "동일 실적(증명서 보유)으로 요건 충족" + memo, ids(same_cert))
    if _meets(same_all, req):
        return Verdict("H-08", CHECK, "증명서가 없는 동일 실적까지 넣어야 충족. 증명서 발급 요청 필요" + memo, ids(same_all))
    if _meets(similar, req):
        return Verdict("H-08", CHECK, "인접 실적까지 넣어야 충족. 유사 범위 해석 필요" + memo, ids(similar), kind="near")
    if outliers:
        return Verdict("H-08", CHECK, "이상치 금액이 있어 판정 보류" + memo, ids(similar))
    if undated or said_unknown(req.get("years")):
        return Verdict("H-08", CHECK, "실적 기간을 확인하지 못해 판정 보류" + memo, ids(similar))
    best = max((r.amount or 0 for r in records), default=0)
    return Verdict("H-08", FAIL, f"유사 실적을 모두 넣어도 요건 미달(가장 큰 건 {best:,}원)" + memo, ids(similar))


def count_for_s1(perfs: list[dict], notice: dict, outlier_krw: int, gap: float) -> tuple[int, int]:
    """S-1용: (동일+증명서 건수, 동일 건수). 기간 제한 없이 센다."""
    kept, _ = dedupe(perfs, gap)
    same = [p for p in kept if match_level(p, notice) == SAME and (to_num(p.get("amount_krw")) or outlier_krw) >= outlier_krw]
    return sum(1 for p in same if p.get("cert_asset_id")), len(same)
