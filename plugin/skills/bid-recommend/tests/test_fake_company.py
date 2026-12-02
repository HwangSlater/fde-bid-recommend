"""가상 회사 「해솔러닝랩」 공고 100건 시험(12/2)에서 찾은 판정 문제."""
from datetime import date

from bid_recommend import hard_gate
from bid_recommend.common import CHECK, FAIL, PASS

TODAY = date(2026, 12, 2)
DOCS = [{"asset_id": "CERT-005", "asset_name": "직접생산확인증명서(교육서비스)", "sub_type": "직접생산확인서",
         "valid_until": "2026-12-31"}]


def test_직접생산확인서가_마감_전에_끝나면_확인_필요():
    n = {"deadline_at": "2027-01-08T15:00", "required_cert": [{"kind": "direct_production", "name": "직접생산확인", "eligibility": True}]}
    v = hard_gate._registration("H-04", "직접생산확인", "direct_production", n, {"direct_production": {"value": "보유"}},
                                DOCS, date(2027, 1, 8))
    assert v.result == CHECK and "2026-12-31" in v.reason
    v = hard_gate._registration("H-04", "직접생산확인", "direct_production", n, {"direct_production": {"value": "보유"}},
                                DOCS, date(2026, 12, 22))
    assert v.result == PASS


def test_여러_시도를_허용하는_지역_제한():
    company = {"hq_region": {"value": "대전광역시"}}
    assert hard_gate.h10({"region_limit": "충청남도·대전광역시·세종특별자치시 소재 업체"}, company).result == PASS
    assert hard_gate.h10({"region_limit": "서울특별시 소재 업체"}, company).result == FAIL
    assert hard_gate.h10({"region_limit": "충청남도, 충청북도"}, company).result == FAIL


def test_소기업_소상공인_제한():
    certs = [{"kind": "sme", "name": "소기업·소상공인 확인서", "eligibility": True}]
    assert hard_gate._sme(certs, {"sme": {"value": "중소기업(소기업 아님)"}}).result == FAIL
    assert hard_gate._sme(certs, {"sme": {"value": "중소기업"}}).result == CHECK
    assert hard_gate._sme([{"kind": "sme", "name": "중소기업확인서", "eligibility": True}],
                          {"sme": {"value": "중소기업(소기업 아님)"}}).result == PASS
