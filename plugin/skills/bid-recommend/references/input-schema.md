# 입력 형식 (공고 추천)

모든 파일은 UTF-8 JSON. 추측해서 채우지 않는다.

- **모르는 값은 `"미확인"`만 쓴다.** 판정에서 확인 필요(CHECK)가 된다.
- `null` · 빈 목록 `[]`은 「요구 없음」이라는 뜻이다(예: 실적 요건이 없는 공고는 `track_record_req: null`). 모를 때 쓰면 통과(PASS)가 되니 쓰지 않는다.
- 판정이 읽는 칸은 빠지면 실행이 멈춘다(run_recommend.py REQUIRED).

## notices.json — 공고 목록 (배열)

기준 A-0 필드에 판정용 필드를 더했다.

| 필드 | 값 | 어디서 |
|---|---|---|
| notice_id, order(차수), title, agency | 문자. agency는 수요기관(없으면 공고기관) | 수집 시트 |
| notice_type | 시트 공고종류(나라장터 값) 그대로. 판정 · 출력에 안 씀 | 수집 시트 |
| budget_krw, budget_source | 숫자(원) 또는 `미확인`, 어느 칸(배정예산/추정가격/기초금액)에서 왔는지 | 수집 시트 |
| budget_vat_included | `Y` / `N` / `미확인`. 뼈대에 쓴 예산 열 기준 값(배정예산 · 기초금액 Y, 추정가격 N)이 들어 있음. 공고문에 다르게 적혀 있으면 고친다 | 수집 시트 → 공고문 |
| base_date | `YYYY-MM-DD`. 공고가 정한 입찰참가 기준일. 없으면 생략(실행일 사용) | 공고문 |
| deadline_at | `YYYY-MM-DD HH:MM` 또는 `미확인` | 수집 시트 |
| register_deadline_at, category_sheet, biz_limit_sheet, consortium_sheet | 참가자격등록마감, 분류 > 세부분류, 업종제한, 공동수급(방식 이름). 참고용. 판정 필드를 채울 때 공고문과 대조 | 수집 시트 |
| sheet_extra | 어느 필드에도 쓰지 않는 시트 열 `{열 이름: 값}`(수집기가 새로 붙인 열 등). 판정에 안 씀 | 수집 시트 |
| consortium | 허용 / 불허 / 필수 / 미확인. fill에 있음 — 공고문 참가자격에서 채운다 | 공고문 참가자격 |
| eligibility_text | 참가자격 원문 요약. 못 읽었으면 `미확인`(관련 항목의 탈락이 모두 CHECK로 바뀜). 이때 참가자격에서 오는 칸(required_cert · required_biz_codes · credit_req · region_limit · track_record_req · applicant_types)도 `[]`·`null`(요구 없음)이 아니라 `미확인`으로 적는다 | 공고문 |
| required_biz_codes | 요구 업종 배열, 없으면 `[]`, 못 읽었으면 `미확인` | 공고문 |
| required_cert | 배열. `{name, kind, eligibility, asset_id?}`. kind: `iso`(인증) / `license`(특수 라이선스·파트너) / `direct_production` / `sw_biz` / `sme`(「중소기업·소상공인 확인서 소지」처럼 중소기업 · 소상공인만 참가하는 조건. 제출 서류에도 적혀 있으면 required_docs에도 넣는다) | 공고문 |
| credit_req | `{min_grade, eligibility}` 또는 `null`. 배점에만 쓰이면 `eligibility: false` | 공고문·RFP 평가표 |
| region_limit | `없음` / 지역명 / `미확인` | 공고문 |
| required_docs | 배열 `{name, sub_type, asset_id?, issue_within_months?}` 또는 `미확인`. sub_type은 자료 목록의 sub_type과 같게 | 공고문 제출서류 |
| track_record_req | `null` 또는 `{years, amount_krw, basis: single/sum/미확인, count?, joint_issue?}` | 공고문·RFP |
| applicant_types | 신청할 수 있는 기관 유형 배열(기업 / 대학 / 공공기관 / 연구기관 / 비영리법인 / 지자체). 제한 없으면 `[]`, 못 읽었으면 `미확인` | 공고문 참가자격 |
| price_weight | 제안요청서 평가표의 가격 배점(숫자, 예: 10) 또는 `미확인`. 점수에는 안 쓰고, 정량 감점 경고가 뜬 공고의 대표 확인 이유에 「가격을 낮춰 메울지」와 함께 보여 준다(인터뷰 2) | 제안요청서 평가표 |
| quant_eval | 정량 평가 항목 배열 `{name, max, company_key, scale: [{조건, 점수}], evidence}` 또는 `미확인`. 조건은 「A- 이상」「6건 이상」「10억 이상」처럼 원문 그대로 | 제안요청서 정량 평가표 |
| project_type, client_type, scope_tags, audience | 기준 C-2 분류 값. client_type: 중앙부처·공공기관 / 지자체·진흥원·전담기관 / 대학 / 연구기관 / 협회 / 민간 기업. project_type: 교육 용역 / 이러닝 플랫폼·콘텐츠 구축 / AI 바우처 공급기업 / 인재양성·지원사업 운영기관 / R&D 과제. scope_tags(여럿): 역량진단(사전·사후) / 집합 교육 / 이러닝 / 프로젝트·해커톤·리빙랩 / 특강 / 컨설팅·자문 / 플랫폼 구축 / 강사 파견. audience: 재직자 / 대학(원)생 / 시민 / 교원 / 청년 구직자. 다른 말(지자체, 부트캠프 …)이 와도 설정 type_aliases로 맞추지만 이 값으로 적는다 | 판단 |
| agency_class | 중앙부처 / 공공기관 / 대기업 / 지자체 / 진흥원 / 대학 / 연구기관 / 그 외 | 판단 |
| business_line | 역량진단 / AI 교육 / AX 컨설팅 / `null` | 판단 |
| differentiation | `{pre_post_diagnosis: {value, quote}, platform_ax: {value, quote}}` | RFP 과업 |
| total_hours, months, instructors | 숫자 또는 `null`(강사 수 없으면 1명 가정 표시) | RFP |
| scope_summary | 3줄 이내: 대상·인원·시간 / 주요 과업 / 평가 방식 | RFP |
| url | 공고상세URL | 수집 시트 |
| evidence | 필드별 원문 위치(예: `제안요청서 s1:p351`) | 첨부 |
| attachments | 뼈대에 들어 있는 첨부 목록 `{파일명, URL, 문서구분}`. 지우지 않는다(보고서가 나라장터 원본 링크로 씀) | prepare_notices.py |
| attachments_folder_url | 첨부를 올린 드라이브 폴더 링크(`05_추천테이블/첨부/<공고번호>/`). 못 올렸으면 넣지 않는다 | 드라이브 업로드 |
| rfp_pending | 두 단계 읽기에서 공고문만 읽고 제안요청서는 아직 안 읽은 공고에 `true`. 추천에 오르지 않고, 실행 결과의 「제안요청서를 읽을 공고」에 들면 제안요청서를 읽어 채운 뒤 지운다 | SKILL.md 3단계 |
| fill | 뼈대 파일에만 있음. 다 채우면 지운다(남아 있으면 실행이 멈춤) | prepare_notices.py |

## company.json — 회사 현황 (자료정리문서 시트 3)

`{key: {value, status}}`. 쓰는 키: `sanction`(없음/제재 중/미확인), `direct_production`, `sw_biz`(보유/미보유/미확인), `biz_codes`(배열 또는 미확인), `credit_grade`(예: B0), `hq_region`, `org_type`(applicant_types와 같은 값, 이 회사는 기업), `sme`(중소기업/소상공인/아님/미확인). 정량 평가표가 대조할 값(예: `perf_count_3y`)도 같은 모양으로 둔다.

## docs.json — 자료 목록 (시트 1, 기준 B-4)

쓰는 칸: `asset_id, asset_name, sub_type, valid_until, ref_date, supply_route(보유/내부 발급/외부 발급/신규 작성/발급 불가), lead_time_days`.

## perfs.json — 실적 Master (시트 4)

`perf_id, client, client_type, project_name, project_type, start_ym, end_ym, amount_krw(원), cert_asset_id, dup_of?`. 실적증명서가 있으면 기간·금액은 증명서 값(B-7).

## history.json — 성과 문서 (선택)

`project_type, client_type, scope_tags, result(선정/탈락), drop_tags[], bid_ratio?`. 과거 이력은 기준 C-8 순서(고객+사업+스코프 → 고객+사업 → 사업)로 찾는다. `bid_ratio`가 있으면 ROI의 제안 금액 비율로 같은 유형 평균을 쓴다.
