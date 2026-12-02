"""공고 수집 시트를 공고 입력 뼈대로 바꾼다(실행 흐름 1단계).

python prepare_notices.py --list 공고목록.csv --attachments 첨부파일.csv --out notices_base.json
                          [--done 지난_추천결과.json ...] [--today 2026-10-01] [--settings 설정.json]

어느 열을 어느 필드로 옮길지는 설정 sheet 묶음(config/settings.default.json)에 있다.

결과 파일의 notices[].fill 에 적힌 필드는 Claude가 첨부를 읽고 채운 뒤 notices.json 으로 저장한다.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from bid_recommend import sheet_input  # noqa: E402
from bid_recommend.common import load_settings, parse_date  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="공고 수집 시트 → 공고 입력 뼈대")
    ap.add_argument("--list", required=True, type=Path, help="「공고목록」 탭(CSV 또는 JSON)")
    ap.add_argument("--attachments", type=Path, help="「첨부파일」 탭(CSV 또는 JSON)")
    ap.add_argument("--done", type=Path, nargs="*", default=[], help="지난 실행의 추천결과 JSON")
    ap.add_argument("--today", help="기준일(YYYY-MM-DD)")
    ap.add_argument("--settings", type=Path, help="설정 시트를 내보낸 JSON(열 이름이 바뀌었을 때 sheet.columns). 없으면 기본값")
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args(argv)

    for p in [args.list, args.attachments, *args.done]:
        if p and not p.exists():
            raise SystemExit(f"파일이 없습니다: {p}")
    today = parse_date(args.today) or date.today()
    cfg = load_settings(args.settings)["sheet"]
    rows = sheet_input.load_rows(args.list)
    attach = sheet_input.load_rows(args.attachments) if args.attachments else []
    lost = sheet_input.check_columns(rows, cfg["columns"], cfg["required"], "공고목록")
    sheet_input.check_columns(attach, cfg["attachment_columns"], cfg["attachment_required"], "첨부파일")
    todo, skipped = sheet_input.select(rows, attach, sheet_input.load_done(args.done), today, cfg)
    fresh = sheet_input.new_columns(rows, cfg)
    args.out.write_text(json.dumps({"기준일": today.isoformat(), "notices": todo, "건너뜀": skipped,
                                   "못 찾은 열": lost, "새 열": fresh},
                                   ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"판정할 공고 {len(todo)}건, 건너뜀 {len(skipped)}건 → {args.out}")
    no_attach = [n["notice_id"] for n in todo if not n["attachments"]]
    if no_attach:
        print("첨부 링크가 없는 공고(사용자에게 파일 첨부 요청): " + ", ".join(no_attach))
    if lost:
        print("시트에서 못 찾은 열(그 필드는 비워 둠): " + ", ".join(f"{f}({' / '.join(cfg['columns'][f])})" for f in lost))
    if fresh:
        print("판정에 쓰지 않는 새 열(공고의 sheet_extra 에 보관): " + ", ".join(fresh))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
