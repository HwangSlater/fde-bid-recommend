---
name: bid-select
description: After 서하늘 picks notices in the recommendation table (공고 추천), open a Google Chat space and Drive folders for each picked notice, ask the CEO for Go/No-go only where 「대표 확인 필요」, and record the decision (S2 선별·참여 결정). Use when the user says "골랐어", "선별했어", "채팅방 만들어 줘", "대표님 답 왔어?", "대표님께 물어봐 줘", or gives picked notice numbers after a 공고 추천 run. Requires the chat-space MCP tools.
---

# 선별 · 참여 결정 (S2)

Talk to 서하늘 in Korean, short sentences and small tables. Do not show tool names, file paths or field names unless asked.

Design: `docs/설계/Google-Chat-연동.md` (6장 S2 흐름). Tools come from the `chat-space` MCP server.

## Before you start

- You need the latest 공고 추천 result file `추천결과_<date>.json` (from the run folder, or the one 서하늘 attaches). Its 「공고별」 rows have every value used below.
- You need the picked notice numbers: from the 추천 테이블 sheet rows marked 「서하늘 선별」 = 「선별」, or the sentence the html copied. Confirm the list back in one table (공고번호 · 공고명 · 대표 확인 필요) before going on.
- If the chat-space tools are missing, say 「채팅방 도구가 연결돼 있지 않습니다」 and stop. Do not pretend to have created anything.

## 1. Open the space

For each picked notice, call `find_bid_space` with the 공고번호. If it is not found, call `create_bid_space` with the row's values:

| tool input | 추천결과 row |
|---|---|
| bid_no | 공고번호 |
| title · agency | 공고명 · 수요기관 |
| deadline | 입찰마감 (`YYYY-MM-DD HH:MM`) |
| budget_band | 예산 구간 (never the amount) |
| score · grade | 적합도 점수 · 등급 |
| ceo_reasons | 이유 (list; empty if none) |
| history | 과거 이력 |
| url | 공고상세URL |

- 입찰마감 「미확인」: the tool refuses. Ask 서하늘 for the deadline from the 공고문, then retry.
- The tool makes the space, the per-notice Drive folders and the pinned 공고 개요. If it returns `note` (pin failed), tell the user in one line and continue.
- Keep the returned `ceo_reasons_safe`; use it instead of 이유 in any chat message (it hides 정량 numbers that come from the company credit grade, a T1 value).

## 2. Ask the CEO or announce

**「대표 확인 필요」 is true** — ask the CEO (messages go out under 서하늘's name; with no buttons the tool adds 「이 글에 답장으로 번호를 적어 주세요: 1 Go / 2 No-go」):

- `post_message(space, thread="승인", grade="T3", mention=[CEO], answerers=[CEO], buttons=["Go", "No-go"], inputs=[{"name":"code","label":"No-go 사유","type":"select","options":["N1 자격 미충족","N2 실적 부족","N3 일정·인력 부족","N4 수익성 부족","N5 경쟁 열위","N6 사업 방향 불일치","N7 기타"]}, {"name":"memo","label":"메모","type":"text"}], request_key="<공고번호>:승인:go:1")`
- text (`find_bid_space` returns `ceo_email`):
  ```
  ✅ 참여 결정
  {@<대표 이메일>} 대표님, [<공고번호>] <공고명> 참여 여부를 정해 주세요.
  - 확인이 필요한 이유: <ceo_reasons_safe, 「 · 」로 이어서>
  - 공고 개요는 이 채팅방 맨 위 고정 글에 있습니다.
  No-go면 사유를 고르고 눌러 주세요.
  ```

**Not flagged** — 서하늘 decides. Post without mentioning the CEO:
`post_message(space, thread="승인", grade="T4", text="✅ 참여 결정\n서하늘 님이 이 공고를 진행하기로 했습니다.", request_key="<공고번호>:승인:operator:1")`

Results:
- `sent` → report 「채팅방을 만들고 대표님께 물었습니다」 (or 「진행 알림을 올렸습니다」) with the space name.
- `not_members`, `blocked`, `failed` → say so plainly. For `failed`, give the `paste` text as a copy block and say 「채팅방 승인 스레드에 붙여 넣어 주세요」. Never say it was sent.
- `duplicate` → it was already sent earlier; say so.

## 3. Read the decision ("대표님 답 왔어?")

- `read_thread(space, "승인")`. The CEO answers by reply (`buttons` is false): use only rows with `from_mentioned` true; `choice` is the picked option (Go / No-go), the rest of the text is the reason or memo. Show it quoted and confirm your reading with 서하늘 before recording. A reply from anyone else is not a decision.
- If `find_bid_space` says `buttons` true (bot mode, not used now), use rows with `kind` 버튼 and `valid` true instead.
- No valid answer yet → say 「아직 답이 없습니다」 and stop.

Record (Drive · Sheets connector, after showing 서하늘 what you will write):
- In the collector sheet `나라장터 공고 수집`, tab 「공고목록」, row of the 공고번호:
  - Flagged notices (the CEO answered): 「대표 Go/No-go」 = Go or No-go, 「판단일」 = the date of the CEO's reply (or button).
  - Not flagged notices (서하늘 decided): leave 「대표 Go/No-go」 empty — the CEO did not decide, and the column must not say so. Write 「1차 검토(서하늘)」 = Go, 「판단일」 = today, and add 「대표 확인 불필요(공고 추천 기준)」 to 「메모」 (keep what is already there, append after it).
  - When you show 서하늘 what you will write, name the columns exactly as above.
  - If those columns do not exist, ask 서하늘 which columns to use; do not add columns.
- Do not write the 추천 테이블's 「대표 결정」 column (one record only, in 공고목록).

Then:
- **Go** → 「자료 요청을 시작할까요?」 (S3·S4 belong to the 자료 요청 skill).
- **No-go** → tell 서하늘 the code and memo, say 「성과 환류에서 'No-go 기록해 줘'라고 하시면 사유를 옮깁니다」, then `close_bid_space(space, "nogo")`. Reading the thread still works after closing.

## Rules

- Never put amounts (사업금액 · 예산 숫자), credit grades or revenue in a chat message. Budget goes as 예산 구간 only.
- Never create a space for a notice that was not picked, and never post to a closed space.
- One notice failing does not stop the others; list failures at the end.
- If the deadline changes (정정 공고), call `update_bid` with the new deadline.
