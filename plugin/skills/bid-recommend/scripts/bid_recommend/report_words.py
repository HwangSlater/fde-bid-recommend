"""고르기 화면에 보이는 말. 판정 결과는 그대로 두고, 사람이 읽을 말로만 바꾼다.

- 기준 번호(H-01, S-1)와 실적 줄 번호(C09, G03)는 화면에 내보내지 않는다(마우스를 올리면 기준 번호만 보임).
- 대표 확인 이유는 「대표님께 여쭐 것」으로, 탈락 이유에는 「채울 수 있는지」(확인할 것)를 붙인다.
"""
from __future__ import annotations

import re
from html import escape

H_NAME = {"H-01": "입찰 금지 처분", "H-02": "공동 참가", "H-03": "업종", "H-04": "직접생산", "H-05": "SW사업자", "H-06": "인증",
          "H-07": "특수 자격", "H-08": "비슷한 실적", "H-09": "신용등급", "H-10": "지역", "H-11": "마감까지 남은 날", "H-12": "낼 서류",
          "H-13": "신청 기관"}
S_NAME = {"S-1": "실적", "S-2": "강점", "S-3": "규모", "S-4": "실적 재활용", "S-5": "발주처 이름값", "S-6": "수익성(ROI)"}

ASK = [  # 판정 이유 → 대표님께 여쭐 것(뜻은 그대로, 말만 풀어 씀)
    ("해 본 적 없는 영역", "처음 해 보는 종류의 사업입니다. 그래도 들어갈지"),
    ("비슷한 실적까지 넣어야", "같은 종류 실적만으로는 요건이 안 되고, 비슷한 실적까지 넣어야 합니다. 그렇게 내도 될지"),
    ("대형사와 경쟁", "규모가 커서 대형사와 경쟁합니다. 그래도 들어갈지"),
]
FILL = {  # 탈락 항목별로 회사가 채울 수 있는지 볼 것(보장이 아니라 확인할 것)
    "H-01": "제재 기간이 끝나는 날짜를 확인",
    "H-03": "해당 업종 등록을 마감 전에 마칠 수 있는지 확인",
    "H-04": "직접생산 확인을 마감 전에 받을 수 있는지 확인",
    "H-05": "소프트웨어사업자 신고를 마감 전에 마칠 수 있는지 확인",
    "H-06": "인증을 갱신(재인증)하면 참가할 수 있습니다. 마감 전에 받을 수 있는지 확인",
    "H-07": "그 자격을 가진 업체와 공동으로 참가할 수 있는지, 또는 자격을 받을 수 있는지 확인(중소기업 제한이면 중소기업 확인서 발급)",
    "H-08": "공동으로 참가해 실적을 합칠 수 있는지, 인정받을 다른 실적이 있는지 확인",
    "H-09": "신용평가를 다시 받아 등급을 올릴 수 있는지 확인",
    "H-10": "해당 지역에 사업장을 둘 수 있는지 확인",
    "H-11": "마감이 지났습니다. 같은 기관의 다음 공고를 기다리기",
    "H-12": "빠진 서류를 마감 전에 발급받을 수 있는지 확인",
    "H-13": "신청 대상 기관이 주관하고 우리가 참여 기업으로 함께할 수 있는지 공고문에서 확인",
}
MEMO = re.compile(r"\s*/\s*[A-Z]\d{2}: [^/;\n<]*")   # 「 / G03: C09와 같은 실적 후보라 1건으로 셈」


def clean(text) -> str:
    t = MEMO.sub("", str(text or ""))
    t = re.sub(r"(?m)^(H-\d{2}|S-\d) ", "", t)
    return re.sub(r"\((S-\d|H-\d{2})[^)]*\)", "", t)


def lines(text) -> str:
    return escape(str(text or "")).replace("\n", "<br>")


def ask(reason: str) -> str:
    m = re.match(r"정량 감점 예상 ([\d.]+)점 · 가격 배점 ([^,]+)점", reason)
    if m:
        return f"정량 평가에서 약 {m.group(1)}점이 깎일 것 같습니다(가격 배점 {m.group(2)}점). 가격을 낮춰서라도 들어갈지"
    return next((q for key, q in ASK if key in reason), reason)


def ceo_lines(text) -> list[str]:
    return [x for x in str(text or "").split("\n") if x.strip()]


def ceo_short(text) -> str:
    """표 칸: 「필요」 + 첫 이유 한 줄."""
    ls = ceo_lines(text)
    if not ls or not ls[0].startswith("필요"):
        return "<span class='none'>필요 없음</span>"
    first = ask(ls[1]).split(".")[0] if len(ls) > 1 else "설정상 모두 확인"
    more = f" 외 {len(ls) - 2}건" if len(ls) > 2 else ""
    return f"<span class='bad b'>필요</span><div class='why2'>{escape(first)}{more}</div>"


def ceo_detail(text) -> str:
    ls = ceo_lines(text)
    if ls and ls[0].startswith("필요") and len(ls) > 1:
        items = "".join(f"<li><b>{escape(ask(x))}</b><div class='why'>판정 근거: {escape(clean(x))}</div></li>" for x in ls[1:])
        return f"<p><span class='bad b'>필요</span> 대표님께 여쭐 것 {len(ls) - 1}가지</p><ol class='asks'>{items}</ol>"
    if ls and ls[0].startswith("필요"):
        return "<p><span class='bad b'>필요</span> 모든 공고를 대표님께 묻도록 설정돼 있습니다</p>"
    return ("<p><b>필요 없음</b> — 해 온 종류의 사업이고, 실적 · 정량 감점 · 규모에 걸리는 것이 없습니다. 서하늘이 진행을 정합니다.</p>"
            "<p class='why'>인터뷰 2: 승산이 분명한 사업은 대표에게 묻지 않고 진행</p>")


def checks(verdicts) -> str:
    out = []
    for v in verdicts:
        name = H_NAME.get(v.item_id, "입력" if v.item_id == "입력" else v.item_id)
        parts = [p.strip() for p in clean(v.reason).split(";") if p.strip()]
        head = f"<b title='기준 A {escape(v.item_id)}'>{escape(name)}</b>"
        if len(parts) > 1:
            out.append(f"<li>{head}<ul class='sub'>{''.join(f'<li>{escape(p)}</li>' for p in parts)}</ul></li>")
        else:
            out.append(f"<li>{head} {escape(parts[0] if parts else '')}</li>")
    return f"<ul class='list'>{''.join(out)}</ul>" if out else "<p class='none'>없음</p>"


def scores(score_list) -> str:
    rows = "".join(f"<tr><td title='기준 A {s.item_id}'>{S_NAME.get(s.item_id, s.item_id)}</td><td class='lv-{s.level}'>{s.level}</td>"
                   f"<td>{escape(clean(s.reason))}</td></tr>" for s in score_list)
    return f"<table class='mini'><tbody>{rows}</tbody></table>"


def quant(text, price) -> str:
    ls = [x for x in str(text or "").split("\n") if x.strip()]
    if not ls:
        return "<p class='none'>—</p>"
    items = "".join(f"<li>{escape(x)}</li>" for x in ls[1:])
    return f"<p><b>{escape(ls[0])}</b> · 가격 배점 {escape(str(price))}</p>" + (f"<ul class='list'>{items}</ul>" if items else "")


def roi(text) -> str:
    ls = [x for x in str(text or "").split("\n") if x.strip()]
    if not ls:
        return "<p class='none'>—</p>"
    body = " ".join(ls[1:])
    m = re.match(r"산출 불가:\s*(.*)", body)
    if m:
        need = " · ".join(x.strip() for x in m.group(1).split(","))
        return f"<p><b>{escape(ls[0])}</b> — 계산에 필요한 값이 아직 없음</p><p class='why'>{escape(need)}</p>"
    return f"<p><b>{escape(ls[0])}</b> {escape(body)}</p>"


def fails(verdicts) -> str:
    items = "".join(f"<li><b>{escape(H_NAME.get(v.item_id, v.item_id))}</b> {escape(clean(v.reason))}"
                    f"<div class='fill'>채울 수 있는지: {escape(FILL.get(v.item_id, '담당자 확인'))}</div></li>" for v in verdicts)
    return f"<section class='wide'><p class='lbl bad'>탈락 이유</p><ul class='list'>{items}</ul></section>"
