# guildops-service

이 파일은 GuildOps에 그래프를 붙일 때의 적용 팩이다. 노드가 조사하는 순서는 `ax-agent/model-context/nodes/`에 있다. 노드 아홉 개와 `human_packet_before_implement`는 `graph.yaml`이 정한다. 아래 작업 단위는 노드를 늘리지 않고, 모델 한계 때문에 한 입씩 도는 조각이다.

## 목적

GuildOps의 현업은 길드 운영이다. 입력과 설명이 한 사람에게 몰리는 일과, 구성원이 분배 근거를 보지 못하는 일을 줄인다. 보이는 면은 약 7일 대시보드와 챗봇이다. 전투력·참여·포인트가 돈과 같이 보인다. 적용 목적 문장은 `PURPOSE.md`, `AGENTS.md`, `sources/implementation/GuildOps_AX_Service_Face_and_Graph_v0.5.md`에 있다. 이 팩은 그 문장을 금액 규칙으로 다시 풀지 않는다.

## 제품 규칙

금액, 신원, 권한의 문장은 `AGENTS.md`와 매핑 계약이 정한다. `structure_amount_effect`는 `none`이다. 노드 출력은 금액을 확정하지 않는다. 전투력과 포인트도 원장 credit이 아니다.

## 게임 필수

필수 칸이 대시보드에 없으면 findings가 열린 채로 남는다.

- 명단
- 전투력/스펙
- 이번 주 참여
- 기여/포인트
- 전리품·내판
- 승인된 몫
- 은행
- 검토 (금액 없음)

## 시트 병합

원본 탭을 화면에 나열하지 않는다. structure는 다섯 목적지만 허용한다. 명단, 이번 주, 기여, 은행, 검토. 상세 매핑은 `docs/SHEET_MERGE.md`. 전투력·포인트 탭은 1차 Import ancillary여도 병합 대상이다. 작업 단위 `sheet_merge`, `game_essentials`.

## 시트 접촉

`connect`와 `record`만 시트를 연다. 조회는 DB다. 작업 단위 `connect_and_record`.

## 작업 단위 → 노드

| work_unit | 노드 |
| --- | --- |
| dashboard_spec | frame, options, structure |
| sheet_merge | evidence, findings, structure |
| game_essentials | evidence, implement |
| local_dashboard | implement, judge_result |
| chatbot | implement, judge_result |
| connect_and_record | structure, implement |
| supabase | human_packet, implement |
| sheets_mcp | implement |
| graph_handoff | handoff |

한 세션이 여러 단위를 한 implement 출력에 몰아 넣지 않는다. 열린 플랜은 `goals/`에 두고, 끝나면 `goals/archive/`로 옮긴다. 01–09는 `goals/archive/plans/`다.

## 근거 범위

저장소 근거의 상대 경로는 `guildops-service.json`의 `evidence_repo_prefixes` 안에 있는 파일만 가리킨다. 접두사는 `ax-agent/`, `goals/`, `schema/draft/`, `schema/review/`, `check/`, `contracts/`, `model-context/`, `service/`, `adapters/`, `mcp/`, `docs/`, `sources/implementation/`다.

## 사람 검토

스키마 잠금, 금액 확정, 권한 변경, 원격 `ax-guildops` 적용은 사람이 `human_packet`을 본 뒤에 정한다. 이 팩의 출력은 그 잠금을 대신하지 않는다.
