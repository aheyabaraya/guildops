# guildops-service

이 파일은 GuildOps에 그래프를 붙일 때의 적용 팩이다. 노드가 조사하는 순서는 `ax-agent/model-context/nodes/`에 있다. 노드 아홉 개와 `human_packet_before_implement`는 `graph.yaml`이 정한다. 아래 작업 단위는 노드를 늘리지 않고, 모델 한계 때문에 한 입씩 도는 조각이다.

## 목적

GuildOps의 현업은 길드 운영이다. 입력과 설명이 한 사람에게 몰리는 일과, 구성원이 분배 근거를 보지 못하는 일을 줄인다. 보이는 면의 목적 문장은 첫 화면인 자기 현황과 중앙 관리, 그리고 챗봇이다. 전투력·참여·포인트가 돈과 같이 보인다. 포인트와 검산은 원장이 아니다. 적용 목적 문장은 `wiki/sources/vision/PURPOSE.md`, `AGENTS.md`에 있다. 구현 메모는 `goals/v0.7-direction.md`다. v0.5 본문은 덮어쓰지 않는다. 이 팩은 그 문장을 금액 규칙으로 다시 풀지 않는다.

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

원본 탭을 첫 화면에 나열하지 않는다. structure는 다섯 목적지 이름만 허용한다. 명단, 이번 주, 기여, 은행, 검토. 첫 화면은 이번 주(자기 현황)와 은행(중앙)이다. 기여 이름의 시트는 중앙의 검산이다. 상세 매핑은 `wiki/sources/docs/SHEET_MERGE.md`. 전투력·포인트 탭은 1차 Import ancillary여도 대상이다. 작업 단위 `sheet_merge`, `game_essentials`.

## 1차 목록 밖

한 문장. 첫 화면은 자기 현황과 중앙 관리를 인터랙티브하게 보여주고, 원본 시트는 따로 연다. 시트가 없어도 같은 틀이다.

`product/service/sheet_records.py`의 1차 목록에 없는 시트는 버리지 않는다. 에이전트는 `guildops-service.json`의 `remainder_clusters`로 그 틀에 넣는다. 작업 단위는 `remainder_clusters`다. 노드가 아니다. 출력 상태는 `proposed`다. 분류 실행은 `python3 ax-agent/classify_frame.py`다. 화면 JSON은 `python3 -m product.service.frame_view`다. 출력 상태는 `proposed`다. 구현 메모는 `goals/v0.7-direction.md`다. 정합성은 로컬 실제 워크북으로 보고, 이름과 수치는 저장소에 넣지 않는다.

- 자기 현황. 보스 참여와 분배·아이템을 첫 화면에서 한눈에 본다. 목적지는 이번 주다. 날짜가 다른 미거래 목록은 목록 하나다.
- 중앙. 은행, 지원, 검산, 길드창고는 한 화면이다. 참여 횟수, 참여율, 주차별 정산, 보탐 포인트는 은행 옆의 검산이고 원장이 아니다.
- 전투력. 명단 스펙으로 이미 읽는다. 칸이 없으면 연결 전이다.
- 명단 보조. 연합원 총괄과 장비 현황은 명단이다.
- 메모. 탈것, 컬렉, 어빌리티, 하드 루미아, 메모, 작업시트, 연합 규칙은 메모 또는 기타다. 목적지는 검토다.

시트가 없으면 총무는 이 틀의 빈 칸에 참석과 내판가를 적는다. 시트가 있으면 위 묶음으로 분류한 뒤 같은 틀을 채운다. 원본 시트 열람은 근거로 따로 연다. 첫 화면이 아니다. 목적지를 여섯 번째로 만들지 않는다. 허용 목록 밖 표를 만들지 않는다. `amount_effect`는 `none`이다.

## 시트 접촉

`connect`와 `record`만 시트를 연다. 조회는 DB다. 작업 단위 `connect_and_record`.

## 작업 단위 → 노드

| work_unit | 노드 |
| --- | --- |
| dashboard_spec | frame, options, structure |
| sheet_merge | evidence, findings, structure |
| remainder_clusters | evidence, findings, structure |
| game_essentials | evidence, implement |
| local_dashboard | implement, judge_result |
| chatbot | implement, judge_result |
| connect_and_record | structure, implement |
| supabase | human_packet, implement |
| sheets_mcp | implement |
| graph_handoff | handoff |

한 세션이 여러 단위를 한 implement 출력에 몰아 넣지 않는다. 열린 플랜은 `goals/`에 두고, 끝나면 `goals/archive/`로 옮긴다. 01–09는 `goals/archive/plans/`다.

## 근거 범위

저장소 근거의 상대 경로는 `guildops-service.json`의 `evidence_repo_prefixes` 안에 있는 파일만 가리킨다. 접두사는 `ax-agent/`, `goals/`, `examples/db/draft/`, `examples/db/review/`, `check/`, `ax-agent/feature-context/`, `examples/ax-agent/`, `product/service/`, `examples/adapters/`, `ax-agent/mcp/`, `wiki/sources/`다.

## 사람 검토

스키마 잠금, 금액 확정, 권한 변경, 원격 `ax-guildops` 적용은 사람이 `human_packet`을 본 뒤에 정한다. 이 팩의 출력은 그 잠금을 대신하지 않는다.
