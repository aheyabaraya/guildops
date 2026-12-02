# 갈래 A · ax-agent에 LangGraph 붙이기 (D83)

브랜치 `feat/v3-a-langgraph`, worktree `../guildops-wt-a-langgraph`. 먼저 `goals/streams/README.md`(공통 규칙)를 읽는다.

## 목표
지금 감독자가 명령을 하나씩 이어 돌린 시트 분석을 **한 번 실행으로 끝나는 LangGraph 그래프**로 만든다. 모델 호출은 Anthropic API, 이후 MCP 서버로 올릴 수 있는 구조. **예시 세 시트 밖의 양식에도** 대응한다.

## 이미 있는 부품 (그대로 노드로 감싼다, 다시 만들지 않는다)
| 단계 | 진입점·모듈 | 산출물·검사 |
|---|---|---|
| 전수 조사(F0) | `product/service/sheet_inventory.py` | `sheet_inventory.schema.json`, `check_node_output.py --artifact sheet_inventory` |
| 검사기(F1) | `product/service/sheet_fidelity.py`, 엔진 `product/service/formula/`(구글 정답 761건 fail 0) | `fidelity_report`, `--strict` |
| 계산 정의(F2a) | `product/service/calc_definition.py`, `product/service/calc_store.py`, `product/service/calc_runtime.py` | `calc_definition`, 사슬 검사 `verify` |
| 분류(F4) | `product/service/triage.py`, `triage_headers.py`(허용 목록 가림), `triage_model.py`, `triage_vocab.py` | `service_binding`, 모델 출력 스키마 `ax-agent/model-output/feature_split.schema.json` |
| 모델 컨텍스트 | `python3 ax-agent/context_for_node.py <node> guildops-service --work-unit <unit> --render` | 노드·작업 단위 팩 |
| 검토·확정(D82) | `product/service/packet.py build|apply-review` | 검토 기록, `calc_runtime confirm` |
그래프 노드 순서는 `ax-agent/graph.yaml` 9노드 그대로, 정지점(검토)은 하나(`single_human_stop` → 이제 에이전트 검토 노드).

## 할 일
1. **의존성**: `langgraph`, `anthropic`을 프로젝트 가상환경(또는 min 요청대로 전역)에 설치하고 `requirements-agent.txt`에 **정확한 버전 고정**(G28). 엔진(`product/service/formula/`)은 외부 패키지를 쓰지 않는다.
2. **그래프**: `ax-agent/pipeline/`(신규). 상태(State) = 워크북 해시, 게임·길드, 각 노드 산출물 경로·해시, 불일치 목록, 비용. 노드 = 위 부품 호출 + `check_node_output.py` 검사. 검사 실패 시 다음 노드로 가지 않고 실패 상태로 끝(조용히 넘어가지 않음). 결정론 노드는 모델 없이, 모델 노드(분류 제안, 에이전트 검토)는 출력 해시 고정 저장·재사용.
3. **모델 호출 교체**: `triage_model.py`의 실행기를 Anthropic API 실행기로(같은 출력 스키마를 tool/structured output으로 강제, 같은 허용 목록 가림, 같은 불투명 id). `claude -p` 실행기는 로컬 대안으로 남긴다. 키는 환경 변수에서만 읽고 저장소에 두지 않는다. 호출 기록은 `model_usage_logs`(D64)와 같은 필드.
4. **에이전트 검토 노드(D82)**: 지금 감독자가 손으로 한 검토(미정 해결, 잘못된 배정 교정)를 노드로. 근거 = 가린 머리글·수식 모양(R1C1, 리터럴 가림)·의존 관계·돈 표시. 출력 = `apply-review` 검토 파일 형식. 서버 검증 통과 시 확정.
5. **오류·불일치 관리 설계(이 갈래의 핵심 추가)**: 그래프가 만나는 실패를 종류별로 분류하고 처리 규칙을 정한다. 최소: 틀린 칸, 계산 거절 함수(QUERY group by, 로캘 날짜 등), 없는 탭 참조, 미정 항목, 적용 불가 탭(원본 보기만), 모델 실패, 시트 재업로드(새 버전 비교·바뀐 탭만 재검토), 적용 뒤 서비스 입력과 시트의 어긋남(서비스 입력 우선, 시트는 이력). 각 종류 → 길드 적용 여부·사람에게 보일 문장·자동 재시도 여부. 결과는 DB에 쓸 `ingest_issues` 형식(값·이름 없음)으로. 플랫폼 화면(B)이 이 형식을 읽는다.
6. **다른 양식 대응**: 세 시트 외 양식을 위한 합성 워크북 세트(헤더 위치·병합·피벗·여러 표 한 탭·가로 표·날짜 탭 반복 등)를 만들어 그래프가 끝까지 돌고, 모르는 것은 미정·불일치로 정직하게 남기는지 테스트. 엔진 함수 밖 함수가 나오면 거절로 막히고 정답 사례 추가 절차(`check/formula_oracle.py`, 구글 드라이브 계산)를 문서화.
7. **작업 서버 뼈대**(README의 권장안): FastAPI 엔드포인트 `POST /jobs`(업로드 참조), 작업 처리기(그래프 실행), `POST /recalc`(입력 한 칸), DB 쓰기 함수. 배포는 하지 않는다. MCP 서버로 올릴 때를 위해 그래프 호출을 함수 하나로 감싼다.

## 연결 계약 (B·C가 의존)

A가 지금 내는 것(2026-11-27):
- 함수: `run_pipeline({guild, game, workbook_ref, actor, model?}, on_step=fn)` → 요약 `{run_id, status(confirmed|needs_review|unchanged|failed), reupload, strict_pass, verify_pass, review_source, confirmed_hash, definition_hash, packet_hash, issues[], issue_summary, cost, node_log[]}`. `on_step(node, 요약)`은 노드마다 한 번(C 대화창의 단계 표시용).
- 작업 서버: `POST /jobs {guild, game, workbook_ref, actor}` → `202 {job_id, status:"queued"}`, `GET /jobs/{id}` → 작업 줄 + `summary` + `issues`. 표 제안 `ax-agent/jobserver/ingest_tables.sql`(`guildops_v07.ingest_jobs`, `ingest_issues`, 값·이름 없음). B가 `product/db/v07/`로 옮길 때 이 파일을 원본으로 쓰고, 원격 적용은 min이 말할 때.
- `POST /recalc {guild, tab, cell, value|clear, actor}` → `{recomputed}`.
- **전투력 열(2026-11-30, H1, SQL 046):** 실행 요약과 작업 줄 `summary`에 `power {status: found|none|ambiguous, source: rule|model, tab_index, column, header_cell, rows, values, gaps}`(이름·값·탭 이름 없음), 서비스 계획 `service_plan.json`에 `feature_inputs[{feature: combat_power, kind: column, ...같은 칸}]`, 실행 폴더 `combat_power.json`(이름·값, 로컬). 작업 줄이 `confirmed`가 되면 일꾼이 `ingest_job_store_power(job, {tab, column, header, rows[{name, cell, value, reason}]})`를 부른다. 면은 `combat_power_roster(guild, actor)`로 출처를 읽는다.
- **`POST /jobs/wake`(2026-11-30, 플랜 23):** 토큰만, 본문 없음 → `200 {ok, requeued, expired, ran[{status, fail_code}], draining}`. `ingest_requeue_stale(10)`과 `ingest_files_expire()`를 부른 뒤 대기열을 그 요청 안에서 `GUILDOPS_WAKE_DRAIN_SECONDS`(기본 780)까지 비운다. 일꾼 스레드와 잠금 하나. 저장소에 닿지 못하면 503 `store_unavailable`. 면은 작업을 쌓은 뒤(`ingest_enqueue_upload`, SQL 038)와 대기·진행 중 작업의 접수 화면을 열 때 부르고 답을 기다리지 않는다(2.5초).
- `POST /jobs/{id}/rerun-classify {actor}` → `202 {job_id, status:"queued", rerun_of}`. 작업이 `needs_review`일 때만(아니면 409 `not_waiting_for_review`), 모델 모드가 api·local일 때만(409 `model_off`), 같은 길드에 진행 중 작업이 없을 때만(409 `job_active`), 알 수 없는 작업은 404. 새 작업은 `fresh_classify=true`·`rerun_of`가 붙고 캐시를 읽지 않는다. **B가 접수 화면(B3–B6)에 붙일 버튼:** "분류 다시 실행" — 작업이 `needs_review`이고 오류 줄에 `classification_failed`(또는 `model_failed`)가 있을 때만 보인다(총무·승인자). 누르면 위 엔드포인트를 서버 간 토큰으로 부르고, 받은 `job_id`로 단계(`step`)와 상태를 다시 읽는다. 409는 `detail` 코드별 문장으로 안내한다. `GET /jobs/{id}`에 `fresh_classify`, `rerun_of`가 더해졌다.
- **lift와 DB 저장소(2026-11-28 제안):** `POST /policy/lift {guild, keys, actor, approved_by, dry_run?}`(계약은 분배 정책 계약 파일). 작업 서버 환경: `GUILDOPS_JOB_DB_DSN`(있으면 Postgres 저장소), `GUILDOPS_JOB_DB_LOCAL_ONLY=1`(로컬 DSN만 허용). B는 SQL 029b까지, A는 030–039(030 = `ingest_files`와 작업 함수). 업로드는 B가 `ingest_files`에 넣고 `ingest_jobs.workbook_ref = 'ingest_files:<id>'`로 대기열에 올린다.
- **새 기록 배치 `record_layout.json`과 `POST /records/calc`(2026-11-28 제안, min이 엔진 경로로 확정):** 한 번의 실행이 `<work_dir>/<길드>/record_layout.json`을 쓴다(시트 이름이 들어가므로 로컬 산출물, 커밋하지 않는다). 못 풀면 파일을 쓰지 않고 남은 파일을 지우며 이유만 `record_layout_proposal.json`에 둔다. 모양: `{kind:"record_layout", schema_version:"1", guild, groups:[{id, shape, content, tab_index, tab, writes[{field, tab, cell}], amounts[{tab, name_cell, amount_cell, name}], totals[{tab, cell, label}]}], default_group}`. `shape`는 둘이다: `budget_marks`(예산 칸 하나 + 줄마다 참여 입력, 기록 필드 `budget`, `mark:<이름>` 1/0, 제우스형 분배 표)와 `rate_rows`(줄마다 값 입력 하나에 수식 안 숫자가 곱해져 몫이 나옴, 기록 필드 `value:<이름>`(이름이 겹치면 `<이름>#<줄>`, 이름 칸이 없으면 `row:<줄>`), 주차 정산 탭·거래 기록). `content`는 탭 글로 가린 boss·siege·war·points·other. 기록 JSON은 `group`(어느 주 탭)·`content`(선택)와 필드를 담는다. 그룹은 `group`, 아니면 그 `content`의 유일한 그룹, 아니면 `default_group`(그룹이 하나일 때만 값이 있다)이고, 못 고르면 `group_ambiguous`로 아무것도 쓰지 않는다. `rate_rows`는 기록이 쓴 줄의 몫만 돌려준다. `default_group`이 있으면 그 그룹의 `writes`·`amounts`를 파일 맨 위에도 두어 `record_calc.apply_record`가 그대로 읽는다. 작업 서버: `GET /records/layout/{guild}` → `{default_group, groups[{id, shape, content, tab_index, tab, rows, fields[], has_total}]}`(화면이 그룹과 입력 칸 목록을 읽는다. 칸 주소 없음, id는 다시 돌리면 바뀔 수 있어 화면은 매번 읽는다, 배치가 없으면 404 `no_layout`), `POST /records/calc {guild, record, roster[이름], actor}` → `{ok, lines[{name, amount}], totals[{label, amount}], group, shape, restore[], unresolved[]}`(안 풀리면 `ok:false`, 200, 칸을 쓰지 않고 균등 분배도 하지 않는다. 이유: `no_calc_store`, `no_layout`, `group_ambiguous`, `group_unknown`, `layout_field`, `name_not_on_roster`, `amount_missing`), `POST /records/restore {guild, restore, actor}`로 반려된 기록을 되돌린다. `/policy/apply`와 `/policy/lift` 뒤의 `/records/calc`는 같은 계산 저장소의 바뀐 비율로 계산한다. 코드: `ax-agent/pipeline/record_layout.py`(배치 제안), `product/service/record_layout.py`(그룹 고르기와 쓰기). 알림: 계산 저장소는 공식이 읽는 입력만 가져 이름 열이 없어서 `amounts[].name`을 싣고 `record_calc.apply_record`가 그것을 먼저 쓴다.
- **판매 합계에서 수식 안 숫자 되짚기(2026-11-29 제안, min 승인, 브랜치 `feat/v3-a-derived-rate`) — B가 쓸 필드:** `rate_rows` 그룹에 `derived`가 붙는 건 시트가 그 수를 스스로 설명할 때뿐이다(같은 탭 손으로 적은 합계 칸 T·분배 칸 D가 `D = T × (1 − cut)`과 `수 = 자른(D ÷ 점수 합)`을 보이고 T로 다시 만든 수가 시트의 수와 같음). `GET /records/layout/{guild}` 그룹에 `accepts_total`(true면 `total`을 받음), `rate`(`derived`|`fixed`), `rate_reason`(`rate_literals`·`rate_values_empty`·`rate_no_evidence`·`rate_ambiguous`·`rate_proof_diff`, `fixed`일 때), `people_rows`(줄이 사람인지에 대한 증거일 뿐 문턱이 아님)가 더해졌다. `POST /records/calc` 기록 본문에 `total`(판매 합계, 0보다 큰 유한한 수)을 `value:<이름>`과 함께 보낸다: 서버가 `total × (1 − cut) ÷ 점수 합`을 시트의 자르는 규칙대로 계산해 승인된 lift의 입력 칸에 쓰고 엔진이 몫을 계산한다. 응답은 이제까지와 같고(`lines`, `totals`, `remainder` = 자르고 남은 길드 잔여, `restore`) `derived {total, cut_pct, pool, rate}`가 더해진다. 이 기록이 그 이벤트 전체라서 기록에 없는 줄은 0으로 쓰이고 `restore`가 그것도 되돌린다. 새 거절 이유(전부 `ok:false`, 칸을 쓰지 않음, 균등 분배 없음): `rate_unexplained`(설명 없는 그룹), `total_not_accepted`(분배 표 그룹), `rate_not_lifted`(그 수의 `/policy/lift`가 아직 승인되지 않음: 화면은 승인자에게 lift를 먼저 보인다), `bad_total`, `bad_value`, `value_sum_zero`, `no_policy`, `no_cut`, `bad_cut`, `rate_zero`. **정책:** cut은 분배 정책의 새 비율 하나다(`group: "cut"`, 키 `r<n>`, `pct` 0 이상 100 미만, 같은 cut이면 키 하나를 그룹들이 같이 쓴다, `source.kind: "derived"`, `readers`·`groups`). 바꾸는 길은 기존 `POST /policy/apply`뿐이고(승인 뒤에 부른다, 승인 전에는 시트의 값) 범위 밖은 400 `bad_percent`다. 되짚어지는 수식 안 숫자의 비율(`c<n>`)에는 `derived_by: "r<n>"`이 있고 손으로 바꾸려 하면 400 `derived_rate`다(lift 자체는 그대로 필요). SQL 035는 `group != weights`인 조절 가능 키를 `unmirrored`로 나열한다: cut도 거기 들어가며 SQL은 이를 적용하지 못한다(시트 공식 분배는 엔진 전용). 계약은 `distribution-policy.v0.2.unapproved.json`(v0.1은 그대로)이고 제안이다. 운영 규칙으로 잠그지 않았다.
- **수식 안 숫자의 증거를 계속 찾기(2026-11-29 제안, min 지시 "한 번만 풀 게 아니라 계속 풀 수 있도록", 브랜치 `feat/v3-a-rate-evidence`) — B가 쓸 것:** (1) 레이아웃 그룹 필드는 그대로다(`accepts_total`·`rate`·`rate_reason`·`people_rows`). `rate_reason`에 새 값이 올 수 있다: `rate_drift`(이전에 증명된 관계가 새 시트에서 깨짐), `rate_ambiguous`, `rate_search_limit`. (2) 이슈는 기존 `policy_unresolved`의 새 code 둘이다: `rate_unexplained`(못 푼 그룹 수, 운영 안내서에 '근거 없음'), `rate_drift`(깨진 관계 수). 모델이 켜진 실행에서 가리킴이 버려지면 `model_rejected`(code `rate_hypothesis`, 개수). (3) 모델 가리킴(작업 단위 `rate_hypothesis`)은 **기본 꺼짐**이다: 작업 서버에 `GUILDOPS_RATE_HYPOTHESIS=1`이 있을 때만 모델이 켜진 실행에서 돈다. 총무가 근거 칸을 지정하는 경로는 이 PR에 없다(min: 총무 부담이라 넣지 않음, B의 #41 브랜치에 남아 있음). 남은 그룹(시트에 근거가 없는 것)은 수가 고정값이고 `accepts_total`이 false라 판매 합계 기록은 `rate_unexplained`로 거절된다. (4) 정책: cut 비율의 `source.tab_index`는 증거가 있는 탭이다(그룹의 탭과 다를 수 있음). 계약은 `distribution-policy.v0.3.unapproved.json`(v0.1·v0.2 유지)과 증거 패턴 데이터 `rate-evidence.v1.unapproved.json`이다. 패턴·cut은 제안이고 운영 규칙으로 잠그지 않았다.
- **분배 정책(2026-11-28 제안):** `distribution_policy`의 모양·규칙·저장 위치·작업 서버 경로는 `ax-agent/feature-context/contracts/distribution-policy.v0.1.unapproved.json`(합성 예시 포함). 현재 정책 파일 `<work_dir>/<길드>/distribution_policy.json`, 실행 폴더에도 같은 이름의 사본, `run.json.policy` 요약. DB 거울(`guild_policies.split_method`·`params`)은 B가 쓴다.
- **실행 폴더와 산출물(2026-11-28 확정, B가 읽는 곳):** 한 번의 실행은 `<work_dir>/<길드>/runs/<run_id>/`(기본 `var/ax-pipeline/<길드>/runs/<run_id>/`)에 쓴다. 상태가 무엇이든(`confirmed`·`needs_review`·`unchanged`·`failed`) 아래 세 파일이 항상 있다(`failed`도 `handoff` 전에 멈췄을 뿐 같은 파일을 쓴다. 길드 id가 폴더 이름으로 안전하지 않을 때만 쓰지 않는다): `run.json`(요약), `ingest_issues.json`(`{kind:"ingest_issues", schema_version:"1", issues[]}`, 줄 모양은 아래 오류·불일치 관리), `operator_guide.json`(운영 안내서, 아래 모양)과 미리보기 `operator_guide.html`. 그 밖의 단계 산출물(`service_binding.json`, `service_plan.json`, `bundles.json` 등)은 해당 단계까지 간 실행에만 있다.
- **`run.json`의 실행 식별자:** `origin`(`job` | `cli`), `job_id`(작업 서버 작업 id, 서버를 거치지 않은 실행은 빈 글자), `rerun_of`(사람이 분류 단계를 다시 돌린 작업의 원래 작업 id, 아니면 빈 글자), `run_id`, `status`, `issue_summary.by_kind`. **"분류 다시 실행" 버튼:** `origin == "job"`이고 `job_id`가 있고 `status == "needs_review"`이며 `issue_summary.by_kind`에 `classification_failed`(또는 `model_failed`)가 있을 때만 보이고, 그 `job_id`로 `POST /jobs/{job_id}/rerun-classify`를 부른다. `origin == "cli"`인 실행은 버튼이 없다(작업이 없으므로). 작업 줄에는 이미 `run_id`가 있어 `ingest_jobs.run_id` ↔ `run.json.run_id`로도 이을 수 있다. `ax-pipeline run --job-id ID`로 직접 실행에 작업 id를 붙일 수 있다.
- 운영 안내서(D88) `operator_guide.json`: `{kind, schema_version, guild, status, headline, bundles[{bundle(members|bank|other), label, area(길드관리|은행관리|기타메모), summary, tabs[{tab_index, name, screens[], undecided, first, changed}], features[{key, screen, manage, use}]}], issues[{kind, severity, label, message, tab_index, tab_name, cells[], count, auto_retries, retry_limit(2), fix_prompt}], next_steps[]}`. 탭 이름이 들어가는 테넌트 데이터라 그 길드 안에서만 보인다. B는 시트 넣기 결과 화면을, C는 대화창 첫 안내와 `fix_prompt` 붙여 넣기를 이 형식으로 읽는다. 모습 예시는 `goals/streams/A-operator-guide-example.html`.

- 입력: `{guild, game, workbook_ref(저장 위치), actor}`. 출력: DB 표 `ingest_jobs(status)`, `ingest_issues`, `calc_definitions/rules/formulas/inputs/results`(`product/db/v07/022_sheet_calc.sql`), `service_binding`, `service_plan`.
- 계산 표(D91, B가 `022_sheet_calc.sql`로 옮길 원본은 `product/service/calc_store.py`): 분류 전에는 `calc_definitions` 한 줄(구조)만 생긴다. 확정 뒤 새 표 `calc_rules(definition_id, tab, family_id, anchor, formula_text, cells, kind normal|array1)` = 묶음당 한 줄, `calc_formulas`는 규칙에 안 맞는 칸만, `calc_inputs`는 수식이 읽는 칸만, `calc_results`는 남긴 수식 칸만. 읽는 쪽은 `list_formulas`(규칙을 칸으로 펼침)를 쓴다. 원격 적용은 min이 말할 때.
- 서비스 계획 `service_plan.json`: `{kind, schema_version, definition_hash, sheet{tabs, formula_cells, input_cells, families, functions}, keep{families, pulled_in, formula_cells, inputs, inputs_in_records, external_frozen}, dropped{...}, records[{slot, tab_index, cells}], repairs[{id, source, cells, needed_cells, target_tab_index, changed_results, status}], features[{feature, rules, results, formula_cells, inputs, inputs_in_records, records}], external[{tab_index, cell, function, provider, needed}], load{before, after}, proof{kept_cells, engine_diff, sheet_diff, cell_set_diff, from_sheet_cache, pass}}`. 값·이름 없음. `records`는 B가 기록 표(명단·참여·은행)로 넣을 범위이고, `inputs_in_records`는 계산이 그 기록을 읽는 칸 수다. 기록 표가 생기면 계산은 거기서 읽고 계산 표의 그 입력은 뺀다(다음 손).
- C(대화창)는 그래프를 함수 호출 하나로 부르고, 단계별 진행·미정·불일치를 받아 대화로 보여 준다.
- **표 열(갈래 B가 `product/db/v07/027_ingest_jobs.sql`·`026_service_binding.sql`로 정의, 2026-11-27 B가 추가):**
  - `ingest_files(id, guild_id, sha256, bytes, size_bytes, uploaded_by, uploaded_at, delete_after)` — 원본 워크북은 여기서만 읽는다(`workbook_ref` = `ingest_files.id`).
  - `ingest_jobs(id, guild_id, file_id, status ∈ queued|running|stopped_for_review|applying|done|failed|cancelled, step ~ ^[a-z_]{1,40}$, progress 0–100, error_code ~ ^[a-z_]{1,60}$, attempts, requested_by, requested_at, started_at, finished_at, worker, binding_id)`. 길드당 활성 작업 하나.
  - `ingest_issues(id, guild_id, job_id, kind ∈ wrong_cell|calc_refused|missing_tab|unresolved|source_only_tab|reupload_diff|service_sheet_drift|model_failed, feature, tab, cells(주소만), count, severity ∈ block|warn|info, guild_applies, message_code ~ ^[a-z_]{1,60}$, retry ∈ auto|manual|none, status, resolved_by, resolved_at, resolution_note)`. 값·이름 없음.
  - `service_bindings(id, guild_id, definition_id, binding_hash, binding_json, confirmed_by, confirmed_at)`와 `service_binding_items(guild_id, binding_id, item_id, tab, r1, c1, r2, c2, decision ∈ keep|combine, slot, feature, part, screen, member_visible)` — 칸 주소는 쓰는 쪽이 풀어 넣는다. `screen`은 `product/face/lib/binding/screen-map.json`으로 정한다. 로컬 적재 진입점 `python3 -m product.service.binding_store load --guild <g>`(B).
  - 작업 가져가기·갱신 함수(`for update skip locked` 등)는 A가 SQL 번호 **030–039**로 추가한다. B는 023–029를 쓴다.

## 오류·불일치 관리 (A4, 채택 전 제안)

원본: `ax-agent/pipeline/issues.py`의 `CATALOG`. 이 표와 다르면 테스트가 실패한다(`test_catalog_doc_matches_code`).

오류 줄 하나(`ingest_issues`, 값·이름 없음): `{kind, node, severity, guild_apply, retry, message, code, tab_index, cells, count}`. `tab_index`는 워크북 안 탭 순번(1부터)이고 탭 이름은 넣지 않는다. 화면(B)은 그 길드의 계산 정의(테넌트 DB)에서 순번으로 이름을 찾는다. `cells`는 A1 주소 최대 50개. `code`는 소문자 짧은 토큰. `severity=block`이 하나라도 있으면 확정하지 않는다.

| 종류 | 심각도 | 길드 적용 | 자동 재시도 | 보일 문장 |
|---|---|---|---|---|
| `wrong_cell` | block | 그 탭 원본 보기 | 아니오 | 시트에 저장된 값과 엔진 계산이 다른 칸이 있습니다. 이 탭은 적용하지 않고 원본 보기로 둡니다. |
| `rejected_function` | block | 그 탭 원본 보기 | 아니오 | 엔진이 계산하지 않는 함수가 있습니다(예: QUERY group by, 로캘 날짜). 이 탭은 원본 보기로 두고 정답 사례를 추가한 뒤 다시 검사합니다. |
| `uncomparable_cell` | block | 그 탭 원본 보기 | 아니오 | 시트에 저장된 값이 없어 엔진 계산과 비교하지 못한 칸이 있습니다. 이 탭은 원본 보기로 둡니다. |
| `missing_tab_ref` | warn | 적용 | 아니오 | 수식이 이 시트에 없는 탭을 참조합니다. 구글 시트 규칙대로 계산했고, AI가 뜻했던 탭을 고른 뒤 필요한 결과가 바뀌지 않으면 고쳐 두고, 바뀌면 승인자에게 묻습니다. |
| `external_value` | info | 적용 | 아니오 | 시트 밖에서 값을 가져오는 칸이 있습니다(외부 함수). 올린 때의 값으로 고정해 계산하고, 이후에는 정해진 곳(같이 올린 시트, 정산 기준 시각, 공개 추첨, 총무 입력)에서 값을 받습니다. |
| `view_only_tab` | warn | 그 탭 원본 보기 | 아니오 | 검사기 100% 일치 전인 탭입니다. 적용하지 않고 원본 보기로만 둡니다. |
| `unresolved_item` | block | 대기 | 아니오 | 분류가 정해지지 않은 항목이 있습니다. 에이전트 검토가 근거로 정하기 전에는 적용하지 않습니다. |
| `model_failed` | warn | 대기 | 예 | AI 분류 호출이 실패했습니다. 규칙 분류로 대신 두고, 자동으로 다시 시도합니다. |
| `classification_failed` | block | 대기 | 아니오(사람이 분류 단계를 다시 실행) | AI 분류 호출이 모든 묶음에서 실패했습니다. 규칙 분류만 남아 있어 자동으로 확정하지 않습니다. 사람이 검토하고 분류 단계를 다시 실행합니다. |
| `policy_unresolved` | warn | 적용 | 아니오 | 분배 비율의 이름이나 근거를 정하지 못했습니다. 시트 계산은 그대로이고, 총무가 비율 화면에서 정합니다. |
| `policy_text_conflict` | info | 적용 | 아니오 | 시트의 설명 글과 입력 칸의 분배 비율이 다릅니다. 입력 칸을 따르고 글은 기록으로 남깁니다. |
| `power_unresolved` | warn | 적용 안 함 | 아니오 | 시트에서 구성원 전투력 열(장비점수·스펙 같은 강함 척도)을 찾지 못했거나, 찾은 전투력 칸이 비어 있습니다. 나머지는 적용하고, 전투력은 총무가 열을 알려 주거나 사진으로 넣거나 직접 적기 전까지 비워 둡니다. |
| `labels_capped` | warn | 적용 | 아니오 | 원본 보기에 쓸 시트 글자 칸(이름·머리글)이 한도를 넘어 일부를 저장하지 않았습니다. 계산과 분배는 적용했지만, 빠진 줄의 구성원은 원본 보기에서 자기 줄을 못 찾을 수 있습니다. 쓰지 않는 탭이나 줄을 줄여 다시 올려 주세요. |
| `sibling_slot_mismatch` | block | 대기 | 아니오 | 같은 모양의 탭(날짜마다 한 장씩 만든 탭 등)이 서로 다른 자리로 나뉘었습니다. 한 종류의 기록이므로 사람이 같은 자리로 정한 뒤 적용합니다. |
| `model_rejected` | info | 대기 | 아니오 | AI 제안 일부가 허용 값 밖이라 버리고 규칙 분류를 남겼습니다. |
| `review_rejected` | block | 적용 안 함 | 아니오 | 에이전트 검토가 서버 검증을 통과하지 못했습니다. 적용하지 않습니다. |
| `review_missing` | block | 대기 | 예 | 에이전트 검토 결과가 없습니다. 검토가 끝나야 적용합니다. |
| `confirm_refused` | block | 적용 안 함 | 아니오 | 확정 조건(미정 0, 엄격 검사 통과, 산출물 검사 통과)을 채우지 못해 확정하지 않았습니다. |
| `chain_mismatch` | block | 적용 안 함 | 아니오 | 저장된 계산 결과와 엔진 전체 재계산이 다릅니다. 적용을 멈춥니다. |
| `artifact_rejected` | block | 적용 안 함 | 아니오 | 단계 산출물이 규격 검사를 통과하지 못해 다음 단계로 가지 않았습니다. |
| `workbook_unreadable` | block | 적용 안 함 | 아니오 | 올린 파일을 엑셀 통합 문서로 읽지 못했습니다. |
| `reupload_changed_tab` | info | 대기 | 아니오 | 시트를 다시 올렸습니다. 이전 확정본과 바뀐 탭만 다시 검토합니다. |
| `reupload_unchanged` | info | 적용 | 아니오 | 이전에 확정한 시트와 같은 내용입니다. 다시 적용하지 않습니다. |
| `service_input_drift` | warn | 적용 | 아니오 | 적용 뒤 서비스에서 바꾼 입력이 시트와 다릅니다. 서비스 입력을 따르고 시트는 이력으로 둡니다. |
| `suspicious_label` | warn | 적용(알림) | 아니오 | 지시문처럼 보이는 탭 이름이나 머리글이 있습니다. 그 글은 가리고 AI에게 보내지 않았습니다. 원본은 그대로 두니 총무가 확인해 주세요. |
| `unknown` | block | 적용 안 함 | 아니오 | 분류되지 않은 오류가 났습니다. 적용하지 않고 기록만 남깁니다. |

처리 규칙:
- 산출물 검사 실패(`artifact_rejected`, `workbook_unreadable`)만 그래프를 멈춘다(`failed`). 나머지는 끝까지 돌고 `needs_review`.
- 시트 재업로드: 마지막 확정과 같은 바이트면 다시 적재하지 않는다(`unchanged`, 서비스에서 바꾼 입력이 옛 시트로 돌아가지 않는다). 구조 서명(역할·입력 범위·수식 모양·항목 id)이 같은 탭은 마지막 확정 결정을 이어받고, 바뀐 탭만 검토로 간다(`reupload_changed_tab`).
- 적용 뒤 서비스 입력과 새 시트가 다르면 서비스 입력을 다시 쓰고(행위자 `service-input-carry`, 입력 변경 기록에 남음) 시트 값은 이력으로 둔다(`service_input_drift`). 그 칸이 수식이 되었으면 강제로 쓰지 않고 `code=input_lost`로 남긴다.

## 다른 양식 (A5)

합성 세트 `ax-agent/pipeline/synthetic_formats.py` 13종: 머리글이 아래에 있는 표(`header_offset`), 병합 머리글, 다른 탭을 SUMIF로 모은 요약(피벗 꼴), 한 탭 여러 표, 가로 표(날짜가 열), 날짜 탭 반복과 합계 탭, 시트 밖 값 함수(분배가 읽음, D91), 엔진 밖 함수(분배 안), 없는 탭 참조, 틀린 저장 값, 글만 있는 탭, 숨은 탭, 영어 머리글. 테스트 `test_formats.py`: 모두 아홉 노드를 실패 없이 돌고, 규칙이 모르는 항목은 미정(`unresolved_item`)으로 남아 확정을 막고, 분배가 쓰는 엔진 밖 함수·틀린 값은 확정하지 않으며, 시트 밖 값은 `external_value`로 남고 막지 않으며, 확정이면 엄격·사슬 PASS이고 막는 오류가 없다. 출력에 구성원 이름 대역 글자가 없다.

### 시트 밖 값을 읽는 함수 (D91)

IMPORTRANGE·GOOGLEFINANCE·IMPORT*·NOW·TODAY·RAND*는 엔진에 넣지 않는다. 올린 때 값으로 고정한 입력과 제공처(`product/service/calc_plan.EXTERNAL_PROVIDERS`)로 처리하고 안내서에 남긴다. 아래 절차는 그 밖의 엔진 밖 함수다.

### 엔진 밖 함수가 나오면

1. 그래프가 `rejected_function`(코드 = 미지원 이유, 탭 순번)과 `view_only_tab`을 남긴다. 그 길드는 확정되지 않고 그 탭은 원본 보기다(D71·D75).
2. 실제 시트를 쓰지 않고 그 함수의 합성 사례를 새 사례 파일(`examples/ax-agent/oracle/cases_vN.json`)에 쓴다. 빈 칸·글·오류·배열 경우를 넣는다.
3. `python3 check/formula_oracle.py build --cases examples/ax-agent/oracle/cases_vN.json --out var/oracle/cases_vN.xlsx`로 사례 워크북을 만든다.
4. 그 워크북을 구글 드라이브에 구글 시트로 올려 구글이 계산하게 하고 xlsx로 내려받는다(합성 값만).
5. `python3 check/formula_oracle.py extract <내려받은.xlsx> --cases examples/ax-agent/oracle/cases_vN.json --out examples/ax-agent/oracle/google_oracle_vN.json`.
6. `product/service/formula/`에 함수를 구현하고 `python3 check/formula_oracle.py verify --oracle examples/ax-agent/oracle/google_oracle_vN.json --cases examples/ax-agent/oracle/cases_vN.json`이 fail 0일 때만 엔진 함수 목록에 넣는다(D78).
7. 그래프를 다시 돌려 그 탭이 엄격 PASS인지 본다.

## 완료 조건
- `python3 -m ax-agent.pipeline run --game G --guild S <xlsx>`(또는 같은 뜻의 진입점) 한 번으로 세 실제 워크북이 끝까지 돈다: 엄격 PASS, 사슬 검사 PASS, 분류 확정, 표기 거절 0. 결과가 지금 수동 결과와 같다(분류는 검토 기록 비교).
- 합성 다른 양식 세트에서 그래프가 실패 없이 끝나고 모르는 것은 미정·불일치로 남는다(테스트).
- 모델 프롬프트 토큰 검사 테스트(허용 어휘만).
- 기존 테스트 전부 통과.

## 진행

| 단계 | 상태 | 내용 |
|---|---|---|
| A1 의존성·그래프 | 끝(2026-11-27) | `requirements-agent.txt`(langgraph 1.2.24, anthropic 2.14.0, 전이 의존성까지 고정). 작업트리 `.venv`는 `python3.14 -m venv .venv && .venv/bin/pip install -r requirements-agent.txt`. `ax-agent/pipeline/`: `state.py`(상태), `nodes.py`(아홉 노드 = 부품 + 산출물 검사), `graph.py`(`graph.yaml` 순서, 실패 시 END), `issues.py`(오류 종류표), `models.py`(실행기 모드 none·cache·api·local), `prompt_guard.py`(허용 어휘 관문), `review.py`(패킷 해시로 저장된 검토 재사용). 진입점 `product/bin/ax-pipeline run|import-review|test`. 세 실제 워크북: 엄격 PASS, 사슬 PASS, 확정 해시가 수동 확정(`var/packets/g-*/confirmed-*.json`)과 같다. 제우스 약 7분. |
| A2 Anthropic API 실행기 | 끝(실제 키 호출만 남음) | `--model api` = `models.AnthropicJsonRunner`: `claude-haiku-5-5`(D61), `output_config.format` json_schema(지원 안 되는 제약은 빼고 사후 검증), effort low, 키는 환경에서만. 보내기 전 `prompt_guard`(허용 어휘·불투명 id·R1C1 탭 참조 `T<n>`). 호출 기록은 `var/ax-pipeline/<길드>/model_usage.jsonl`, 필드는 `model_usage_logs`(D64) 그대로. 오류·거절·잘림은 `model_failed`(재시도) 오류 줄, 규칙 분류가 남는다. `--model local`은 `claude -p`에 같은 관문. 가짜 클라이언트 테스트 9개(`test_models.py`). 실제 워크북 세 개 프롬프트가 관문을 통과(개수만 확인). 관문이 찾은 토크나이저 결함(`([가림])`의 가림을 낱말로 읽음)을 `product/service/triage_headers.py`에서 고쳤다(첫 가림 결과·캐시 해시는 그대로). 실제 키 호출은 min 크레딧 뒤. |
| A3 에이전트 검토 모델 | 끝(모델 품질은 열림) | 작업 단위 `agent_review`(노드 `human_packet`, `ax-agent/model-context/work_units/agent_review.md`, 출력 스키마 `model-output/agent_review.schema.json`, `check_context.py agent_review` ACCEPT). `pipeline/review_model.py`: 근거 = 가린 탭·머리글, R1C1 모양(리터럴 가림, 탭 참조 `T<n>`), 읽는 탭·읽히는 탭, 같은 탭 항목, 돈 표시. 출력은 항목마다 서버 검증 함수로 걸러 바뀐 것만 `apply-review` 파일로, 입력 해시 캐시(`var/ax-runs/review-model/`), 결과는 패킷 해시로 저장(`var/ax-runs/review/`). 실패는 `model_failed`(`review:*`), 허용 밖 제안은 `model_rejected`. 실제 세 패킷 프롬프트 관문 PASS(모양 153개 중 3개만 빠짐). 실제 확인(로컬 `claude -p`, 히트2 한 번): 탭·머리글이 모두 가려진 항목 3개를 모델이 미정으로 남겨 `needs_review`(추측 확정 없음). 수동 검토(14건 분배 조합)와는 다르다. 세 길드의 확정은 저장된 에이전트 검토로 재현한다. |
| A4 오류·불일치 관리 | 끝(채택 전 제안) | 종류표 23종(D91로 `external_value`, 2026-11-28 `classification_failed`·`policy_unresolved`·`policy_text_conflict`·`sibling_slot_mismatch` 추가)과 처리 규칙은 아래 "오류·불일치 관리". `pipeline/history.py`: 마지막 확정 기록(`var/ax-pipeline/<길드>/confirmed.json`), 같은 바이트 재업로드는 다시 적재하지 않음(`unchanged`, 여섯 노드 건너뜀), 탭 구조 서명으로 바뀐 탭만 검토, 서비스 입력 우선(`calc_runtime.cmd_set(encoded=…)`로 저장 값 그대로 다시 씀). 테스트 `test_history.py` 4개. |
| A5 합성 다른 양식 | 끝 | 아래 "다른 양식". 13종 모두 실패 없이 끝나고 모르는 것은 미정·불일치로 남는다. 엔진 밖 함수 절차 문서화. |
| A7 원문 전송(D86) | 끝 | 탭 이름·머리글은 원문(한 줄·60자), 숫자 칸·데이터 줄은 안 보냄. 관문은 모양 검사(정해진 키, 라벨 길이·줄바꿈, 그 밖 자유 글 금지, 수식 모양 탭 참조 `T<n>`). 옛 가림은 `headers_for_binding(mode="masked")`로 남김. |
| A8 묶음·병렬(D87) | 끝 | `pipeline/bundles.py`: 전수 조사 직후 1차 묶음(어댑터 배치 → 탭 이름 → 위쪽 줄 → 추정 `other`), 분류 모델은 묶음마다 병렬 호출, 분류 뒤 최종 묶음(분배 입력=참여 기록, 원본 보기는 투표 안 함) → `bundles.json`. 묶음 = 플랫폼 영역(길드관리·은행관리·기타메모). |
| A9 자동 처리 2회(D88) | 끝 | 분류 모델 실패는 묶음마다 최대 2번 더, 검토 모델은 미정·거절 항목에 피드백을 달아 최대 2번 더(시도 번호가 캐시 열쇠에 들어가 같은 답을 다시 쓰지 않음). 그 뒤는 오류 줄 + 안내서의 대화창 문장. |
| A10 운영 안내서(D88) | 끝 | `pipeline/guide.py`: `operator_guide.json`(묶음별 탭·화면·관리법·이용법, 확인할 것·자동 재시도 수·대화창에 붙여 넣을 문장, 다음 할 일) + GuildOps 면 토큰으로 그린 미리보기 HTML. 저장소 예시 `goals/streams/A-operator-guide-example.html`(합성, `product/bin/ax-pipeline example-guide`). |
| A11 모델 비교(D89) | 끝 | `claude -p`로 세 길드 확정 기록과 비교(`pipeline/compare.py`). Sonnet 5.5 높은 노력이 Opus 5.5 낮은 노력보다 낫고(정확 일치 331 vs 314/664, 돈 항목 109 vs 84/282, 비용 낮음) 기본 프로필이 됐다. 지시 보강 뒤 380/664, 돈 항목 197/282. 세 길드 모두 확정, 남은 미정 0. 표는 `wiki/findings.md`. |
| A12 서비스 계획(D91) | 끝 | 시트를 칸째 DB로 옮기지 않는다. `options`는 정의(구조)만 저장(`calc_runtime.cmd_register`), 확정 뒤 `implement`가 `product/service/calc_plan.build_plan`으로 확정 기능이 쓰는 수식 묶음과 그 위쪽, 그 수식이 읽는 빈칸 아닌 입력, 그 결과만 골라 증명(저장할 줄만으로 다시 계산 = 엔진 = 시트 저장 값) 뒤 `cmd_load_plan`으로 저장. 수식은 묶음당 규칙 한 줄(`calc_rules`, 채우기로 같은 수식이 되는 칸만, 단일 칸 배열 수식은 `array1`), 나머지는 예외 줄. 산출물 `service_plan.json`(칸 수·함수·남김/버림·기록 범위·외부 값·없는 탭 처리·적재 전후 줄 수·증명). 서비스가 읽지 않는 칸을 고치려 하면 `not_calc_input`. 검사기와 정의는 한 번 계산을 같이 쓴다(전에는 두 번). 엄격 관문은 확정 계산이 쓰는 묶음에만(`calc_plan.scoped_strict_ok`, 패킷 `strict_scope`). 세 실제 워크북: 히트2 입력 94,716 → 206, 로드나인 90,541 → 75,963(75,590은 참여·입출금 기록 범위), 제우스 106,793 → 8,639, 수식 190 → 3줄, 7,520 → 33줄, 23,694 → 3,705줄, 세 길드 증명 0건 차이. 테스트 `test_plan.py`. |
| A13 외부 값(D91) | 끝 | 시트 밖을 읽는 함수 칸은 올린 때 값으로 고정한 입력이 되고 제공처가 붙는다: IMPORTRANGE `upload_source`, GOOGLEFINANCE·IMPORT* `frozen_input`(공개 시세 자동 수집 안 함), NOW·TODAY `settlement_time`, RAND* `platform_draw`. 오류 줄 `external_value`(info)와 안내서 대화창 문장(제공처별). 그 값만 읽어 계산 못 하던 칸은 고정 값으로 계산되어 확정을 막지 않는다. 실제 세 시트는 0건. |
| A14 없는 탭 참조 처리(D91) | 끝 | 작업 단위 `missing_tab`(노드 `findings`, `ax-agent/model-context/work_units/missing_tab.md`, 출력 스키마 `model-output/missing_tab.schema.json`, `pipeline/repair.py`). 규칙 후보(이름이 가장 가깝고 열이 충분한 탭) 뒤 모델이 탭 이름·머리글·수식 모양만 보고 고른다(D86, 값 없음, 입력 해시 캐시 `var/ax-runs/missing-tab/`). 서비스 계획이 그 탭으로 바꿔 다시 계산해서 필요한 결과가 그대로면 고친 수식을 저장(`applied`), 바뀌면 바뀌는 칸 수와 함께 승인자에게(`needs_approval`), 후보가 없으면 `no_candidate`, 계산이 안 쓰면 `not_used`. 시트 수식은 사람 승인 없이 바꾸지 않는다. |
| A15 엔진 빈틈(D91) | 끝 | INDIRECT·OFFSET·이름 붙인 범위(`product/service/formula/references.py`). 합성 사례 `examples/ax-agent/oracle/cases_v5.json` 59건을 구글 드라이브 왕복으로 `google_oracle_v5.json`: v5 통과 58, 실패 0, 1건(모르는 이름)은 의도적으로 계산 안 함. v1–v4 그대로 실패 0. 의존 관계는 인자가 고정값이면 그 칸, 아니면 그 탭 전체(탭도 실행 때 정해지면 모든 탭). xlsx 읽기가 이름 정의를 읽고 저장 수식은 참조로 남긴다. 서비스 계획도 같은 읽기(`collect_read_refs`)로 남길 입력을 고른다. 계산 안 함으로 남긴 것: 상대 R1C1 글 주소, 음수 크기 OFFSET. 실제 세 시트는 이 함수 0건이라 결과 그대로(정의 해시 같음). 구글 드라이브의 합성 사례 파일 하나("guildops-formula-oracle-cases_v5 (synthetic)")는 지워도 된다. |
| A6 작업 서버 뼈대 | 끝(배포 안 함) | `ax-agent/jobserver/`: FastAPI `POST /jobs`(202, 대기열), `GET /jobs/{id}`, `POST /recalc`(입력 한 칸 → 의존 수식만 재계산, 수식 칸 거절), `GET /health`. 서버 간 토큰 `X-Job-Token`(환경 `GUILDOPS_JOB_TOKEN`, 없으면 503). 작업 처리기는 한 작업씩 `run_pipeline`을 돌리고 단계(`step`)·상태·오류 줄을 쓴다. 재시도 표시 오류는 api/local에서 한 번 다시 넣는다. 워크북 참조는 업로드 폴더(`GUILDOPS_UPLOAD_ROOT`) 안 xlsx만(밖·`..`은 `workbook_unreadable`). 저장은 로컬 SQLite(`var/ax-pipeline/jobs.sqlite`), 원격 표 제안 `ax-agent/jobserver/ingest_tables.sql`(적용 안 함). `product/bin/ax-pipeline serve`(기본 127.0.0.1:8790). `fastapi==0.165.0`, `uvicorn==0.54.0` 고정. 테스트 `test_jobserver.py` 6개. |
| A16 `main` 맞추기 | 끝(2026-11-28) | #23 병합 뒤 `origin/main`을 merge(충돌 20개는 `main` 폴더 구조 기준), `relayout --rewrite`·`--check` PASS. 테스트: 그래프 61 + 작업 서버 8, 서비스 1128(51 skip), JS 164, 정답 v1–v5 실패 0. 실제 세 워크북 `--model cache`는 이동이 팩 경로 글을 바꿔 캐시가 빗나갔다(`wiki/findings.md` 2026-11-28). 경로 글만 바뀐 것을 확인하고 옛 답을 새 열쇠로 이은 뒤(분류 9, 없는 탭 2) 세 길드 확정·해시 같음(제우스 287초). PR #21 `main` 병합(`bd9e991`). 작업 서버 요약에 `definition_hash`·`packet_hash`. |
| A17 로컬 serve 시험 | 끝(2026-11-28) | `product/bin/ax-pipeline serve`(127.0.0.1, 임시 토큰·업로드 폴더·작업 폴더, `GUILDOPS_PIPELINE_MODEL=cache`, 이동 전 팩 글로 캐시를 맞춤). `/health` 200, 토큰 없음·틀림 401(`/jobs`·`GET /jobs`·`/recalc`). `POST /jobs` 세 개 202 → 세 길드 `confirmed`, 확정·정의 해시가 D91과 같음, 오류 줄 2·3·0, 단계 `handoff`. 소요: 제우스 293초, 로드나인 25초, 히트2 7초(캐시라 모델 호출 없음). 업로드 폴더 밖(`../`, 절대 경로) 2건 `failed`·`workbook_unreadable`, 응답에 `workbook_ref` 없음. `POST /recalc`(히트2 입력 한 칸) 200 `recomputed 1`(결과 190칸 중), 되돌림 200, 수식 칸 400 `not_input`. 서버는 내렸다. 자동 테스트로 더한 것: 심볼릭 링크로 밖을 가리키는 업로드 거절, `/recalc` 토큰, 요약 해시 키. |
| A18 실제 모델 새 호출 시험 | 끝(2026-11-28) | `--model local --profile sonnet-high`, 새 작업 폴더·빈 모델 캐시·빈 검토 저장소, 히트2 → 로드나인 → 제우스 한 번씩(재시도 없음). 세 길드 `confirmed`, 엄격·사슬 PASS, 오류 줄 0·3·2(모두 `missing_tab_ref`, 규칙 후보 없음 0·2·1), 모델 호출 4·5·5번 $0.41·$0.96·$1.39, 전체 약 62·123·583초. 저장 입력 206·75,963·8,639, 규칙 2·16·60, 증명 차이 0(D91과 같음). 분류는 D91 실행과 결정 65/65·242/258·303/341 같고 돈 항목 3/3·113/114·155/165(확정 해시는 달라짐). 일회용 로컬 Postgres에 넣고 다시 꺼내 사슬 검사 PASS. 서버에 올릴 모델 컨텍스트 목록·해시 `ax-agent/jobserver/context_manifest.json`(`ax-agent/context_manifest.py --check`). 찾은 결함 하나를 고침(묶음이 모두 실패하면 재시도 수가 합쳐져 `failed`로 멈춤 → 묶음별 최대). 계약 어긋남 목록은 `wiki/findings.md` 2026-11-28 실제 모델 새 호출 시험. |
| A19 사람 검토·없는 탭 겹침·칸 수 줄임 | 끝(2026-11-28) | 모델 호출이 모든 묶음에서 실패하면 `classification_failed`(block)로 `needs_review`, 사람이 분류 단계만 다시 실행: `POST /jobs/{id}/rerun-classify`, `ax-pipeline rerun-classify --job ID`, `run --fresh-classify`(캐시 안 읽는 새 호출, D88 재시도 그대로). 없는 탭 `found` 알림이 탭별 줄과 같은 칸을 겹쳐 세던 것을 뺌. FALSE 체크박스 1,000개 이상이면 증명 가드로 저장에서 뺌(로드나인 75,963 → 12,262, 증명 차이 0). 새 호출 히트2 4번 $0.41 64.5초, 로드나인 5번 $0.98 141초(둘 다 확정). 로컬 face 두 길드 54쪽 200. 발표 자료 `goals/streams/A-ax-agent-flow-deck.html`. |
| A22 서비스 기준 분류·분배 정책 | 끝(2026-11-28, 채택 전) | 분류 팩 자리를 서비스 쓰임으로 다시 정의(지난 판매 기록 → 원본 보기). `distribution_policy` 제안(`pipeline/policy.py`, 계약 `contracts/distribution-policy.v0.1.unapproved.json`), 작업 서버 `GET /policy/{길드}`·`POST /policy/apply`, 시트 없는 길드 `template_policy`, 오류 종류 `policy_unresolved`·`policy_text_conflict`(22종). 합성 시트 실행·HTML 미리보기 `ax-pipeline example-run`, 화면 `goals/streams/screens/A-*.png`. 개수는 `wiki/findings.md` 2026-11-28 서비스 기준. |
| A23 lift·DB 업로드·사후 검사 | 끝(2026-11-28, 채택 전) | `POST /policy/lift`(수식 안 숫자를 입력 칸으로, 다른 승인자·재계산 차이 0), SQL 030(`ingest_files`·가져가기·파일·결과·다시 실행·만료, `guildops_worker`)과 Postgres 작업 저장소 `pgstore.py`(로컬 Postgres 시험), 원본 보기 탭 묶음 수정, `sibling_slot_mismatch`(오류 23종), 분류 팩에 참석 횟수 요약 표 문장, 로드나인 일치율 확인. 개수는 `wiki/findings.md` 2026-11-28 lift. |

실행 결과·산출물은 `var/ax-pipeline/<길드>/`(원본 저장소 `var/` 링크)다. 수동 결과는 덮어쓰지 않는다. 모델 캐시는 `var/ax-runs/triage`, 저장된 검토는 `var/ax-runs/review/<packet_hash>.json`.


## 세션 노트 2026-11-27 (D91 마무리)

min 지시: "모든 칸을 DB로 절대 옮기면 안된다. AI가 받고서 분석을 하고서 들어가야지." → D91 채택("지금 내가 말한 것들과 … 그대로 적용해서 ax-agent 마무리").

한 것(커밋 `5dc9c88`, `01b06da`, `297e8e0`):
- 서비스 계획(A12): 분류 전 정의만, 확정 뒤 쓰는 수식 묶음(규칙 한 줄)·읽는 입력·결과만 증명 뒤 저장.
- 외부 값(A13), 없는 탭 참조 AI 처리(A14), 엔진 INDIRECT·OFFSET·이름 범위(A15, 구글 정답 v5, 별도 작업트리 포크가 만들고 cherry-pick).
- 테스트: `product/bin/ax-pipeline test` 61 + 6, 서비스 632(46 skip), 정답 v1–v5 실패 0, `check_pr_docs` PASS.
- 설명 페이지·안내서 예시 다시 게시(claude.ai 아티팩트 NyahhYatDPMUL7WGuyUStq, HKim3gjNhcZMxXF4woUQfb).

실제 세 워크북 처음부터 끝까지(새 폴더 `var/ax-pipeline-d91`, `--model local` Sonnet 높은 노력, 저장된 검토 없이 새 AI 분석):
- 히트2: 확정, 엄격·사슬 PASS, 오류 0, 저장 입력 206·규칙 2·예외 1·결과 190, 모델 4번 약 $0.45, 약 70초.
- 로드나인: 확정, 엄격·사슬 PASS, 저장 입력 75,963·규칙 16·예외 17·결과 7,520, 없는 탭 2개는 AI가 후보 없음(`no_candidate`)으로 판단해 사람에게, 모델 5번 약 $0.96, 약 124초.
- 제우스: 확정, 엄격·사슬 PASS, 저장 입력 8,639·규칙 60·예외 3,645·결과 23,526, 없는 탭 1개는 AI가 후보 없음(`no_candidate`)으로 판단해 사람에게, 모델 6번 약 $2.65, 약 13분(전에는 약 7분: 이번엔 모델 호출과 증명 재계산이 더해짐).
- 기본 모델 캐시 `var/ax-runs`에는 가림 시절(D81) 분류 답만 있어 이번 실행은 새로 불렀다. D89 비교 때 답은 비교용 캐시에 있다.

다음 손:
1. 제우스 한 번 약 13분: 증명 재계산·계획의 의존 그래프를 줄여 Modal 시간 안에 넣기.
2. B: `calc_rules`를 `022_sheet_calc.sql`로, 기록 범위(`service_plan.records`)를 기록 표로 넣고 계산이 거기서 읽게 → 계산 표의 기록 입력 제거(로드나인 75,590칸).
3. min: Modal 준비 → 작업 서버를 요청 안 실행으로 바꿔 올리기. 원격 표 적용은 min 지시 때.
4. 정리: 구글 드라이브의 합성 정답 사례 파일 "guildops-formula-oracle-cases_v5 (synthetic)"는 지워도 됨. 포크 작업트리 `.claude/worktrees/agent-acd5825deecc15424`는 커밋이 들어왔으니 지워도 됨.
5. 남은 엔진 한계: 상대 R1C1 글 주소, 음수 크기 OFFSET은 계산 안 함으로 남김. 서비스가 다시 짠 뒤 `INDIRECT("이름")`은 이름 목록이 없어 `#REF!`가 되고 사슬 검사가 잡는다.

## 세션 노트 2026-11-28 (실제 세 워크북 재확인, 정책·lift, 녹화, 비율 비교)

**이 세션이 한 일** (모두 갈래 A, 병합은 감독 세션)
- 실제 세 워크북을 처음부터 끝까지 `--model local` Sonnet 높은 노력으로 다시 돌렸다(히트2·로드나인·제우스 확정, 엄격·사슬 PASS). 로컬 Postgres 확인과 로드나인 일치율 확인, 같은 모양 탭 사후 검사(`sibling_slot_mismatch`), 원본 보기 탭 묶음, 모델 호출이 전부 실패할 때 사람 검토 대기와 다시 분류(API·CLI).
- 분류 기준에 서비스 자리 기준을 더하고 분배 정책(`distribution_policy`)과 시트 없는 길드용 템플릿, B에 주는 계약 한 줄을 만들었다.
- 수식 안 비율 끌어올리기(lift: `calc_lift`, `POST /policy/lift`)와 SQL 030(작업 서버가 DB의 업로드 파일을 읽기), 실제 세 시트 lift(로컬 복사본, 개수·PASS/FAIL만).
- 녹화 여섯 개와 시트 기준 비교(분배 결과 칸 12·190·393·1438 모두 시트 = 저장 = 엔진). API 키가 없으면 크래시하던 것을 모델 실패로 고침.
- 길드 × 콘텐츠 비율 비교(`wiki/findings.md` 마지막 절)와 B에 줄 비율 구조·정답 사례(`examples/ax-agent/ratio_cases/ratio_cases.json`).

**병합된 PR**: #25, #30, #32, #34. **예정**: #35(이 브랜치 `feat/v3-a-recording`: 모델 실패 처리, 비교 결과, 비율 사례, 문서).

**결정과 제안** (채택 전, 사람이 채택한 것만 `wiki/decisions.md`로 올린다)
- 제안: 플랫폼 시트 공식 비율은 지금 길드당 한 벌이다. 한 길드에서 보탐·공성 비율이 다른 시트가 오면 비율 행에 콘텐츠 종류 칸을 더한다. 지금 시트 셋에는 그런 길드가 없었다.
- 제안: SQL 034는 전투력·참여 두 가중치만 옮긴다. 히트2·로드나인 비율은 전부 수식 안 숫자라 계산 저장소(작업 서버) 경로로만 적용된다. B가 그 범위를 화면에 적고, 두 키를 넘는 구조(제우스형 외)는 사례 파일로 시험한다.
- 제안: 로드나인에 바꿔도 결과가 안 변하는 수식 안 숫자 3개가 있다. B 화면에 "바뀌는 칸 수"를 보이자.
- 이전에 정한 대로 두었다: D91 보충 후보(FALSE 줄 정리)는 기록만, 입력 칸 문구 충돌은 입력 칸을 따른다.

**남은 것**
- **`record_layout.json`·`POST /records/calc` 만듦(2026-11-28~29, 브랜치 `feat/v3-a-record-layout`).** min이 보류했다가 "엔진으로 옮기기"로 다시 열었다. 시트 공식 분배는 SQL이 아니라 계산 엔진이 한다. 계약은 위 「연결 계약」, 코드는 `ax-agent/pipeline/record_layout.py`(제안)·`product/service/record_layout.py`(그룹 고르기·쓰기·되돌리기·길드별 잠금)·`ax-agent/jobserver/app.py`(`/records/calc`, `/records/restore`). 알게 된 것: 실제 세 시트의 "분배" 탭은 대부분 줄마다 값 입력 하나에 수식 안 숫자가 곱해지는 모양(`rate_rows`)이고, 예산 칸 + 참여 표시(`budget_marks`)는 제우스형 분배 표뿐이다. 계산 저장소에는 이름 열이 없어 이름을 배치에 싣는다. 제우스·로드나인은 주차 복제 탭마다 그룹이 있어 기록이 `group`으로 어느 주인지 말해야 한다. B 검토 반영: 이름 없는 줄은 막고, 몫 합이 예산을 넘으면 막고, 길드별 잠금, 제안 파일에는 이름을 넣지 않는다.
- **수식 안 숫자를 판매 합계에서 되짚기(2026-11-29, 브랜치 `feat/v3-a-derived-rate`).** min 승인. 시트가 스스로 설명하는 `rate_rows` 그룹만 `derived`를 붙이고(같은 탭의 합계·분배 칸), `POST /records/calc`가 `total`을 받아 결과값까지 엔진이 계산한다. cut은 분배 정책의 비율 하나(`group: cut`). 새 저장소·정책 파일·계산기는 없고, 수는 기존 lift 입력 칸에 쓴다. 로드나인 근거 붙음 4/8, 히트2·제우스는 미확정(`rate_literals`·`rate_no_evidence`). 계산 엔진에 `cmd_set_many`(칸 여럿을 한 번에)를 더했다: 실제 시트에서 `cmd_set` 한 번이 2~30초였다. 남은 것: B 화면(판매 합계 칸, lift 승인 흐름, cut 비율), min의 미확정 그룹 결정(위 「연결 계약」 마지막 문단과 `wiki/findings.md` 마지막 절).
- 제우스 한 번 약 13분: 증명 재계산·계획의 의존 그래프를 줄여 Modal 시간 안에 넣기.
- B가 비율 사례(`ratio_cases.json`)로 034를 길드별 구조에 맞게 고치기(전투력·참여 두 가중치만 가정 → 키 목록 일반화).
- 원격 DB 적용, 운영 이미지의 DB 접속 방식(psql 또는 psycopg)은 min 결정으로 남았다.

## 세션 노트 2026-11-30 (세션 종료·정리)

세션 "ax-agent 실제 시트 시험 (claude -p Sonnet)"과 "갈래 A: main 맞추기·문서 정리·로컬 serve·병합"은 이 노트를 남기고 보관했다. 이 세션에서 main에 들어간 것: #37(기록 배치 `record_layout.json`과 `POST /records/calc`·`/records/restore`), #38(판매 합계에서 수식 안 숫자 되짚기, 로드나인 8개 그룹 중 6개 증명), #40(근거 패턴 목록·다시 올릴 때 다시 증명해 이어받기·관계가 깨지면 `rate_drift`, 모델 가설 단계는 기본 꺼짐, 근거 칸 지정 경로는 뺌), #43(작업 서버 Modal 준비, 쓰지 않을 때 컨테이너 0개, 배포는 안 함). 원격 SQL 022–037은 감독 세션이 2026-11-29에 적용했다. 남은 A 쪽 일은 없다. 다음 손은 `NEXT.md`의 "정리(2026-11-30)"다: min의 Modal 배포, 웹 업로드 연결(작업을 쌓은 뒤 작업 서버 깨우기, `ingest_requeue_stale` 부르기), 실제 길드 QA. 채택 전 제안(되짚기 계산식·뗄 비율, "기록 = 그 주 이벤트 전체", FALSE 줄임, `psql` 대 psycopg)은 그대로 min 결정 대기다.
