"""공고 수집 시트(김홍비 수집기) → 공고 입력 뼈대.

「공고목록」 한 줄을 기준 A-0 필드로 옮기고, 「첨부파일」 탭에서 읽을 파일(RFP = Y, 문서구분 = 공고서)을 붙인다.
첨부를 읽어야 아는 값(참가자격, 실적 요건, 정량 평가표 등)은 비워 두고 fill 목록에 적는다. 그 값은 Claude가 채운다.

시트 열과 기준 A-0 필드는 이름도 갈래도 다르다(예: A-0 budget_krw ↔ 시트 배정예산 · 추정가격 · 기초금액).
어느 열을 어느 필드로 옮길지는 설정 sheet.columns 에 적는다. 수집기가 열 이름을 바꾸거나 열을 더해도 코드를 고치지 않는다.
- 필드마다 후보 열 이름을 앞에서부터 보고, 값이 있는 첫 열을 쓴다(수요기관이 비면 공고기관).
- 꼭 있어야 하는 열(sheet.required)이 시트에 없으면 있는 열 목록과 함께 멈춘다.
- 어느 필드에도 쓰지 않는 열은 버리지 않고 공고의 sheet_extra 에 그대로 담고, 실행 끝에 「새 열」로 알린다.
"""
from __future__ import annotations

import csv
import io
from datetime import date
from pathlib import Path

from .common import UNKNOWN, parse_date, read_json

# 첨부를 읽어 Claude가 채울 필드(references/input-schema.md)
FILL_BY_CLAUDE = [
    "base_date", "budget_vat_included", "consortium", "eligibility_text", "required_biz_codes", "required_cert",
    "credit_req", "region_limit", "required_docs", "track_record_req", "applicant_types", "quant_eval", "price_weight",
    "project_type", "client_type", "scope_tags", "audience", "agency_class", "business_line", "differentiation",
    "total_hours", "months", "instructors", "scope_summary", "evidence",
]


def load_rows(path: Path) -> list[dict]:
    """시트를 내려받은 CSV 또는 [{열 이름: 값}] JSON.

    CSV는 UTF-8(구글 시트 내보내기)을 먼저 읽고, 안 되면 엑셀 기본 저장(cp949)으로 읽는다.
    칸 수가 머리줄과 다른 줄은 남는 칸을 버리고 모자란 칸은 빈칸으로 둔다.
    """
    if path.suffix.lower() == ".json":
        rows = read_json(path)
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise SystemExit(f"{path}: [{{열 이름: 값}}, ...] 모양의 목록이어야 합니다")
        return rows
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp949"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise SystemExit(f"{path}: 글자 인코딩을 알 수 없습니다. 구글 시트에서 CSV로 다시 내려받아 주세요.")
    rows = list(csv.DictReader(io.StringIO(text, newline="")))   # 칸 안 줄바꿈(메모 등)도 그대로
    return [{k: ("" if v is None else v) for k, v in r.items() if k is not None} for r in rows]


def _num(value):
    text = str(value or "").replace(",", "").strip()
    try:
        return int(float(text)) if text else None
    except ValueError:
        return None


def _headers(rows: list[dict]) -> list[str]:
    seen: dict[str, None] = {}
    for r in rows:
        seen.update(dict.fromkeys(r))
    return list(seen)


def check_columns(rows: list[dict], columns: dict, required: list[str], tab: str) -> list[str]:
    """꼭 있어야 하는 필드의 열이 하나도 없으면 멈춘다. 못 찾은 선택 필드 이름을 돌려준다."""
    heads = set(_headers(rows))
    lost = [f for f, names in columns.items() if not heads.intersection(names)]
    hard = [f for f in lost if f in required]
    if rows and hard:
        need = ", ".join(f"{f}({' / '.join(columns[f])})" for f in hard)
        raise SystemExit(f"「{tab}」 탭에 꼭 있어야 하는 열이 없습니다: {need}\n"
                         f"시트에 있는 열: {', '.join(sorted(heads))}\n"
                         "열 이름이 바뀌었으면 설정 sheet.columns 의 후보에 새 이름을 더하세요.")
    return [f for f in lost if f not in required]


class Sheet:
    """설정 sheet 묶음으로 시트 한 줄에서 필드 값을 꺼낸다."""

    def __init__(self, cfg: dict):
        self.cols: dict[str, list[str]] = cfg["columns"]
        self.atch: dict[str, list[str]] = cfg["attachment_columns"]
        self.cfg = cfg
        self.used = {name for names in self.cols.values() for name in names}

    def get(self, row: dict, field: str, cols=None) -> tuple[str, str]:
        """(값, 열 이름). 후보 중 값이 있는 첫 열."""
        for name in (cols or self.cols).get(field, []):
            value = row.get(name)
            if value not in (None, ""):
                return str(value).strip(), name
        return "", ""

    def v(self, row: dict, field: str, cols=None) -> str:
        return self.get(row, field, cols)[0]

    def key(self, row: dict, cols=None) -> tuple[str, str]:
        return self.v(row, "notice_id", cols), self.v(row, "order", cols)


def _budget(sheet: Sheet, row: dict):
    for name in sheet.cols.get("budget", []):
        n = _num(row.get(name))
        if n:
            return n, name
    return UNKNOWN, ""


def _attachments(sheet: Sheet, rows: list[dict], key: tuple[str, str]) -> list[dict]:
    picked, a = [], sheet.atch
    kinds = set(sheet.cfg.get("attachment_doc_kinds", []))
    for r in rows:
        if sheet.key(r, a) != key:
            continue
        if sheet.v(r, "rfp", a).upper() == "Y" or sheet.v(r, "doc_kind", a) in kinds:
            picked.append({"파일명": sheet.v(r, "file", a), "URL": sheet.v(r, "url", a), "문서구분": sheet.v(r, "doc_kind", a)})
    return picked


def to_notice(sheet: Sheet, row: dict, attach_rows: list[dict]) -> dict:
    key = sheet.key(row)
    budget, source = _budget(sheet, row)
    vat = sheet.cfg.get("budget_vat_by_column", {}).get(source, UNKNOWN)
    notice = {
        "notice_id": key[0],
        "order": key[1],
        "title": sheet.v(row, "title"),
        "agency": sheet.v(row, "agency"),
        "notice_type": sheet.v(row, "notice_type"),
        "budget_krw": budget,
        "budget_source": source,
        "budget_vat_included": vat,          # 열 기준 기본값. 공고문에 다르게 적혀 있으면 Claude가 고친다
        "deadline_at": sheet.v(row, "deadline") or UNKNOWN,
        "register_deadline_at": sheet.v(row, "register_deadline") or UNKNOWN,
        "contract_method": " / ".join(x for x in (sheet.v(row, "contract_method"), sheet.v(row, "award_method")) if x),
        "consortium": UNKNOWN,           # 시트의 「공동수급」은 방식 이름이라 공고문으로 다시 확인
        "consortium_sheet": sheet.v(row, "consortium_sheet"),
        "category_sheet": " > ".join(x for x in (sheet.v(row, "category"), sheet.v(row, "sub_category")) if x),
        "biz_limit_sheet": sheet.v(row, "biz_limit"),
        "url": sheet.v(row, "url"),
        "collected_at": sheet.v(row, "collected_at"),
        "attachments": _attachments(sheet, attach_rows, key),
        "sheet_extra": {k: v for k, v in row.items() if k not in sheet.used and v not in (None, "")},
        "fill": list(FILL_BY_CLAUDE),
    }
    rfp_url = sheet.v(row, "rfp_url")
    if not notice["attachments"] and rfp_url:
        notice["attachments"] = [{"파일명": sheet.v(row, "rfp_name"), "URL": rfp_url, "문서구분": "RFP"}]
    return notice


def select(list_rows: list[dict], attach_rows: list[dict], done: set[tuple[str, str]], today: date, cfg: dict):
    """판정할 공고와 건너뛴 공고(이유 포함)를 나눈다. cfg 는 설정의 sheet 묶음."""
    sheet = Sheet(cfg)
    closed = set(cfg.get("closed_status", []))
    todo, skipped = [], []
    for row in list_rows:
        key = sheet.key(row)
        deadline = parse_date(sheet.v(row, "deadline"))
        if sheet.v(row, "status") in closed or (deadline and deadline < today):
            skipped.append({"공고번호": key[0], "차수": key[1], "이유": "마감"})
        elif key in done:
            skipped.append({"공고번호": key[0], "차수": key[1], "이유": "이미 판정함(같은 차수)"})
        else:
            todo.append(to_notice(sheet, row, attach_rows))
    return todo, skipped


def new_columns(list_rows: list[dict], cfg: dict) -> list[str]:
    """어느 필드에도 쓰지 않는 열(수집기가 새로 붙인 열 등). 값은 sheet_extra 에 남는다."""
    known = Sheet(cfg).used | set(cfg.get("known_columns", []))
    return [h for h in _headers(list_rows) if h not in known]


def load_done(paths: list[Path]) -> set[tuple[str, str]]:
    """지난 실행의 추천결과 JSON에서 이미 판정한 (공고번호, 차수)를 모은다."""
    done = set()
    for p in paths:
        data = read_json(p)
        for r in (data.get("공고별", []) if isinstance(data, dict) else []):
            done.add((str(r.get("공고번호")), str(r.get("차수", ""))))
    return done
