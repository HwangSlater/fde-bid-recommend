"""실제 공공기관 공고로 시험하다 찾은 것(12/2). 회사 예시공고 한 건에는 없던 조건들."""
import pytest

from bid_recommend import pipeline
from bid_recommend.common import CHECK, FAIL, PASS


def _gate(ev):
    return {v.item_id: v.result for v in ev.verdicts}


def _eval(notice, company, docs, perfs, settings, today):
    return pipeline.evaluate(notice, company, docs, perfs, settings, [], today)



@pytest.mark.parametrize("sme, want", [("중소기업", PASS), ("아님", FAIL), ("미확인", CHECK), (None, CHECK)])
def test_중소기업_제한_공고(sme, want, notice, company, docs, perfs, settings, today):
    """실제 공고 시험(12/2): 문체부 · 출판진흥원 공고 셋이 「중소기업 · 소상공인 확인서」를 참가자격으로 요구."""
    notice["required_cert"] = [{"name": "중소기업·소상공인 확인서", "kind": "sme", "eligibility": True}]
    if sme is not None:
        company["sme"] = {"value": sme, "status": "확인"}
    assert _gate(_eval(notice, company, docs, perfs, settings, today))["H-07"] == want


def test_중소기업_제한과_라이선스가_함께면_나쁜_쪽(notice, company, docs, perfs, settings, today):
    notice["required_cert"] = [{"name": "중소기업 확인서", "kind": "sme"}, {"name": "Google 파트너", "kind": "license"}]
    v = next(v for v in _eval(notice, company, docs, perfs, settings, today).verdicts if v.item_id == "H-07")
    assert v.result == FAIL and "Google 파트너" in v.reason and "중소기업" in v.reason


def test_넓은_구분으로_다른_서류를_잡지_않음(notice, company, docs, perfs, settings, today):
    """「확인서」 구분만 같다고 벤처기업 확인서를 중소기업 확인서로 보면 안 됨(실제 공고 시험 12/2)."""
    docs.append({"asset_id": "CERT-002", "asset_name": "벤처기업확인서", "sub_type": "확인서", "supply_route": "보유"})
    notice["required_docs"] = [{"name": "중소기업확인서", "sub_type": "확인서"}]
    v = next(v for v in _eval(notice, company, docs, perfs, settings, today).verdicts if v.item_id == "H-12")
    assert v.result == CHECK and "중소기업확인서: 자료 목록에 없음" in v.reason and "CERT-002" not in v.asset_ids


# ── 가상 공고 30건 시험(정답을 먼저 적고 대조, 12/2)에서 찾은 것 ──

@pytest.mark.parametrize("text, want", [("약 8억원(부가세 포함)", 800_000_000), ("1억 5천만원", 150_000_000),
                                        ("금47,200,000원", 47_200_000), ("4,720만원", 47_200_000)])
def test_글자로_적은_금액도_읽음(text, want, notice, company, docs, perfs, settings, today):
    notice["budget_krw"] = text
    ev = _eval(notice, company, docs, perfs, settings, today)
    assert ev.notice["budget_krw"] == want
    s3 = next(s for s in ev.scores if s.item_id == "S-3")
    assert s3.level != "보류"
    if want >= 700_000_000:   # 7억 이상이면 대표 확인
        assert ev.needs_ceo and any("대형사" in r for r in ev.review_reasons)


def test_외화_금액은_미확인(notice, company, docs, perfs, settings, today):
    notice["budget_krw"] = "AED 131,000"
    ev = _eval(notice, company, docs, perfs, settings, today)
    assert next(s for s in ev.scores if s.item_id == "S-3").level == "보류"


def test_정해_둔_값이_아닌_신청_대상은_확인_필요(notice, company, docs, perfs, settings, today):
    company["org_type"] = {"value": "기업", "status": "확인"}
    notice["applicant_types"] = ["중소기업"]
    assert _gate(_eval(notice, company, docs, perfs, settings, today))["H-13"] == CHECK
    notice["applicant_types"] = ["대학"]
    assert _gate(_eval(notice, company, docs, perfs, settings, today))["H-13"] == FAIL


def test_확인_전인_회사_값으로는_탈락시키지_않음(notice, company, docs, perfs, settings, today):
    notice["credit_req"] = {"min_grade": "BBB-", "eligibility": True}
    company["credit_grade"] = {"value": "B0", "status": "확인"}
    assert _gate(_eval(notice, company, docs, perfs, settings, today))["H-09"] == FAIL
    company["credit_grade"] = {"value": "B0", "status": "미확인"}
    v = next(v for v in _eval(notice, company, docs, perfs, settings, today).verdicts if v.item_id == "H-09")
    assert v.result == CHECK and "확인 전" in v.reason
