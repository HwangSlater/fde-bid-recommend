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


VENTURE = [{"asset_id": "CERT-005", "asset_name": "벤처기업확인서", "sub_type": "확인서", "valid_until": "2026-01-26"},
           {"asset_id": "CERT-016", "asset_name": "벤처기업 확인 신청서(2026 갱신)", "sub_type": "확인서", "valid_until": ""}]


def test_만료된_벤처확인서와_갱신_신청서만_있으면_탈락():
    """E2E(12/2): 갱신 신청서를 확인서로 보고 통과시키던 것. 신청서는 확인서가 아니고, 확인서는 마감 전에 끝남."""
    n = {"required_cert": [{"kind": "license", "name": "벤처기업확인서", "eligibility": True}]}
    v = hard_gate.h07(n, VENTURE, {}, date(2026, 12, 21))
    assert v.result == FAIL and "2026-01-26" in v.reason
    n = {"required_cert": [{"kind": "iso", "name": "벤처기업확인서", "eligibility": True}]}
    assert hard_gate.h06(n, VENTURE, date(2026, 12, 21)).result == FAIL


def test_갱신된_확인서가_있으면_통과():
    docs = VENTURE + [{"asset_id": "CERT-020", "asset_name": "벤처기업확인서(2026)", "sub_type": "확인서", "valid_until": "2029-01-25"}]
    n = {"required_cert": [{"kind": "license", "name": "벤처기업확인서", "eligibility": True}]}
    assert hard_gate.h07(n, docs, {}, date(2026, 12, 21)).result == PASS


def test_ISO_표기가_달라도_같은_인증서를_찾음():
    """E2E(12/2): 「ISO/IEC 27001 인증서」를 「ISO27001 인증서」로 못 찾아 「자료 목록에 없음」으로 제외하던 것(이유가 틀림)."""
    docs = [{"asset_id": "CERT-003", "asset_name": "ISO27001 인증서", "sub_type": "인증서", "valid_until": "2025-07-31"}]
    n = {"required_cert": [{"kind": "iso", "name": "ISO/IEC 27001 인증서", "eligibility": True}]}
    v = hard_gate.h06(n, docs, date(2026, 12, 20))
    assert v.result == FAIL and "2025-07-31" in v.reason
    n = {"required_cert": [{"kind": "iso", "name": "ISO 9001 인증서", "eligibility": True}]}
    assert "자료 목록에 없음" in hard_gate.h06(n, docs, date(2026, 12, 20)).reason


def test_음수_ROI는_작은따옴표를_붙이지_않음():
    from bid_recommend.report_xlsx import _safe
    assert _safe("-28.4% (하)") == "-28.4% (하)"
    assert _safe("=HYPERLINK(1)") == "'=HYPERLINK(1)"


def test_유형_말이_달라도_실적과_이력을_맞춤():
    """E2E(12/2): 05_성과문서는 「지자체·진흥원·전담기관」 「부트캠프·교육 운영」, 실적 Master는 「공공」 「교육 용역」을 써서
    실적 일치도와 S-4가 다 어긋나던 것."""
    from bid_recommend.common import canon_types, load_settings
    from bid_recommend.track_record import match_level
    s = load_settings()
    notice = canon_types({"client_type": "지자체·진흥원·전담기관", "project_type": "부트캠프·교육 운영"}, s)
    perf = canon_types({"client_type": "공공", "project_type": "교육 용역"}, s)
    assert notice["project_type"] == "교육 용역" and match_level(perf, notice) == "동일"
    assert match_level(canon_types({"client_type": "기업", "project_type": "교육 용역"}, s), notice) == "인접"
