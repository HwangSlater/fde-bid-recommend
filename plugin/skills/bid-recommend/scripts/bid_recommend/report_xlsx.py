"""추천 테이블 엑셀. 드라이브에 올리면 구글 시트로 열린다.

탭: 추천 / 보류 / 제외 / 판정 상세. 디자인은 「차분한 업무형」(12/2 시안 A안 선택).
- 구글 시트로 바꿔도 남는 서식만 쓴다: 칸 색 · 글자 · 테두리 · 틀 고정 · 필터 · 목록 고르기. (표 스타일 · 데이터 막대는 시트에서 사라져 안 씀)
- 추천 · 보류 탭은 맨 위에 열 묶음 줄(공고 · 판정 · 직접 입력), 그 아래 머리줄.
- 사람이 채우는 칸은 노란색, 선택지는 목록으로 고른다.
"""
from __future__ import annotations

import re

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from . import rows

# 색 · 글꼴 토큰(디자인을 바꿀 때는 여기만)
FONT_NAME = "맑은 고딕"
INK, SUB = "1D232B", "5D6672"
HEAD_FILL, HEAD_TEXT = "27364B", "FFFFFF"     # 짙은 남색 머리줄
GROUP_FILL = "EEF1F5"                          # 열 묶음 줄
BAND_FILL = "F4F6F8"                           # 줄무늬
LINE = "D5DAE1"
HUMAN_FILL, HUMAN_HEAD, HUMAN_TEXT = "FFF6D6", "8A6D00", "8A6D00"   # 직접 입력 칸
GRADE = {"높음": ("E6F4EC", "1B7A4C"), "보통": ("FDF1DF", "A35A00"), "낮음": ("F1F3F5", SUB)}
ALERT_FILL, ALERT_TEXT = "FDECEA", "B42318"    # 대표 확인 · 탈락
CHECK_TEXT = "A35A00"
SOON_DAYS = 7                                  # 마감이 이만큼 남았으면 빨간 글씨

GROUPS = [
    ("공고", ["순위", "공고번호", "공고명", "수요기관", "프로젝트 유형", "고객 유형", "예산(원)", "예산 기준", "입찰마감", "D-day", "공고 요약"]),
    ("판정", ["Hard Gate", "확인 필요 항목", "적합도 점수", "등급", "점수 근거", "ROI", "정량 점수 예상", "가격 배점", "대표 확인 필요", "과거 이력", "공고상세URL"]),
    ("직접 입력", rows.HUMAN_COLUMNS),
]
WIDTHS = {
    "공고명": 30, "공고 요약": 36, "확인 필요 항목": 40, "점수 근거": 44, "ROI": 30, "과거 이력": 28, "대표 확인 필요": 22,
    "수요기관": 18, "정량 점수 예상": 22, "공고상세URL": 18, "근거": 60, "메모": 24, "Hard Gate": 14,
}
CHOICES = {"서하늘 선별": "선별,보류,제외", "대표 결정": "Go,No-go"}


def _fill(color: str) -> PatternFill:
    return PatternFill("solid", fgColor=color)


def _font(**kw) -> Font:
    return Font(name=FONT_NAME, size=kw.pop("size", 10), **kw)


def _safe(value):
    """공고명 등 외부 글자가 =, +, -, @로 시작하면 수식으로 읽히지 않게 글자로 둔다."""
    # 「-28.4% (하)」처럼 음수로 시작하는 값은 수식이 아니라 그대로 둔다(12/2 E2E: ROI 칸 앞에 ' 가 보이던 것)
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@") and value != "-" and not re.match(r"-\d", value):
        return "'" + value
    return value


def _soon(value) -> bool:
    text = str(value)
    return text.startswith("D-") and text[2:].isdigit() and int(text[2:]) <= SOON_DAYS


def _group_row(ws, columns: list[str]):
    col = 1
    for name, members in GROUPS:
        n = len([c for c in members if c in columns])
        if not n:
            continue
        ws.merge_cells(start_row=1, start_column=col, end_row=1, end_column=col + n - 1)
        cell = ws.cell(1, col, name)
        human = name == "직접 입력"
        cell.font = _font(bold=True, color=HUMAN_TEXT if human else SUB)
        cell.fill = _fill(HUMAN_FILL if human else GROUP_FILL)
        cell.alignment = Alignment(horizontal="left", vertical="center", indent=1)
        col += n


def _style_cell(cell, name: str, value, banded: bool):
    cell.alignment = Alignment(wrap_text=True, vertical="top")
    cell.font = _font(color=INK)
    cell.border = Border(bottom=Side(style="thin", color=LINE))
    if banded:
        cell.fill = _fill(BAND_FILL)
    if name == "예산(원)":
        cell.number_format = "#,##0"
    elif name == "적합도 점수":
        cell.font = _font(size=12, bold=True, color=INK)
    elif name == "등급" and value in GRADE:
        bg, fg = GRADE[value]
        cell.fill, cell.font = _fill(bg), _font(bold=True, color=fg)
    elif name == "대표 확인 필요" and str(value).startswith("필요"):
        cell.fill, cell.font = _fill(ALERT_FILL), _font(bold=True, color=ALERT_TEXT)
    elif name == "D-day" and _soon(value):
        cell.font = _font(bold=True, color=ALERT_TEXT)
    elif (name == "FAIL 항목" and value) or (name == "판정" and value == "FAIL"):
        cell.fill, cell.font = _fill(ALERT_FILL), _font(bold=True, color=ALERT_TEXT)
    elif name == "판정" and value == "CHECK":
        cell.font = _font(bold=True, color=CHECK_TEXT)
    if name in rows.HUMAN_COLUMNS:
        cell.fill = _fill(HUMAN_FILL)


def _sheet(wb, title: str, columns: list[str], data: list[dict], human: bool = False):
    ws = wb.create_sheet(title)
    ws.sheet_view.showGridLines = False
    top = 1
    if human:                      # 추천 · 보류: 열 묶음 줄을 위에
        _group_row(ws, columns)
        top = 2
    for i, name in enumerate(columns, start=1):
        cell = ws.cell(top, i, name)
        is_human = name in rows.HUMAN_COLUMNS
        cell.font = _font(bold=True, color=HEAD_TEXT)
        cell.fill = _fill(HUMAN_HEAD if is_human else HEAD_FILL)
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = WIDTHS.get(name, 12)
    ws.row_dimensions[top].height = 30
    for r_i, item in enumerate(data):
        for i, name in enumerate(columns, start=1):
            value = _safe(item.get(name, ""))
            _style_cell(ws.cell(top + 1 + r_i, i, value), name, item.get(name, ""), banded=bool(r_i % 2))
    last = max(top + len(data), top + 1)
    if human:
        for name, options in CHOICES.items():
            col = get_column_letter(columns.index(name) + 1)
            dv = DataValidation(type="list", formula1=f'"{options}"', allow_blank=True)
            ws.add_data_validation(dv)
            dv.add(f"{col}{top + 1}:{col}{last + 50}")
    ws.freeze_panes = ws.cell(top + 1, 4)       # 머리줄과 순위 · 공고번호 · 공고명은 늘 보이게
    ws.auto_filter.ref = f"A{top}:{get_column_letter(len(columns))}{last}"
    return ws


def write(path: Path, recommended, held, excluded) -> Path:
    wb = Workbook()
    wb.remove(wb.active)
    _sheet(wb, "추천", rows.COLUMNS, [rows.recommend_row(i + 1, e) for i, e in enumerate(recommended)], human=True)
    _sheet(wb, "보류", rows.COLUMNS, [rows.recommend_row("-", e) for e in held], human=True)
    _sheet(wb, "제외", rows.EXCLUDED_COLUMNS, [rows.excluded_row(e) for e in excluded])
    details = [r for e in (*recommended, *held, *excluded) for r in rows.detail_rows(e)]
    _sheet(wb, "판정 상세", rows.DETAIL_COLUMNS, details)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


def write_sheet_csv(path: Path, recommended, held, excluded) -> Path:
    """드라이브에 올릴 짧은 표(rows.SHEET_COLUMNS). Drive 커넥터 create_file에 textContent로 한 번에 올리면 구글 시트가 된다."""
    import csv
    out = [rows.sheet_row("추천", i + 1, e) for i, e in enumerate(recommended)]
    out += [rows.sheet_row("보류", "-", e) for e in held] + [rows.sheet_row("제외", "-", e) for e in excluded]
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows.SHEET_COLUMNS)
        w.writeheader()
        for r in out:
            w.writerow({k: _safe(v) for k, v in r.items()})
    return path
