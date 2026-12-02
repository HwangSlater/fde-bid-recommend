"""고르기 화면 html(파일 하나, 서버 없음). 디자인은 2-4안(12/2 선택).

- 고르기의 기본 길은 추천 테이블 시트의 「서하늘 선별」 칸이다(Claude 채팅에서 「골랐어」 → Claude가 시트를 읽음).
  이 화면은 근거를 펼쳐 보는 용도이고, 체크해서 [선택한 공고 문장 복사]를 누르면 채팅에 붙일 짧은 문장을 만든다(예비 길).
- 첨부: 나라장터 원본 링크, 그리고 Claude가 드라이브에 올린 공고별 첨부 폴더(attachments_folder_url)가 있으면 그 링크.
- 판정 · 점수는 그대로, 보이는 말만 report_words 가 사람 말로 바꾼다.
"""
from __future__ import annotations

import json
from html import escape
from pathlib import Path

from . import report_words as w
from . import rows

STYLE_FILE = Path(__file__).with_name("report.css")
ICON = {
    "out": "<svg viewBox='0 0 16 16' aria-hidden='true'><path d='M9 3h4v4M13 3L7 9M11 9v4H3V5h4'/></svg>",
    "chev": "<svg viewBox='0 0 16 16' aria-hidden='true'><path d='M6 3l5 5-5 5'/></svg>",
    "file": "<svg viewBox='0 0 16 16' aria-hidden='true'><path d='M4 2h5l3 3v9H4zM9 2v3h3'/></svg>",
    "folder": "<svg viewBox='0 0 16 16' aria-hidden='true'><path d='M2 4h4l1.5 1.5H14V13H2z'/></svg>",
}
SOON_DAYS = 7


def _http(url) -> bool:
    return str(url or "").startswith(("https://", "http://"))


def _gate(text: str) -> str:
    parts = text.replace("PASS ", "통과 ").replace("CHECK ", "확인 ").replace("FAIL ", "탈락 ").split(" / ")
    cls = ["", " class='c'", " class='f'"]
    return "<span class='gate'>" + " · ".join(
        f"<b{cls[i] if not p.endswith(' 0') else ''}>{escape(p)}</b>" for i, p in enumerate(parts)) + "</span>"


def _attach(n: dict) -> str:
    files = [a for a in n.get("attachments") or [] if isinstance(a, dict)]
    links = "".join(
        f"<a href='{escape(a['URL'])}' target='_blank' rel='noopener'>{ICON['file']}<span>{escape(Path(str(a.get('파일명') or '첨부')).stem)}</span>"
        f"<span class='ext'>{escape(Path(str(a.get('파일명') or '')).suffix[1:].upper())}</span></a>" for a in files if _http(a.get("URL")))
    folder = n.get("attachments_folder_url")
    if _http(folder):
        links += f"<a class='folder' href='{escape(folder)}' target='_blank' rel='noopener'>{ICON['folder']}드라이브 폴더 열기</a>"
    return f"<div class='att'>{links}</div>" if links else "<div class='att'><span class='none'>첨부 없음<br>파일을 받아 올려 주세요</span></div>"


def _detail(e, row: dict, lead: str = "") -> str:
    return ("<div class='dt'>" + lead
            + f"<section><p class='lbl'>확인할 것</p>{w.checks(e.checks)}</section>"
            + f"<section><p class='lbl'>대표 확인</p>{w.ceo_detail(row['대표 확인 필요'])}<p class='lbl'>정량 점수 예상</p>{w.quant(row['정량 점수 예상'], row['가격 배점'])}</section>"
            + f"<section><p class='lbl'>점수 근거</p>{w.scores(e.scores)}</section>"
            + f"<section><p class='lbl'>과거 이력</p><p>{escape(w.clean(row['과거 이력']))}</p><p class='lbl'>수익성(ROI)</p>{w.roi(row['ROI'])}</section></div>")


def _table(evals, excluded: bool = False) -> str:
    head = ("<div class='rowg th'><span></span><span></span><span>공고명</span><span>점수</span><span>대표 확인</span>"
            "<span>참가 자격 검사</span><span class='r'>예산(원)</span><span>마감</span><span>첨부</span></div>")
    body = ""
    for i, e in enumerate(evals):
        r = rows.recommend_row("-" if excluded else i + 1, e)
        n = e.notice
        data = escape(json.dumps({"id": str(r["공고번호"]), "title": r["공고명"], "ceo": r["대표 확인 필요"].startswith("필요")}, ensure_ascii=False))
        title = escape(str(r["공고명"]))
        link = f"<a href='{escape(n['url'])}' target='_blank' rel='noopener' title='나라장터 공고 열기'>{title}{ICON['out']}</a>" if _http(n.get("url")) else title
        dd = str(r["D-day"])
        soon = dd.startswith("D-") and dd[2:].isdigit() and int(dd[2:]) <= SOON_DAYS
        score = (f"<span class='bad b'>탈락</span><div class='why2'>{escape(', '.join(w.H_NAME.get(v.item_id, '') for v in e.fails))}</div>" if excluded
                 else f"<span class='score num'>{r['적합도 점수']}</span><span class='gr {escape(str(r['등급']))}'>{escape(str(r['등급']))}</span>")
        budget = r["예산(원)"]
        body += (f"<div class='item'><div class='rowg'>"
                 f"<span><button type='button' class='exp' aria-expanded='false' aria-label='{title} 근거 펼치기'>{ICON['chev']}</button></span>"
                 f"<span><label class='pick'><input type='checkbox' data-notice='{data}' aria-label='{title} 고르기'></label></span>"
                 f"<span><div class='ttl'>{link}</div><div class='no num'>{escape(str(r['공고번호']))} · {escape(str(r['수요기관']))}</div></span>"
                 f"<span>{score}</span><span>{w.ceo_short(r['대표 확인 필요'])}</span><span>{_gate(r['Hard Gate'])}</span>"
                 f"<span class='r num'>{f'{budget:,}' if isinstance(budget, (int, float)) else escape(str(budget))}</span>"
                 f"<span><span class='dd num{' soon' if soon else ''}'>{escape(dd)}</span><div class='sub2 num'>{escape(str(r['입찰마감']))}</div></span>"
                 f"<span>{_attach(n)}</span></div>{_detail(e, r, w.fails(e.fails) if excluded else '')}</div>")
    return f"<div class='tbl'>{head}{body}</div>"


SCRIPT = """
const boxes=[...document.querySelectorAll('input[data-notice]')];const bar=document.getElementById('batch'),cnt=document.getElementById('count'),btn=document.getElementById('send');
const toast=document.getElementById('toast');let tt;function hide(){toast.classList.remove('on');}
function say(html,ms){toast.innerHTML=html+"<button type='button' class='x' aria-label='알림 닫기'>×</button>";toast.querySelector('.x').onclick=hide;toast.classList.add('on');clearTimeout(tt);if(ms)tt=setTimeout(hide,ms);}
function sync(){const n=boxes.filter(b=>b.checked).length;cnt.textContent=n;bar.classList.toggle('on',n>0);boxes.forEach(b=>b.closest('.item').classList.toggle('sel',b.checked));}
boxes.forEach(b=>b.addEventListener('change',sync));document.getElementById('clear').addEventListener('click',()=>{boxes.forEach(b=>b.checked=false);sync();});
function copyText(t){const a=document.createElement('textarea');a.value=t;a.style.cssText='position:fixed;opacity:0';document.body.appendChild(a);a.select();let ok=false;try{ok=document.execCommand('copy');}catch(_){}a.remove();return ok;}
btn.addEventListener('click',async()=>{const list=boxes.filter(b=>b.checked).map(b=>JSON.parse(b.dataset.notice));
 const text='공고 추천에서 고른 공고: '+list.map(x=>x.id+(x.ceo?'(대표 확인)':'')).join(', ');
 let ok=false;try{await navigator.clipboard.writeText(text);ok=true;}catch(_){ok=copyText(text);}
 const esc=t=>t.replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
 say(ok?'<b>'+list.length+'건을 복사했습니다</b><span>Claude 채팅에 붙여 넣으세요</span>':'<b>복사하지 못했습니다</b><span>아래 글을 복사해 Claude 채팅에 붙여 넣으세요</span><textarea readonly>'+esc(text)+'</textarea>',ok?2000:0);});
document.querySelectorAll('.exp').forEach(b=>b.addEventListener('click',()=>{const it=b.closest('.item');it.classList.toggle('open');b.setAttribute('aria-expanded',it.classList.contains('open'));}));
"""


def write(path: Path, recommended, held, excluded, run_label: str) -> Path:
    css = STYLE_FILE.read_text(encoding="utf-8")
    html = f"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>공고 추천 테이블 {escape(run_label)}</title><style>{css}</style></head><body>
<header class="top"><h1>공고 추천 테이블</h1><p class="lead">{escape(run_label)} · 적합도 점수는 정해진 기준으로 계산한 값이고, 붙을 확률이 아닙니다.</p>
<p class="how"><b>고르는 법</b> 드라이브의 추천 테이블 시트에서 「서하늘 선별」 칸에 「선별」을 고르고 Claude 채팅에 「골랐어」라고 하면 됩니다. 이 화면에서 체크해 문장을 복사해 붙여 넣어도 됩니다.</p></header>
<main><h2>추천 {len(recommended)}건<small>왼쪽 화살표를 누르면 근거가 펼쳐집니다</small></h2>{_table(recommended)}
<h2>보류 {len(held)}건</h2>{_table(held)}
<h2>제외 {len(excluded)}건<small>탈락 이유와 채울 수 있는지를 함께 남깁니다</small></h2>{_table(excluded, excluded=True)}</main>
<div class="batch" id="batch" role="region" aria-label="고른 공고"><span><span class="cnt" id="count">0</span>건 선택됨</span><span class="sp"></span>
<button type="button" class="clear" id="clear">선택 해제</button><button id="send" type="button">선택한 공고 문장 복사</button></div>
<div class="toast" id="toast" role="status" aria-live="polite"></div><script>{SCRIPT}</script></body></html>"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
    return path
