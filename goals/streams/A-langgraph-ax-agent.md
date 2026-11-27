# 갈래 A · ax-agent에 LangGraph 붙이기 (D83)

브랜치 `feat/v3-a-langgraph`, worktree `../guildops-wt-a-langgraph`. 먼저 `goals/streams/README.md`(공통 규칙)를 읽는다.

## 목표
지금 감독자가 명령을 하나씩 이어 돌린 시트 분석을 **한 번 실행으로 끝나는 LangGraph 그래프**로 만든다. 모델 호출은 Anthropic API, 이후 MCP 서버로 올릴 수 있는 구조. **예시 세 시트 밖의 양식에도** 대응한다.

## 이미 있는 부품 (그대로 노드로 감싼다, 다시 만들지 않는다)
| 단계 | 진입점·모듈 | 산출물·검사 |
|---|---|---|
| 전수 조사(F0) | `service/sheet_inventory.py` | `sheet_inventory.schema.json`, `check_node_output.py --artifact sheet_inventory` |
| 검사기(F1) | `service/sheet_fidelity.py`, 엔진 `service/formula/`(구글 정답 761건 fail 0) | `fidelity_report`, `--strict` |
| 계산 정의(F2a) | `service/calc_definition.py`, `service/calc_store.py`, `service/calc_runtime.py` | `calc_definition`, 사슬 검사 `verify` |
| 분류(F4) | `service/triage.py`, `triage_headers.py`(허용 목록 가림), `triage_model.py`, `triage_vocab.py` | `service_binding`, 모델 출력 스키마 `ax-agent/model-output/feature_split.schema.json` |
| 모델 컨텍스트 | `python3 ax-agent/context_for_node.py <node> guildops-service --work-unit <unit> --render` | 노드·작업 단위 팩 |
| 검토·확정(D82) | `service/packet.py build|apply-review` | 검토 기록, `calc_runtime confirm` |
그래프 노드 순서는 `ax-agent/graph.yaml` 9노드 그대로, 정지점(검토)은 하나(`single_human_stop` → 이제 에이전트 검토 노드).

## 할 일
1. **의존성**: `langgraph`, `anthropic`을 프로젝트 가상환경(또는 min 요청대로 전역)에 설치하고 `requirements-agent.txt`에 **정확한 버전 고정**(G28). 엔진(`service/formula/`)은 외부 패키지를 쓰지 않는다.
2. **그래프**: `ax-agent/pipeline/`(신규). 상태(State) = 워크북 해시, 게임·길드, 각 노드 산출물 경로·해시, 불일치 목록, 비용. 노드 = 위 부품 호출 + `check_node_output.py` 검사. 검사 실패 시 다음 노드로 가지 않고 실패 상태로 끝(조용히 넘어가지 않음). 결정론 노드는 모델 없이, 모델 노드(분류 제안, 에이전트 검토)는 출력 해시 고정 저장·재사용.
3. **모델 호출 교체**: `triage_model.py`의 실행기를 Anthropic API 실행기로(같은 출력 스키마를 tool/structured output으로 강제, 같은 허용 목록 가림, 같은 불투명 id). `claude -p` 실행기는 로컬 대안으로 남긴다. 키는 환경 변수에서만 읽고 저장소에 두지 않는다. 호출 기록은 `model_usage_logs`(D64)와 같은 필드.
4. **에이전트 검토 노드(D82)**: 지금 감독자가 손으로 한 검토(미정 해결, 잘못된 배정 교정)를 노드로. 근거 = 가린 머리글·수식 모양(R1C1, 리터럴 가림)·의존 관계·돈 표시. 출력 = `apply-review` 검토 파일 형식. 서버 검증 통과 시 확정.
5. **오류·불일치 관리 설계(이 갈래의 핵심 추가)**: 그래프가 만나는 실패를 종류별로 분류하고 처리 규칙을 정한다. 최소: 틀린 칸, 계산 거절 함수(QUERY group by, 로캘 날짜 등), 없는 탭 참조, 미정 항목, 적용 불가 탭(원본 보기만), 모델 실패, 시트 재업로드(새 버전 비교·바뀐 탭만 재검토), 적용 뒤 서비스 입력과 시트의 어긋남(서비스 입력 우선, 시트는 이력). 각 종류 → 길드 적용 여부·사람에게 보일 문장·자동 재시도 여부. 결과는 DB에 쓸 `ingest_issues` 형식(값·이름 없음)으로. 플랫폼 화면(B)이 이 형식을 읽는다.
6. **다른 양식 대응**: 세 시트 외 양식을 위한 합성 워크북 세트(헤더 위치·병합·피벗·여러 표 한 탭·가로 표·날짜 탭 반복 등)를 만들어 그래프가 끝까지 돌고, 모르는 것은 미정·불일치로 정직하게 남기는지 테스트. 엔진 함수 밖 함수가 나오면 거절로 막히고 정답 사례 추가 절차(`check/formula_oracle.py`, 구글 드라이브 계산)를 문서화.
7. **작업 서버 뼈대**(README의 권장안): FastAPI 엔드포인트 `POST /jobs`(업로드 참조), 작업 처리기(그래프 실행), `POST /recalc`(입력 한 칸), DB 쓰기 함수. 배포는 하지 않는다. MCP 서버로 올릴 때를 위해 그래프 호출을 함수 하나로 감싼다.

## 연결 계약 (B·C가 의존)
- 입력: `{guild, game, workbook_ref(저장 위치), actor}`. 출력: DB 표 `ingest_jobs(status)`, `ingest_issues`, `calc_definitions/formulas/inputs/results`(`schema/v07/022_sheet_calc.sql`), `service_binding`.
- C(대화창)는 그래프를 함수 호출 하나로 부르고, 단계별 진행·미정·불일치를 받아 대화로 보여 준다.

## 완료 조건
- `python3 -m ax-agent.pipeline run --game G --guild S <xlsx>`(또는 같은 뜻의 진입점) 한 번으로 세 실제 워크북이 끝까지 돈다: 엄격 PASS, 사슬 검사 PASS, 분류 확정, 표기 거절 0. 결과가 지금 수동 결과와 같다(분류는 검토 기록 비교).
- 합성 다른 양식 세트에서 그래프가 실패 없이 끝나고 모르는 것은 미정·불일치로 남는다(테스트).
- 모델 프롬프트 토큰 검사 테스트(허용 어휘만).
- 기존 테스트 전부 통과.

## 진행

| 단계 | 상태 | 내용 |
|---|---|---|
| A1 의존성·그래프 | 끝(2026-11-27) | `requirements-agent.txt`(langgraph 1.2.24, anthropic 2.14.0, 전이 의존성까지 고정). 작업트리 `.venv`는 `python3.14 -m venv .venv && .venv/bin/pip install -r requirements-agent.txt`. `ax-agent/pipeline/`: `state.py`(상태), `nodes.py`(아홉 노드 = 부품 + 산출물 검사), `graph.py`(`graph.yaml` 순서, 실패 시 END), `issues.py`(오류 종류표), `models.py`(실행기 모드 none·cache·api·local), `prompt_guard.py`(허용 어휘 관문), `review.py`(패킷 해시로 저장된 검토 재사용). 진입점 `bin/ax-pipeline run|import-review|test`. 세 실제 워크북: 엄격 PASS, 사슬 PASS, 확정 해시가 수동 확정(`var/packets/g-*/confirmed-*.json`)과 같다. 제우스 약 7분. |
| A2 Anthropic API 실행기 | 끝(실제 키 호출만 남음) | `--model api` = `models.AnthropicJsonRunner`: `claude-haiku-5-5`(D61), `output_config.format` json_schema(지원 안 되는 제약은 빼고 사후 검증), effort low, 키는 환경에서만. 보내기 전 `prompt_guard`(허용 어휘·불투명 id·R1C1 탭 참조 `T<n>`). 호출 기록은 `var/ax-pipeline/<길드>/model_usage.jsonl`, 필드는 `model_usage_logs`(D64) 그대로. 오류·거절·잘림은 `model_failed`(재시도) 오류 줄, 규칙 분류가 남는다. `--model local`은 `claude -p`에 같은 관문. 가짜 클라이언트 테스트 9개(`test_models.py`). 실제 워크북 세 개 프롬프트가 관문을 통과(개수만 확인). 관문이 찾은 토크나이저 결함(`([가림])`의 가림을 낱말로 읽음)을 `service/triage_headers.py`에서 고쳤다(첫 가림 결과·캐시 해시는 그대로). 실제 키 호출은 min 크레딧 뒤. |
| A3 에이전트 검토 모델 | 끝(모델 품질은 열림) | 작업 단위 `agent_review`(노드 `human_packet`, `model-context/work_units/agent_review.md`, 출력 스키마 `model-output/agent_review.schema.json`, `check_context.py agent_review` ACCEPT). `pipeline/review_model.py`: 근거 = 가린 탭·머리글, R1C1 모양(리터럴 가림, 탭 참조 `T<n>`), 읽는 탭·읽히는 탭, 같은 탭 항목, 돈 표시. 출력은 항목마다 서버 검증 함수로 걸러 바뀐 것만 `apply-review` 파일로, 입력 해시 캐시(`var/ax-runs/review-model/`), 결과는 패킷 해시로 저장(`var/ax-runs/review/`). 실패는 `model_failed`(`review:*`), 허용 밖 제안은 `model_rejected`. 실제 세 패킷 프롬프트 관문 PASS(모양 153개 중 3개만 빠짐). 실제 확인(로컬 `claude -p`, 히트2 한 번): 탭·머리글이 모두 가려진 항목 3개를 모델이 미정으로 남겨 `needs_review`(추측 확정 없음). 수동 검토(14건 분배 조합)와는 다르다. 세 길드의 확정은 저장된 에이전트 검토로 재현한다. |
| A4 오류·불일치 관리 | 진행 | 종류표 있음. 재업로드 비교·서비스 입력 어긋남 남음. |
| A5 합성 다른 양식 | 예정 | |
| A6 작업 서버 뼈대 | 예정 | |

실행 결과·산출물은 `var/ax-pipeline/<길드>/`(원본 저장소 `var/` 링크)다. 수동 결과는 덮어쓰지 않는다. 모델 캐시는 `var/ax-runs/triage`, 저장된 검토는 `var/ax-runs/review/<packet_hash>.json`.

