---
name: bid-recommend
description: Recommend which public bid notices (나라장터) 러닝메이트랩 should pursue and build the recommendation table (공고 추천). Use when the user asks "이번 주 신규 공고 보여 줘", "공고 추천해 줘", 공고 우선순위, 추천 테이블, 어떤 공고에 들어갈지, or Go/No-go candidates. Reads the bid collector sheet, extracts facts from each notice and RFP with quotes, then a fixed rule script decides Hard Gate, Soft Gate, quantitative-score estimate and the 「대표 확인 필요」 flag. Never invents scores or values.
---

# 공고 추천

You fill input files faithfully from the source documents; `scripts/run_recommend.py` does all judging and scoring. Do not score, rank or estimate probability yourself. Criteria: team doc 「기준 A」 (신유진) plus the interview-2 changes recorded in `docs/설계/Skill-A-공고-우선순위.md`.

Talk to the user (서하늘) in Korean, as tables and short sentences. Do not show code, file paths or field names unless asked.

## Environment

Runs in a Claude Desktop chat (Team plan) with code execution, like the team's other skills. Needs:
- the Google Drive connector, added by the workspace owner (read the sheets, upload files, create folders);
- network access for code execution with `g2b.go.kr` allowed, so attachments can be downloaded. If it is off, step 3 asks the user to attach the files instead.

## Flow

Work in a dated run folder (e.g. `runs/2026-12-01/`). Keep every input and output there; it is the record of what was judged. It contains company data, so it never goes into git.

1. **Read the collector sheet.** Find the Drive sheet titled `나라장터 공고 수집`. Export its 「공고목록」 and 「첨부파일」 tabs as CSV (or JSON rows) into the run folder. If the sheet is not found, ask for its name or link and stop.
2. **Pick notices.**
   ```
   python scripts/prepare_notices.py --list 공고목록.csv --attachments 첨부파일.csv --out notices_base.json [--done <earlier 추천결과_*.json>...]
   ```
   This maps sheet columns to fields, drops closed notices and ones already judged (same 공고번호 and 차수), and lists the attachments to read. If the user named specific notices, keep only those.
   Column names come from settings `sheet.columns`, not the code. If it stops because a required column is missing, show the user the message (it lists the sheet's columns) and ask which column holds the value; do not guess. If it reports 「못 찾은 열」 or 「새 열」, tell the user in one line; new columns stay in each notice's `sheet_extra` and are not judged.
3. **Read attachments.** For each notice, read every file in `attachments` (공고문 and 제안요청서) with the bundled reader (a copy of Skill C's, see `scripts/external/material_request/SOURCE.md`):
   ```
   python scripts/external/material_request/fetch_rfp.py <URL> [<URL> ...] --out <run folder>/rfp_files
   ```
   It downloads and prints text with locations like `[s1:p351]` (hwp·hwpx·pdf). Files the user attached in the chat (hwp·hwpx·pdf): `python scripts/read_local.py <file> [<file> ...]` (same exit codes; pdf locations are `[page 3]`).
   - Exit 0: all read. Exit 1: some files failed (unsupported, 배포용·암호 hwp, missing) — ask the user to attach only those. Exit 2: nothing could be downloaded — ask the user to download the files from the sheet link and attach them.
   - A file that still cannot be read: mark that notice's attachment-based fields 「미확인」 and continue with the others. PDF needs `pypdf`; without it, read the PDF with Read.
   - Upload each notice's files to Drive `05_추천테이블/첨부/<공고번호>/` (create the folder) and put the folder link in the notice's `attachments_folder_url`. The report links to it so 서하늘 opens the files in one click. If the files already sit in a Drive folder per notice, link that folder instead of uploading again. If the upload fails, leave the field out and say so in one line.
   - **Many notices (more than 15): read in two passes.** Pass 1: read only each notice's 공고문 (입찰공고서 · 참가자격) and fill the fields whose source in `references/input-schema.md` is the 공고문 or the sheet; set the RFP-only fields (`quant_eval`, `price_weight`, `differentiation`, `total_hours`, `months`, `instructors`, `scope_summary`) to `"미확인"` and add `"rfp_pending": true`. Run step 7. The output lists 「제안요청서를 읽을 공고」: only those can still reach 추천. Pass 2: read the 제안요청서 of just those notices, fill the RFP fields, delete `rfp_pending`, run step 7 again. Notices in 「제안요청서 안 읽고 마친 공고」 stay 보류 with the note 「제안요청서를 아직 읽지 않음」; say so in one line and offer to read any of them.
4. **Fill the fields** listed in each notice's `fill` (meaning and allowed values: `references/input-schema.md`).
   - Copy values from the documents. Put the source location in `evidence` (e.g. `제안요청서 s1:p351`).
   - Unknown → `"미확인"`. Never guess. 미확인 becomes CHECK, never FAIL.
   - `differentiation.*.quote` must quote the RFP; without a quote there is no credit.
   - `quant_eval`: copy the 정량 평가표 rows and their points exactly. If the RFP has no table you can read, `"미확인"`.
   - `price_weight`: the 가격 points in the same 평가표 (e.g. 10). Not scored; it is shown to the CEO with the 정량 warning so they can decide whether to bid lower. Unknown → `"미확인"`.
   - Certification, credit grade or revenue that only earns points is not an entry condition (`eligibility: false`).
   - Delete `fill` when done and save all notices as `notices.json`.
5. **Company data.** From Drive 「자료정리문서」: 회사 현황 → `company.json`, 자료 목록 → `docs.json`, 실적 Master → `perfs.json`; 성과 문서 → `history.json` (optional). Use only the values written in 회사 현황 for T1 material; never open T1 files. If 자료정리문서 does not exist yet, tell the user that most company checks will be CHECK, then continue with empty company values.
6. **Settings.** Export the Drive 「설정」 sheet to `settings.json` if it exists; otherwise defaults in `config/settings.default.json` apply. Do not edit settings yourself.
7. **Run.**
   ```
   python scripts/run_recommend.py --input <run folder> --out <run folder> [--settings settings.json]
   ```
   If it stops with 「notices.json 확인 필요」, fix the listed fields and run again.
8. **Report and upload.** Upload `추천테이블_시트_<date>.csv` to Drive `05_추천테이블` in one call: Drive connector `create_file` with the file's text as `textContent`, `contentMimeType` `text/csv`, title `추천테이블_<date>`; Drive turns it into a Google Sheet. Do not write the table cell by cell with the Sheets connector (40 notices took over 40 minutes that way). Give the user that sheet link, and give `추천테이블_<date>.xlsx` (all reasons and the 판정 상세 tab) and `추천테이블_<date>.html` (a view-only page: each notice's reasons unfold, with links to 나라장터 and the attachment folder) as files in the chat; they are too large to send through the connector. Tell the user:
   - how many notices: 추천 / 보류 / 제외,
   - for each 추천 notice: 적합도 점수·등급, 「대표 확인 필요」 and its reason, the CHECK items they must confirm,
   - excluded notices with their FAIL reason (never hide them).
   Quote the script's reasons; add no score or probability of your own.
9. **Hand-off.** 서하늘 picks in the uploaded sheet (the 「추천테이블_<date>」 Google Sheet): 「서하늘 선별」 = 「선별」, then says 「골랐어」 (or similar) in the chat. Read that sheet again through the Drive connector and take the rows marked 「선별」; confirm the list back in one table before going on. If nothing is marked, say so and wait. The html can also copy a short sentence with the picked notice numbers; if the user pastes it, use those numbers the same way. Then follow the `bid-select` skill (S2): it opens a Google Chat space per picked notice and asks the CEO only where 「대표 확인 필요」; for the rest 서하늘 decides and the space is informed. Give it this run's `추천결과_<date>.json`.

## Rules

- 적합도 점수 is a weighted sum from fixed rules, not a probability. Say so if asked.
- Weights, bands, N and review rules change only in the 설정 sheet through the quarterly review.
- 서하늘 may overturn a FAIL; record the reason in 메모.
- ROI (S-6) shows 「보류」 until the company gives instructor rates and labor costs; the formula itself is awaiting 유진's decision.

## Files

- `scripts/prepare_notices.py` + `scripts/bid_recommend/sheet_input.py`: collector sheet → notice skeletons
- `scripts/run_recommend.py`: judging entry point (checks notices.json first)
- `scripts/external/material_request/`: copy of Skill C's attachment reader (do not edit; re-copy from the source, see SOURCE.md)
- `scripts/bid_recommend/`: `hard_gate.py` (H-01～H-13), `track_record.py` (similar track record), `soft_gate.py` (S-1～S-5), `roi.py` (S-6), `quant.py` (정량 점수 예상), `review_flag.py` (대표 확인 필요), `pipeline.py`, `rows.py`, `report_xlsx.py`, `report_html.py`
- `references/input-schema.md`: input fields
- `tests/`: `python -m pytest tests` (made-up data only)
