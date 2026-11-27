# V2-F1a · 수식 엔진(Python)과 시트 검사기 (`sheet_fidelity`)
상태: 실행(2026-11-26). 근거: `goals/v2-sheet-fidelity.md` §3 F1, D71·D74·D75·D78, F0 결과(`wiki/findings.md` 2026-11-26 F0 항).
다음: F1b가 같은 벡터를 통과하는 JS 엔진을 만든다. 이 플랜은 Python만.

## 목표
워크북의 **입력 칸 값**(수식이 없는 칸의 저장 값)만으로 모든 수식 칸을 저장소 안 결정론적 엔진으로 **다시 계산**하고, 워크북에 저장된 결과(캐시 `<v>`)와 칸 단위로 비교한다. 결과는 개수·칸 주소·함수 이름만 쓴다.

## 읽지 않는 것 (절대)
실제 워크북(`product/service/workbook_index.py`의 `DEFAULT_FILES`), `~/Downloads`, `var/`, 실제 `*.xlsx`, 스크린샷, `.env`, 토큰. 테스트는 테스트 안에서 `zipfile`로 만든 합성 xlsx와 합성 벡터만 쓴다. 실제 워크북 실행은 감독자가 한다.

## 건드릴 파일
- `product/service/formula/__init__.py`, `product/service/formula/parser.py`, `product/service/formula/evaluate.py`, `product/service/formula/functions.py`, `product/service/formula/values.py` (신규) — 표준 라이브러리만.
- `product/service/sheet_fidelity.py` (신규) — 진입점.
- `product/service/xlsx_cells.py`는 고치지 말고, 필요한 읽기(칸 타입, 공유 문자열, 공유 수식, 배열 수식 `ref`)는 `product/service/sheet_fidelity.py` 또는 `product/service/formula/` 안에 둔다. `product/service/sheet_inventory.py`의 zip 크기 검사·DUMMYFUNCTION 처리 함수는 가져다 써도 된다(그 파일의 동작 변경 금지).
- `ax-agent/formula_vectors.json` (신규) — Python·JS 공통 테스트 벡터(합성 값).
- `ax-agent/harness/nodes/fidelity_report.schema.json` (신규), `ax-agent/check_node_output.py`의 `check_artifact`에 `fidelity_report` 종류 추가.
- `ax-agent/graph.yaml` `work_units`에 `sheet_fidelity_check` 추가.
- 테스트: `product/service/test_formula_engine.py`, `product/service/test_sheet_fidelity.py` (신규), ax-agent 테스트에 산출물 검사 2개.

## 엔진 범위 (D78: F0에서 나온 함수만)
**지원 함수:** IF, IFERROR, AND, OR, NOT, ISNUMBER, COUNTIF, COUNTIFS, COUNTA, SUM, SUMIF, SUMIFS, VLOOKUP, XLOOKUP, TRUNC, ROUNDDOWN, SUBSTITUTE, VALUE, FILTER, SORT, SEQUENCE, ARRAYFORMULA.
**표시 전용(계산하지 않음, 따로 셈):** SPARKLINE.
**미지원(계산하지 않음, 칸은 `unsupported`):** QUERY, 그리고 목록 밖 모든 함수. 미지원 함수가 들어간 칸과 그 칸을 참조하는 칸은 `unsupported`로 세고 계산 값을 만들지 않는다.

### 문법
- 숫자(지수 표기 포함), 문자열 `"..."`(`""` 이스케이프), `TRUE`/`FALSE`, 오류 리터럴(`#REF!`, `#N/A`, `#DIV/0!`, `#VALUE!`, `#NAME?`, `#NUM!`, `#NULL!`).
- 참조: `A1`, `$A$1`, `A1:B9`, `A:A`, `A:C`, `1:1`, `Sheet!A1`, `'시트 이름'!A1:B2`(`''` 이스케이프). 전체 열·행 범위는 그 시트의 실제 최대 행·열에서 자른다.
- 연산자 우선순위(엑셀): `:` 범위 → 단항 `-`/`+` → `%` → `^` → `*` `/` → `+` `-` → `&` → `=` `<>` `<` `>` `<=` `>=`. 
- 배열 상수 `{1,2;3,4}`.
- `_xlfn.`/`_xlws.`/`_xll.` 접두사는 반복해서 떼고 함수 이름은 대문자로 맞춘다.
- 이름 정의(definedName)는 지원하지 않는다 → 그 칸은 `unsupported`(이유 `defined_name`).

### 값과 형변환 (엑셀 규칙)
- 값 종류: 숫자(float), 문자열, 불리언, 오류, 빈 칸. 빈 칸은 산술에서 0, 문자열 결합에서 `""`, 비교에서 0 또는 `""`(상대 타입을 따름).
- 산술에 숫자처럼 생긴 문자열은 숫자로 바꾸고, 아니면 `#VALUE!`. 불리언은 1/0.
- 비교: 문자열 비교는 대소문자 무시. 타입 순서 숫자 < 문자열 < 불리언.
- 오류는 전파된다(IFERROR·ISNUMBER 등 예외만).
- `SUM`/`SUMIF(S)`/`COUNTA`의 범위 인수에서는 문자열·불리언을 무시(직접 인수는 형변환). `COUNTA`는 빈 칸이 아닌 것(오류 포함, `""` 수식 결과도 셈).
- 조건 문자열(COUNTIF/COUNTIFS/SUMIF/SUMIFS): `">=5"`, `"<>x"`, `"=x"`, `"x"`, 와일드카드 `*` `?` `~`, 숫자 조건은 숫자 칸만, 빈 조건 `""`는 빈 칸과 `""`.
- `VLOOKUP(v, range, col, [approx=TRUE])`: 정확 일치(FALSE/0)는 대소문자 무시, 와일드카드. 근사 일치는 정렬 가정 이진 탐색(엑셀처럼 마지막 ≤ 값). 없으면 `#N/A`, col 범위 밖 `#REF!`.
- `XLOOKUP(v, lookup, return, [if_not_found], [match_mode=0], [search_mode=1])`: match_mode 0, -1, 1, 2(와일드카드), search_mode 1, -1. 그 밖의 모드는 `unsupported`.
- `TRUNC(x,[n])`, `ROUNDDOWN(x,n)`: 0 쪽으로 자르기. 십진 오차를 피하려 `decimal.Decimal(repr(x))`로 자른다.
- `FILTER`, `SORT`, `SEQUENCE`, `ARRAYFORMULA`는 배열을 돌려준다. 칸 하나에 배열이 오면 그 칸 값은 왼쪽 위 값이고, 배열 수식(`<f t="array" ref="A1:C9">`)이면 `ref` 범위에 펼친다. 배열 산술(`A1:A9*B1:B9`)은 원소별.

## 칸 상태 (검사기)
수식 칸마다 정확히 하나:
- `match` — 다시 계산한 값 = 캐시 값.
- `mismatch` — 다르다.
- `unsupported` — 미지원 함수/이름 정의/미지원 모드가 있거나, 그런 칸을 (직간접) 참조한다. 이유 코드를 단다(`function:QUERY`, `defined_name`, `depends_on_unsupported`, `circular`, `xlookup_mode` 등).
- `display_only` — SPARKLINE.
- `uncomparable` — 캐시 값이 없다(F0의 `formula_without_cache`). 계산은 하되 비교하지 않는다.
- `spill_of` — 구글 시트 내보내기의 흘린 칸: `__xludf.DUMMYFUNCTION("""COMPUTED_VALUE""")`(리터럴 안 글이 정확히 `"COMPUTED_VALUE"`). 그 칸 값은 같은 탭에서 위쪽/왼쪽으로 가장 가까운 앵커(진짜 DUMMYFUNCTION 수식 칸)의 배열 결과에서 위치로 가져와 비교한다. 앵커를 못 찾으면 `unsupported`(이유 `spill_anchor_missing`).

### 구글 시트 DUMMYFUNCTION
- `IFERROR(__xludf.DUMMYFUNCTION("원래수식"), 캐시)` 모양은 **리터럴 안의 원래 수식**(`""`→`"`)을 파싱해 계산하고 그 결과를 그 칸 값으로 쓴다. 바깥 IFERROR의 두 번째 인수는 계산하지 않는다(시트가 남긴 캐시일 뿐).
- 원래 수식 안에 미지원 함수(QUERY 등)가 있으면 `unsupported`.

### 다른 수식 칸 참조
수식이 다른 수식 칸을 참조하면 **그 칸을 다시 계산한 값**을 쓴다(캐시를 쓰지 않는다). 순환은 `circular`. 메모이즈한다. 재귀 깊이는 반복(스택) 또는 `sys.setrecursionlimit` 상향으로 수만 칸을 견딘다.

### 비교 규칙
- 숫자: 둘 다 정수에 가까우면(|x-round(x)|<1e-9) 정수로 비교, 허용 오차 0. 아니면 `abs(a-b) <= 1e-9 * max(1, abs(a), abs(b))`.
- 문자열은 그대로 같아야 한다(대소문자 포함). 캐시 타입 `t="str"`/`s`/`inlineStr`는 문자열, `t="b"`는 불리언(`1`/`0`), `t="e"`는 오류 글, 타입 없음은 숫자.
- 계산 결과가 빈 칸이면 캐시 `0`(숫자) 또는 `""`와 같다고 본다(엑셀 표시 규칙).

## 진입점
```
python3 -m product.service.sheet_fidelity --game zeus|lordsnine|hit2 [--out PATH] <xlsx> [<xlsx> ...]
python3 -m product.service.sheet_fidelity        # 인자 없음: workbook_index.DEFAULT_FILES 세 개, 게임은 zeus, lordsnine, hit2 순
```
- 기본 `--out`은 `var/sheet-fidelity.json`. 화면 출력은 순번과 숫자만:
  `workbook 1: formula_cells N, match A, mismatch B, unsupported C, uncomparable D, display_only E, spill F, match_rate_comparable P%` 와 마지막 `cell_values_written: no`, `output: ...`.
- `match_rate_comparable` = match / (match + mismatch). 0으로 나누면 `n/a`.

## 출력 JSON (`var/sheet-fidelity.json`)
키 정렬, `ensure_ascii=False`, 시각·절대 경로 없음. `{"kind":"fidelity_report","schema_version":"1","report_hash":..., "engine_functions":[...정렬...], "workbooks":[...]}`.
워크북: `index`, `game`, `sha256`, `totals`(상태별 개수 + `formula_cells`), `by_function`(`{함수:{상태:개수}}` — 칸에 나온 함수마다), `unsupported_reasons`(`{이유:개수}`), `tabs`: 탭마다 `name`, `totals`(상태별), `fully_matched`(bool: mismatch 0, unsupported 0, 비교 가능 칸 ≥1 또는 수식 0), `mismatch_cells`(칸 주소 문자열 목록, 최대 200개, 정렬) 와 `mismatch_cells_truncated`(bool), `mismatch_by_function`(`{함수:개수}`).
**값·수식 글·캐시 값·계산 값은 어디에도 쓰지 않는다.** 칸 주소(`B12`)와 탭 이름, 함수 이름, 개수만.

## 스키마
`fidelity_report.schema.json`은 `sheet_inventory.schema.json`과 같은 작은 키워드만 쓴다. `check_artifact("fidelity_report", doc)`는 스키마 + 금지 키(`value`, `values`, `formula`, `formula_text`, `text`, `amount`, `nickname`, `cells`, `cached`, `computed`) + 개수 맵의 0 이상 정수 + `mismatch_cells` 원소가 `^[A-Z]{1,3}[0-9]{1,7}$`인지 검사한다.

## 공통 벡터 `ax-agent/formula_vectors.json`
JS 엔진(F1b)도 이 파일을 통과해야 한다. 모양:
```json
{"version":"1","sheets":{"S":{"A1":1,"A2":"x","B1":true}, "다른 탭":{...}},
 "cases":[{"id":"sum-basic","sheet":"S","formula":"=SUM(A1:A3)","expect":6}, {"id":"...","expect":{"error":"#N/A"}}, {"id":"...","expect":{"array":[[1],[2]]}}]}
```
- 지원 함수마다 정상 2건 이상 + 오류·경계 1건 이상(빈 칸, 문자열 섞인 범위, 와일드카드, 근사 VLOOKUP, XLOOKUP not_found/역방향, TRUNC 음수·소수 자리, ROUNDDOWN 부동소수 경계 `ROUNDDOWN(2.675,2)=2.67`, `0.1+0.2` 비교, 문자열 대소문자 비교, 오류 전파, 배열 산술, FILTER 결과 없음 `#CALC!`는 지원하지 않으면 그 사례를 `unsupported` 기대로). 합계 80건 이상. 값은 합성.

## 완료 조건 (나쁜 경우를 실패시키는 테스트, 진입점 호출)
`product/service/test_formula_engine.py`
- `test_formula_vectors_all_pass` — `formula_vectors.json` 전부를 공개 함수 `product.service.formula.evaluate_formula(formula, sheet, workbook_values)`로 계산해 기대와 같다.
- `test_unsupported_function_is_not_computed` — `=QUERY(A1:B2,"select A")`는 값이 아니라 `unsupported`(이유 `function:QUERY`).
- `test_operator_precedence` — `=-2^2`=4(엑셀 규칙), `=2+3*4&"x"`="14x", `=50%*2`=1.
- `test_criteria_wildcards_and_operators`, `test_vlookup_approx_and_exact`, `test_xlookup_modes`, `test_trunc_rounddown_decimal_edges`, `test_array_arithmetic_and_filter_sort_sequence`, `test_blank_coercion`, `test_error_propagation`.

`product/service/test_sheet_fidelity.py` (합성 xlsx를 만들고 `python3 -m product.service.sheet_fidelity ... --out <tmp>`를 `subprocess`로 부른다. 기대 숫자는 고정값)
- `test_fidelity_matches_when_cache_is_correct` — 합성 워크북의 모든 캐시가 맞으면 mismatch 0, `fully_matched` true.
- `test_fidelity_detects_tampered_cache` — 캐시 하나를 틀리게 넣으면 mismatch 1, 그 칸 주소가 `mismatch_cells`에 있고 `fully_matched` false.
- `test_fidelity_recomputes_chained_formulas_not_cache` — B1=A1*2, C1=B1+1에서 B1의 캐시만 틀리게 넣으면 B1은 mismatch, C1은 다시 계산한 B1을 써서 match(캐시를 믿지 않음을 증명).
- `test_fidelity_unsupported_and_dependents` — QUERY 칸과 그것을 참조하는 칸이 모두 unsupported, 이유 개수 맞음.
- `test_fidelity_uncomparable_without_cache`, `test_fidelity_display_only_sparkline`, `test_fidelity_circular_reference`.
- `test_fidelity_google_dummyfunction_and_spill` — 앵커 `=IFERROR(__xludf.DUMMYFUNCTION("FILTER(A1:A5,A1:A5>2)"),3)`와 그 아래 `=IFERROR(__xludf.DUMMYFUNCTION("""COMPUTED_VALUE"""),4)` 두 칸 → 앵커 match, 흘린 칸 상태 `spill_of`로 세고 값 비교 결과도 반영(맞으면 match 수에 넣지 않고 spill 개수로, 틀리면 mismatch). 바깥 IFERROR의 캐시 인수는 계산에 쓰지 않음을 캐시를 틀리게 넣어 증명.
- `test_fidelity_array_formula_ref_range` — `<f t="array" ref="C1:C3">`가 세 칸에 펼쳐져 비교된다.
- `test_fidelity_shared_formula_children` — 공유 수식 자식 칸이 상대 참조를 옮겨 계산된다(`B1: =A1*2` 공유 → `B2`는 `A2*2`).
- `test_fidelity_output_has_no_values` — 칸 값·수식 리터럴에 `SYNTH_PRIVATE_합성값`, 캐시 값에 `987654321`을 넣고 JSON·화면 어디에도 없음.
- `test_fidelity_is_deterministic`, `test_fidelity_output_passes_artifact_check`.
- ax-agent: `test_fidelity_artifact_rejects_value_keys`, `test_fidelity_artifact_rejects_bad_cell_address`, `test_graph_has_sheet_fidelity_work_unit`.

통과해야 하는 명령(감독자가 다시 돌린다):
```
python3 -m unittest product.service.test_formula_engine product.service.test_sheet_fidelity product.service.test_sheet_inventory
python3 -m unittest discover -s ax-agent -p 'test_*.py'
python3 check/check_pr_docs.py
python3 check/check_mapping_proposal.py
```
성능: 합성 2만 수식 칸(COUNTIF 전체 열 범위 포함)을 60초 안에 끝내야 한다 — `test_fidelity_performance_20k_cells`(시간 단언).

## 금지
- 실제 워크북·`var/`·`~/Downloads` 읽기·실행. 외부 패키지(openpyxl, formulas, pycel 등).
- AI·모델 호출. 계산은 모두 결정론적 코드.
- `VERSION`, 계약 JSON, `schema/`, `product/face/`, `examples/adapters/`, 기존 노드 스키마, `product/service/sheet_inventory.py`의 동작 변경.
- 기존 테스트 단언 약화. 문서(`NEXT.md`, `STATUS.md`, `wiki/`, `wiki/sources/docs/`, `CHANGELOG.md`) 수정 — 감독자가 한다.
- 커밋·푸시.

## 추가 수정 1 (감독자 검증 뒤, 2026-11-26)
첫 구현은 완료 조건을 통과했다. 세 실제 워크북(감독자 로컬 실행, 개수만)에서 틀린 칸의 원인을 모양으로 갈랐고, 아래 네 규칙을 임시 패치로 넣자 제우스 틀린 칸 1,610→0, 로드나인 5,597→1, 히트2 0이 되었다. 세 워크북 모두 구글 시트 내보내기(`docProps/app.xml` 없음)다. 이 규칙을 엔진·검사기에 정식으로 넣는다. 기존 코드·테스트를 유지하고 단언을 약하게 바꾸지 않는다. 벡터 기대값이 아래 규칙과 부딪히면 그 벡터를 고치고 어떤 id를 바꿨는지 보고한다.

1. **빈 칸으로 찾기는 일치하지 않는다.** `VLOOKUP`(정확 일치), `XLOOKUP`(match_mode 0·2)에서 찾을 값이 빈 칸이면 범위 안의 빈 칸과 일치시키지 않고 `#N/A`(XLOOKUP은 if_not_found가 있으면 그것)다. 원인: `iferror(if(vlookup(B1,$G:$H,2,false)="…",…),…)`에서 B가 빈 줄 5,595칸. 벡터 `vlookup-blank-key-na`, `xlookup-blank-key-not-found`. 근사 일치는 지금 그대로 둔다.
2. **빈 칸을 조건으로 주면 아무것도 세지 않는다.** `COUNTIF`·`COUNTIFS`·`SUMIF`·`SUMIFS`에서 조건 인수가 **빈 칸 참조**(값이 빈 칸)면 어떤 칸과도 일치하지 않는다(결과 0). 문자열 리터럴 `""` 조건은 지금 규칙(빈 칸과 `""`) 그대로. 원인: `5*countifs('T'!$C:$C,H212)+…`에서 H가 빈 줄. 벡터 `countifs-blank-cell-criterion-zero`, `sumifs-blank-cell-criterion-zero`, `countif-empty-string-literal-counts-blanks`(기존 규칙 보존 확인).
3. **오류 값을 문자열로 내보낸 캐시.** 캐시 타입이 문자열(`t="str"`·`s`·`inlineStr`)이고 글이 오류 코드(`#DIV/0!`, `#N/A`, `#REF!`, `#VALUE!`, `#NAME?`, `#NUM!`, `#NULL!`, `#ERROR!`)와 정확히 같으면, 엔진의 같은 코드 오류와 `match`다(흘린 칸 비교도 같다). 다른 코드면 `mismatch`. 원인: `TRUNC(H5/I5*N)&"…"` 651칸과 흘린 칸 636칸, `#REF!` 3칸. 테스트 `test_fidelity_error_text_cache_matches_engine_error`(같은 코드 match, 다른 코드 mismatch, 일반 문자열 "#DIV/0" 오타는 mismatch).
4. **없는 탭 참조.** 수식이 워크북에 없는 탭 이름을 참조하면 빈 칸으로 읽지 않는다. 그 칸은 `unsupported`(이유 `missing_sheet`)이고 그 칸을 참조하는 칸은 `depends_on_unsupported`. 탭 이름 비교는 정확 일치(그 다음 대소문자 무시 일치까지는 허용, NFC 정규화). 테스트 `test_fidelity_missing_sheet_is_unsupported`.

`fidelity_report` 스키마와 `check_artifact`가 새 이유 코드를 받아들이는지 확인한다(이유 맵은 열린 개수 맵). 통과 명령은 위와 같다.
