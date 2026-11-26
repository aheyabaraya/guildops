# V2-F2a · 길드 계산 정의, 저장, 쓸 때 다시 계산
상태: 실행(2026-11-26). 근거: `goals/v2-sheet-fidelity.md` §3 F2·§5, D58·D68·D71–D75·D80. 선행: F1c(엔진·검사기·정답 벡터).
다음: F2b(배포본에서 엔진을 어디서 돌릴지, 정지점 패킷·ax-agent 파이프라인 연결).

## 목표
1. 워크북에서 **계산 정의**(값 없음)를 결정론적으로 뽑는다: 입력 범위, 기준표, 수식 묶음, 결과 범위, 의존 그래프, 탭별 적용 가능 여부(F1 엄격 결과).
2. 계산 정의 + 입력 값을 저장하는 표를 둔다(로컬 SQLite, 원격용 SQL 파일 — 원격 적용은 하지 않는다).
3. 계산기는 F1 엔진 **하나**다(D80). 처음 적재 때 전체를 계산해 결과를 저장하고, 입력 칸이 바뀌면 그 칸에 기대는 수식만 다시 계산해 저장한다.
4. 사슬 검사: 저장된 결과 = 엔진 전체 재계산 = (처음 적재 때) 시트 캐시. 하나라도 다르면 실패.

## 읽지 않는 것 (절대)
실제 워크북, `~/Downloads`, `var/`(테스트는 임시 폴더만), 스크린샷, `.env`, 토큰. 원격 DB 접속 금지. 테스트는 합성 xlsx(테스트 안에서 `zipfile`로 생성)만.

## 건드릴 파일
- `service/calc_definition.py` (신규) — 진입점 `python3 -m service.calc_definition --game G [--out PATH] <xlsx>`(기본 출력 `var/calc-definition.json`).
- `service/calc_store.py` (신규) — SQLite 저장·읽기(표준 `sqlite3`).
- `service/calc_runtime.py` (신규) — 진입점 아래.
- `service/sheet_fidelity.py` — 계산 함수를 재사용할 수 있게 공개 함수로 꺼낸다(동작 변경 금지, 기존 테스트 그대로 통과). 필요하면 `service/formula/workbook.py`(신규)로 옮기고 검사기는 그것을 부른다.
- `schema/v07/022_sheet_calc.sql` (신규) — 원격용, 적용하지 않음. `check/check_v07_schema.py`의 목록에 추가(그 검사가 통과해야 함). `bin/guildops-v07-apply` 목록에도 추가하되 실행하지 않는다.
- `ax-agent/harness/nodes/calc_definition.schema.json` (신규), `ax-agent/check_node_output.py`의 `check_artifact`에 `calc_definition` 추가, `graph.yaml` work_unit `calc_definition`.
- 테스트: `service/test_calc_definition.py`, `service/test_calc_runtime.py` (신규), ax-agent 테스트 추가.

## 1. 계산 정의 (`calc_definition`, 값 없음)
```json
{"kind":"calc_definition","schema_version":"1","definition_hash":"…","engine_version":"…",
 "workbook":{"sha256":"…","dialect":"google_sheets|excel","game":"zeus"},
 "tabs":[{"name":"…","calc_role":"input|result|ledger|none","placement":{"cluster":"…","destination":"…"}|null,
          "adoptable":true|false,"blocked_reasons":{"missing_sheet":N,...},
          "input_ranges":["A2:D120"], "families":["f12","f13"]}],
 "families":[{"id":"f12","tab":"…","anchor":"E2","cells":"E2:E120","cell_count":119,"r1c1":"=SUMIFS(C[-2],…)","functions":["SUMIFS"],
              "kind":"normal|array|dummy|spill","depends_on_tabs":["…"]}],
 "reference_tables":[{"tab":"…","range":"$G:$H","used_by":["f12"],"role":"lookup|criteria"}],
 "results":[{"tab":"…","cells":"…","family":"f12"}],
 "graph":{"edges":N,"order_hash":"…"}}
```
- 수식 묶음 = 같은 탭에서 R1C1 정규화 글이 같은 칸들(공유 수식, 복사된 수식 모두). 묶음 id는 탭 순서·앵커 주소로 정해 결정론적이다. R1C1 정규화 때 **문자열 리터럴 내용은 정의에 넣지 않는다**: `r1c1`에서 리터럴은 `"…"`로 가리고, 리터럴 원문은 저장소·출력에 쓰지 않는다(리터럴에 이름이 들어 있을 수 있다). 계산에는 원래 수식이 필요하므로 원래 수식 글은 **값과 같은 등급**으로 다룬다(아래 저장 표에만, `var/`·DB).
- 기준표 = 묶음이 절대 참조(`$`)로 읽는 입력 범위 중 조회(VLOOKUP·XLOOKUP 범위)·조건(COUNTIF류 범위) 자리. 등급표·세율표가 여기로 잡힌다(D73).
- `adoptable` = F1 `--strict` 기준으로 그 탭의 수식 칸이 모두 검증(틀림·미지원·비교 불가 0)되고, 그 탭이 기대는 탭도 모두 `adoptable`. 아니면 거짓이고 이유를 단다(D75: 원본 보기만).
- `definition_hash` = 값·리터럴 없는 정의 본문(이 해시 자신 제외)의 정렬 JSON sha256. 같은 워크북은 같은 해시.

## 2. 저장 (`service/calc_store.py`, SQLite)
표(로컬 파일 경로는 인자, 기본 `var/calc.sqlite`):
- `calc_definitions(id integer pk, guild text, definition_hash text unique, definition_json text, confirmed_by text null, confirmed_at text null, created_at text)` — 확인 전에는 결과를 "적용됨"으로 내지 않는다.
- `calc_formulas(definition_id, tab, addr, family_id, formula_text)` — 원래 수식(리터럴 포함). 값 등급.
- `calc_inputs(definition_id, tab, row, col, kind, num, txt)` — `kind ∈ number,text,bool,error,blank`. 값.
- `calc_results(definition_id, tab, row, col, kind, num, txt, status)` — 엔진 결과. `status ∈ match,spill_of,display_only,unsupported,…`(F1 상태), 처음 적재 때 시트 캐시와 비교한 결과.
- `calc_input_log(id pk, definition_id, tab, row, col, old_kind, old_num, old_txt, new_kind, new_num, new_txt, actor text, created_at)` — 입력 변경 기록(정정은 덮어쓰지 않고 기록을 남긴다, D7).
SQLite와 `022_sheet_calc.sql`(Postgres, `guildops_v07` 스키마, `guild_id uuid` 테넌트 복합 키 D58, RLS 켬, anon 접근 없음, 원래 수식·입력·결과 표는 총무·승인자만 읽기 — 구성원은 서비스 바인딩된 결과만 별도 읽기 모델로, F2b)의 열 이름은 같다.

## 3. 런타임 (`service/calc_runtime.py`)
```
python3 -m service.calc_runtime load --game G --guild SLUG --db PATH <xlsx>     # 정의+수식+입력 저장, 전체 계산, 결과 저장, 시트 캐시와 비교
python3 -m service.calc_runtime confirm --guild SLUG --db PATH --hash H --actor A  # 정지점 확인 기록(사람). 해시가 다르면 거절
python3 -m service.calc_runtime set --guild SLUG --db PATH --actor A --tab T --cell B7 --value 123   # 입력 한 칸 바꾸고 기대는 수식만 재계산
python3 -m service.calc_runtime verify --guild SLUG --db PATH                  # 사슬 검사
```
- `load`: F1 엔진으로 전체 계산(검사기와 같은 함수). 결과·상태 저장. 화면 출력은 개수만(`results N, verified V, blocked B, adoptable_tabs A/T`), 값·이름 없음.
- `set`: 수식 칸이나 없는 탭·범위 밖 칸을 바꾸려 하면 거절(입력 칸만). 값 타입은 숫자로 읽히면 숫자, `TRUE/FALSE`는 불리언, 그 밖은 글. **의존 그래프로 영향받는 수식만** 다시 계산해 그 결과만 갱신한다. 재계산 칸 수를 출력한다(`recomputed K`). 바뀐 입력은 `calc_input_log`에 남긴다. `confirm` 전 정의에 대한 `set`은 허용하되 결과는 미확인 상태다.
- `verify`: (a) 저장된 결과 전부 = 저장된 입력으로 엔진 **전체** 재계산 결과(값·타입 일치, `fidelity_match` 규칙), (b) 처음 적재의 시트 캐시 비교 상태가 저장된 그대로, (c) `adoptable` 탭에는 막힌 칸이 0. 하나라도 어긋나면 종료 코드 1과 어긋난 칸 수·주소(값 없이).
- 증분 재계산은 전체 재계산과 **항상 같아야** 한다: `set` 직후 내부적으로 영향 범위만 계산하지만, 테스트는 매번 전체 재계산과 비교한다.

## 4. 스키마·검사
- `calc_definition.schema.json` + `check_artifact("calc_definition", doc)`: 금지 키(`value`, `values`, `formula`, `formula_text`, `text`, `amount`, `nickname`, `cells_values`, `cached`, `computed`, `literal`) — 단, `cells`(범위 주소 글)와 `r1c1`(리터럴 가린 글)은 허용한다. `r1c1`에 가리지 않은 문자열 리터럴(`"…"` 아닌 `"x"`)이 있으면 거부.

## 완료 조건 (나쁜 경우를 실패시키는 테스트, 진입점 호출)
`service/test_calc_definition.py`
- `test_definition_groups_copied_formulas_into_families` — 같은 R1C1 수식 3칸(공유·복사 섞음) → 묶음 1개 `cell_count` 3.
- `test_definition_marks_reference_tables` — `VLOOKUP(A2,$G:$H,2,FALSE)` 묶음 → `$G:$H`가 기준표 `lookup`, `COUNTIF($C:$C,…)` → `criteria`.
- `test_definition_has_no_literals_or_values` — 리터럴·입력 값·캐시에 `SYNTH_PRIVATE_합성값`, `987654321` → 정의 JSON·화면에 없음, `check_artifact` 통과.
- `test_definition_adoptable_follows_strict` — 없는 탭을 참조하는 탭과 그 탭에 기대는 탭은 `adoptable:false`, 이유 `missing_sheet`/`depends_on_blocked`. 깨끗한 탭은 참.
- `test_definition_hash_is_deterministic`.
`service/test_calc_runtime.py`
- `test_load_stores_results_matching_sheet_cache` — 캐시가 맞는 합성 워크북 → 결과 저장, verify 통과.
- `test_set_recomputes_only_dependents_and_equals_full` — 입력 하나 바꾸면 `recomputed`가 의존 칸 수와 같고(독립 칸은 다시 계산하지 않음), 저장 결과 = 전체 재계산.
- `test_set_chain_through_lookup_and_criteria` — 기준표 값(등급표)을 바꾸면 그 표를 VLOOKUP·SUMIFS로 읽는 묶음이 모두 바뀐다.
- `test_set_rejects_formula_cell_and_unknown_tab`.
- `test_set_logs_old_and_new` — 정정 기록이 남고 이전 기록을 덮어쓰지 않는다.
- `test_verify_detects_tampered_result` — 저장된 결과 하나를 SQL로 바꾸면 verify 종료 1, 그 주소 보고.
- `test_confirm_requires_matching_hash`.
- `test_runtime_uses_same_engine_as_fidelity` — 런타임 결과와 `sheet_fidelity` 엔진 결과가 같은 합성 워크북에서 칸마다 같다(구글 방언 빈 결과·펼친 칸·오류 글 포함).
- `test_runtime_performance_20k` — 합성 2만 수식 칸 load 60초 이내, 입력 한 칸 `set`(의존 100칸) 2초 이내.
- ax-agent: `test_calc_definition_artifact_rejects_literal`, `test_graph_has_calc_definition_work_unit`.

통과 명령:
```
python3 -m unittest service.test_calc_definition service.test_calc_runtime service.test_formula_engine service.test_sheet_fidelity service.test_sheet_inventory service.test_formula_oracle
python3 -m unittest discover -s ax-agent -p 'test_*.py'
python3 check/formula_oracle.py verify
python3 check/check_v07_schema.py
python3 check/check_pr_docs.py
python3 check/check_mapping_proposal.py
```

## 금지
- 실제 워크북·`var/` 읽기(테스트 임시 폴더 제외), 원격 DB 접속·SQL 적용, 외부 패키지, 모델 호출.
- 수식을 SQL로 번역하기(D80). 엔진을 두 벌 만들기.
- 금액을 AI가 정하거나 승인하기. 원장(`ledger`) 반영 — 이 플랜은 계산 결과 저장까지이고 원장 반영은 승인 경로(D16)를 따르는 별도 플랜이다.
- 정답 JSON·기존 테스트 단언 약화, 문서 수정, `VERSION`·계약·`face/`·`adapters/` 수정, 커밋·푸시.

## 추가 수정 1 (감독자 실제 워크북 검증 뒤, 2026-11-26)
테스트는 통과했지만 감독자가 세 실제 워크북을 `load` → `verify` 하니 모두 **verify FAIL**(제우스 7,456칸, 로드나인 1,771칸, 히트2 166칸). 원인 진단(값 없이): 원본 `sheet_fidelity` 준비 결과와 `reconstruct_prepared` 결과를 칸마다 비교하면 입력 값·타입은 모두 같고, **수식 참조가 181칸에서 다르다**(히트2, 모두 공유 수식 자식 칸: `E6*0.2*0.5` 꼴). 저장한 수식 글을 다시 읽을 때 공유 수식 이동(dcol, drow)을 두 번 하거나 빠뜨린다. 합성 테스트에 공유 수식 자식 칸이 없어서 못 잡았다.

1. **수식 저장 왕복.** `calc_formulas.formula_text`에는 그 칸의 **실제 수식**(공유 수식이면 자식 위치로 옮긴 뒤의 A1 글, DUMMYFUNCTION이면 원문 그대로, 배열 수식이면 `ref`도 함께)을 저장하고, `reconstruct_prepared`는 그 글을 다시 옮기지 않는다. 배열 수식 범위(`array_ref`)와 칸 종류(normal/array/dummy/spill)는 열을 더해 저장한다(SQLite·`022_sheet_calc.sql` 둘 다).
   - 테스트 `test_store_round_trip_equals_original`: 공유 수식(부모+자식 여러 줄·여러 열, 절대·상대 섞임, 다른 탭 참조), 배열 수식 `ref`, DUMMYFUNCTION 앵커와 펼친 칸, 오류 글 캐시, 빈 결과가 있는 합성 워크북을 `load`하고, (a) 원본 준비 결과와 재구성 결과의 칸별 참조·입력이 같고 (b) `verify`가 PASS.
2. **빈 칸 쓰기.** 새 기록은 시트의 빈 줄에 들어간다. `set`은 알려진 탭에서 **수식 칸·펼친 칸·배열 수식 범위가 아닌 모든 칸**(빈 칸, 시트 끝 아래 새 줄 포함)을 받는다. 값 `""`(빈 글)이 아니라 `--clear`로 칸을 비울 수 있다. 이전 값이 없으면 기록의 old는 `blank`.
   - 새 줄이 시트 최대 행·열을 넘으면 그 탭의 크기를 늘리고, 전체 열·행 참조(`$C:$C`, `2:2`)를 가진 수식은 의존으로 잡는다.
   - 테스트 `test_set_fills_blank_cell_in_new_row_read_by_whole_column`(SUMIFS($C:$C,…)·COUNTIF·VLOOKUP($G:$H) 모두 갱신), `test_set_clear_cell`, `test_set_rejects_spill_and_array_region`.
3. **무작위 편집 속성 테스트.** `test_random_edits_always_equal_full_recompute`: 고정 시드로 합성 워크북(위 1번 요소 + 전체 열 조건 + 다른 탭 기준표 + QUERY/FILTER 펼침 + 그것을 다시 읽는 수식)에 편집 60번(기존 값 바꾸기, 빈 칸 채우기, 새 줄, 지우기, 숫자↔글↔불리언)을 하고, **매 편집 뒤** 저장된 모든 결과 = 저장 입력으로 엔진 전체 재계산(`verify` PASS)임을 단언한다. 실패하면 어느 편집 번호인지 메시지에 낸다.
4. **빈 입력은 저장하지 않는다.** `calc_inputs`에 `blank`를 넣지 않는다(없음 = 빈 칸). 감독자 실측 히트2 load 117초(빈 칸 22만 줄 저장). 테스트 `test_load_does_not_store_blank_inputs`, `test_runtime_performance_100k_inputs`(입력 10만 칸·병합 9천·수식 200칸 load 30초 이내, 일괄 삽입).
통과 명령은 위와 같다. 감독자가 실제 워크북으로 다시 `load`·`verify`·무작위 `set`을 돌린다.
