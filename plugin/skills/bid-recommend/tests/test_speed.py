"""12/3 Desktop E2E: 공고 40건 S1이 1시간 — 결과 표를 시트에 칸마다 쓰는 데 42분. 두 단계 읽기와 짧은 시트 CSV."""

from bid_recommend import pipeline
from bid_recommend.common import Score, load_settings

S = load_settings()


class Ev:
    def __init__(self, nid, total, s2, s6, pending=True, fails=()):
        self.notice = {"notice_id": nid, "rfp_pending": pending}
        self.total, self.days_left, self.fails = total, 10, list(fails)
        self.scores = [Score("S-2", "", s2, ""), Score("S-6", "", s6, "")]


def test_제안요청서를_읽어도_추천에_못_드는_공고만_뺀다():
    w = S["weights"]
    # 확정 점수(S-2 · S-6 뺀 점수)가 높은 공고들과, 최고로 받아도 못 따라가는 공고
    strong = [Ev(f"A{i}", 80 + w["S-6"] * 0.5, 0, 0.5) for i in range(S["recommend_count"])]
    hopeless = Ev("B", 20 + w["S-6"] * 0.5, 0, 0.5)
    maybe = Ev("C", 60 + w["S-6"] * 0.5, 0, 0.5)
    failed = Ev("D", 99, 0, 0.5, fails=["H-10"])
    picked = {e.notice["notice_id"] for e in pipeline.rfp_shortlist(strong + [hopeless, maybe, failed], S)}
    assert "B" not in picked and "D" not in picked and "C" in picked and {"A0"} <= picked


def test_시트_CSV는_짧고_사람_칸이_있다(tmp_path):
    from bid_recommend import rows
    assert len(rows.SHEET_COLUMNS) < 20 and "서하늘 선별" in rows.SHEET_COLUMNS
    assert rows._short("가" * 500).endswith("…") and len(rows._short("가" * 500)) == rows.SHEET_TEXT_MAX
