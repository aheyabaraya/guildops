# 버전

| 이름 | 값 | 파일 |
| --- | --- | --- |
| 파운데이션 | `0.2.8` | `VERSION`, `CHANGELOG.md` |
| 기준선 | GuildOps AX v0.4, 2026-11-20 | `sources/` |
| 매핑 계약 | `0.1.0-unapproved` | `contracts/mapping-proposal.v0.1.unapproved.json` |
| 컨텍스트 번들 | `guildops-context-v0.1.0-unapproved` | 같은 계약과 `model-context/MODEL_CONTEXT.md` |
| 스킬 | `source-to-schema-v0.1.0-unapproved` | `skills/source-to-schema/SKILL.md` |
| 계약 상태 | `unapproved_foundation` | `VERSION`의 `contract_status` |
| 다음 작업 기록 | 2026-11-21, 두 세션 목표 | `goals/` |
| 로컬 운영 화면 | 2026-11-21, 기계 버전은 `0.2.5` 유지 | `service/web.py`, `references/LOCAL_OPERATING_FLOW.md` |
| 대시보드 조회 | 2026-11-22, 기계 버전은 `0.2.5` 유지 | `service/pipeline.py` `dashboard_view` |
| 대시보드 길드 홈 | 2026-11-22, 기계 버전은 `0.2.5` 유지 | `service/web.py` |
| 대시보드 일정과 승인 | 2026-11-22, 기계 버전은 `0.2.5` 유지 | `service/web.py`, `service/pipeline.py` `event_view` |
| 대시보드 세 모양 | 2026-11-22, 기계 버전은 `0.2.5` 유지 | `schema/draft/scenario_month.sql`, `service/samples.py` |
| 대시보드 운영 기록 | 2026-11-22, 기계 버전은 `0.2.5` 유지 | `service/web.py`, `service/pipeline.py` `dashboard_view` |
| 로그인과 역할 화면 | 2026-11-22, 기계 버전은 `0.2.5` 유지 | `service/web.py` |
| 역할 쓰기 권한 | 2026-11-22, 기계 버전은 `0.2.5` 유지 | `service/web.py` |
| 우선 시트 로컬 적재 | 2026-11-22, 기계 버전은 `0.2.5` 유지 | `service/sheet_records.py` |
| 현재 동작 문서 | 2026-11-22, `0.2.8` 대시보드와 노드 그래프 | `docs/FUNCTIONAL_SPEC.md`, `docs/REQUIREMENTS.md`, `docs/ARCHITECTURE.md` |
| AX 노드 그래프 | 2026-11-21, 기계 버전 `0.2.6` | `ax-agent/graph.yaml`, `ax-agent/check_node_output.py` |
| 노드 모델 컨텍스트 계획 | 2026-11-22, 기계 버전 `0.2.7` | `goals/ax-agent-model-context.md` |
| 노드 모델 컨텍스트 | 2026-11-22, 기계 버전 `0.2.8` | `ax-agent/model-context/` |

검사기는 `VERSION`과 계약 JSON의 이 값들이 같은지 확인한다. 다르면 스위트는 실패한다.

다음 버전을 올릴 때 계약 파일 이름을 유지한 채 숫자만 바꾸지 않는다. 새 버전 파일을 추가하고 이전 초안을 남긴다. 위키의 이 표, `STATUS.md`, `CHANGELOG.md`를 같은 변경에서 고친다.
