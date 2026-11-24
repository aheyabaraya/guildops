# 요구사항 — 기본 가지 로컬 초안

기준: 파운데이션 `0.2.8`의 코드와 테스트. 각 항목은 그 진입점이 지금 지키는 동작이다. R40은 Postgres 정산이며 아직 진입점이 없다. 측정값, 출시, Discord, 공식 게임 API, 스키마 잠금은 요구로 적지 않는다. 다음 손은 `NEXT.md`다. 끝난 플랜은 `goals/archive/plans/`다. 열린 플랜은 `goals/next-sql-face.md`다. 채택된 목표 면은 7일 대시보드(전투력 포함)와 챗봇이다. 기능 설명은 `sources/docs/FUNCTIONAL_SPEC.md`, 흐름과 DB는 `sources/docs/ARCHITECTURE.md`다.

> **원점 참고**: 아이디어의 출발은 `sources/origin/ORIGIN_CONVERSATION.md`에 정리된 민석·김병성 대화다. 핵심 우선순위는 “참여자 체크(코드 or 스샷 AI)를 소비자 입장에서 간단하게” + “엔빵으로 먼저 완성 후 은행·투명 조회”. 현재 요구사항은 그 중 로컬·결정론적 정산 루프를 먼저 닫는 부분이다. Discord/OCR 출석, 다계정 연결은 이후 갭.

| ID | 요구 | 지키는 곳 |
| --- | --- | --- |
| R1 | 게임 세 개는 어댑터만 다르고 데이터베이스는 하나다. | `adapters/`, `service/store.py`, `schema/draft/schema.sql` |
| R2 | 매핑 제안은 계약 검사를 통과하기 전에는 승인 대기이거나 거부된다. 거부된 제안은 이벤트를 만들지 않는다. | `service/pipeline.py` `stage_sheet`, `check/check_mapping_proposal.py` |
| R3 | 허용 목록 밖 대상, 출처 누락, 승인된 금액으로 적힌 제안은 거부된다. | `python3 check/check_mapping_proposal.py` |
| R4 | 매핑 승인과 정산 승인은 초안 작성자와 다른 approver만 한다. | `approve_mapping`, `approve_settlement` |
| R5 | member는 시트를 올리거나 자신의 가져오기를 승인하지 못한다. | `require_role`, `service.test_pipeline` |
| R6 | 새 정산은 정수 최소 단위의 균등 분배다. 나누어 떨어지지 않는 잔여는 캐릭터 지급이 아닌 길드 잔여다. | `split_even`, `create_equal_split`, `post_settlement` |
| R7 | 승인 전에는 원장에 반영하지 않는다. 같은 반영은 한 번만 행을 만든다. | `post_settlement` |
| R8 | 정정은 원래 `credit` 행의 금액을 유지하고 `adjustment` 행을 더한다. | `correct_posted` |
| R9 | 길드 멤버십이 없는 조회는 거절된다. 다른 길드 구성원도 같다. | `read_guild` |
| R10 | 제우스 문구와 입력 칸이 다르면 입력 칸을 채택 값으로 남기고 문구는 이슈로 남긴다. 그 가중치를 새 이벤트의 정산 정책으로 쓰지 않는다. | `adapters/zeus`, 시드의 `equal_split` |
| R11 | 수식 글은 계산하지 않는다. 적힌 합계와 줄 합이 다르면 둘 다 그대로 두고 이슈로 남긴다. `FALSE` 참여는 `present`가 아니다. | `adapters/hit2`, `adapters/lordsnine` |
| R12 | 동명이인은 한 사람으로 합치지 않는다. | `approve_mapping` |
| R13 | 로컬 화면은 이 컴퓨터의 `127.0.0.1:8765`이고, 테스트가 `GET /health`와 길드 조회를 호출한다. `GET /`는 금액을 나열하지 않는다. | `service/web.py`, `./bin/guildops serve` |
| R14 | 실제 워크북 셀과 닉네임 원장은 저장소에 두지 않는다. 집계 출력은 `var/`이다. | `service/workbook_index.py`, `.gitignore` |
| R15 | 기본 `serve`는 로컬 SQLite에 `schema/draft/schema.sql`과 `scenario_month.sql`만 넣는다. 원격 적용은 사람 패킷 뒤이며 `serve --remote`만 DualConn이다. | `service/store.py`, `bin/guildops serve` |
| R16 | 로컬 화면은 한 달 시나리오를 `dashboard_view`로 읽고, 구성원 화면에는 입력 폼과 반영 전 초안이 없다. 다른 길드와 길드 밖은 금액 없이 거절된다. | `service/web.py`, `service.test_local_service` |
| R17 | 작성자가 자기 정산 초안을 승인하면 화면 문장은 “초안을 만든 사람은 승인할 수 없습니다.”이고 상태는 `draft`다. | `POST /runs/{run_id}/approve` |
| R18 | 참여의 `absent`는 거절된다. `unmarked`는 참석이 아니다. | `record_participation` |
| R19 | 세금과 공성 풀은 캐릭터 지급이 아니다. 금액과 캐릭터는 비어 있고 unresolved다. | `refuse_pool_character_payout` |
| R20 | 등급·세율·수식·기초잔액 칸 찾기는 시트와 칸만 돌려주고 값은 돌려주지 않는다. 없는 칸은 unresolved다. | `adapters/common.py` `locate_labeled_cells` |
| R21 | 총무와 구성원은 7일 대시보드에서 몫·은행·전투력·이번 주를 본다. 총무만 오늘 보탐 초안 칸이 있다. `POST /login`은 쿠키로 입장하고, Discord OAuth는 붙지 않는다. | `service/web.py` `_face_page` |
| R22 | 구성원, 다른 길드, 승인자의 일정 추가와 구성원의 분배 초안 POST는 403이고 금액 표를 돌려주지 않는다. | `require_role` |
| R23 | 검토 행은 제우스 문구 불일치, 로드나인 합계 차이, 히트2 수식을 보여 주고 그 항목의 계산 금액을 만들지 않는다. | `dashboard_view`, `service/samples.py` |
| R24 | 우선 source 시트만 메모리 DB에 들인다. 계산 시트는 건너뛰고 xlsx는 저장소에 두지 않는다. | `service/sheet_records.py` |
| R25 | AX 노드 순서는 아홉 개이고 `human_packet`이 `implement`보다 앞이다. `work_units`의 `sheet_merge`, `remainder_clusters`, `game_essentials`는 노드가 아니다. 1차 목록 밖 묶음의 목적지는 명단·이번 주·기여·은행·검토 안이다. | `ax-agent/graph.yaml`, `python3 -m unittest ax-agent.test_check_node_output` |
| R26 | 노드 출력 검사는 모델을 호출하지 않는다. 판단 누락, 근거 누락, 한 문장, 승인된 금액 상태는 거부한다. | `python3 ax-agent/check_node_output.py` |
| R27 | 노드 모델 컨텍스트는 공통 절차, 노드 산문, 적용 팩으로 나뉘고 제품 팩과 파일을 섞지 않는다. | `ax-agent/model-context/`, `context_for_node.py` |
| R28 | 총무만 오늘 보탐 참석·내판가로 엔빵 초안을 만든다. 구성원의 `POST /g/{guild}/tonight`는 403이다. 초안은 원장에 바로 안 넣는다. | `create_tonight_split`, `POST /g/{guild}/tonight` |
| R29 | 구성원 홈은 7일 대시보드다. 전투력 칸이 있고 엔빵 폼이 없다. `/bank`와 `/raid`는 대시보드 칸으로 보낸다. 금액은 반영된 줄만이다. | `service/web.py` `_face_page` |
| R30 | 챗봇은 대시보드 칸만 말하고 승인·원장·병합 문장은 거절한다. CLI가 없으면 칸 안내로 내려간다. | `service/chat.py`, `POST /g/{guild}/chat`, `model-context/features/dashboard-ask.md` |
| R31 | Discord OAuth는 붙지 않는다. `GET /login/discord`는 `/`로 보낸다. 토큰은 저장소에 없다. | `service/web.py` |
| R32 | 전투력과 포인트는 스펙/기여 필드다. 매핑 대상은 허용 목록의 `characters` 또는 `evidence`이고 `amount_effect`는 `none`이다. 원장 승인처럼 적은 제안은 거부된다. 칸이 없으면 `unconnected`이지 0이 아니다. | `adapters/zeus`, `adapters/lordsnine`, `adapters/hit2`, `check/check_mapping_proposal.py`, `adapters.zeus.test.test_essentials` |
| R33 | 시트는 처음 연결과 기록 POST에만 연다. 조회 GET은 DB만 읽는다. 구성원은 연결하지 못한다. | `service/ingest.py`, `POST /g/{guild}/connect`, `service.test_connect` |
| R34 | 원격 표는 조직 `guildops`의 `ax-guildops`만 대상으로 한다. 사람 패킷 없이 적용하지 않는다. `aheyabaraya_prod`는 거절한다. 표 이름은 SQLite·Prisma·적용 SQL이 같다. 보안 격차는 이 패킷이 닫지 않는다. | `schema/review/PACKET.md`, `python3 check/check_remote_schema.py`, `service/store.py` |
| R35 | 시트 MCP는 연결·읽기·참석·내판만 둔다. 원장 반영 도구와 은행 합계 칸 쓰기는 거절한다. 조회 GET은 Sheets를 부르지 않는다. | `mcp/sheets.json`, `service/sheets.py`, `python3 check/check_sheets_mcp.py`, `service.test_sheets` |
| R36 | 서비스 면 세션 묶음은 아홉 노드 JSON이다. 매핑 도구와 대시보드 파일이 근거로 연결된다. 금액 확정 상태는 거부된다. `serve`는 그래프를 호출하지 않는다. | `ax-agent/sessions/service-face-v0.5/`, `python3 ax-agent/check_session.py`, `ax-agent.test_check_session` |
| R37 | `ax-guildops` 공개 표는 RLS가 켜지고 anon은 권한이 없다. 기본 `serve`는 SQLite다. `serve --remote`는 링크된 `ax-guildops`가 진실이다. 조회는 캐시, 쓰기는 커밋 때 원격이다. `aheyabaraya_prod`는 거절한다. | `schema/review/rls.sql`, `python3 check/check_rls.py`, `service/store.py` `DualConn`, `bin/guildops serve --remote` |
| R38 | PR 문서·버전 검사는 `VERSION`과 계약 JSON이 같고, `STATUS.md`와 `wiki/versions.md` 지금 표가 그 값을 가지며, `NEXT.md`에 지난 현재 문장이 없어야 통과한다. | `python3 check/check_pr_docs.py` |
| R39 | 로컬 Next 면은 `127.0.0.1`만 연다. 구성원 홈에 상단 막대, 왼쪽 목록, 잔액 막대, 지출 줄이 있다. 오늘 보탐 폼이 없고, 전투력 칸은 “아직 연결 전”이며 0이 아니다. 은행과 보탐은 탭이라 한 응답에 두 표가 같이 없다. 그 면은 금액을 나누지 않는다. 구성원은 줄을 눌러 그 줄의 참석과 상태를 보고, 그 줄로 챗봇에 묻는다. 게시는 은행 반영이 아니다. 공개 URL은 없다. | `./bin/guildops-face`, `python3 -m unittest service.test_next_face` |
| R41 | 총무는 금액 초안을 만들지 않는다. 시트가 없으면 참석을 이 시스템에 적고 그 화면은 몫을 계산하지 않는다. 시트가 있으면 파일 이름이 세 길드 워크북과 같을 때만 로컬 DB로 옮긴다. 응답은 장수와 건수만 담고 경로·닉네임을 담지 않는다. 원장과 캐릭터 행은 늘지 않는다. 없는 파일과 다른 이름은 열지 않는다. | `python3 -m service.convert_local`, `POST /g/{guild}/connect`, `service.test_convert_local`, `service.test_next_face` |
| R42 | 시트 이름 분류는 첫 화면 틀이다. 시트가 없으면 같은 빈 틀이다. 출력은 `proposed`이고 금액 효과는 `none`이다. 검산·지원·창고·메모 기록은 원장 행을 늘리지 않는다. 라이브 Next 면은 그 JSON을 읽는다. 구성원 홈의 왼쪽은 길드·은행·자기 현황·메모이고, 은행 응답에 지원·검산·창고가 같이 있다. 이번 주 응답에는 은행 표가 없다. 구성원 응답에 내판가 폼이 없다. 은행 탭과 이번 주 탭은 한 응답에 같이 없다. 히트2는 전투력 열과 지원 시트 이름이 없다고 말하고, 로드나인은 내판 순번 시트 이름이 없다고 말한다. | `python3 ax-agent/classify_frame.py`, `python3 -m service.frame_view`, `ax-agent.test_classify_frame`, `service.test_frame_view`, `service.test_next_face` |
| R40 | **다음 손. 아직 진입점 없음.** `equal_split`·길드 잔여·`approver_must_differ`는 Postgres 함수다. 지금 계산은 R4·R6다. | `goals/plans/12-sql-split.md` |

계약 버전과 `VERSION`이 다르면 검사 스위트는 실패한다. 이 요구 목록을 고친다고 그 기계 버전이 올라가는 것은 아니다. R40은 목표이지 지금 코드가 아니다. R42는 지금 진입점이다.

개발·엔지니어링 변경이 있으면 이 파일과 `sources/docs/FUNCTIONAL_SPEC.md`, `sources/docs/ARCHITECTURE.md`를 같은 PR에서 고친다. 규칙 문장은 `AGENTS.md`에 있다.
