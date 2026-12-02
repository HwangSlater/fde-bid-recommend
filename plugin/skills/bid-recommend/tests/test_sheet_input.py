"""공고 수집 시트 → 입력 뼈대. 열 이름은 수집기(proposal-ax bid-collector)의 LIST_COLUMNS를 따른 가상 데이터."""
import json
from datetime import date

import pytest

from bid_recommend import sheet_input
from bid_recommend.common import load_settings

CFG = load_settings()["sheet"]

LIST = [
    {"공고번호": "R26BK0000001", "차수": "000", "공고상태": "신규", "공고종류": "일반", "공고명": "가상 AI 교육 용역",
     "공고기관": "조달청", "수요기관": "가상대학교", "계약방법": "협상에 의한 계약", "낙찰방법": "",
     "입찰마감": "2026-11-02 11:00:00", "추정가격": "42,909,091", "배정예산": "47,200,000", "공동수급": "공동이행",
     "공고상세URL": "https://example.invalid/1", "RFP파일명": "", "RFP URL": "", "최초수집": "2026-10-01"},
    {"공고번호": "R26BK0000002", "차수": "000", "공고상태": "마감", "공고명": "마감된 공고", "입찰마감": "2026-09-01 10:00:00"},
    {"공고번호": "R26BK0000003", "차수": "001", "공고상태": "변경", "공고명": "이미 본 공고", "입찰마감": "2026-12-01 10:00:00",
     "추정가격": "", "배정예산": ""},
]
ATCH = [
    {"공고번호": "R26BK0000001", "차수": "000", "순번": "A1", "문서구분": "공고서", "파일명": "공고문.hwp", "URL": "https://example.invalid/a", "RFP": ""},
    {"공고번호": "R26BK0000001", "차수": "000", "순번": "A2", "문서구분": "기타", "파일명": "제안요청서.hwpx", "URL": "https://example.invalid/b", "RFP": "Y"},
    {"공고번호": "R26BK0000001", "차수": "000", "순번": "A3", "문서구분": "기타", "파일명": "서식.hwp", "URL": "https://example.invalid/c", "RFP": ""},
]


def test_칸_옮기기와_첨부_고르기():
    todo, skipped = sheet_input.select(LIST, ATCH, {("R26BK0000003", "001")}, date(2026, 10, 1), CFG)
    assert [n["notice_id"] for n in todo] == ["R26BK0000001"]
    n = todo[0]
    assert n["agency"] == "가상대학교" and n["budget_krw"] == 47_200_000 and n["budget_source"] == "배정예산"
    assert [a["파일명"] for a in n["attachments"]] == ["공고문.hwp", "제안요청서.hwpx"]
    assert n["consortium"] == "미확인" and {"quant_eval", "consortium"} <= set(n["fill"])
    assert n["budget_vat_included"] == "Y"  # 배정예산은 부가세 포함
    assert {s["이유"] for s in skipped} == {"마감", "이미 판정함(같은 차수)"}


def test_예산이_없으면_미확인():
    todo, _ = sheet_input.select(LIST[2:], [], set(), date(2026, 10, 1), CFG)
    assert todo[0]["budget_krw"] == "미확인"


def test_CSV_읽기와_지난_결과(tmp_path):
    csv_path = tmp_path / "list.csv"
    csv_path.write_text("공고번호,차수,공고명\nR1,000,가\n", encoding="utf-8-sig")
    assert sheet_input.load_rows(csv_path)[0]["공고명"] == "가"
    done = tmp_path / "prev.json"
    done.write_text(json.dumps({"공고별": [{"공고번호": "R1", "차수": "000"}]}), encoding="utf-8")
    assert sheet_input.load_done([done]) == {("R1", "000")}


def test_열_이름이_바뀌어도_후보로_찾기():
    row = {"공고번호": "R9", "차수": "000", "수집상태": "마감", "공고명": "옛 열 이름", "입찰마감": "2026-12-01 10:00:00"}
    todo, skipped = sheet_input.select([row], [], set(), date(2026, 10, 1), CFG)
    assert not todo and skipped[0]["이유"] == "마감"


def test_꼭_있어야_하는_열이_없으면_멈춤():
    rows = [{"공고 번호": "R1", "차수": "000", "공고명": "가", "입찰마감": "2026-12-01"}]
    with pytest.raises(SystemExit) as e:
        sheet_input.check_columns(rows, CFG["columns"], CFG["required"], "공고목록")
    assert "notice_id" in str(e.value) and "공고 번호" in str(e.value)


def test_새_열은_버리지_않고_알림():
    row = dict(LIST[0], 지역제한="서울", 메모="대표님께 여쭤볼 것")
    todo, _ = sheet_input.select([row], [], set(), date(2026, 10, 1), CFG)
    assert todo[0]["sheet_extra"]["지역제한"] == "서울"
    assert sheet_input.new_columns([row], CFG) == ["지역제한"]  # 메모는 아는 열(사람 칸)이라 알리지 않음
    assert sheet_input.check_columns([row], CFG["columns"], CFG["required"], "공고목록") == [
        "category", "sub_category", "register_deadline", "biz_limit"]


def test_추정가격만_있으면_부가세_별도():
    row = dict(LIST[0], 배정예산="")
    todo, _ = sheet_input.select([row], [], set(), date(2026, 10, 1), CFG)
    assert todo[0]["budget_source"] == "추정가격" and todo[0]["budget_vat_included"] == "N"


def test_엑셀_기본_저장_cp949와_칸_안_줄바꿈(tmp_path):
    p = tmp_path / "list.csv"
    p.write_bytes('공고번호,차수,공고명,입찰마감,메모\nR1,000,가,2026-12-01,"첫 줄\n둘째 줄"\nR2,000\n'.encode("cp949"))
    rows = sheet_input.load_rows(p)
    assert rows[0]["메모"] == "첫 줄\n둘째 줄" and rows[1]["공고명"] == "" and None not in rows[0]


def test_깨진_JSON은_알기_쉽게_멈춤(tmp_path):
    p = tmp_path / "list.json"
    p.write_text("[{깨진", encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        sheet_input.load_rows(p)
    assert "JSON 형식이 깨졌습니다" in str(e.value)
