"""테스트용 가상 회사·공고. 과제 자료 값은 쓰지 않고, 기준 A-7 테스트 케이스의 '모양'만 따른다."""
from __future__ import annotations

import copy
import json
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))  # bid_recommend 패키지와 run_recommend.py

TODAY = date(2026, 10, 12)


@pytest.fixture
def settings():
    return json.loads((ROOT / "config" / "settings.default.json").read_text(encoding="utf-8"))


@pytest.fixture
def company():
    return {
        "sanction": {"value": "미확인", "status": "미확인"},
        "direct_production": {"value": "미확인", "status": "미확인"},
        "sw_biz": {"value": "미확인", "status": "미확인"},
        "biz_codes": {"value": "미확인", "status": "미확인"},
        "credit_grade": {"value": "BB0", "status": "미확인"},
        "hq_region": {"value": "서울특별시", "status": "확인"},
    }


@pytest.fixture
def docs():
    return [
        {"asset_id": "CERT-001", "asset_name": "ISO 9001 인증서", "sub_type": "인증서",
         "valid_until": "2026-03-31", "supply_route": "보유"},
        {"asset_id": "CERT-005", "asset_name": "신용평가등급 확인서", "sub_type": "확인서",
         "supply_route": "외부 발급", "lead_time_days": None},
        {"asset_id": "PERF-001", "asset_name": "가상기관 Q 실적증명서", "sub_type": "실적증명서",
         "supply_route": "보유", "ref_date": None},
        {"asset_id": "CO-002", "asset_name": "사업자등록증", "sub_type": "등록증", "supply_route": "보유"},
    ]


@pytest.fixture
def perfs():
    return [
        # 대학 교육 용역 실적 2건(증명서 1건)
        {"perf_id": "P1", "client": "가상대학 가", "client_type": "대학", "project_type": "교육 용역",
         "start_ym": "2025-03", "end_ym": "2025-08", "amount_krw": 60_000_000, "cert_asset_id": "PERF-001"},
        {"perf_id": "P2", "client": "가상대학 나", "client_type": "대학", "project_type": "교육 용역",
         "start_ym": "2024-03", "end_ym": "2024-07", "amount_krw": 45_000_000},
        # 종료일이 3년 밖인 실적(TC-04 모양)
        {"perf_id": "P3", "client": "가상기업 다", "client_type": "기업", "project_type": "교육 용역",
         "start_ym": "2022-11", "end_ym": "2023-08", "amount_krw": 90_000_000, "cert_asset_id": "PERF-001"},
        # 같은 실적이 두 시트에 10% 차이로 올라간 경우(TC-05 모양)
        {"perf_id": "P4", "client": "가상협회 라", "client_type": "기업", "project_type": "교육 용역",
         "start_ym": "2025-01", "end_ym": "2025-04", "amount_krw": 20_000_000, "cert_asset_id": "PERF-001"},
        {"perf_id": "P5", "client": "가상협회 라", "client_type": "공공", "project_type": "교육 용역",
         "start_ym": "2025-01", "end_ym": "2025-04", "amount_krw": 22_000_000},
        # 금액이 이상한 실적(TC-06 모양)
        {"perf_id": "P6", "client": "가상기관 마", "client_type": "공공", "project_type": "교육 용역",
         "start_ym": "2024-05", "end_ym": "2024-09", "amount_krw": 185_000},
    ]


BASE_NOTICE = {
    "notice_id": "R26BK0000001",
    "title": "가상대학 AI 리빙랩 운영 용역",
    "agency": "가상대학교",
    "notice_type": "신규",
    "budget_krw": 47_000_000,
    "budget_vat_included": "Y",
    "base_date": "2026-10-12",
    "deadline_at": "2026-11-02 10:00",
    "consortium": "불허",
    "eligibility_text": "소프트웨어사업자 신고 업체가 아닌 일반 용역 참가 자격",
    "required_biz_codes": [],
    "required_cert": [],
    "credit_req": {"min_grade": "B", "eligibility": False},
    "region_limit": "없음",
    "required_docs": [
        {"name": "사업자등록증", "sub_type": "등록증"},
        {"name": "신용평가등급 확인서", "sub_type": "확인서"},
        {"name": "실적증명서", "sub_type": "실적증명서", "issue_within_months": 6},
    ],
    "track_record_req": None,
    "project_type": "교육 용역",
    "client_type": "대학",
    "agency_class": "대학",
    "business_line": "AI 교육",
    "differentiation": {
        "pre_post_diagnosis": {"value": True, "quote": "제안요청서 3쪽 「사전·사후 진단」"},
    },
    "total_hours": 30,
    "months": 2,
    "instructors": None,
    "scope_summary": "재학생 40명, 30시간, 리빙랩 운영",
    "applicant_types": [],
    "quant_eval": [],
    "url": "https://example.invalid/notice",
}


@pytest.fixture
def notice():
    return copy.deepcopy(BASE_NOTICE)


@pytest.fixture
def today():
    return TODAY
