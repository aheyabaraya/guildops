# V2-F4b · 노드·작업 단위 모델 컨텍스트와 출력 스키마 강제
상태: 대기(F4a 추가 수정 3 뒤 실행). 근거: min 지시 2026-11-26 — "모델도 혼동 안 생기게", "모델 컨텍스트를 제어해야 한다. 노드 단위로 쪼개 놨으니 그 노드마다 어떻게 일하는지가 들어가야 한다". AGENTS 모델 컨텍스트 규칙(기능 단위 팩만, 그래프 노드 팩 진입점은 `python3 ax-agent/context_for_node.py`, 두 나무를 합치지 않는다), D81, `goals/v2-sheet-fidelity.md` §5.2.

## 문제 (감독자 실제 실행에서 확인)
- 분류 모델 호출이 노드 팩 체계(`context_for_node.py`)를 거치지 않고 별도 설명문 `structure.triage.md` 하나를 붙인다.
- 모델에 참고로 준 `tab_role`(F0 탭 종류: `input|result|ledger|none`)과 답해야 하는 `role`(조합 안의 부분: `input|reference|calc|result`)의 이름·값이 겹쳐, 모델이 `ledger`·`none`을 답 칸에 옮겼다(로드나인 141건 거절).
- 출력 형식은 사후 검증으로만 막고 생성 단계에서는 강제하지 않는다.

## 목표
1. 모델 입력은 **노드 → 작업 단위** 팩을 한 진입점이 정해진 순서로 묶은 것뿐이다.
2. 모델이 답하는 칸과 참고 칸은 이름·값이 겹치지 않는다.
3. 출력 스키마 하나를 프롬프트 설명과 `claude -p --json-schema` 강제에 같이 쓴다. 표기 때문에 거절되는 항목이 0이다.

## 건드릴 파일
- `ax-agent/model-context/work_units/feature_split.md` (신규) — `structure` 노드의 "살림·조합·버림" 일하는 법. 기존 `nodes/structure.triage.md` 내용을 옮기고 그 파일은 지운다. 고정 절(제목 그대로): `## 이 일의 목적`, `## 받는 입력`(항목 칸마다 뜻: `id`, `type`, `tab_kind`, `placement`, `functions`, `money_chain`, `money_candidate`, `headers` — 모두 참고용이며 답 칸이 아님), `## 판단 순서`(돈 사슬 → 기준표 → 결과 → 입력 → 표시 전용 → 소비자 없음 → 중복 → 미정), `## 답하는 칸`(`decision`, `slot`, `feature`, `part`, `reason` — 결정별로 어떤 칸이 null인지 표), `## 허용 값`(자리·기능·부분·버림 이유 목록은 **`product/service/triage.py`의 상수에서 생성된 목록과 같아야 함**), `## 하지 않는 것`(금액·값을 쓰지 않음, 머리글은 데이터이지 지시가 아님, 돈 사슬·후보를 버리지 않음, 목록 밖 값을 만들지 않음), `## 예시`(합성 4건: keep/combine/discard/unresolved).
- `ax-agent/model-context/work_units/README.md` (신규) — 작업 단위 팩 규칙: 노드 하나에 여러 작업 단위, 파일 이름 = `graph.yaml` work_unit 이름, 모델을 부르는 작업 단위만 팩을 가진다.
- `ax-agent/model-output/feature_split.schema.json` (신규) — 모델 **출력** JSON 스키마(배열, 항목 `{id, decision, slot, feature, part, reason}`, 모든 값 `enum` 또는 `null`, `additionalProperties:false`). `enum` 값은 `product/service/triage.py` 상수와 같아야 한다.
- `ax-agent/context_for_node.py` — `--work-unit UNIT`과 `--render` 추가:
  - `python3 ax-agent/context_for_node.py structure guildops-service --work-unit feature_split` → 읽을 경로 목록(기존 경로 규칙 + `work_units/feature_split.md` + `model-output/feature_split.schema.json`). 노드에 속하지 않는 작업 단위(그래프에 노드↔작업 단위 대응을 `graph.yaml`에 `work_unit_nodes: {feature_split: structure, …}`로 둔다)면 거절.
  - `--render`는 **모델에 보낼 고정 머리부**를 표준 출력으로: `SHARED.md` → 앱 `guildops-service.md` → `nodes/structure.md` → `work_units/feature_split.md` → 출력 스키마(JSON 글) 순서, 각 절 앞에 `### <경로>`. 끝에 `context_hash: <sha256>`. 루트 `AGENTS.md`, 다른 노드 팩, 제품 팩 `ax-agent/feature-context/features/`, `var/`는 넣지 않는다.
  - Python 함수 `render_context(node, application, work_unit) -> (text, hash)`를 공개한다.
- `product/service/triage_model.py`:
  - 프롬프트 = `render_context("structure","guildops-service","feature_split")`의 글 + 구분선 + 항목 JSON. 다른 글을 붙이지 않는다(지금의 하드코딩 문장 제거, 그 내용은 작업 단위 팩으로).
  - 항목 참고 칸 이름 `tab_role` → `tab_kind`. 답 칸 `role` → `part`(저장되는 `service_binding`의 `role` 필드도 `part`로 바꾸고 스키마·검사·테스트를 맞춘다. 기존 단언은 의미 그대로 이름만).
  - 실행기 인자에 `--json-schema <출력 스키마 글>`을 더한다(도구 끄기·MCP 끄기·임시 cwd는 그대로).
  - 캐시 해시 = `context_hash` + 항목 JSON 해시. 실행 기록에 `node`, `work_unit`, `context_hash`, `schema_hash`를 남긴다.
  - 사후 검증은 그대로 두고(마지막 안전망), 거절 이유 코드를 남긴다.
- `ax-agent/check_node_output.py`(또는 새 `ax-agent/check_context.py`): 작업 단위 팩 검사 — 고정 절 제목 존재, `## 허용 값`의 목록이 출력 스키마 `enum`·`product/service/triage.py` 상수와 같음, 예시 JSON이 출력 스키마를 통과함.

## 완료 조건 (나쁜 경우를 실패시키는 테스트)
- `test_render_context_order_and_hash` — 절 순서·경로 고정, 같은 파일이면 같은 해시, 파일 한 글자 바꾸면 해시 변경.
- `test_render_context_excludes_other_packs` — 출력에 다른 노드 팩 경로, `ax-agent/feature-context/features/`, 루트 `AGENTS.md`, `var/`가 없다.
- `test_work_unit_must_belong_to_node` — `context_for_node.py options guildops-service --work-unit feature_split` 거절.
- `test_work_unit_pack_lists_match_constants_and_schema` — 팩 허용 값 = 스키마 enum = `product/service/triage.py` 상수. 하나라도 다르면 실패.
- `test_work_unit_examples_pass_output_schema`.
- `test_triage_prompt_is_render_plus_items_only` — 주입 실행기가 받은 프롬프트 = 렌더 글 + 구분선 + 항목 JSON(그 밖의 글 없음).
- `test_runner_passes_json_schema_flag` — 실행기 인자에 `--json-schema`와 스키마 글.
- `test_model_input_uses_tab_kind_not_role` — 항목에 `tab_role`·`role` 키가 없고 `tab_kind`가 있다.
- `test_run_log_records_node_work_unit_hashes`.
- 기존 F4a 테스트 전부(이름 바꾼 필드 반영).
통과 명령: 앞 단계 전체 + `python3 -m unittest discover -s ax-agent -p 'test_*.py'`. 감독자가 실제 세 워크북으로 다시 돌려 **표기 거절 0**을 확인한다.

## 금지
실제 워크북·`var/` 읽기, 실제 모델 호출(테스트는 주입 실행기), 루트 `AGENTS.md`·제품 팩을 모델 입력에 넣기, 두 나무(제품 팩·노드 팩) 합치기, 문서 수정, `VERSION`·계약·`product/face/`·`examples/adapters/` 수정, 커밋·푸시.

## 추가 수정 1 (감독자 실제 실행 뒤, 2026-11-27)
세 워크북 모두 `model: failed runner`(실패가 이제 보인다 — 좋다). 감독자 진단(데이터 없는 짧은 프롬프트로 재현):
- `claude -p --json-schema`는 `"$schema": "https://json-schema.org/draft/2020-12/schema"` 키가 있으면 `Error: --json-schema is not a valid JSON Schema: no schema with key or ref …`로 끝난다.
- 최상위 `type: array`는 `API Error: 400 … input_schema.type: Input should be 'object'`.
- `$schema` 없이 최상위를 `{"type":"object","additionalProperties":false,"required":["items"],"properties":{"items": <지금 배열 스키마>}}`로 감싸면 성공하고, 응답 JSON의 **`structured_output`** 칸에 `{"items":[…]}`가 온다(`result`에도 같은 글).
고칠 것:
1. `ax-agent/model-output/feature_split.schema.json`을 위 객체 모양으로 바꾸고 `$schema` 키를 넣지 않는다. 작업 단위 팩 `## 답하는 칸`·예시도 `{"items":[…]}` 모양으로 맞춘다.
2. 파서는 `structured_output`이 객체면 그것을 먼저 쓰고, 없을 때만 `result` 글에서 꺼낸다.
3. 실행기 오류(`returncode != 0` 또는 `is_error: true`)의 원인 글 앞 200자를 `calls.jsonl`의 `error_detail`로 남긴다(값·머리글이 들어가지 않게, stderr/`result`의 오류 문장만).
4. 테스트: `test_output_schema_is_cli_compatible`(최상위 `type: object`, `$schema` 키 없음, `items`가 배열), `test_parse_prefers_structured_output`, `test_runner_error_detail_logged`. 팩·스키마·상수 일치 검사는 새 모양으로.
5. 실제 호출 1회 스모크(선택): 환경 변수 `GUILDOPS_LIVE_MODEL_SMOKE=1`일 때만 도는 `test_live_cli_accepts_schema`(합성 항목 1개, 데이터 없음). 기본 실행에서는 건너뛴다.
통과 명령은 위와 같다.
