# V2-F1c · 구글 시트 정답 벡터, QUERY, 빈 결과, 엄격 관문
상태: 실행(2026-11-26). 선행: `v2-f1a-fidelity-engine.md`(추가 수정 1까지). 근거: D71·D75·D78·D79, min 지시("절대로 오류나면 안 된다", 누락 없이).

## 목표
1. **누락이 숨지 못하게**: 검사기에 엄격 관문을 둔다. `mismatch`·`unsupported`·`uncomparable`이 하나라도 있으면 그 워크북은 `complete: false`이고 `--strict`에서 종료 코드 1이다.
2. **구글 시트가 계산한 정답으로 엔진 규칙을 맞춘다.** 합성 사례 워크북(수식만, 값 없음)을 만들고, 감독자가 그것을 구글 시트로 올려 다시 계산한 뒤 xlsx로 내려받는다. 내려받은 파일에서 정답 벡터 JSON을 뽑고 엔진이 전부 통과해야 한다.
3. 제우스에 남은 빈 칸 두 묶음을 닫는다: 빈 결과(캐시 없음) 3,658칸, QUERY 4칸과 그에 기대는 3,068칸.

## 읽지 않는 것 (절대)
실제 워크북, `~/Downloads`, `var/`, 스크린샷, `.env`, 토큰. 구글 드라이브 업로드·다운로드는 **감독자가** 한다. 이 플랜의 코드는 네트워크를 쓰지 않는다.

## 건드릴 파일
- `service/formula/` — QUERY 부분 구현, 아래 규칙.
- `service/sheet_fidelity.py` — 빈 결과 규칙, `complete`, `--strict`.
- `ax-agent/harness/nodes/fidelity_report.schema.json`, `ax-agent/check_node_output.py` — `complete`(bool), `coverage`(개수 맵) 필드.
- `check/formula_oracle.py` (신규) — 사례 워크북 만들기·정답 뽑기 도구(표준 라이브러리).
- `ax-agent/oracle/cases.json` (신규) — 합성 사례 정의(입력 칸 + 수식).
- `ax-agent/oracle/google_oracle.json` — **감독자가 만든다**(구글 결과에서 뽑음). Grok은 만들지 않는다. 테스트는 이 파일이 있으면 돌고, 없으면 `skipTest`가 아니라 **실패**한다(`test_google_oracle_present`). 감독자가 이 플랜 실행 뒤 파일을 넣는다.
- 테스트: `service/test_formula_oracle.py`(신규), `service/test_sheet_fidelity.py`·`service/test_formula_engine.py`에 추가.

## 1. 빈 결과 규칙
구글 시트는 수식 결과가 빈 문자열이면 `<v>`를 비우거나 생략해 내보낸다(감독자 확인: `IF(B1="","",1)` → `<c t="str"><f>…</f><v></v></c>`). 워크북이 구글 내보내기(`docProps/app.xml` 없음 **또는** `__xludf` 수식 존재)이면, 캐시가 없거나 빈 수식 칸은 캐시 `""`(문자열)로 보고 비교한다. 엔진 결과가 빈 칸 또는 `""`면 match. 엑셀 파일(app.xml 있음)은 지금처럼 `uncomparable`. 출력 워크북에 `dialect: "google_sheets" | "excel"`.
테스트 `test_fidelity_google_empty_result_is_compared`(구글 방언에서 빈 결과 match, 엔진이 글을 내면 mismatch), `test_fidelity_excel_missing_cache_stays_uncomparable`.

## 2. QUERY 부분 구현
범위: 구글 시각화 쿼리 언어 중 아래만. 그 밖의 절·함수는 `unsupported`(이유 `query:<절이름>`)로 두고 조용히 계산하지 않는다.
- 데이터: 범위(`A1:C9`, 다른 탭 포함) 또는 배열 리터럴 `{범위, 범위, 배열식}`(가로 묶음 `,`, 세로 묶음 `;`).
- 머리줄 인수 `headers`: 0(머리줄 없음)·생략(구글 추정 — **생략은 unsupported**, 이유 `query:headers_omitted`)·양의 정수.
- 열 이름: 범위 데이터는 열 문자(`A`,`B`…, 범위의 실제 열 문자), 배열 리터럴은 `Col1`, `Col2`…
- 절: `select <열 목록 | *>`, `where <조건>`(조건: `X is null`, `X is not null`, `X = 값`, `!=`, `<>`, `<`, `<=`, `>`, `>=`, `and`, `or`, `not`, 괄호, 값은 숫자·`'문자열'`·`"문자열"`·`true/false`), `order by <열> [asc|desc][, …]`, `limit N`, `offset N`. 키워드 대소문자 무시.
- 열 타입: 구글은 열마다 **다수 타입**을 정하고 소수 타입 칸은 null로 본다. 숫자 열에서 글 칸은 null, 글 열에서 숫자 칸은 null(동률이면 숫자 우선이 아니라 **글 우선** — 정답 벡터로 확인되면 맞춘다). `is null`은 빈 칸과 그 null을 포함.
- 정렬: 안정 정렬, null은 오름차순에서 앞, 내림차순에서 뒤(정답 벡터로 맞춘다). 문자열 비교는 대소문자 구분(구글 QUERY 규칙, 정답 벡터로 확인).
- 결과: 2차원 배열. 결과 행 0개면 `#N/A`(구글: "Query completed with an empty output"). 
- 테스트 `test_query_select_where_order_limit`, `test_query_array_literal_colN`, `test_query_unsupported_clause_is_not_computed`(`group by`, `pivot`, `label`, `format`, 함수 `sum(` 등).

## 3. 엄격 관문
- 워크북·탭 출력에 `complete`(bool) = mismatch 0 **그리고** unsupported 0 **그리고** uncomparable 0 **그리고** 수식 칸 ≥ 0. `display_only`(SPARKLINE)는 관문을 막지 않지만 `coverage.display_only`로 센다.
- `coverage`: `{"formula_cells":N,"verified":match+spill_of 일치,"display_only":…,"blocked":mismatch+unsupported+uncomparable}`. `verified + display_only + blocked == formula_cells`를 코드가 단언하고(어긋나면 예외), 테스트가 확인한다.
- `python3 -m service.sheet_fidelity --strict ...`: 어떤 워크북이라도 `complete`가 거짓이면 종료 코드 1, 화면 마지막 줄 `strict: FAIL`. 모두 참이면 `strict: PASS`.
- 테스트 `test_strict_fails_on_any_unsupported`, `test_strict_fails_on_mismatch`, `test_strict_passes_clean_workbook`, `test_coverage_sums_to_formula_cells`.

## 4. 정답 벡터 도구 `check/formula_oracle.py`
```
python3 check/formula_oracle.py build --out <cases.xlsx>          # cases.json → 수식만 있는 xlsx(값 캐시 없음)
python3 check/formula_oracle.py extract <google.xlsx> --out ax-agent/oracle/google_oracle.json
python3 check/formula_oracle.py verify [--oracle ax-agent/oracle/google_oracle.json]   # 엔진 vs 정답, 하나라도 다르면 종료 1
```
- `cases.json`: `{"version":"1","tabs":{"In":{셀:값}, "In2":{...}}, "cases":[{"id":"...","tab":"Cases","cell":"A1","formula":"=..."}]}`. build는 `In*` 탭 입력과 `Cases` 탭(사례마다 한 칸, 펼침 공간을 위해 사례 사이에 빈 줄·열을 충분히 둔다: 사례 칸은 `A`열 10줄 간격, 배열 결과는 최대 8×8로 제한)을 만든다.
- extract: 구글 내보내기의 `Cases` 탭에서 사례 칸의 캐시 값(타입 포함), 펼쳐진 칸(COMPUTED_VALUE)으로 배열 결과를 모아 `{"id","formula","expect"}`로 쓴다. 구글이 바꿔 쓴 수식 글(DUMMYFUNCTION 감싸기)은 `google_formula`로 남긴다. 오류는 `{"error":"#N/A"}`, 배열은 `{"array":[[...]]}`, 빈 결과는 `""`.
- verify: 엔진으로 `formula`를 같은 입력 탭에서 계산해 `expect`와 비교(검사기의 `fidelity_match`와 같은 규칙). 결과 `oracle: N cases, pass P, fail F, unsupported U` — 통과 조건은 F=0, U=0.
- 표준 라이브러리만. 사례 xlsx는 `var/oracle/`에 쓴다(저장소에 xlsx를 두지 않는다, `.gitignore`).

### `cases.json` 필수 범위 (합성 값, 최소 400건)
지원 함수 23종(SPARKLINE 제외) **각각** 아래를 모두 덮는다. 사례 id는 `<함수>-<경우>`.
- 정상 2건 이상.
- 인수 종류별 형변환: 숫자, 숫자 같은 글(`"12"`, `" 12 "`, `"1,000"`, `"1e3"`, `"12%"`), 일반 글, 불리언, 빈 칸, `""` 수식 결과 칸, 오류 칸(`#N/A`, `#DIV/0!`), 날짜처럼 보이는 글(`"2026-11-26"`).
- 범위 인수: 섞인 범위(숫자·글·불리언·빈·오류), 전체 열 `A:A`, 크기 다른 범위 쌍(SUMIFS·COUNTIFS·FILTER), 다른 탭 범위, 1칸 범위.
- 조건(COUNTIF·COUNTIFS·SUMIF·SUMIFS): `">5"`, `">=5"`, `"<5"`, `"<>5"`, `"5"`, `5`, `"=5"`, `"<>"`, `"="`, `""`, 빈 칸 참조, `"a*"`, `"?b"`, `"~*"`, 대소문자, 숫자 같은 글 `"5"` 대 숫자 칸, 날짜 글, 불리언 `TRUE`·`"TRUE"`.
- 조회(VLOOKUP·XLOOKUP): 정확/근사, 정렬 안 된 근사, 빈 키, 숫자 키 대 글 키(`5` vs `"5"`), 대소문자, 와일드카드, 열 번호 0·범위 밖·소수, 첫 열 중복, XLOOKUP 모드 0/-1/1/2·검색 1/-1·not_found 있음/없음·반환 범위가 여러 열.
- 논리(IF·AND·OR·NOT·IFERROR·ISNUMBER): 글 인수, 빈 칸 인수, 범위 인수(AND(A1:A5)), 오류 인수, 인수 생략(`IF(A1,,)`).
- 수(SUM·TRUNC·ROUNDDOWN·VALUE): 부동소수 경계(`0.1+0.2`, `2.675`, `-2.5`, `1E+16`), 음수 자릿수, 매우 큰 값, `VALUE("")`, `VALUE("abc")`, `VALUE(TRUE)`.
- 글(SUBSTITUTE): 빈 대상, 없는 대상, 몇 번째 인수, 겹침(`"aaa","aa","b"`), 숫자 인수.
- 배열(FILTER·SORT·SEQUENCE·ARRAYFORMULA): 결과 없음, 여러 조건 곱, 정렬 여러 열·내림차순·글/숫자 섞임, SEQUENCE 음수 step·소수, ARRAYFORMULA로 IF·연산·SUBSTITUTE·VALUE 펼치기.
- QUERY: 위 2절의 모든 절과 타입 혼합 열, null 정렬 위치, 빈 결과, `headers` 0과 1.
- 연산자: 우선순위, `&`의 숫자 표기(`1/3&""`, `1E+20&""`, `0.1+0.2&""`), 글 비교 대소문자, 글 대 숫자 비교(`"a">1`), 빈 칸 비교, `%`.
- 오류 전파: 각 함수에 오류 인수 1건 이상.

## 완료 조건
- `python3 -m unittest service.test_formula_engine service.test_sheet_fidelity service.test_sheet_inventory service.test_formula_oracle`
- `python3 -m unittest discover -s ax-agent -p 'test_*.py'`, `python3 check/check_pr_docs.py`, `python3 check/check_mapping_proposal.py`
- `python3 check/formula_oracle.py build --out var/oracle/cases.xlsx`가 돈다(감독자가 업로드).
- `test_google_oracle_present`와 `test_engine_passes_google_oracle`은 **감독자가 정답 파일을 넣기 전까지 실패하는 것이 정상**이다. 보고에 그렇게 적는다. 나머지는 모두 통과.

## 금지
- 네트워크·드라이브 호출, 실제 워크북·`var/` 읽기(쓰기는 `var/oracle/`만), 외부 패키지.
- 정답 벡터를 손으로 만들거나 추측으로 채우기(`google_oracle.json`은 감독자만).
- 기존 테스트 단언 약화, 문서 수정, `VERSION`·계약·`schema/`·`face/`·`adapters/` 수정, 커밋·푸시.
