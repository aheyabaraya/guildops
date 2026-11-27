# V2-F0 · 시트 전수 조사 도구 (`sheet_inventory`)
상태: 실행(2026-11-26). 근거: `goals/v2-sheet-fidelity.md` §3 F0, §5.1, D71–D75(min 채택 2026-11-26).

## 목표
워크북 한 개 이상을 받아 **값·이름·수식 글 없이 개수와 종류만** 세는 결정론적 도구를 만든다. 이 결과로 "읽지 못한 것"의 범위(함수 종류, 수식 칸 수, 서비스 자리가 없는 탭)를 잡고, F1 검사기와 계산 엔진 결정(G28)의 입력으로 쓴다.

## 읽지 않는 것 (절대)
실제 워크북(`product/service/workbook_index.py`의 `DEFAULT_FILES`), `~/Downloads`, `var/`, `*.xlsx` 파일, 스크린샷, `.env`, 토큰. 테스트는 **테스트 안에서 `zipfile`로 만든 합성 xlsx**만 쓴다. 실제 워크북 실행은 감독자가 한다.

## 건드릴 파일
- `product/service/sheet_inventory.py` (신규) — 표준 라이브러리만(`zipfile`, `xml.etree`, `hashlib`, `json`, `re`, `argparse`). openpyxl 등 외부 패키지 금지.
- `product/service/test_sheet_inventory.py` (신규)
- `ax-agent/harness/nodes/sheet_inventory.schema.json` (신규) — 기존 노드 스키마는 고치지 않는다.
- `ax-agent/check_node_output.py` — 산출물 스키마 검사 함수 하나 추가(기존 동작·단언 변경 금지).
- `ax-agent/graph.yaml` — `work_units`에 `sheet_inventory` 한 줄 추가(노드는 9개 그대로).
- `ax-agent/test_check_node_output.py` 또는 `ax-agent/test_check_session.py` — 위 두 변경의 테스트 추가.

## 진입점
```
python3 -m product.service.sheet_inventory --game zeus|lordsnine|hit2 [--out PATH] <xlsx> [<xlsx> ...]
python3 -m product.service.sheet_inventory            # 인자 없음: workbook_index.DEFAULT_FILES 세 개, 게임은 순서대로 zeus, lordsnine, hit2
```
- 기본 `--out`은 `var/sheet-inventory.json`. 파일이 없으면 `missing workbook: <순번>`으로 끝난다(경로·파일 이름 출력 금지).
- 여러 파일에 `--game`을 하나만 주면 모두 그 게임이다. `--game`을 파일 수만큼 반복해도 된다.
- 표준 출력(화면 요약)은 **순번과 숫자만**: `workbook 1: tabs N, hidden H, formula_cells M, functions F, unread_tabs K`, 마지막 줄 `cell_values_written: no`, `output: var/...`. 파일 이름·탭 이름·함수 이름도 화면에는 내지 않는다(함수 이름은 JSON에만).

## 출력 JSON (`var/sheet-inventory.json`)
키는 정렬, 들여쓰기 2, `ensure_ascii=False`. 시각·절대 경로는 넣지 않는다(결정론). 최상위:
```json
{"kind":"sheet_inventory","schema_version":"1","inventory_hash":"<sha256>","workbooks":[...]}
```
`inventory_hash` = `workbooks` 배열의 정렬 키 JSON(`separators=(",",":")`)의 sha256. 같은 파일을 두 번 돌리면 같은 값.

워크북 한 개:
- `index`(1부터), `game`, `sha256`(파일 바이트), `macro_present`(bool: `xl/vbaProject.bin` 존재)
- `totals`: 아래 탭 개수들의 합 + `tabs`, `hidden_tabs`, `very_hidden_tabs`, `defined_names`, `pivot_tables`(`xl/pivotTables/*.xml` 개수), `charts`(`xl/charts/chart*.xml` 개수), `external_links`(`xl/externalLinks/*.xml` 개수)
- `functions`: `{함수이름: 칸 수}` — 전체 합. 
- `tabs`: 탭마다
  - `name`(탭 이름 — JSON에만, `var/`에만 남음), `position`, `state`(`visible|hidden|veryHidden`)
  - `nonempty_cells`, `formula_cells`, `shared_formula_cells`(`<f t="shared">`로 수식을 물려받는 칸 포함), `array_formula_cells`(`t="array"`), `data_table_cells`(`t="dataTable"`)
  - `formula_without_cache`(수식은 있는데 `<v>`가 없거나 빈 칸)
  - `error_cells`: `{"#REF!": n, "#N/A": n, ...}` (`t="e"`의 값 종류별, 0인 것은 빼도 된다)
  - `cross_sheet_ref_cells`(수식에 `!` 참조), `external_ref_cells`(수식에 `[숫자]` 또는 `[파일]` 외부 참조)
  - `functions`: `{함수이름: 칸 수}` — 칸 하나에 같은 함수가 여러 번 나와도 그 칸은 1로 센다.
  - `merged_ranges`, `data_validations`, `conditional_formats`
  - `calc_role`: `ax-agent/calc_graph.py`의 `classify_calc_roles`로 정한 역할(`input|result|none` 등 그 함수가 내는 값). 입력으로 넘길 `tabs` 구조는 그 함수가 받는 모양에 맞추되 **칸 값 대신 숫자 여부·수식 여부만** 넘긴다. 그 함수가 값이 필요하면 값 자리에 숫자 칸은 `"0"`, 글 칸은 `"x"` 같은 자리표시만 넣는다.
  - `placement`: `ax-agent/classify_frame.py`의 `placement(game, name)` 결과에서 `cluster`, `destination`만, 없으면 `null`.
  - `unread`: `placement`가 `null`이고 `nonempty_cells > 0`이면 `true`. (서비스 자리가 없는 탭 = 읽지 못한 묶음)
- `unread_tabs`: `unread`가 참인 탭 수.

### 함수 이름 세기 규칙
- 수식 글에서 **문자열 리터럴(`"..."`, `""` 이스케이프 포함)을 먼저 지운 뒤** `[A-Z][A-Z0-9._]*\s*\(` 패턴으로 이름을 뽑는다. 대문자로 맞춘다.
- `_xlfn.`, `_xlws.`, `_xll.` 접두사는 떼고 센다(`_xlfn.FILTER` → `FILTER`). 접두사가 있었던 칸 수는 `totals.future_function_cells`로 따로 센다.
- 시트 이름 따옴표(`'탭'!A1`)와 칸 주소는 함수가 아니다.
- 공유 수식의 자식 칸(`<f t="shared" si="3"/>`, 글 없음)은 같은 `si`의 부모 수식 글로 함수를 센다.

## 안전
- zip 항목 하나의 압축 해제 크기가 200MB를 넘거나 전체가 500MB를 넘으면 열지 않고 `workbook too large: <순번>`으로 끝난다(`ZipInfo.file_size` 합으로 판단, 읽기 전에).
- xlsx가 아니면(`xl/workbook.xml` 없음) `not an xlsx: <순번>`.
- JSON·화면 어디에도 칸 값, 공유 문자열, 수식 글, 정의된 이름의 참조 범위·이름 글을 넣지 않는다. 정의된 이름은 **개수만**.

## 스키마 (`sheet_inventory.schema.json`)
`check_node_output.py`의 작은 검사기가 이해하는 키워드만 쓴다(`type`, `required`, `properties`, `additionalProperties`, `const`, `enum`, `minLength`, `minItems`, `items`). 모든 객체는 `additionalProperties: false`. `functions`·`error_cells`처럼 키가 열린 맵은 `type: object`만 두고, 검사 함수가 값이 모두 0 이상 정수인지 따로 본다.
- `check_node_output.py`에 `check_artifact(kind: str, doc: dict) -> list[str]`를 더한다. `kind == "sheet_inventory"`면 위 스키마로 검사하고, 추가로 문서 전체의 키 이름에 `value`, `values`, `formula`, `formula_text`, `text`, `amount`, `nickname`, `cells`가 있으면 거부 이유를 낸다. CLI는 `python3 ax-agent/check_node_output.py --artifact sheet_inventory <file.json>`(기존 2-인자 CLI는 그대로).

## 완료 조건 (나쁜 경우를 실패시키는 테스트, 모두 진입점 호출)
`product/service/test_sheet_inventory.py` — 합성 xlsx를 임시 폴더에 만들고 `python3 -m product.service.sheet_inventory ... --out <tmp>`를 `subprocess`로 부르거나 모듈의 공개 함수를 부른다. 기대값을 테스트 안에서 다시 계산하지 말고 고정 숫자로 단언한다.
- `test_inventory_counts_formulas_and_functions` — SUM 2칸, `_xlfn.FILTER` 1칸, `IF(SUM(..))` 1칸이면 SUM 3·IF 1·FILTER 1, `future_function_cells` 1.
- `test_inventory_shared_formula_children_count_parent_functions` — 부모 SUMIF + 자식 3칸이면 SUMIF 4, `shared_formula_cells` 4.
- `test_inventory_ignores_names_inside_string_literals` — `=IF(A1="VLOOKUP(x)",1,0)`이면 VLOOKUP 0.
- `test_inventory_counts_hidden_and_very_hidden_tabs`
- `test_inventory_counts_cross_sheet_and_external_refs`
- `test_inventory_counts_errors_and_missing_cache` — `#REF!` 2, `#N/A` 1, 캐시 없는 수식 1.
- `test_inventory_counts_names_merges_validations_cf_pivot_chart_macro`
- `test_inventory_marks_unread_tabs` — 프레임 팩에 없는 이름의 비어 있지 않은 탭은 `unread: true`, 빈 탭은 `false`, 팩에 있는 이름(팩에서 하나 골라 쓴다)은 `placement`가 있고 `false`.
- `test_inventory_output_has_no_values_or_formula_text` — 합성 칸 값·공유 문자열·수식 리터럴·정의된 이름 글에 `SYNTH_PRIVATE_합성값` 같은 표지 문자열을 넣고, JSON 파일과 표준 출력 어디에도 없음을 단언. 파일 이름(`합성길드표지.xlsx`)도 표준 출력에 없음.
- `test_inventory_is_deterministic` — 같은 파일 두 번 → `inventory_hash`와 JSON 바이트가 같다.
- `test_inventory_refuses_oversize_and_non_xlsx` — 선언 크기가 큰 항목(작은 실제 데이터로 `file_size`를 크게 만들기 어렵다면 상한을 모듈 상수로 두고 테스트에서 낮춰 부른다), xlsx 아닌 zip.
- `test_inventory_output_passes_artifact_check` — 도구 출력이 `check_artifact("sheet_inventory", doc)`를 통과.
- ax-agent 테스트: `test_artifact_check_rejects_value_keys`(탭에 `values` 키를 넣으면 거부), `test_artifact_check_rejects_negative_counts`, `test_graph_has_sheet_inventory_work_unit`(노드 9개 그대로).

통과해야 하는 명령(감독자가 다시 돌린다):
```
python3 -m unittest product.service.test_sheet_inventory
python3 -m unittest discover -s ax-agent -p 'test_*.py'
python3 ax-agent/check_session.py
python3 check/check_pr_docs.py
python3 check/check_mapping_proposal.py
```

## 금지
- 실제 워크북·`var/`·`~/Downloads` 읽기·실행. 외부 패키지 추가.
- `VERSION`, 계약 JSON, `schema/`, `product/face/`, `examples/adapters/`, 기존 노드 스키마 9개 수정.
- 기존 테스트 단언을 약하게 바꾸기. 문서(`NEXT.md`, `STATUS.md`, `wiki/`, `wiki/sources/docs/`) 수정 — 감독자가 한다.
- 커밋·푸시.

## 추가 수정 1 (감독자 검증 뒤, 2026-11-26)
첫 구현은 위 완료 조건을 통과했다. 이미 있는 코드·테스트를 유지하고 아래 세 가지만 고친다. 기존 테스트 단언은 바꾸지 않는다.
1. **겹친 접두사.** 엑셀은 `_xlfn._xlws.FILTER(`, `_xlfn._xlws.SORT(`처럼 접두사를 두 겹 붙인다. 지금 `extract_functions`는 이것을 `XLFN._XLWS.FILTER`로 센다. `_xlfn.`/`_xlws.`/`_xll.` 접두사를 **반복해서** 떼고 `FILTER`로 센다. 그 칸은 `future_function_cells`에 1로 센다. 테스트 `test_inventory_strips_stacked_future_prefixes`.
2. **구글 시트 내보내기.** 구글 시트가 xlsx로 내보낼 때 시트 전용 함수(QUERY, ARRAYFORMULA, IMPORTRANGE 등)는 `__xludf.DUMMYFUNCTION("QUERY(A:B,""select A"")")` 모양으로 원래 수식을 문자열 리터럴에 넣는다. 지금은 리터럴을 지워서 이 함수들이 빠진다.
   - `__XLUDF.DUMMYFUNCTION(` 바로 뒤의 첫 문자열 리터럴을 꺼내 `""`를 `"`로 되돌린 뒤, 그 글을 **같은 규칙(리터럴 제거 → 함수 이름 추출)**으로 다시 센다. 다른 리터럴은 지금처럼 지운다.
   - `DUMMYFUNCTION`, `__XLUDF.DUMMYFUNCTION` 자체는 함수로 세지 않는다. 그런 칸 수를 탭·`totals`의 `sheets_only_function_cells`로 센다(스키마에도 추가, 0 이상 정수).
   - 리터럴 안의 글은 여전히 출력하지 않는다(함수 이름만).
   - 테스트 `test_inventory_counts_google_sheets_dummyfunction` — `=IFERROR(__xludf.DUMMYFUNCTION("QUERY(A:B,""select A where B='SYNTH_PRIVATE_합성값'"")"),0)` 한 칸과 `=__xludf.DUMMYFUNCTION("ARRAYFORMULA(SUM(A1:A3))")` 한 칸 → QUERY 1, ARRAYFORMULA 1, SUM 1, IFERROR 1, DUMMYFUNCTION 없음, `sheets_only_function_cells` 2, JSON·화면에 표지 문자열 없음.
3. **조용한 실패 금지.** `_calc_roles`가 `calc_graph` 예외를 삼키고 모든 탭을 `none`으로 만든다. 예외가 나면 `InventoryError("calc role failed: <순번>")`으로 끝나고 종료 코드 1이다. 테스트 `test_inventory_calc_role_failure_is_visible`(모듈 함수 `inventory_workbook`을 부르고 `calc_graph` 로더를 테스트 안에서 실패하게 바꾼다).

통과 명령은 위와 같다.
