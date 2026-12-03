"""Skill A 실행 진입점.

python run_recommend.py --input <폴더> --out <폴더> [--settings 설정.json] [--today 2026-10-12]

입력 폴더(JSON, UTF-8)
- notices.json  공고 목록(공고 수집 시트 + Claude가 공고문·RFP에서 뽑은 값). 모양은 references/input-schema.md
- company.json  회사 현황 {key: {value, status}}
- docs.json     자료 목록(자료정리문서 시트 1)
- perfs.json    실적 Master(자료정리문서 시트 4)
- history.json  성과 문서(선택). 없으면 과거 이력 「없음」
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bid_recommend import pipeline, report_html, report_xlsx, rows  # noqa: E402
from bid_recommend.common import load_settings, parse_date, read_json  # noqa: E402

def load_json(path: Path, default=None):
    if not path.exists():
        if default is not None:
            return default
        raise SystemExit(f"입력 파일이 없습니다: {path}")
    return read_json(path)


# 판정에 꼭 있어야 하는 공고 필드. 값을 모르면 「미확인」이라도 적혀 있어야 한다(빈칸과 구분).
# 판정기가 읽는 칸은 모두 넣는다. 칸이 없으면 판정기가 「요구 없음」으로 읽어 PASS가 되기 때문.
REQUIRED = ["notice_id", "title", "deadline_at", "budget_krw", "project_type", "client_type", "agency_class",
            "eligibility_text", "consortium", "required_biz_codes", "required_cert", "credit_req", "region_limit",
            "required_docs", "track_record_req", "applicant_types", "quant_eval", "differentiation"]


def check_notices(notices: list[dict]) -> None:
    """빠진 필드나 아직 채우지 않은 필드가 있으면 어느 공고의 무엇인지 알리고 멈춘다."""
    if not isinstance(notices, list) or not all(isinstance(n, dict) for n in notices):
        raise SystemExit("notices.json 확인 필요: 공고 목록([{...}, ...]) 모양이어야 합니다")
    problems = []
    for n in notices:
        nid = n.get("notice_id", "(공고번호 없음)")
        missing = [k for k in REQUIRED if k not in n]
        left = n.get("fill") or []
        if missing:
            problems.append(f"{nid}: 필드 없음 {', '.join(missing)}")
        if left:
            problems.append(f"{nid}: 아직 채우지 않은 필드 {', '.join(left)} (채운 뒤 fill 목록을 지울 것)")
    if problems:
        raise SystemExit("notices.json 확인 필요\n" + "\n".join(problems))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="공고 추천 테이블 만들기")
    ap.add_argument("--input", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--settings", type=Path, help="설정 시트를 내보낸 JSON. 없으면 기본값")
    ap.add_argument("--today", help="기준일(YYYY-MM-DD). 공고에 base_date가 있으면 그것이 우선")
    args = ap.parse_args(argv)

    settings = load_settings(args.settings)
    today = parse_date(args.today) or date.today()

    src = args.input
    notices = load_json(src / "notices.json")
    check_notices(notices)
    # 회사 자료가 없어도 멈추지 않는다. 비어 있으면 관련 항목이 「확인 필요」로 나온다(모름은 탈락이 아님)
    company = load_json(src / "company.json", default={})
    docs = load_json(src / "docs.json", default=[])
    perfs = load_json(src / "perfs.json", default=[])
    absent = [n for n in ("company.json", "docs.json", "perfs.json") if not (src / n).exists()]
    if absent:
        print("회사 자료 파일 없음(관련 항목은 확인 필요로 나옴): " + ", ".join(absent))
    history = load_json(src / "history.json", default=[])

    evals = [pipeline.evaluate(n, company, docs, perfs, settings, history, today) for n in notices]
    recommended, held, excluded = pipeline.rank(evals, settings)

    stamp = today.isoformat()
    xlsx = report_xlsx.write(args.out / f"추천테이블_{stamp}.xlsx", recommended, held, excluded)
    sheet_csv = report_xlsx.write_sheet_csv(args.out / f"추천테이블_시트_{stamp}.csv", recommended, held, excluded)
    html = report_html.write(args.out / f"추천테이블_{stamp}.html", recommended, held, excluded,
                             f"기준일 {stamp} · 공고 {len(notices)}건")
    summary = {
        "기준일": stamp,
        "공고 수": len(notices),
        "추천": [e.notice["notice_id"] for e in recommended],
        "보류": [e.notice["notice_id"] for e in held],
        "제외": [e.notice["notice_id"] for e in excluded],
        # Chat 연결(S2)이 공고 개요 카드를 만들 때 읽는 값
        "공고별": [
            {"공고번호": e.notice["notice_id"], "차수": e.notice.get("order", ""), "구분": kind, "적합도 점수": e.total, "등급": e.grade,
             "대표 확인 필요": e.needs_ceo, "이유": e.review_reasons, "Hard Gate": e.gate_summary(),
             "정량 점수 예상": e.quant.summary(), "가격 배점": e.notice.get("price_weight", "미확인"),
             "공고명": e.notice.get("title", ""), "수요기관": e.notice.get("agency", ""),
             "입찰마감": e.notice.get("deadline_at", "미확인"),
             "예산 구간": rows.budget_band(e.notice.get("budget_krw"), settings["budget_band_edges_krw"]),
             "과거 이력": e.history, "공고상세URL": e.notice.get("url", "")}
            for kind, group in (("추천", recommended), ("보류", held), ("제외", excluded)) for e in group
        ],
        "파일": [str(xlsx), str(html), str(sheet_csv)],
    }
    short = pipeline.rfp_shortlist(evals, settings)
    if short:   # 2단계 읽기: 이 공고들만 제안요청서를 읽어 채우고 rfp_pending을 지운 뒤 다시 돌린다
        summary["제안요청서를 읽을 공고"] = [e.notice["notice_id"] for e in short]
        picked = {id(e) for e in short}
        summary["제안요청서 안 읽고 마친 공고"] = [e.notice["notice_id"] for e in evals
                                       if e.notice.get("rfp_pending") and id(e) not in picked and not e.fails]
    (args.out / f"추천결과_{stamp}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
