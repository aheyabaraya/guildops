# 버전

| 이름 | 값 | 파일 |
| --- | --- | --- |
| 파운데이션 | `0.2.8` | `VERSION`, `CHANGELOG.md` |
| 기준선 | GuildOps AX v0.4, 2026-11-20 | `sources/` |
| 설계 추가본 v0.5 | 2026-11-22, 기계 버전은 `0.2.8` 유지 | `sources/implementation/GuildOps_AX_Service_Face_and_Graph_v0.5.md` |
| 대시보드 칸 규격 | 2026-11-22 | `docs/DASHBOARD_SPEC.md` |
| 시트 병합 매핑 | 2026-11-22 | `docs/SHEET_MERGE.md` |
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
| 로컬 A단계 화면 | 2026-11-22, 기계 버전은 `0.2.8` 유지 | `service/web.py`, `service/crowd.py`, `create_tonight_split` |
| 제품 면 라우트 | 2026-11-22, 기계 버전은 `0.2.8` 유지 | `service/ui.py`, `service/chat.py`, `service/bridge.py` |
| 총무·구성원 시트와 은행 | 2026-11-22, 기계 버전은 `0.2.8` 유지 | `service/ui.py`, `service/workbook.py`, `service/web.py` |
| 설계 정합 검토 보드 | 2026-11-22, 기계 버전은 `0.2.8` 유지 | `docs/review/alignment-2026-11-22.html` |
| 서비스 우선 · 대시보드+챗봇 | 2026-11-22, 기계 버전은 `0.2.8` 유지 | D27–D29, `goals/guildops-service-face.md`, `goals/ax-agent-after-service.md` |
| 지금 할 일 순서 | 2026-11-22, 기계 버전은 `0.2.8` 유지 | D30, `goals/work-now.md` |
| 7일 대시보드·병합·연결 시점 | 2026-11-22, 기계 버전은 `0.2.8` 유지 | D31–D38, `goals/plans/` |
| 01·02 문서 잠금, 다음 코드 03 | 2026-11-23, 기계 버전은 `0.2.8` 유지 | `docs/DASHBOARD_SPEC.md`, `docs/SHEET_MERGE.md`, `goals/plans/03-adapters-essentials.md` |
| 03 어댑터 필수 추출 | 2026-11-23, 기계 버전은 `0.2.8` 유지 | `adapters/`, `schema/draft/schema.sql` `character_specs`, `adapters.test_essentials` |
| 04 로컬 7일 대시보드 | 2026-11-23, 기계 버전은 `0.2.8` 유지 | `service/web.py`, `service/ingest.py`, `service.test_local_service` |
| 05 대시보드 챗봇 | 2026-11-23, 기계 버전은 `0.2.8` 유지 | `service/chat.py`, `model-context/features/dashboard-ask.md`, `POST /g/{guild}/chat` |
| 06 연결과 기록 | 2026-11-23, 기계 버전은 `0.2.8` 유지 | `source_workbooks`, `POST /g/{guild}/connect`, `service.test_connect` |
| 07 `ax-guildops` 검토 패킷 | 2026-11-23, 기계 버전은 `0.2.8` 유지 | `schema/review/PACKET.md`, `schema/review/apply.sql`, `check/check_remote_schema.py` |
| 08 시트 MCP | 2026-11-23, 기계 버전은 `0.2.8` 유지 | `mcp/sheets.json`, `service/sheets.py`, `POST /g/{guild}/connect` 시트 id |
| 09 세션 묶음 | 2026-11-23, 기계 버전은 `0.2.8` 유지 | `ax-agent/sessions/service-face-v0.5/`, `ax-agent/check_session.py` |
| 검토 패킷 결정문 | 2026-11-23, 기계 버전은 `0.2.8` 유지 | `schema/review/PACKET.md` |
| `ax-guildops` 빈 표 적용 | 2026-11-23, 기계 버전은 `0.2.8` 유지 | `schema/review/apply.sql`, 공개 스키마 표 26개 |
| RLS와 `serve --remote` | 2026-11-23, 기계 버전은 `0.2.8` 유지 | `schema/review/rls.sql`, `bin/guildops serve --remote` |
| DualConn 원격 읽기·쓰기 | 2026-11-23, 기계 버전은 `0.2.8` 유지 | `service/store.py` `DualConn`, `bin/guildops serve --remote` |
| 플랜 01–09 PR #11 인계 | 2026-11-23, 기계 버전은 `0.2.8` 유지 | `control/session-notes/2026-11-23-guildops-service-face.md`, PR #11 |

검사기는 `VERSION`과 계약 JSON의 이 값들이 같은지 확인한다. 다르면 스위트는 실패한다.

다음 버전을 올릴 때 계약 파일 이름을 유지한 채 숫자만 바꾸지 않는다. 새 버전 파일을 추가하고 이전 초안을 남긴다. 위키의 이 표, `STATUS.md`, `CHANGELOG.md`를 같은 변경에서 고친다.
