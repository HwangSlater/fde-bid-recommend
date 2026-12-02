"""출력(엑셀·html·결과 JSON)이 만들어지고 새 칸이 들어가는지 본다. 가상 데이터만 쓴다."""
import json

from openpyxl import load_workbook

import run_recommend


def test_보고서_생성과_새_칸(tmp_path, notice, company, docs, perfs):
    src = tmp_path / "in"
    src.mkdir()
    flagged = dict(notice, notice_id="N-대표확인", project_type="이러닝 플랫폼 구축")  # 같은 유형 실적 없음
    plain = dict(notice, notice_id="N-수식", title="=HYPERLINK(\"x\")")
    for name, obj in {"notices": [flagged, plain], "company": company, "docs": docs, "perfs": perfs}.items():
        (src / f"{name}.json").write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "out"
    assert run_recommend.main(["--input", str(src), "--out", str(out), "--today", "2026-10-01"]) == 0

    wb = load_workbook(out / "추천테이블_2026-10-01.xlsx")
    assert wb.sheetnames == ["추천", "보류", "제외", "판정 상세"]
    assert wb["추천"]["A1"].value == "공고"            # 맨 위는 열 묶음 줄(공고 · 판정 · 직접 입력)
    head = [c.value for c in wb["추천"][2]]
    assert "정량 점수 예상" in head and "대표 확인 필요" in head
    titles = [r[2] for sheet in ("추천", "보류") for r in wb[sheet].iter_rows(min_row=3, values_only=True)]
    assert "'=HYPERLINK(\"x\")" in titles  # 수식으로 실행되지 않게 글자로 저장
    assert any(r[1] == "H-13" for r in wb["판정 상세"].iter_rows(min_row=2, values_only=True))

    html = (out / "추천테이블_2026-10-01.html").read_text(encoding="utf-8")
    assert "대표님께 여쭐 것" in html and "&quot;ceo&quot;: true" in html
    assert "H-0" not in html.replace("title='기준 A H-", "")   # 기준 번호는 화면 글자에 안 나옴(마우스 올림 제목만)
    assert "<script>" in html and "/pick" not in html          # 서버 없이 복사만

    summary = json.loads((out / "추천결과_2026-10-01.json").read_text(encoding="utf-8"))
    row = next(r for r in summary["공고별"] if r["공고번호"] == "N-대표확인")
    assert row["대표 확인 필요"] is True and row["이유"]


def test_빠진_필드와_덜_채운_필드는_멈춤(tmp_path, notice, company, docs, perfs):
    import pytest
    src = tmp_path / "in"
    src.mkdir()
    broken = dict(notice)
    del broken["required_docs"]
    broken["fill"] = ["quant_eval"]
    for name, obj in {"notices": [broken], "company": company, "docs": docs, "perfs": perfs}.items():
        (src / f"{name}.json").write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        run_recommend.main(["--input", str(src), "--out", str(tmp_path / "out")])
    assert "required_docs" in str(e.value) and "quant_eval" in str(e.value)


def test_첨부_링크는_http만():
    from bid_recommend import report_html
    n = {"attachments": [{"파일명": "제안요청서.hwpx", "URL": "https://example.org/a"}, {"파일명": "x.hwp", "URL": "javascript:alert(1)"}, "글자"],
         "attachments_folder_url": "https://example.org/folder"}
    html = report_html._attach(n)
    assert "제안요청서" in html and "HWPX" in html and "드라이브 폴더 열기" in html
    assert "javascript" not in html
    assert "첨부 없음" in report_html._attach({"attachments": "미확인", "attachments_folder_url": "file:///C:/x"})


def test_budget_band_names():
    from bid_recommend.rows import budget_band
    edges = [50_000_000, 100_000_000, 300_000_000, 700_000_000]
    assert budget_band(47_200_000, edges) == "5천만 미만"
    assert budget_band(50_000_000, edges) == "5천만~1억"
    assert budget_band(250_000_000, edges) == "1억~3억"
    assert budget_band(300_000_000, edges) == "3억~7억"
    assert budget_band(800_000_000, edges) == "7억 이상"
    assert budget_band("미확인", edges) == budget_band(None, edges) == "미확인"


def test_bad_budget_band_setting_stops(tmp_path):
    import json

    import pytest

    from bid_recommend.common import load_settings
    bad = tmp_path / "s.json"
    bad.write_text(json.dumps({"budget_band_edges_krw": [300_000_000, 100_000_000]}), encoding="utf-8")
    with pytest.raises(SystemExit):
        load_settings(bad)
