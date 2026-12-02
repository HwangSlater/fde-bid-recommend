"""기준 A-7 테스트 케이스(TC-01~13)를 가상 자료로 옮긴 것.

TC-08(무관 분야)·TC-09(재현율)는 공고 수집 단계(김홍비) 몫이라 여기서는 다루지 않는다.
"""
import pytest

from bid_recommend import pipeline
from bid_recommend.common import CHECK, FAIL, PASS


def _gate(ev):
    return {v.item_id: v.result for v in ev.verdicts}


def _eval(notice, company, docs, perfs, settings, today, history=None):
    return pipeline.evaluate(notice, company, docs, perfs, settings, history or [], today)


def test_tc01_정상(notice, company, docs, perfs, settings, today):
    ev = _eval(notice, company, docs, perfs, settings, today)
    gate = _gate(ev)
    assert not ev.fails
    assert sorted(k for k, v in gate.items() if v == CHECK) == ["H-01", "H-12"]
    assert "6개월 이내 발급본" in next(v.reason for v in ev.verdicts if v.item_id == "H-12")
    s = {x.item_id: x.level for x in ev.scores}
    assert s["S-2"] == "상" and s["S-6"] == "보류"


def test_tc02_만료_인증(notice, company, docs, perfs, settings, today):
    notice["required_cert"] = [{"name": "ISO 9001", "kind": "iso", "eligibility": True}]
    ev = _eval(notice, company, docs, perfs, settings, today)
    v = next(v for v in ev.verdicts if v.item_id == "H-06")
    assert v.result == FAIL and "2026-03-31" in v.reason


def test_tc03_특수_라이선스(notice, company, docs, perfs, settings, today):
    notice["required_cert"] = [{"name": "Google 파트너", "kind": "license"}]
    assert _gate(_eval(notice, company, docs, perfs, settings, today))["H-07"] == FAIL


def test_tc04_실적_기간(notice, company, docs, perfs, settings, today):
    # 3년 밖 실적(P3)만 9천만 원 이상이므로 기간 안에서는 미달이어야 한다.
    notice["client_type"] = "기업"
    notice["track_record_req"] = {"years": 3, "amount_krw": 80_000_000, "basis": "single"}
    perfs = [p for p in perfs if p["perf_id"] != "P6"]  # 이상치는 TC-06에서 따로 본다
    v = next(v for v in _eval(notice, company, docs, perfs, settings, today).verdicts if v.item_id == "H-08")
    assert v.result == FAIL and "P3" not in v.asset_ids


def test_tc05_중복_실적(notice, company, docs, perfs, settings, today):
    # 가상협회 라 실적이 두 줄이지만 1건(증명서 있는 P4)으로 셈 → 합산 4천만 원 미달
    notice["client_type"] = "기업"
    notice["track_record_req"] = {"years": 3, "amount_krw": 40_000_000, "basis": "sum"}
    v = next(v for v in _eval(notice, company, docs, perfs, settings, today).verdicts if v.item_id == "H-08")
    assert "P5" in v.reason and "1건" in v.reason
    assert "P5" not in v.asset_ids


def test_tc06_이상치(notice, company, docs, perfs, settings, today):
    notice["client_type"] = "공공"
    notice["track_record_req"] = {"years": 3, "amount_krw": 100_000_000, "basis": "single"}
    v = next(v for v in _eval(notice, company, docs, perfs, settings, today).verdicts if v.item_id == "H-08")
    assert v.result == CHECK and "이상치" in v.reason


def test_tc07_실적_미달(notice, company, docs, perfs, settings, today):
    notice["track_record_req"] = {"years": 3, "amount_krw": 300_000_000, "basis": "single"}
    perfs = [p for p in perfs if p["perf_id"] != "P6"]
    v = next(v for v in _eval(notice, company, docs, perfs, settings, today).verdicts if v.item_id == "H-08")
    assert v.result == FAIL


def test_tc10_대규모(notice, company, docs, perfs, settings, today):
    notice["budget_krw"] = 800_000_000
    ev = _eval(notice, company, docs, perfs, settings, today)
    s3 = next(s for s in ev.scores if s.item_id == "S-3")
    assert not ev.fails and s3.level == "하" and "대형사" in s3.reason


def test_tc11_실적_없는_유형(notice, company, docs, perfs, settings, today):
    notice["project_type"] = "이러닝 플랫폼 구축"
    notice["required_cert"] = [{"name": "SW사업자 신고", "kind": "sw_biz"}]
    notice["track_record_req"] = {"years": 3, "amount_krw": 30_000_000, "basis": "single"}
    history = [{"project_type": "이러닝 플랫폼 구축", "result": "탈락", "drop_tags": ["기술 역량"]}]
    ev = _eval(notice, company, docs, perfs, settings, today, history)
    gate = _gate(ev)
    assert gate["H-05"] == CHECK and gate["H-08"] == CHECK
    assert "탈락" in ev.history and "선정 0건" in ev.history


def test_tc12_긴급(notice, company, docs, perfs, settings, today):
    notice["deadline_at"] = "2026-10-17"
    assert _gate(_eval(notice, company, docs, perfs, settings, today))["H-11"] == CHECK


def test_tc13_값_없음(notice, company, docs, perfs, settings, today):
    notice["eligibility_text"] = "미확인"
    notice["required_cert"] = [{"name": "Google 파트너", "kind": "license"}]
    ev = _eval(notice, company, docs, perfs, settings, today)
    assert not ev.fails
    assert _gate(ev)["H-07"] == CHECK


def test_rank_fail_excluded_and_top_n(notice, company, docs, perfs, settings, today):
    bad = dict(notice, notice_id="X", deadline_at="2026-10-01")
    evs = [_eval(dict(notice, notice_id=f"N{i}"), company, docs, perfs, settings, today) for i in range(7)]
    evs.append(_eval(bad, company, docs, perfs, settings, today))
    rec, held, excl = pipeline.rank(evs, settings)
    assert [e.notice["notice_id"] for e in excl] == ["X"]
    assert len(rec) == settings["recommend_count"] == 3 and len(held) == 7 - 3


def test_score_total_and_grade(notice, company, docs, perfs, settings, today):
    ev = _eval(notice, company, docs, perfs, settings, today)
    # S-1 중(0.5×30) + S-2 상(20) + S-3 중(0.5×15, 4,700만 원은 표준 1억～3억 밖) + S-4 상(10) + S-5 중(0.5×10) + S-6 보류(0.5×15)
    assert ev.total == 15 + 20 + 7.5 + 10 + 5 + 7.5
    assert ev.grade == "보통"  # 65점: 60～74


def test_roi_계산(notice, settings):
    from bid_recommend import roi
    cfg = dict(settings["roi"], bid_ratio_default=0.9, instructor_rate_per_hour=100_000, ops_allocation=0.5,
               monthly_labor_cost=4_000_000, expense_rate=0.1, hourly_labor_cost=30_000, min_roi=0.2)
    s, res = roi.score(notice, cfg, [])
    supply = 47_000_000 / 1.1
    cost = 30 * 1 * 100_000 + 2 * 0.5 * 4_000_000 + supply * 0.1 + 28 * 30_000
    assert abs(res.roi - (supply * 0.9 - cost) / cost) < 1e-9
    assert s.level == "상" and "강사 수 가정: 1명" in res.assumptions
    assert abs(roi.min_roi_from_margin(0.2) - 0.25) < 1e-9


def test_tc19_규모_표준구간(notice, company, docs, perfs, settings, today):
    for budget, level in [(200_000_000, "상"), (100_000_000, "상"), (300_000_000, "상"),
                          (47_000_000, "중"), (500_000_000, "중"), (700_000_000, "하")]:
        notice["budget_krw"] = budget
        ev = _eval(notice, company, docs, perfs, settings, today)
        assert next(s for s in ev.scores if s.item_id == "S-3").level == level, budget


def test_tc14_참가_주체_대학만(notice, company, docs, perfs, settings, today):
    notice["applicant_types"] = ["대학"]
    company["org_type"] = {"value": "기업", "status": "확인"}
    ev = _eval(notice, company, docs, perfs, settings, today)
    v = next(v for v in ev.verdicts if v.item_id == "H-13")
    assert v.result == FAIL and "대학" in v.reason
    rec, held, excl = pipeline.rank([ev], settings)
    assert excl == [ev]


def test_tc15_참가_주체_회사유형_미확인(notice, company, docs, perfs, settings, today):
    notice["applicant_types"] = ["기업", "비영리법인"]
    v = next(v for v in _eval(notice, company, docs, perfs, settings, today).verdicts if v.item_id == "H-13")
    assert v.result == CHECK


def test_h13_제한없음_통과(notice, company, docs, perfs, settings, today):
    v = next(v for v in _eval(notice, company, docs, perfs, settings, today).verdicts if v.item_id == "H-13")
    assert v.result == PASS


CREDIT_ITEM = {
    "name": "경영상태(신용평가등급)", "max": 10, "company_key": "credit_grade",
    "scale": [{"조건": "A- 이상", "점수": 10}, {"조건": "BB- 이상", "점수": 7},
              {"조건": "B- 이상", "점수": 4}, {"조건": "B- 미만", "점수": 1}],
}


def test_tc16_정량_감점(notice, company):
    from bid_recommend import quant
    notice["quant_eval"] = [CREDIT_ITEM]
    company["credit_grade"] = {"value": "B0", "status": "확인"}
    res = quant.estimate(notice, company)
    assert res.loss == 6 and res.summary() == "정량 예상 4 / 10 (감점 6)"


def test_tc17_정량_평가표_미확인(notice, company, settings):
    from bid_recommend import quant
    notice["quant_eval"] = "미확인"
    res = quant.estimate(notice, company)
    assert res.summary() == "정량 평가표 미확인" and not quant.alert(res, settings)


def test_정량_회사값_없음_감점에_안넣음(notice, company):
    from bid_recommend import quant
    notice["quant_eval"] = [CREDIT_ITEM, {"name": "유사 실적", "max": 6, "company_key": "perf_count_3y",
                                          "scale": [{"조건": "6건 이상", "점수": 6}, {"조건": "1건 이상", "점수": 3}]}]
    company["credit_grade"] = {"value": "A0", "status": "확인"}
    res = quant.estimate(notice, company)
    assert res.loss == 0 and res.unknown == 1 and "미확인 1항목" in res.summary()


def test_정량_숫자_조건(notice, company):
    from bid_recommend import quant
    notice["quant_eval"] = [{"name": "유사 실적", "max": 6, "company_key": "perf_count_3y",
                             "scale": [{"조건": "6건 이상", "점수": 6}, {"조건": "1건 이상", "점수": 3}]}]
    company["perf_count_3y"] = {"value": 2, "status": "확인"}
    assert quant.estimate(notice, company).loss == 3


def test_tc16_대표확인_정량감점(notice, company, docs, perfs, settings, today):
    notice["quant_eval"] = [CREDIT_ITEM]
    company["credit_grade"] = {"value": "B0", "status": "확인"}
    ev = _eval(notice, company, docs, perfs, settings, today)
    assert ev.quant_alert and ev.needs_ceo and any("정량 감점" in r for r in ev.review_reasons)


def test_tc18_대표확인_불필요(notice, company, docs, perfs, settings, today):
    # 동일 실적 + 증명서 2건, 정량 감점 0, 3억 미만
    perfs = perfs + [{"perf_id": "P9", "client": "가상대학 바", "client_type": "대학", "project_type": "교육 용역",
                      "start_ym": "2025-05", "end_ym": "2025-10", "amount_krw": 70_000_000, "cert_asset_id": "PERF-009"}]
    notice["quant_eval"] = [CREDIT_ITEM]
    company["credit_grade"] = {"value": "A0", "status": "확인"}
    ev = _eval(notice, company, docs, perfs, settings, today)
    assert ev.review_reasons == [] and not ev.needs_ceo


def test_대표확인_범위_all(notice, company, docs, perfs, settings, today):
    settings["ceo_review_scope"] = "all"
    perfs = perfs + [{"perf_id": "P9", "client": "가상대학 바", "client_type": "대학", "project_type": "교육 용역",
                      "end_ym": "2025-10", "amount_krw": 70_000_000, "cert_asset_id": "PERF-009"}]
    ev = _eval(notice, company, docs, perfs, settings, today)
    assert ev.review_reasons == [] and ev.needs_ceo


def test_회사값_몰라서_생긴_CHECK는_대표확인_아님(notice, company, docs, perfs, settings, today):
    perfs = perfs + [{"perf_id": "P9", "client": "가상대학 바", "client_type": "대학", "project_type": "교육 용역",
                      "end_ym": "2025-10", "amount_krw": 70_000_000, "cert_asset_id": "PERF-009"}]
    ev = _eval(notice, company, docs, perfs, settings, today)
    assert any(v.item_id == "H-01" for v in ev.checks) and not ev.review_reasons


def test_tc20_과거이력_C8_순서(notice, company, docs, perfs, settings, today):
    history = [
        {"project_type": "교육 용역", "client_type": "대학", "result": "탈락", "drop_tags": ["실적 구체성 부족"]},
        {"project_type": "교육 용역", "client_type": "공공", "result": "선정"},
    ]
    ev = _eval(notice, company, docs, perfs, settings, today, history)
    assert ev.history.startswith("같은 유형 제출 1건, 선정 0건") and "고객·사업 유형" in ev.history


def test_과거이력_없으면_다른유형_안끌어옴(notice, company, docs, perfs, settings, today):
    history = [{"project_type": "이러닝 플랫폼 구축", "client_type": "대학", "result": "탈락"}]
    assert _eval(notice, company, docs, perfs, settings, today, history).history == "유사 이력 없음"


def test_대표확인_같은유형_실적없음(notice, company, docs, perfs, settings, today):
    notice["project_type"] = "이러닝 플랫폼 구축"
    ev = _eval(notice, company, docs, perfs, settings, today)
    assert any(r.startswith("해 본 적 없는 영역(같은 유형 실적 없음") for r in ev.review_reasons)


def test_대표확인_증명서만_부족하면_표시안함(notice, company, docs, perfs, settings, today):
    # 같은 유형 실적은 있으나 증명서가 2건 미만(S-1 중) → 해 온 영역이므로 표시하지 않는다
    ev = _eval(notice, company, docs, perfs, settings, today)
    assert next(s for s in ev.scores if s.item_id == "S-1").level == "중"
    assert ev.review_reasons == []


# ── 「모르면 확인 필요」 원칙(코드 점검 2026-12-01에서 찾은 것) ──

@pytest.mark.parametrize("field", ["required_cert", "track_record_req", "credit_req", "required_docs", "differentiation"])
def test_미확인이면_멈추지_않고_확인필요(field, notice, company, docs, perfs, settings, today):
    notice[field] = "미확인"
    ev = _eval(notice, company, docs, perfs, settings, today)
    assert not ev.fails


def test_회사_자료가_비었으면_탈락이_아니라_확인필요(notice, company, settings, today):
    notice["required_cert"] = [{"name": "ISO 9001", "kind": "iso", "eligibility": True},
                               {"name": "Google 파트너", "kind": "license"}]
    notice["track_record_req"] = {"years": 3, "amount_krw": 50_000_000, "basis": "single"}
    g = _gate(_eval(notice, company, [], [], settings, today))
    assert g["H-06"] == g["H-07"] == g["H-08"] == CHECK


def test_배점용_자격은_H07_탈락이_아님(notice, company, docs, perfs, settings, today):
    notice["required_cert"] = [{"name": "Google 파트너", "kind": "license", "eligibility": False}]
    assert _gate(_eval(notice, company, docs, perfs, settings, today))["H-07"] == PASS


def test_지역은_시도로_비교(notice, company, docs, perfs, settings, today):
    company = dict(company, hq_region={"value": "충청북도 청주시", "status": "확인"})
    notice["region_limit"] = "충청남도"
    assert _gate(_eval(notice, company, docs, perfs, settings, today))["H-10"] == FAIL
    notice["region_limit"] = "충북"
    assert _gate(_eval(notice, company, docs, perfs, settings, today))["H-10"] == PASS


def test_남은_날은_실행일_기준(notice, company, docs, perfs, settings, today):
    from datetime import timedelta
    notice["base_date"] = (today - timedelta(days=40)).isoformat()
    notice["deadline_at"] = (today + timedelta(days=3)).isoformat()
    ev = _eval(notice, company, docs, perfs, settings, today)
    assert ev.days_left == 3 and _gate(ev)["H-11"] == CHECK


def test_쉼표_숫자와_끝난날_모르는_실적(notice, company, docs, settings, today):
    notice["track_record_req"] = {"years": 3, "amount_krw": "50,000,000", "basis": "single"}
    perfs = [{"perf_id": "X1", "client": "가", "client_type": "대학", "project_type": "교육 용역",
              "end_ym": "끝난 날 모름", "amount_krw": "90,000,000", "cert_asset_id": "C1"}]
    assert _gate(_eval(notice, company, docs, perfs, settings, today))["H-08"] == CHECK


def test_양쪽_모르는_유형은_동일_실적이_아님():
    from bid_recommend.track_record import NONE, match_level
    assert match_level({"project_type": "미확인", "client_type": "미확인"},
                       {"project_type": "미확인", "client_type": "미확인"}) == NONE


def test_정량_구간은_순서와_상관없이_가장_높은_점수(notice, company, docs, perfs, settings, today):
    company = dict(company, perf_count_3y={"value": 7, "status": "확인"}, revenue={"value": 1_200_000_000, "status": "확인"})
    notice["quant_eval"] = [
        {"name": "실적", "max": 5, "company_key": "perf_count_3y", "scale": [{"조건": "1건 이상", "점수": 1}, {"조건": "6건 이상", "점수": 5}]},
        {"name": "매출", "max": 3, "company_key": "revenue", "scale": [{"조건": "10억원 이상", "점수": 3}]},
    ]
    q = _eval(notice, company, docs, perfs, settings, today).quant
    assert q.loss == 0 and q.unknown == 0


def test_같은_공고가_두_번이어도_줄이_사라지지_않음(notice, company, docs, perfs, settings, today):
    ev = _eval(notice, company, docs, perfs, settings, today)
    import copy
    rec, held, exc = pipeline.rank([ev, copy.deepcopy(ev)], dict(settings, recommend_count=1))
    assert len(rec) + len(held) + len(exc) == 2


def test_날짜_표기_여러가지():
    from datetime import date
    from bid_recommend.common import parse_date
    for t in ("2026-12-01 10:00:00", "2026/12/01", "2026. 12. 1.", "20261201"):
        assert parse_date(t) == date(2026, 12, 1)
    assert parse_date("2025-03") == parse_date("202503") == date(2025, 3, 1)


def test_주제와_무관한_공고는_추천되지_않음(notice, company, docs, perfs, settings, today):
    """인터뷰 2: 「AI 하면 조류독감 나올 때 있습니다」. 수집기는 넓게 가져오니 Skill A에서 걸러져야 한다."""
    notice.update(title="조류 인플루엔자(AI) 방역 물품 구매", project_type="물품 구매", client_type="지자체",
                  agency_class="지자체", business_line=None, differentiation={}, budget_krw=900_000_000)
    rec, held, exc = pipeline.rank([_eval(notice, company, docs, perfs, settings, today)], settings)
    assert not rec


def test_정량_경고에_가격_배점을_같이_보여줌(notice, company, docs, perfs, settings, today):
    """인터뷰 2: 정량에서 잃으면 가격을 낮춰서라도 들어갈지 대표가 정한다."""
    company = dict(company, credit_grade={"value": "B0", "status": "확인"})
    notice["quant_eval"] = [{"name": "신용등급", "max": 10, "company_key": "credit_grade",
                             "scale": [{"조건": "A- 이상", "점수": 10}, {"조건": "B0 이상", "점수": 4}]}]
    notice["price_weight"] = 20
    ev = _eval(notice, company, docs, perfs, settings, today)
    assert ev.quant_alert and any("가격 배점 20점" in r for r in ev.review_reasons)
    notice.pop("price_weight")
    ev = _eval(notice, company, docs, perfs, settings, today)
    assert any("가격 배점 미확인" in r for r in ev.review_reasons)


# ── 처음부터 끝까지 시험(2026-12-02)에서 찾은 것: 모양이 틀린 입력 ──

@pytest.mark.parametrize("field,value", [
    ("required_docs", "사업자등록증"), ("required_cert", ["ISO 9001"]), ("track_record_req", [1, 2]),
    ("credit_req", ["BB"]), ("applicant_types", "기업"), ("consortium", ["허용"]), ("quant_eval", [{"name": "q", "scale": "A- 이상"}]),
])
def test_모양이_틀린_칸은_미확인으로_보고_알림(field, value, notice, company, docs, perfs, settings, today):
    notice[field] = value
    ev = _eval(notice, company, docs, perfs, settings, today)
    assert any(v.item_id == "입력" and field in v.reason for v in ev.checks) and not ev.fails


def test_회사_자료에_깨진_줄이_있어도_멈추지_않음(notice, company, docs, perfs, settings, today):
    ev = _eval(notice, ["회사"], docs + ["깨진 줄", None], perfs + [3], settings, today)
    assert ev.verdicts


def test_이상한_값이_섞인_서류와_정량표(notice, company, docs, perfs, settings, today):
    notice["quant_eval"] = [{"name": "q", "max": 10, "company_key": "credit_grade", "scale": [{"조건": None, "점수": 3}]}]
    docs = [dict(d, lead_time_days="14일") for d in docs]
    _eval(notice, company, docs, perfs, settings, today)


def test_근거_문장의_조사가_맞음():
    from bid_recommend.common import josa
    assert josa("SW사업자 신고", "을", "를") == "SW사업자 신고를" and josa("직접생산확인", "을", "를") == "직접생산확인을"
    assert josa("기업", "은", "는") == "기업은" and josa("대학", "은", "는") == "대학은" and josa("공공기관", "은", "는") == "공공기관은"
