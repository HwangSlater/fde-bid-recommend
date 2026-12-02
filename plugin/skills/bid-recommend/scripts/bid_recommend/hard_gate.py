"""Hard Gate(기준 A-1). 공고 한 건을 회사 현황·자료 목록·실적 Master와 맞춰 H-01～H-12와 H-13(더함)을 판정한다.

규칙
- 자료로 충족이 확인되면 PASS, 회사 값을 모르거나 해석이 필요하면 CHECK, 미충족이 확인되면 FAIL.
- 공고에서 못 뽑은 값(미확인)은 FAIL로 만들지 않고 CHECK로 넘긴다(P-1).
"""
from __future__ import annotations

import re

from datetime import date

from .common import CHECK, FAIL, PASS, UNKNOWN, Verdict, credit_rank, is_unknown, josa, parse_date, region_of, regions_in, said_unknown, to_num
from .track_record import judge_h08


ORG_TYPES = ("기업", "대학", "공공기관", "연구기관", "비영리법인", "지자체")   # input-schema applicant_types 값
UNVERIFIED = ("미확인", "미입력")
# 회사 현황 한 칸으로 탈락을 정하는 항목. 그 칸이 아직 확인되지 않은 값이면 탈락 대신 확인 필요(가상 공고 시험 12/2)
COMPANY_KEY = {"H-03": "biz_codes", "H-04": "direct_production", "H-05": "sw_biz", "H-09": "credit_grade",
               "H-10": "hq_region", "H-13": "org_type"}


def _company(company: dict, key: str):
    """회사 현황 값. {key: {value, status}} 또는 {key: value} 둘 다 받는다."""
    item = company.get(key)
    if isinstance(item, dict):
        return item.get("value"), item.get("status")
    return item, None


def _norm(text) -> str:
    return "".join(str(text or "").lower().split())


GENERIC_SUB_TYPES = {"확인서", "증명서", "인증서", "서식", "등록증"}   # 이 이름만으로는 어떤 서류인지 모름


def _find_docs(docs: list[dict], name: str = "", sub_type: str = "", asset_id: str = "") -> list[dict]:
    """자료 목록에서 서류 찾기: 자료 ID → 이름 → 구분(sub_type) 순.

    구분으로 찾는 건 구분이 구체적이고 맞는 서류가 하나뿐일 때만. 「확인서」처럼 넓은 구분으로 찾으면
    중소기업 확인서를 요구했는데 벤처기업 확인서가 잡히는 식으로 틀린다(실제 공고 시험 12/2에서 발견).
    """
    if asset_id:
        return [d for d in docs if d.get("asset_id") == asset_id]
    # 「벤처기업 확인 신청서」는 확인서가 아니다(12/2 가상 회사 E2E: 만료된 확인서 대신 갱신 신청서를 보유로 봄).
    # 유효기간이 늦은 서류를 앞에 둔다(같은 확인서의 옛 판 · 새 판)
    found = [d for d in docs if name and _norm(name) in _norm(d.get("asset_name")) and "신청" not in str(d.get("asset_name"))]
    if not found and name:
        # 「ISO/IEC 27001 인증서」 ↔ 「ISO27001 인증서」처럼 표기만 다른 인증은 ISO 번호로 찾는다(12/2 E2E)
        num = re.search(r"(?:iso|ISO)[^0-9]{0,6}(\d{4,5})", str(name))
        if num:
            found = [d for d in docs if re.search(rf"(?:iso|ISO)[^0-9]{{0,6}}{num.group(1)}", str(d.get("asset_name") or ""))
                     and "신청" not in str(d.get("asset_name"))]
    found.sort(key=lambda d: str(d.get("valid_until") or ""), reverse=True)
    if not found and isinstance(sub_type, str) and sub_type and sub_type not in GENERIC_SUB_TYPES:
        same = [d for d in docs if d.get("sub_type") == sub_type]
        found = same if len(same) == 1 else []
    return found


def _certs(notice):
    """요구 인증 · 등록 목록. 공고에서 못 읽었으면(「미확인」) None."""
    certs = notice.get("required_cert")
    if said_unknown(certs):
        return None
    return certs or []


def h01(notice, company) -> Verdict:
    value, _ = _company(company, "sanction")
    if value == "없음":
        return Verdict("H-01", PASS, "부정당업자 제재 없음 확인")
    if value == "제재 중":
        return Verdict("H-01", FAIL, "부정당업자 제재 중")
    return Verdict("H-01", CHECK, "회사의 부정당 제재 여부를 확인한 자료가 없음")


def h02(notice) -> Verdict:
    value = notice.get("consortium", UNKNOWN)
    if value in ("허용", "불허"):
        return Verdict("H-02", PASS, f"공동수급 {value}, 단독 참여 가능")
    if value == "필수":
        return Verdict("H-02", CHECK, "공동수급이 필수라 함께할 업체가 필요")
    return Verdict("H-02", CHECK, "공동수급 조건을 공고에서 확인하지 못함")


def h03(notice, company) -> Verdict:
    required = notice.get("required_biz_codes", [])
    if required == UNKNOWN:
        return Verdict("H-03", CHECK, "요구 업종을 공고에서 확인하지 못함")
    if not required:
        return Verdict("H-03", PASS, "요구 업종 없음")
    held, _ = _company(company, "biz_codes")
    if is_unknown(held):
        return Verdict("H-03", CHECK, f"요구 업종 {', '.join(required)}. 회사 보유 업종 미확인")
    missing = [c for c in required if c not in held]
    if missing:
        return Verdict("H-03", FAIL, f"요구 업종 미보유: {', '.join(missing)}")
    return Verdict("H-03", PASS, f"요구 업종 보유: {', '.join(required)}")


def _registration(item_id: str, label: str, key: str, notice, company, docs=None, deadline: date | None = None) -> Verdict:
    """직접생산확인(H-04), SW사업자 신고(H-05)처럼 회사 현황 한 칸으로 정하는 항목.
    보유여도 자료 목록의 그 증명서가 입찰마감 전에 끝나면 확인 필요(갱신) — 12/2 가상 회사 시험."""
    certs = _certs(notice)
    if certs is None:
        return Verdict(item_id, CHECK, f"요구 인증 · 등록을 공고에서 확인하지 못함({label})")
    needed = any(c.get("kind") == key and c.get("eligibility", True) for c in certs)
    if not needed:
        return Verdict(item_id, PASS, f"{label} 요구 없음")
    value, _ = _company(company, key)
    if value in ("보유", "유효", True) or (isinstance(value, str) and value.startswith(("보유", "유효"))):
        found = _find_docs(docs or [], label) if docs else []
        until = parse_date(found[0].get("valid_until")) if found else None
        if until and deadline and until < deadline:
            return Verdict(item_id, CHECK, f"{label} 보유하나 {until.isoformat()} 만료로 입찰마감({deadline.isoformat()}) 전에 끝남 — 갱신해야 함",
                           [found[0].get("asset_id", "")])
        return Verdict(item_id, PASS, f"{label} 보유" + (f"({until.isoformat()}까지)" if until else ""))
    if value in ("미보유", False):
        return Verdict(item_id, FAIL, f"{josa(label, '을', '를')} 요구하나 미보유")
    return Verdict(item_id, CHECK, f"{josa(label, '을', '를')} 요구하나 회사 보유 여부 미확인")


def h06(notice, docs, deadline: date | None) -> Verdict:
    all_certs = _certs(notice)
    if all_certs is None:
        return Verdict("H-06", CHECK, "요구 인증을 공고에서 확인하지 못함")
    certs = [c for c in all_certs if c.get("kind") == "iso" and c.get("eligibility", True)]
    if not certs:
        return Verdict("H-06", PASS, "참가자격으로 요구하는 인증 없음")
    worst, reasons, ids = PASS, [], []
    for cert in certs:
        found = _find_docs(docs, cert.get("name", ""), asset_id=cert.get("asset_id", ""))
        if not found:
            # 기준 A: 자료 목록에 없으면 미보유(FAIL). 단 자료 목록이 통째로 비었으면 모르는 것이라 확인 필요
            if docs:
                worst = FAIL
                reasons.append(f"{cert.get('name')}: 자료 목록에 없음")
            else:
                worst = CHECK if worst == PASS else worst
                reasons.append(f"{cert.get('name')}: 자료 목록이 비어 있어 보유 여부 확인")
            continue
        doc = found[0]
        ids.append(doc.get("asset_id", ""))
        until = parse_date(doc.get("valid_until"))
        if until is None:
            worst = CHECK if worst == PASS else worst
            reasons.append(f"{cert.get('name')}: 유효기간 미확인")
        elif deadline and until < deadline:
            worst = FAIL
            reasons.append(f"{cert.get('name')}: {until.isoformat()} 만료")
        else:
            reasons.append(f"{cert.get('name')}: {until.isoformat()}까지 유효")
    return Verdict("H-06", worst, "; ".join(reasons), ids)


SME_OK = ("중소기업", "소상공인", "보유", True)


def _sme(certs, company) -> Verdict | None:
    """중소기업 · 소상공인 제한 공고(kind: sme). 회사 현황 sme 값으로 본다. 모르면 확인 필요."""
    if not any(c.get("kind") == "sme" and c.get("eligibility", True) for c in certs):
        return None
    value, _ = _company(company, "sme")
    small = any(c.get("kind") == "sme" and "소기업" in str(c.get("name", "")).replace("중소기업", "") for c in certs)
    if small:   # 「소기업 · 소상공인」 제한은 중소기업이라도 소기업이어야 함(12/2 가상 회사 시험)
        v = str(value or "")
        if "소기업 아님" in v or "소기업아님" in v or "중견" in v:
            return Verdict("H-07", FAIL, f"소기업 · 소상공인만 참가할 수 있는데 회사는 {v}")
        if "소상공인" in v or ("소기업" in v.replace("중소기업", "")):
            return Verdict("H-07", PASS, f"소기업 · 소상공인 제한, 회사 {v}")
        return Verdict("H-07", CHECK, f"소기업 · 소상공인 제한. 회사가 소기업인지 미확인({v or '값 없음'})")
    if value in SME_OK or (isinstance(value, str) and value.startswith("중소기업")):
        return Verdict("H-07", PASS, f"중소기업 · 소상공인 제한, 회사 {value if isinstance(value, str) else '해당'}")
    if value in ("아님", False):
        return Verdict("H-07", FAIL, "중소기업 · 소상공인만 참가할 수 있는데 회사가 해당하지 않음")
    return Verdict("H-07", CHECK, "중소기업 · 소상공인 확인서가 필요. 회사 해당 여부 · 확인서 보유 미확인")


def h07(notice, docs, company=None, deadline: date | None = None) -> Verdict:
    certs = _certs(notice)
    if certs is None:
        return Verdict("H-07", CHECK, "요구 자격을 공고에서 확인하지 못함")
    sme = _sme(certs, company or {})
    licenses = [c for c in certs if c.get("kind") == "license" and c.get("eligibility", True)]
    if not licenses:
        return sme or Verdict("H-07", PASS, "특수 라이선스·파트너 자격 요구 없음")
    missing, expired = [], []
    for c in licenses:
        found = _find_docs(docs, c.get("name", ""), asset_id=c.get("asset_id", ""))
        until = parse_date(found[0].get("valid_until")) if found else None
        if not found:
            missing.append(c.get("name"))
        elif until and deadline and until < deadline:      # 벤처확인서처럼 유효기간이 있는 자격(12/2 가상 회사 E2E)
            expired.append(f"{c.get('name')}({until.isoformat()} 만료)")
    if expired and docs:
        out = Verdict("H-07", FAIL, f"요구 자격 만료: {', '.join(expired)}")
    elif missing and not docs:
        out = Verdict("H-07", CHECK, f"자료 목록이 비어 있어 보유 여부 확인: {', '.join(map(str, missing))}")
    elif missing:
        out = Verdict("H-07", FAIL, f"요구 자격 미보유: {', '.join(map(str, missing))}")   # 기준 A: 자료 목록에 없으면 미보유(TC-03)
    else:
        out = Verdict("H-07", PASS, "요구 자격 보유")
    if sme is None or sme.result == PASS:
        return out
    if out.result == PASS:
        return sme
    rank = {PASS: 0, CHECK: 1, FAIL: 2}   # 둘 다 걸리면 나쁜 쪽 판정에 이유를 함께 적음
    worst = out.result if rank[out.result] >= rank[sme.result] else sme.result
    return Verdict("H-07", worst, f"{out.reason}; {sme.reason}", out.asset_ids)


def h09(notice, company, docs) -> Verdict:
    req = notice.get("credit_req")
    if said_unknown(req):
        return Verdict("H-09", CHECK, "신용등급 조건을 공고에서 확인하지 못함")
    if not isinstance(req, dict) or not req.get("eligibility"):
        return Verdict("H-09", PASS, "신용등급이 참가자격이 아님(배점 항목이면 Soft Gate 주석)")
    grade, _ = _company(company, "credit_grade")
    have, need = credit_rank(grade), credit_rank(req.get("min_grade"))
    if have is None or need is None:
        return Verdict("H-09", CHECK, f"요구 {req.get('min_grade')}, 회사 등급 미확인")
    if have > need:
        return Verdict("H-09", FAIL, f"요구 {req.get('min_grade')} 이상, 회사 {grade}")
    proof = _find_docs(docs, "신용평가등급", sub_type="확인서")
    if proof and proof[0].get("supply_route") == "보유":
        return Verdict("H-09", PASS, f"요구 {req.get('min_grade')} 이상 충족, 확인서 보유", [proof[0].get("asset_id", "")])
    return Verdict("H-09", CHECK, f"등급 {grade}로 충족하나 확인서 미확보")


def h10(notice, company) -> Verdict:
    limit = notice.get("region_limit")
    if limit in (None, "", "없음"):
        return Verdict("H-10", PASS, "지역 제한 없음")
    if limit == UNKNOWN:
        return Verdict("H-10", CHECK, "지역 제한을 공고에서 확인하지 못함")
    region, _ = _company(company, "hq_region")
    if is_unknown(region):
        return Verdict("H-10", CHECK, f"{limit} 제한. 회사 소재지 미입력")
    wants, have = regions_in(limit), region_of(region)
    if not wants or have is None:
        return Verdict("H-10", CHECK, f"{limit} 제한, 회사 소재지 {region}. 시 · 도를 알아보지 못해 사람 확인")
    if have in wants:   # 「충청남도 · 대전광역시 · 세종특별자치시」처럼 여러 곳이면 그중 하나면 됨
        return Verdict("H-10", PASS, f"{limit} 제한, 회사 소재지 {region}")
    return Verdict("H-10", FAIL, f"{limit} 제한, 회사 소재지 {region}")


def h11(days_left: int | None, min_days: int) -> Verdict:
    if days_left is None:
        return Verdict("H-11", CHECK, "마감일을 확인하지 못함")
    if days_left < 0:
        return Verdict("H-11", FAIL, "마감 경과")
    if days_left < min_days:
        return Verdict("H-11", CHECK, f"마감까지 {days_left}일. 외부 발급 서류가 늦을 수 있음")
    return Verdict("H-11", PASS, f"마감까지 {days_left}일")


def h13(notice, company) -> Verdict:
    """참가 주체 제한(더함). 「대학만 신청 가능」처럼 기관 유형을 제한하는 공고."""
    allowed = notice.get("applicant_types", [])
    if allowed == UNKNOWN:
        return Verdict("H-13", CHECK, "신청할 수 있는 기관 유형을 공고에서 확인하지 못함")
    if not allowed:
        return Verdict("H-13", PASS, "참가 주체 제한 없음")
    org, _ = _company(company, "org_type")
    if is_unknown(org):
        return Verdict("H-13", CHECK, f"신청 대상 {', '.join(allowed)}. 회사 기관 유형 미확인")
    if org in allowed:
        return Verdict("H-13", PASS, f"신청 대상 {', '.join(allowed)}에 회사({org})가 들어감")
    odd = [a for a in allowed if a not in ORG_TYPES]
    if odd:   # 「중소기업」처럼 정해 둔 기관 유형이 아닌 값은 뜻을 모르니 확인 필요(가상 공고 시험 12/2)
        return Verdict("H-13", CHECK, f"신청 대상 {', '.join(allowed)}. 「{', '.join(odd)}」에 회사({org})가 드는지 사람 확인")
    return Verdict("H-13", FAIL, f"신청 대상이 {', '.join(allowed)}뿐이라 {josa(org, '은', '는')} 신청할 수 없음")


def _doc_status(req: dict, docs: list[dict], base: date | None, days_left: int | None, reissue_days: int):
    """필수 서류 하나의 상태: (ok|need|fail, 설명, 자료 ID)."""
    found = _find_docs(docs, req.get("name", ""), req.get("sub_type", ""), req.get("asset_id", ""))
    if not found:
        return "need", f"{req.get('name')}: 자료 목록에 없음, 수급 경로 확인", ""
    doc = found[0]
    route, aid = doc.get("supply_route"), doc.get("asset_id", "")
    if route == "신규 작성":
        return "ok", "", aid
    if route == "발급 불가":
        return "fail", f"{req.get('name')}: 발급 불가", aid
    lead = to_num(doc.get("lead_time_days"))   # 「14일」 같은 글자는 모름(None)
    if route == "보유":
        within = req.get("issue_within_months")
        issued = parse_date(doc.get("ref_date"))
        if not within:
            return "ok", "", aid
        if issued and base and (base - issued).days <= int(within) * 30:
            return "ok", "", aid
        lead = reissue_days
        label = f"{req.get('name')}: {within}개월 이내 발급본 필요(발급일 {'없음' if issued is None else issued.isoformat()}), 재발급 약 {lead}일"
    else:
        label = f"{req.get('name')}: {route or '수급 경로 미확인'}, " + (f"소요 {lead:g}일" if lead is not None else "소요일 미확인")
    if lead is not None and days_left is not None and lead > days_left:
        label += ". 마감 전 확보가 어려움"
    return "need", label, aid


def h12(notice, docs, base, days_left, reissue_days) -> Verdict:
    required = notice.get("required_docs", UNKNOWN)
    if required is None or said_unknown(required):
        return Verdict("H-12", CHECK, "필수 제출 서류를 공고에서 확인하지 못함")
    states = [_doc_status(r, docs, base, days_left, reissue_days) for r in required]
    ids = [aid for _, _, aid in states if aid]
    fails = [t for s, t, _ in states if s == "fail"]
    needs = [t for s, t, _ in states if s == "need"]
    if fails:
        return Verdict("H-12", FAIL, "; ".join(fails), ids)
    if needs:
        return Verdict("H-12", CHECK, "; ".join(needs), ids)
    return Verdict("H-12", PASS, "필수 서류 모두 보유", ids)


def days_until(notice: dict, today: date) -> int | None:
    """마감까지 남은 날(실행일 기준). 마감을 모르면 None. 추천 테이블의 D-day도 이 값을 쓴다."""
    deadline = parse_date(notice.get("deadline_at"))
    return (deadline - today).days if deadline else None


def run(notice: dict, company: dict, docs: list[dict], perfs: list[dict], settings: dict, today: date) -> list[Verdict]:
    gate = settings["hard_gate"]
    base = parse_date(notice.get("base_date")) or today   # 실적 기간 · 서류 발급일을 셀 때
    deadline = parse_date(notice.get("deadline_at"))
    days_left = days_until(notice, today)                 # 마감까지 남은 날은 늘 실행일 기준
    verdicts = [
        h01(notice, company),
        h02(notice),
        h03(notice, company),
        _registration("H-04", "직접생산확인", "direct_production", notice, company, docs, deadline),
        _registration("H-05", "SW사업자 신고", "sw_biz", notice, company, docs, deadline),
        h06(notice, docs, deadline),
        h07(notice, docs, company, deadline),
        judge_h08(perfs, notice, base, gate["outlier_amount_krw"], gate["dup_amount_gap"]),
        h09(notice, company, docs),
        h10(notice, company),
        h11(days_left, gate["min_days_left"]),
        h12(notice, docs, base, days_left, gate["reissue_days"]),
        h13(notice, company),
    ]
    for v in verdicts:
        key = COMPANY_KEY.get(v.item_id) or ("sme" if v.item_id == "H-07" and v.reason.startswith("중소기업") else None)
        if key and v.result == FAIL and _company(company, key)[1] in UNVERIFIED:
            v.result, v.reason = CHECK, f"회사 값이 아직 확인 전이라 탈락으로 두지 않음. {v.reason}"
    if is_unknown(notice.get("eligibility_text")):
        # 참가자격 원문을 못 읽었으면 그 원문에 기대는 항목은 FAIL로 두지 않는다(TC-13).
        for v in verdicts:
            if v.item_id in ("H-03", "H-04", "H-05", "H-06", "H-07", "H-08", "H-09", "H-10", "H-13") and v.result == FAIL:
                v.result, v.reason = CHECK, "참가자격 원문 미확인. " + v.reason
    return verdicts
