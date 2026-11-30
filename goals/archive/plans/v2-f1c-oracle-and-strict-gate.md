# V2-F1c · 구글 시트 정답 벡터, QUERY, 빈 결과, 엄격 관문
상태: 실행(2026-11-26). 선행: `v2-f1a-fidelity-engine.md`(추가 수정 1까지). 근거: D71·D75·D78·D79, min 지시("절대로 오류나면 안 된다", 누락 없이).

## 목표
1. **누락이 숨지 못하게**: 검사기에 엄격 관문을 둔다. `mismatch`·`unsupported`·`uncomparable`이 하나라도 있으면 그 워크북은 `complete: false`이고 `--strict`에서 종료 코드 1이다.
2. **구글 시트가 계산한 정답으로 엔진 규칙을 맞춘다.** 합성 사례 워크북(수식만, 값 없음)을 만들고, 감독자가 그것을 구글 시트로 올려 다시 계산한 뒤 xlsx로 내려받는다. 내려받은 파일에서 정답 벡터 JSON을 뽑고 엔진이 전부 통과해야 한다.
3. 제우스에 남은 빈 칸 두 묶음을 닫는다: 빈 결과(캐시 없음) 3,658칸, QUERY 4칸과 그에 기대는 3,068칸.

## 읽지 않는 것 (절대)
실제 워크북, `~/Downloads`, `var/`, 스크린샷, `.env`, 토큰. 구글 드라이브 업로드·다운로드는 **감독자가** 한다. 이 플랜의 코드는 네트워크를 쓰지 않는다.

## 건드릴 파일
- `product/service/formula/` — QUERY 부분 구현, 아래 규칙.
- `product/service/sheet_fidelity.py` — 빈 결과 규칙, `complete`, `--strict`.
- `ax-agent/harness/nodes/fidelity_report.schema.json`, `ax-agent/check_node_output.py` — `complete`(bool), `coverage`(개수 맵) 필드.
- `check/formula_oracle.py` (신규) — 사례 워크북 만들기·정답 뽑기 도구(표준 라이브러리).
- `examples/ax-agent/oracle/cases.json` (신규) — 합성 사례 정의(입력 칸 + 수식).
- `examples/ax-agent/oracle/google_oracle.json` — **감독자가 만든다**(구글 결과에서 뽑음). Grok은 만들지 않는다. 테스트는 이 파일이 있으면 돌고, 없으면 `skipTest`가 아니라 **실패**한다(`test_google_oracle_present`). 감독자가 이 플랜 실행 뒤 파일을 넣는다.
- 테스트: `product/service/test_formula_oracle.py`(신규), `product/service/test_sheet_fidelity.py`·`product/service/test_formula_engine.py`에 추가.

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
- `python3 -m product.service.sheet_fidelity --strict ...`: 어떤 워크북이라도 `complete`가 거짓이면 종료 코드 1, 화면 마지막 줄 `strict: FAIL`. 모두 참이면 `strict: PASS`.
- 테스트 `test_strict_fails_on_any_unsupported`, `test_strict_fails_on_mismatch`, `test_strict_passes_clean_workbook`, `test_coverage_sums_to_formula_cells`.

## 4. 정답 벡터 도구 `check/formula_oracle.py`
```
python3 check/formula_oracle.py build --out <cases.xlsx>          # cases.json → 수식만 있는 xlsx(값 캐시 없음)
python3 check/formula_oracle.py extract <google.xlsx> --out examples/ax-agent/oracle/google_oracle.json
python3 check/formula_oracle.py verify [--oracle examples/ax-agent/oracle/google_oracle.json]   # 엔진 vs 정답, 하나라도 다르면 종료 1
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
- `python3 -m unittest product.service.test_formula_engine product.service.test_sheet_fidelity product.service.test_sheet_inventory product.service.test_formula_oracle`
- `python3 -m unittest discover -s ax-agent -p 'test_*.py'`, `python3 check/check_pr_docs.py`, `python3 check/check_mapping_proposal.py`
- `python3 check/formula_oracle.py build --out var/oracle/cases.xlsx`가 돈다(감독자가 업로드).
- `test_google_oracle_present`와 `test_engine_passes_google_oracle`은 **감독자가 정답 파일을 넣기 전까지 실패하는 것이 정상**이다. 보고에 그렇게 적는다. 나머지는 모두 통과.

## 금지
- 네트워크·드라이브 호출, 실제 워크북·`var/` 읽기(쓰기는 `var/oracle/`만), 외부 패키지.
- 정답 벡터를 손으로 만들거나 추측으로 채우기(`google_oracle.json`은 감독자만).
- 기존 테스트 단언 약화, 문서 수정, `VERSION`·계약·`schema/`·`product/face/`·`examples/adapters/` 수정, 커밋·푸시.

## 추가 수정 1 (구글 정답 대조 뒤, 2026-11-26)
감독자가 `var/oracle/cases.xlsx`를 구글 시트에 올려 계산하고 내려받아 `examples/ax-agent/oracle/google_oracle.json`을 만들었다(625건, **이 파일은 정답이다. 고치지 않는다**). `python3 check/formula_oracle.py verify` 결과 pass 546, fail 77, unsupported 2. 아래 목록이 전부다(합성 값). 엔진을 **구글 시트 규칙**으로 고쳐 fail 0을 만든다. 기존 `formula_vectors.json`의 기대값이 구글 결과와 부딪히면 구글 쪽으로 고치고 바꾼 id를 보고한다(벡터 기대값은 추측이었고 정답 벡터가 이긴다).

### 고칠 규칙 (원인별)
1. **추출 도구 버그 — 펼친 결과.** `SORT` 같은 네이티브 배열 결과는 구글이 앵커 칸에만 수식을 두고 옆 칸에 값만 둔다. extract가 앵커 값만 잡아 `google: 1`이 되었다. extract는 사례 칸부터 다음 사례 칸 전까지(10줄)·A~H 열 블록의 값을 모아, 값이 둘 이상이면 `{"array": ...}`(뒤쪽 빈 줄·열은 잘라냄)로 쓴다. 고친 뒤 감독자가 extract를 다시 돈다 — **너는 `google_oracle.json`을 다시 만들지 말고**, 같은 xlsx가 없으므로 extract 로직 테스트는 합성 파일로 한다(`test_extract_collects_native_spill`).
2. **빈 결과 `""`는 숫자 문맥에서 0, 논리 문맥에서 FALSE.** (`IF(In!K1…)`, `NOT`, `TRUNC`, `ROUNDDOWN`, `VALUE("")`, `SEQUENCE(…, start="")` → 0/FALSE)
3. **참조 인수는 범위 규칙.** `SUM(In!F1)`처럼 칸 참조로 들어온 글·불리언·`""`·날짜 글은 무시(0). 리터럴만 형변환한다.
4. **COUNTA는 `""`를 세지 않는다.**
5. **조건이 오류면 일치 없음(0).** COUNTIF·COUNTIFS·SUMIF·SUMIFS의 조건 인수가 오류 값이면 오류를 전파하지 않고 아무것도 일치하지 않는다.
6. **정확 일치 조회는 타입을 구분한다.** VLOOKUP(FALSE)·XLOOKUP: `"5"`(글)와 `5`(숫자)는 다르다. VLOOKUP 열 번호 < 1은 `#VALUE!`.
7. **날짜 글.** 숫자 문맥(TRUNC, ROUNDDOWN, VALUE, SEQUENCE 시작값)에서 `YYYY-MM-DD` 글은 날짜 일련번호(1899-12-30 기준, `2026-11-26`→46352)로 바꾼다. 다른 날짜 모양(`/`, 월 이름, 시각 포함)은 계산하지 않고 `unsupported`(이유 `date_text_format`) — 로캘에 따라 달라서 추측하지 않는다. 참조 인수로 들어온 날짜 글은 3번(무시) 규칙.
8. **배열 문맥.** 최상위 수식이 배열 수식(`t="array"`)·ARRAYFORMULA·FILTER/SORT/SEQUENCE/QUERY 인수가 아닌 곳에서 범위를 단일 값 자리(IF 조건, 비교 등)에 쓰면 `#VALUE!`(`IF(In!A1:A3>1,1,0)` → `#VALUE!`). AND/OR의 인수가 모두 빈 칸이면 `#VALUE!`.
9. **ARRAYFORMULA는 스칼라 함수를 원소별로 펼친다**(SUBSTITUTE, VALUE, IF, TRUNC, ROUNDDOWN, 산술·비교·`&`).
10. **구글 FILTER.** 세 번째 이후 인수도 조건이다(엑셀의 if_empty 없음). 일치 0건·조건 크기 불일치·조건이 숫자 아닌 글·조건 오류 → 모두 `#N/A`.
11. **구글 SORT(range, sort_column, is_ascending, …).** 세 번째 인수는 오름차순 여부(0/FALSE만 내림차순, `-1` 포함 그 밖은 오름차순). 짝으로 여러 열. 데이터에 오류 칸이 있으면 `#N/A`가 아니라 정답 벡터대로(`sort-err` → `#N/A`).
12. **SEQUENCE(0)** → `#NUM!`.
13. **QUERY.** (a) 데이터의 모든 열이 빈 줄은 처리 전에 버린다. (b) 문자열 정렬은 대소문자 무시. (c) `headers=1`이면 첫 줄을 머리줄로 내보내고 그 값은 글로 바꾼다(`1`→`"1"`). 머리줄이 여러 줄이면 열마다 공백으로 이어 붙인다. (d) 데이터에 오류 칸이 있으면: 데이터가 칸 하나면 그 오류, 열에 섞이면 결과 칸에 그 오류를 그대로 둔다.
14. **숫자를 글로(`&`).** 정수이고 절댓값 < 1e21이면 지수 없이 모든 자리(`1E+20&""` → `"100000000000000000000"`). 그 밖은 지금 규칙 유지, 단 정답 벡터 다른 사례가 깨지지 않게.
15. **엔진이 계산을 거절하는 사례.** `query-headers-omitted`(머리줄 추정), `xlookup-mode-bad`(search_mode 2 이진 탐색)는 계속 `unsupported`로 둔다. 거절은 틀린 값이 아니며 실제 시트에서 나오면 엄격 관문이 그 길드를 막는다. `cases.json`의 두 사례에 `"engine_declines": true`를 두고, verify는 이 표시가 있는 사례의 `unsupported`만 허용한다(표시 없는 unsupported는 실패). 출력 `oracle: N cases, pass P, fail F, declined D, unsupported U`.

### 실패 목록 (원문)
```
fail if-empty | =IF(In!K1,1,0) | google: 0 | engine: {"error": "#VALUE!"}
fail if-empty_formula | =IF(IF(TRUE,"",""),1,0) | google: 0 | engine: {"error": "#VALUE!"}
fail if-range | =IF(In!A1:A3>1,1,0) | google: {"error": "#VALUE!"} | engine: {"array": [[0], [1], [1]]}
fail and-blank | =AND(In!ZZ99) | google: {"error": "#VALUE!"} | engine: true
fail or-blank | =OR(In!ZZ99) | google: {"error": "#VALUE!"} | engine: false
fail not-empty | =NOT(In!K1) | google: true | engine: {"error": "#VALUE!"}
fail not-empty_formula | =NOT(IF(TRUE,"","")) | google: true | engine: {"error": "#VALUE!"}
fail counta-blank-and-empty | =COUNTA(In!K1,In!ZZ99) | google: 0 | engine: 1
fail counta-empty | =COUNTA(In!K1) | google: 0 | engine: 1
fail counta-range-mixed | =COUNTA(In!E1:E8) | google: 6 | engine: 7
fail sum-numtext | =SUM(In!F1) | google: 0 | engine: 12
fail sum-numtext_space | =SUM(In!F2) | google: 0 | engine: 12
fail sum-numtext_comma | =SUM(In!F3) | google: 0 | engine: 1000
fail sum-numtext_exp | =SUM(In!F4) | google: 0 | engine: 1000
fail sum-numtext_pct | =SUM(In!F5) | google: 0 | engine: 0.12
fail sum-text | =SUM(In!C1) | google: 0 | engine: {"error": "#VALUE!"}
fail sum-bool | =SUM(In!D1) | google: 0 | engine: 1
fail sum-empty | =SUM(In!K1) | google: 0 | engine: {"error": "#VALUE!"}
fail sum-date | =SUM(In!H1) | google: 0 | engine: {"error": "#VALUE!"}
fail countif-crit-err_na | =COUNTIF(In!A1:A8,In!G1) | google: 0 | engine: {"error": "#N/A"}
fail countif-crit-err_div | =COUNTIF(In!A1:A8,In!G2) | google: 0 | engine: {"error": "#DIV/0!"}
fail countif-err | =COUNTIF(In!A1:A8,In!G1) | google: 0 | engine: {"error": "#N/A"}
fail countifs-err | =COUNTIFS(In!A1:A8,In!G1) | google: 0 | engine: {"error": "#N/A"}
fail countifs-crit-err_na | =COUNTIFS(In!A1:A8,In!G1) | google: 0 | engine: {"error": "#N/A"}
fail countifs-crit-err_div | =COUNTIFS(In!A1:A8,In!G2) | google: 0 | engine: {"error": "#DIV/0!"}
fail sumif-err | =SUMIF(In!A1:A8,In!G1) | google: 0 | engine: {"error": "#N/A"}
fail sumif-crit-err_na | =SUMIF(In!A1:A8,In!G1) | google: 0 | engine: {"error": "#N/A"}
fail sumif-crit-err_div | =SUMIF(In!A1:A8,In!G2) | google: 0 | engine: {"error": "#DIV/0!"}
fail sumifs-err | =SUMIFS(In!B1:B8,In!A1:A8,In!G1) | google: 0 | engine: {"error": "#N/A"}
fail sumifs-crit-err_na | =SUMIFS(In!B1:B8,In!A1:A8,In!G1) | google: 0 | engine: {"error": "#N/A"}
fail sumifs-crit-err_div | =SUMIFS(In!B1:B8,In!A1:A8,In!G2) | google: 0 | engine: {"error": "#DIV/0!"}
fail vlookup-num-vs-text | =VLOOKUP("5",In!I1:J5,2,FALSE) | google: {"error": "#N/A"} | engine: "c"
fail vlookup-col0 | =VLOOKUP(1,In!I1:J5,0,FALSE) | google: {"error": "#VALUE!"} | engine: {"error": "#REF!"}
fail xlookup-num-vs-text | =XLOOKUP("5",In!I1:I5,In!J1:J5) | google: {"error": "#N/A"} | engine: "c"
fail trunc-empty | =TRUNC(In!K1) | google: 0 | engine: {"error": "#VALUE!"}
fail trunc-empty_formula | =TRUNC(IF(TRUE,"","")) | google: 0 | engine: {"error": "#VALUE!"}
fail trunc-date | =TRUNC(In!H1) | google: 46352 | engine: {"error": "#VALUE!"}
fail rounddown-empty | =ROUNDDOWN(In!K1,0) | google: 0 | engine: {"error": "#VALUE!"}
fail rounddown-empty_formula | =ROUNDDOWN(IF(TRUE,"",""),0) | google: 0 | engine: {"error": "#VALUE!"}
fail rounddown-date | =ROUNDDOWN(In!H1,0) | google: 46352 | engine: {"error": "#VALUE!"}
fail value-empty-lit | =VALUE("") | google: 0 | engine: {"error": "#VALUE!"}
fail value-date-lit | =VALUE("2026-11-26") | google: 46352 | engine: {"error": "#VALUE!"}
fail value-empty | =VALUE(In!K1) | google: 0 | engine: {"error": "#VALUE!"}
fail value-empty_formula | =VALUE(IF(TRUE,"","")) | google: 0 | engine: {"error": "#VALUE!"}
fail value-date | =VALUE(In!H1) | google: 46352 | engine: {"error": "#VALUE!"}
fail filter-empty | =FILTER(In!A1:A8,In!A1:A8>99) | google: {"error": "#N/A"} | engine: {"error": "#CALC!"}
fail filter-if-empty | =FILTER(In!A1:A8,In!A1:A8>99,"none") | google: {"error": "#N/A"} | engine: "none"
fail filter-size-mismatch | =FILTER(In!A1:A8,In!B1:B3) | google: {"error": "#N/A"} | engine: {"error": "#VALUE!"}
fail filter-include-numtext | =FILTER(In!A1:A1,In!F1) | google: {"error": "#N/A"} | engine: {"error": "#VALUE!"}
fail filter-include-numtext_space | =FILTER(In!A1:A1,In!F2) | google: {"error": "#N/A"} | engine: {"error": "#VALUE!"}
fail filter-include-numtext_comma | =FILTER(In!A1:A1,In!F3) | google: {"error": "#N/A"} | engine: {"error": "#VALUE!"}
fail filter-include-numtext_exp | =FILTER(In!A1:A1,In!F4) | google: {"error": "#N/A"} | engine: {"error": "#VALUE!"}
fail filter-include-numtext_pct | =FILTER(In!A1:A1,In!F5) | google: {"error": "#N/A"} | engine: {"error": "#VALUE!"}
fail filter-include-text | =FILTER(In!A1:A1,In!C1) | google: {"error": "#N/A"} | engine: {"error": "#VALUE!"}
fail filter-include-blank | =FILTER(In!A1:A1,In!ZZ99) | google: {"error": "#N/A"} | engine: {"error": "#CALC!"}
fail filter-include-empty | =FILTER(In!A1:A1,In!K1) | google: {"error": "#N/A"} | engine: {"error": "#VALUE!"}
fail filter-include-empty_formula | =FILTER(In!A1:A1,IF(TRUE,"","")) | google: {"error": "#N/A"} | engine: {"error": "#VALUE!"}
fail filter-include-err_div | =FILTER(In!A1:A1,In!G2) | google: {"error": "#N/A"} | engine: {"error": "#DIV/0!"}
fail filter-include-date | =FILTER(In!A1:A1,In!H1) | google: {"error": "#N/A"} | engine: {"error": "#VALUE!"}
fail sort-desc | =SORT(In!M1:M4,1,-1) | google: 1 | engine: {"array": [[5], [3], [2], [1]]}
fail sort-2d | =SORT(In!I1:J3,1,-1) | google: 1 | engine: {"array": [[5, "c"], [3, "b"], [1, "a"]]}
fail sort-other-tab | =SORT(In2!A1:A4,1,-1) | google: 100 | engine: {"array": [[400], [300], [200], [100]]}
fail sort-err | =SORT(In!G1:G2) | google: {"error": "#N/A"} | engine: {"array": [[{"error": "#DIV/0!"}], [{"error": "#N/A"}]]}
fail sequence-bad | =SEQUENCE(0) | google: {"error": "#NUM!"} | engine: {"error": "#VALUE!"}
fail sequence-empty | =SEQUENCE(2,1,In!K1) | google: 0 | engine: {"error": "#VALUE!"}
fail sequence-empty_formula | =SEQUENCE(2,1,IF(TRUE,"","")) | google: 0 | engine: {"error": "#VALUE!"}
fail sequence-date | =SEQUENCE(2,1,In!H1) | google: 46352 | engine: {"error": "#VALUE!"}
fail arrayformula-sub | =ARRAYFORMULA(SUBSTITUTE(In!C1:C3,"a","z")) | google: "z" | engine: {"error": "#VALUE!"}
fail arrayformula-value | =ARRAYFORMULA(VALUE(In!F1:F2)) | google: 12 | engine: {"error": "#VALUE!"}
fail query-order-nulls-desc | =QUERY(In!Y1:Y4,"select Y order by Y desc",0) | google: {"array": [[30], [20], [10]]} | engine: {"array": [[30], [20], [10], [null]]}
fail query-order-case | =QUERY(In!Z1:Z3,"select Z order by Z",0) | google: {"array": [["a"], ["B"], ["C"]]} | engine: {"array": [["B"], ["C"], ["a"]]}
fail query-headers-1 | =QUERY(In!A1:B3,"select A, B",1) | google: {"array": [["1", "10"], [2, 20], [3, 30]]} | engine: {"array": [[2, 20], [3, 30]]}
fail query-data-err_na | =QUERY(In!G1,"select *",0) | google: {"error": "#N/A"} | engine: {"array": [[null]]}
fail query-data-err_div | =QUERY(In!G2,"select *",0) | google: {"error": "#DIV/0!"} | engine: {"array": [[null]]}
fail query-err | =QUERY(In!G1:G2,"select G",0) | google: {"array": [[{"error": "#N/A"}], [{"error": "#DIV/0!"}]]} | engine: {"array": [[null], [null]]}
unsupported query-headers-omitted | =QUERY(In!A1:A3,"select A") | google: {"array": [[1], [2], [3]]} | engine: {"unsupported": "query:headers_omitted"}
fail op-concat-exp | =1E+20&"" | google: "100000000000000000000" | engine: "1e+20"
fail sort-col2 | =SORT(In!A1:B4,2,-1) | google: 1 | engine: {"array": [[4, 40], [3, 30], [2, 20], [1, 10]]}
unsupported xlookup-mode-bad | =XLOOKUP(1,In!I1:I5,In!J1:J5,,0,2) | google: "a" | engine: {"unsupported": "xlookup_mode"}
```

### 완료 조건
- `python3 check/formula_oracle.py verify` → fail 0, unsupported 0(declined 2 허용). 1번(추출) 때문에 SORT 사례는 감독자가 extract를 다시 돌린 뒤에 확정된다 — 너는 extract 로직을 고치고, 그 사례들은 지금 정답 파일 기준으로는 실패해도 된다고 보고에 적는다.
- 나머지 통과 명령은 위와 같다. 기존 단언 약화 금지(구글 정답과 부딪힌 벡터만 예외, 목록 보고).

## 추가 수정 2 (감독자 재추출 뒤, 2026-11-26)
감독자가 고친 extract로 구글 원본 내보내기에서 `google_oracle.json`을 다시 뽑았다(이 파일이 정답, 고치지 않는다). verify: pass 621, fail 2, declined 2. 남은 두 건만 고친다.
1. `xlookup-return-2d` | `=XLOOKUP(1,In!I1:I5,In!I1:J5)` | 구글 `{"array":[[1,"a"]]}` | 엔진 `[[1],[3],[5],[7],[9]]`. 세로 찾기 범위에 반환 범위가 여러 열이면 찾은 **행**의 가로 배열을 돌려준다(가로 찾기 범위면 찾은 열의 세로 배열).
2. `sort-err` | `=SORT(In!G1:G2)` | 구글 `{"array":[[{"error":"#N/A"}],[{"error":"#DIV/0!"}]]}` | 엔진 `#N/A`. 추가 수정 1의 11번 끝 문장("sort-err → #N/A")은 잘못된 추출에서 나온 것이라 **철회**한다. SORT는 오류 칸을 버리지 않고 값으로 두고 정렬한다. 이 사례에서 구글 순서는 `#N/A`, `#DIV/0!`(입력 순서 그대로)이므로 오류끼리는 안정 정렬로 순서를 유지하고, 숫자·글·불리언과 섞이면 오류는 맨 뒤에 둔다.
완료: `python3 check/formula_oracle.py verify` → fail 0, unsupported 0, declined 2. 나머지 명령 통과. `google_oracle.json`을 쓰거나 고치지 않는다.

## 추가 수정 3 (실제 워크북 엄격 실행 뒤, 2026-11-26)
정답 벡터는 fail 0이다(재추출 확인). 실제 워크북 엄격 실행에서 제우스 한 탭 12칸이 틀렸고, 감독자가 원인을 찾았다: **배열을 내는 수식의 시작 칸(앵커)을 다른 수식이 칸·범위로 읽으면, 그 칸의 값(배열의 왼쪽 위) 대신 배열 객체 전체가 들어간다.** QUERY 결과(C5 앵커, H5 앵커)를 다시 `QUERY(C5:H1001, …)`가 읽을 때 C열·H열 첫 칸이 `Array`였다(종류 집계: `col C {'Array': 1, 'str': 108, …}`). 그 결과 정렬·선택이 어긋났다.
1. `FidelityContext`(와 엔진 `Context`)의 칸 읽기·범위 읽기는 수식 칸의 계산 결과가 `Array`면 그 칸 자리의 값만 돌려준다: 앵커는 `[0][0]`, 배열 수식 `ref` 범위·펼친 칸은 자기 위치 값. 배열 전체는 펼침 계산(`_spill_value`)에서만 쓴다. 범위 캐시에 `Array`가 원소로 들어가지 않게 한다.
2. 단언을 코드에 둔다: 범위 행렬 원소가 `Array`면 예외(`AssertionError`)로 끝낸다 — 조용히 넘어가지 않는다.
3. 테스트(합성 xlsx, 진입점 호출):
   - `test_fidelity_reads_anchor_cell_as_top_left` — `A1: =IFERROR(__xludf.DUMMYFUNCTION("SORT(D1:D3)"),1)`와 펼친 칸 A2·A3(COMPUTED_VALUE), `B1: =SUM(A1:A3)`, `C1: =A1*10`, 그리고 `E1: =IFERROR(__xludf.DUMMYFUNCTION("QUERY(A1:A3,""select A order by A desc"",0)"),…)`와 펼친 칸. 캐시가 맞으면 전부 match, A1 캐시만 틀리면 A1만 mismatch.
   - `test_fidelity_array_formula_anchor_read_by_other_formula` — `t="array" ref="C1:C3"` 결과를 `D1: =SUM(C1:C3)`가 읽는다.
4. 고친 뒤 감독자가 실제 워크북에 다시 돈다. 너는 실제 워크북을 읽지 않는다.
통과 명령은 위와 같고 `python3 check/formula_oracle.py verify`도 fail 0을 유지한다.

## 추가 수정 4 (2차 정답 사례 대조 뒤, 2026-11-26)
감독자가 2차 합성 사례 `examples/ax-agent/oracle/cases_v2.json`(98건)을 구글 시트로 계산해 `examples/ax-agent/oracle/google_oracle_v2.json`을 뽑았다(**정답, 고치지 않는다**). verify: pass 70, fail 16, declined 10, unsupported 2. 1차 정답(`google_oracle.json`)은 fail 0을 유지해야 한다.

### 고칠 규칙
1. **15자리 유효숫자.** 구글은 계산 결과 숫자를 유효숫자 15자리로 다룬다. `TRUNC`·`ROUNDDOWN`은 인수를 먼저 유효숫자 15자리로 반올림한 뒤 자른다(`TRUNC(4.35*100)`=435). 비교(`=`, 조건, 조회 일치)에도 같은 정규화를 쓸지는 기존 1차 정답 `0.1+0.2` 사례와 부딪히지 않게 정하고 보고한다.
2. **숫자 → 글(`&`, TO_TEXT 문맥).** 유효숫자 15자리로 반올림 후: 절댓값 ≥ 1e21이면 `1E+21` 모양(대문자 E, 지수 부호, 가수는 불필요한 0 제거), 그 밖은 지수 없이 십진 표기(`0.0000001`, `0.000001`, `9007199254740990`, `1234567890123450000`, `1000000000000000`), `-0`은 `"0"`. 기존 사례(`1/3&""` 등)가 계속 통과해야 한다.
3. **조건 글이 숫자로 읽히면 숫자 비교.** COUNTIF·COUNTIFS·SUMIF·SUMIFS에서 조건 `"5"`(연산자 없음)는 숫자 5와 같은 칸 **그리고** 앞뒤 공백·앞자리 0을 무시하고 숫자로 읽히는 글 칸(`"5"`, `"5 "`, `"05"`)과 일치한다(`COUNTIF(D1:D5,"5")`=5, D = 5, "5", "5 ", 5.0, "05"). 조건 숫자 `5`의 기존 결과(정답 통과)는 그대로.
4. **와일드카드 이스케이프.** `~*`, `~?`, `~~`는 문자 그대로. `COUNTIF(C4:C5,"x~*y")`=1.
5. **ARRAYFORMULA 안의 조건 함수 펼치기.** `ARRAYFORMULA(COUNTIF(F1:F5,F1:F5))`는 조건 인수의 원소마다 계산한 세로 배열([2,2,2,1,2] → 왼쪽 위 2). COUNTIFS·SUMIF·SUMIFS도 같다.
6. **SORT.** 결과에서 데이터의 빈 칸 줄(정렬 열이 빈 칸인 줄)을 뺀다. 오류는 가장 큰 값으로 친다: 오름차순이면 맨 뒤, 내림차순이면 맨 앞, 오류끼리는 입력 순서. 타입 순서는 정답 그대로(숫자 < 글 < 불리언, 글은 대소문자 무시·같으면 입력 순서).
7. **NA() 함수**를 지원 목록에 더한다(`#N/A`). 실제 워크북 F0 목록 밖이지만 정답 사례에 필요하고 위험이 없다.
8. **QUERY 열 타입.** 열마다 다수 타입을 정한다(빈 칸 제외 숫자·글·불리언 개수). 다수가 **글**이면 소수 타입 값은 글로 바꿔 남긴다(숫자 `1`→`"1"`, 불리언→`"TRUE"`), 빈 칸은 `""`(null 아님). 다수가 숫자면 소수 타입은 null(기존). 동률 규칙은 정답 사례에 맞춘다(`v2-q-mixed-majority`: 숫자 2·글 3 → 글).
9. **QUERY 빈 줄.** 1차의 "모든 열이 빈 줄은 버린다"를 고친다: **데이터 끝쪽의 연속된 빈 줄만** 버린다. 중간 빈 줄은 남고, 글 열이면 `""`로, 숫자 열이면 null로 정렬된다(`v2-q-null-asc`). 1차 `query-order-nulls-desc`가 계속 통과해야 한다.
10. `cmd_verify`와 테스트가 **두 정답 파일을 모두** 대조한다: `test_engine_passes_google_oracle_v2` 추가, `verify`에 인자 없으면 1차·2차를 차례로 대조하고 합계를 낸다.

### 실패 목록 (원문)
```
fail v2-sort-mixed-asc | =SORT(V!A1:A9) | google: {"array": [[1], [3], [10], ["10"], ["a"], ["b"], ["B"], [true]]} | engine: {"array": [[1], [3], [10], ["10"], ["a"], ["b"], ["B"], [true], [null]]} 
fail v2-sort-mixed-desc | =SORT(V!A1:A9,1,FALSE) | google: {"array": [[true], ["b"], ["B"], ["a"], ["10"], [10], [3], [1]]} | engine: {"array": [[null], [true], ["b"], ["B"], ["a"], ["10"], [10], [3], [1]]} 
unsupported v2-sort-with-errors | =SORT({3;1/0;1;NA();2}) | google: {"array": [[1], [2], [3], [{"error": "#DIV/0!"}], [{"error": "#N/A"}]]} | engine: {"unsupported": "function:NA"} 
unsupported v2-sort-errors-desc | =SORT({3;1/0;1;NA();2},1,FALSE) | google: {"array": [[{"error": "#DIV/0!"}], [{"error": "#N/A"}], [3], [2], [1]]} | engine: {"unsupported": "function:NA"} 
fail v2-q-null-asc | =QUERY(V!A1:A9,"select A order by A",0) | google: {"array": [[""], ["1"], ["10"], ["10"], ["3"], ["a"], ["b"], ["B"], ["TRUE"]]} | engine: {"array": [[null], [null], [null], [null], [null], ["10"], ["a"], ["b"], ["B"]]} 
fail v2-q-mixed-majority | =QUERY(V!D1:D5,"select D",0) | google: {"array": [["5"], ["5"], ["5 "], ["5"], ["05"]]} | engine: {"array": [[null], ["5"], ["5 "], [null], ["05"]]} 
unsupported v2-q-contains | =QUERY(V!K1:K5,"select K where K contains 'ap'",0) | google: "apple" | engine: {"unsupported": "query:where"} | declines
unsupported v2-q-group | =QUERY(V!F1:G5,"select F, sum(G) group by F",0) | google: {"array": [["", "sum "], ["k", 40], ["m", 70], ["z", 40]]} | engine: {"unsupported": "query:sum"} | declines
fail v2-q-not-null-num | =QUERY(V!A1:A9,"select A where A is not null",0) | google: {"array": [["3"], ["b"], ["TRUE"], ["1"], ["a"], ["B"], ["10"], ["10"]]} | engine: {"array": [["b"], ["a"], ["B"], ["10"]]} 
fail v2-num2text-2 | =1E+21&"" | google: "1E+21" | engine: "1e+21" 
fail v2-num2text-3 | =1E-7&"" | google: "0.0000001" | engine: "1e-07" 
fail v2-num2text-6 | =2^53&"" | google: "9007199254740990" | engine: "9007199254740992" 
fail v2-num2text-7 | =1E+15+0.3&"" | google: "1000000000000000" | engine: "1e+15" 
fail v2-num2text-9 | =1234567890123456789&"" | google: "1234567890123450000" | engine: "1234567890123456768" 
fail v2-num2text-10 | =0.000001&"" | google: "0.000001" | engine: "1e-06" 
fail v2-num2text-12 | =-0&"" | google: "0" | engine: "-0" 
fail v2-trunc-float | =TRUNC(4.35*100) | google: 435 | engine: 434 
fail v2-countif-text-crit | =COUNTIF(V!D1:D5,"5") | google: 5 | engine: 3 
fail v2-countif-wild-literal | =COUNTIF(V!C4:C5,"x~*y") | google: 1 | engine: 0 
fail v2-af-countif | =ARRAYFORMULA(COUNTIF(V!F1:F5,V!F1:F5)) | google: 2 | engine: 0 
unsupported v2-date-fmt-1 | =VALUE(V!H1) | google: 46352 | engine: {"unsupported": "date_text_format"} | declines
unsupported v2-date-trunc-1 | =TRUNC("2026/11/26") | google: 46352 | engine: {"unsupported": "date_text_format"} | declines
unsupported v2-date-fmt-2 | =VALUE(V!H2) | google: {"error": "#VALUE!"} | engine: {"unsupported": "date_text_format"} | declines
unsupported v2-date-trunc-2 | =TRUNC("11/26/2026") | google: {"error": "#VALUE!"} | engine: {"unsupported": "date_text_format"} | declines
unsupported v2-date-fmt-3 | =VALUE(V!H3) | google: {"error": "#VALUE!"} | engine: {"unsupported": "date_text_format"} | declines
unsupported v2-date-trunc-3 | =TRUNC("26 Nov 2026") | google: {"error": "#VALUE!"} | engine: {"unsupported": "date_text_format"} | declines
unsupported v2-date-fmt-4 | =VALUE(V!H4) | google: 46352.41667 | engine: {"unsupported": "date_text_format"} | declines
unsupported v2-date-trunc-4 | =TRUNC("2026-11-26 10:00") | google: 46352 | engine: {"unsupported": "date_text_format"} | declines
```
`declines` 표시가 있는 10건(QUERY contains·group by, 로캘 날짜 글)은 엔진이 계속 거절한다. 구글 결과는 기록으로 남는다: 이 계정 로캘에서 `2026/11/26`은 날짜, `11/26/2026`·`26 Nov 2026`은 `#VALUE!` — 로캘에 따라 달라서 추측하지 않는다는 판단의 근거다.

완료: `python3 check/formula_oracle.py verify` → 1차 fail 0·unsupported 0, 2차 fail 0·unsupported 0(declined만). 나머지 명령 통과. 정답 JSON 수정 금지.
