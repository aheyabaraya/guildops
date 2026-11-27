# 요구사항 — 기본 가지 로컬 초안

기준: 파운데이션 `0.2.8`의 코드와 테스트. 2026-11-24 v0.7 방향(D50–D65)의 목표 요구는 아래 "v0.7 목표 요구" 표에 따로 있고, 진입점이 생기기 전에는 지금 요구가 아니다. 각 항목은 그 진입점이 지금 지키는 동작이다. R40은 Postgres 정산이다. R58–R62는 플랜 21b 면 경화다. V5·V6은 R40, V7은 R48, V15는 R49로 옮겼다. V10·V16은 R39·R43으로 옮겼다. V13의 표는 R44로 옮겼다. V20 화면은 R47이다. V1·V3·V21은 R50, V2는 R51, V14는 R52로 옮겼다. 측정값, 출시, Discord, 공식 게임 API, 스키마 잠금은 요구로 적지 않는다. 다음 손은 `NEXT.md`다. 끝난 플랜은 `goals/archive/plans/`다. 열린 플랜은 `goals/v0.7-direction.md`다. 채택된 목표 면은 7일 대시보드(전투력 포함)와 챗봇이다. 기능 설명은 `sources/docs/FUNCTIONAL_SPEC.md`, 흐름과 DB는 `sources/docs/ARCHITECTURE.md`다.

> **원점 참고**: 아이디어의 출발은 `sources/origin/ORIGIN_CONVERSATION.md`에 정리된 민석·김병성 대화다. 핵심 우선순위는 “참여자 체크(코드 or 스샷 AI)를 소비자 입장에서 간단하게” + “엔빵으로 먼저 완성 후 은행·투명 조회”. 현재 요구사항은 그 중 로컬·결정론적 정산 루프를 먼저 닫는 부분이다. Discord/OCR 출석, 다계정 연결은 이후 갭.

| ID | 요구 | 지키는 곳 |
| --- | --- | --- |
| R1 | 게임 세 개는 어댑터만 다르고 데이터베이스는 하나다. 로컬 SQLite와 `public` 초안의 키는 TEXT(`g-zeus` 등)이고, 그 길드 범위는 앱 코드(`read_guild`)가 지킨다. v0.7 테넌트 스키마는 R44. | `adapters/`, `service/store.py`, `schema/draft/schema.sql` |
| R2 | 매핑 제안은 계약 검사를 통과하기 전에는 승인 대기이거나 거부된다. 거부된 제안은 이벤트를 만들지 않는다. | `service/pipeline.py` `stage_sheet`, `check/check_mapping_proposal.py` |
| R3 | 허용 목록 밖 대상, 출처 누락, 승인된 금액으로 적힌 제안은 거부된다. | `python3 check/check_mapping_proposal.py` |
| R4 | 매핑 승인과 정산 승인은 초안 작성자와 다른 approver만 한다. | `approve_mapping`, `approve_settlement` |
| R5 | member는 시트를 올리거나 자신의 가져오기를 승인하지 못한다. | `require_role`, `service.test_pipeline` |
| R6 | 로컬 `serve`의 새 정산은 정수 최소 단위의 균등 분배다. 나누어 떨어지지 않는 잔여는 캐릭터 지급이 아닌 길드 잔여다. Next 면과 `guildops_v07` 정산은 R40. | `split_even`, `create_equal_split`, `post_settlement` |
| R7 | 승인 전에는 원장에 반영하지 않는다. 같은 반영은 한 번만 행을 만든다. | `post_settlement` |
| R8 | 정정은 원래 `credit` 행의 금액을 유지하고 `adjustment` 행을 더한다. | `correct_posted` |
| R9 | 길드 멤버십이 없는 조회는 거절된다. 다른 길드 구성원도 같다. | `read_guild` |
| R10 | 제우스 문구와 입력 칸이 다르면 입력 칸을 채택 값으로 남기고 문구는 이슈로 남긴다. 그 가중치를 새 이벤트의 정산 정책으로 쓰지 않는다. **v0.7(D52)에서 바뀜:** 입력 칸 채택(D14)은 유지하고, 그 칸의 공식을 그 길드의 정산 정책으로 쓴다. 목표 V6. | `adapters/zeus`, 시드의 `equal_split` |
| R11 | 수식 글은 계산하지 않는다. 적힌 합계와 줄 합이 다르면 둘 다 그대로 두고 이슈로 남긴다. `FALSE` 참여는 `present`가 아니다. **D71(2026-11-26 채택)로 바뀜:** 길드 계산 정의의 수식은 결정론적 엔진이 계산하고, 미지원 함수는 검사기 불일치로 남긴다. 지금 코드는 아직 이전 동작이고 2차 F1·F2에서 바뀐다. | `adapters/hit2`, `adapters/lordsnine` |
| R12 | 동명이인은 한 사람으로 합치지 않는다. | `approve_mapping` |
| R13 | 로컬 화면은 이 컴퓨터의 `127.0.0.1:8765`이고, 테스트가 `GET /health`와 길드 조회를 호출한다. `GET /`는 금액을 나열하지 않는다. | `service/web.py`, `./bin/guildops serve` |
| R14 | 실제 워크북 셀과 닉네임 원장은 저장소에 두지 않는다. 집계 출력은 `var/`이다. 추적 파일에서 `작업시트` 앞에 한글 단어가 붙은 탭 이름은 `합성`과 `(개인 이름)`만 허용한다. | `service/workbook_index.py`, `.gitignore`, `ax-agent.test_repo_tabname` |
| R15 | 기본 `serve`는 로컬 SQLite에 `schema/draft/schema.sql`과 `scenario_month.sql`만 넣는다. 원격 적용은 사람 패킷 뒤이며 `serve --remote`만 DualConn이다. | `service/store.py`, `bin/guildops serve` |
| R16 | 로컬 화면은 한 달 시나리오를 `dashboard_view`로 읽고, 구성원 화면에는 입력 폼과 반영 전 초안이 없다. 다른 길드와 길드 밖은 금액 없이 거절된다. | `service/web.py`, `service.test_local_service` |
| R17 | 작성자가 자기 정산 초안을 승인하면 화면 문장은 “초안을 만든 사람은 승인할 수 없습니다.”이고 상태는 `draft`다. | `POST /runs/{run_id}/approve` |
| R18 | 참여의 `absent`는 거절된다. `unmarked`는 참석이 아니다. | `record_participation` |
| R19 | 세금과 공성 풀은 캐릭터 지급이 아니다. 금액과 캐릭터는 비어 있고 unresolved다. **D72(2026-11-26 채택)로 바뀜:** 시트에 공성·세금 기준이 있으면 그 기준 그대로 계산하고, 없으면 지금처럼 비운다. 지금 코드는 아직 이전 동작이고 2차 F2에서 바뀐다. | `refuse_pool_character_payout` |
| R20 | 등급·세율·수식·기초잔액 칸 찾기는 시트와 칸만 돌려주고 값은 돌려주지 않는다. 없는 칸은 unresolved다. **D73(2026-11-26 채택)로 바뀜:** 등급표·세율표는 길드 계산 정의의 기준표 데이터로 테넌트 DB에 옮긴다(저장소·모델 예시는 합성 값). 지금 코드는 아직 이전 동작이고 2차 F2에서 바뀐다. | `adapters/common.py` `locate_labeled_cells` |
| R21 | 총무와 구성원은 7일 대시보드에서 몫·은행·전투력·이번 주를 본다. 총무만 오늘 보탐 초안 칸이 있다. `POST /login`은 쿠키로 입장하고, Discord OAuth는 붙지 않는다. | `service/web.py` `_face_page` |
| R22 | 구성원, 다른 길드, 승인자의 일정 추가와 구성원의 분배 초안 POST는 403이고 금액 표를 돌려주지 않는다. | `require_role` |
| R23 | 검토 행은 제우스 문구 불일치, 로드나인 합계 차이, 히트2 수식을 보여 주고 그 항목의 계산 금액을 만들지 않는다. **D74(2026-11-26 채택)로 바뀜:** 계산하되 검사기가 시트와 다르다고 하면 그 금액은 적용하지 않고 검토로 보낸다. 지금 코드는 아직 이전 동작이고 2차 F1·F2에서 바뀐다. | `dashboard_view`, `service/samples.py` |
| R24 | 우선 source 시트만 메모리 DB에 들인다. 계산 시트는 건너뛰고 xlsx는 저장소에 두지 않는다. | `service/sheet_records.py` |
| R25 | AX 노드 순서는 아홉 개이고 `human_packet`이 `implement`보다 앞이다. `work_units`의 `sheet_merge`, `remainder_clusters`, `game_essentials`는 노드가 아니다. 1차 목록 밖 묶음의 목적지는 명단·이번 주·기여·은행·검토 안이다. | `ax-agent/graph.yaml`, `python3 -m unittest ax-agent.test_check_node_output` |
| R26 | 노드 출력 검사는 모델을 호출하지 않는다. 판단 누락, 근거 누락, 한 문장, 승인된 금액 상태는 거부한다. | `python3 ax-agent/check_node_output.py` |
| R27 | 노드 모델 컨텍스트는 공통 절차, 노드 산문, 적용 팩으로 나뉘고 제품 팩과 파일을 섞지 않는다. | `ax-agent/model-context/`, `context_for_node.py` |
| R28 | 총무만 오늘 보탐 참석·내판가·분배 방식으로 초안을 남긴다. 몫은 시스템이 계산한다. 구성원의 `POST /g/{guild}/tonight`는 403이다. 초안은 원장에 바로 안 넣는다. | `create_split_draft`, `POST /g/{guild}/tonight` |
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
| R39 | 합성 Next 면(`GUILDOPS_FACE_LIVE` 꺼짐)은 `127.0.0.1`만 연다. 작업 화면은 `/g/[guild]`이고 질의는 `area`·`tab`·`period`다. 역할은 R46 세션 멤버십이다. 픽스처 개발만 `GUILDOPS_FACE_DEV_ROLE=1`일 때 `?role=`로 합성 사용자를 고른다. 모든 작업 화면에 `#topbar`, `#area-nav`(내 현황·길드관리·은행관리·기타메모), `#period`(1일·7일·1달, 활성에 `aria-current`), `#range`, `#chat-launcher`(“왜 이 숫자예요?”)가 있다. 구성원 홈은 `#my-chips`(기간 내 몫·내 은행·기간 내 참여·진행 중 입찰), `#my-raids`, `#my-items`, `#my-bank`, `#combat`다. 전투력이 없으면 정확히 “전투력 · 아직 연결 전”이고 0이 없다. 구성원 응답(모든 area·period)에 `#tonight`, `#connect`, `#approve-desk`, `name="sale_minor"`, 초안 금액, 내판가가 없다. 홈에 `#bank-table`이 없고 은행에 `#my-raids`가 없다. `/bank`는 `area=bank`, `/raid`는 `area=guild&tab=raids`로 보낸다. 구성원 POST `/tonight`·`/screenshot`·`/screenshot/confirm`은 403이고 금액 표가 없다. CSS는 `--r-card:12px`와 `--accent:#5C7BA8`을 쓰고 `#1f8f45` `#d64545` `.plate`는 없다. 760px 아래는 아래 탭이고 가로 페이지 스크롤이 없다. 375px에서 `.drops`는 한 줄이다. 총무 보탐은 분배 방식을 고르고 시스템이 초안을 보여 준다(R49). 스크린샷 읽기는 R50·R52다. 구성원 응답에 초안 미리보기와 분배 방식 칸이 없다. 공개 URL은 없다. 라이브 면은 R42다. | `./bin/guildops-face`, `python3 -m unittest service.test_next_face` |
| R41 | 총무 입력과 시트 옮기기. ① 총무는 몫 숫자를 적지 않는다. 몫 계산은 시스템 몫이다. ② 시트가 없으면 총무는 보스·참석·내판가·분배 방식을 `POST /g/{guild}/tonight`로 남기고, 시스템은 초안을 계산해 보여 주고 은행에는 넣지 않는다. ③ 시트가 있으면 `python3 -m service.convert_local`(또는 `POST /g/{guild}/connect`)이 파일을 연다. 파일 이름이 코드에 적힌 세 길드 워크북 이름 중 하나와 같을 때만 연다. 다른 이름이나 없는 파일은 열지 않고 거절한다. ④ 연 파일의 기록과 스펙은 gitignore된 `var/local-convert.sqlite`에만 들어간다. 원장 행과 캐릭터 행은 하나도 늘지 않는다. ⑤ 응답과 표준 출력에는 시트 장수와 기록 건수만 있고, 파일 경로와 닉네임은 없다. ⑥ 구성원의 같은 POST는 403이다. 손 입력 `#tonight`은 남고, 스크린샷 입력은 R50이다. **v0.7(D55)에서 바뀜:** 세 이름 제한은 어떤 시트든 누락 탭 0 배치로 바뀐다. 목표 V9. | `python3 -m service.convert_local`, `POST /g/{guild}/connect`, `POST /g/{guild}/tonight`, `service.test_convert_local`, `service.test_next_face` |
| R42 | 시트 이름 분류는 첫 화면 틀이다. 시트가 없으면 같은 빈 틀이다. `match=name_contains`인 항목은 이름에 그 글자가 들어 있으면 같은 자리에 둔다. 제우스 작업시트는 검토(메모)다. 출력은 `proposed`이고 금액 효과는 `none`이다. 검산·지원·창고·메모 기록은 원장 행을 늘리지 않는다. 라이브 Next 면은 `frame_view` JSON을 같은 영역에 넣는다. `self_status`는 내 현황, 중앙 은행·지원·검산·창고는 은행관리 탭, 전투력·명단은 길드 명단, 메모는 기타메모, 원본 시트 목록은 길드 원본 보기다. 검산 줄은 `#bank-table`에 없고 은행 시트 닉네임은 구성원 홈에 없다. 구성원 응답에 내판가 폼이 없다. 히트2는 “전투력 열이 없어요”이고 지원 탭 이름이 없다. 로드나인은 “내판 순번이라는 시트 이름이 없어요.”다. | `python3 ax-agent/classify_frame.py`, `python3 -m service.frame_view`, `ax-agent.test_classify_frame`, `service.test_frame_view`, `service.test_next_face` |
| R43 | 대시보드 기간은 1일 / 7일 / 1달이고 기본은 7일이다. `#period`와 `#range`가 모든 작업 화면에 있다. 기간을 바꾸면 날짜가 있는 반영 줄 목록과 범위 문구만 바뀐다. 반영된 칩 금액은 초안이 되지 않고, 반영되지 않은 줄은 더하지 않는다. 합성 픽스처의 7일은 `2026-11-17 – 2026-11-23`, 1일은 `2026-11-23`, 1달은 `2026-10-25 – 2026-11-23`이다. | `./bin/guildops-face`, `python3 -m unittest service.test_next_face` |
| R40 | `guildops_v07` 정산 함수는 `split_equal`·`split_by_power`·`split_custom_pct`·`split_sheet_formula`·`create_split_draft`·`approve_settlement`·`post_settlement`다. 금액은 정수 최소 단위다. 100을 세 명에게 나누면 33/33/33과 길드 잔여 1이다. 전투력 없음·0은 `missing_power`다. 비율 합이 100이 아니면 `pct_not_100`이다. 시트 공식 v1은 입력 칸 가중치(`w_participation`/`w_power`)다. 모르는 모양은 `formula_unresolved`이고 줄을 쓰지 않는다. 작성자 승인은 `approver_must_differ`다. 반영은 승인 뒤에만이고 같은 키는 원장 행을 한 번만 만든다. 함수는 `security invoker`이고 스키마는 `guildops_v07`만이다. | `schema/v07/007_profiles_and_splits.sql`, `python3 check/check_v07_schema.py`, `GUILDOPS_V07_LIVE=1 python3 -m unittest service.test_v07_splits_remote` |
| R48 | 세 게임 프로필의 등급·아이템 분류·클래스는 `game_grades`·`game_item_categories`·`game_classes`에 들어가고, 전투력 이름·단위는 `games.power_name`·`power_unit`이다. 시드는 스크린샷 읽기 JSON에서 `python3 -m service.profile_seed`가 만들며 JSON에 있는 이름만 넣는다. | `service/profile_seed.py`, `schema/v07/008_seed_profiles.sql`, `python3 -m unittest service.test_profile_seed` |
| R49 | 보탐 기록에서 총무가 분배 방식을 고른다: 엔빵 / 전투력 / 시트 공식 / 기타 %. 기본은 `guild_policies`다. 초안 미리보기는 “계산됨 · 승인 전”이고 은행에 넣지 않는다. 승인자 반영은 `approve_settlement` / `post_settlement`다. 구성원은 반영된 줄만 본다. 375px에서 가로 스크롤이 없다. 픽스처 JS 분배는 면 검사용이고, `GUILDOPS_V07_LIVE=1`이면 JS와 SQL 숫자가 같다. | `face/lib/data/splits.js`, `POST /g/{guild}/tonight`, `POST /g/{guild}/approve`, `python3 -m unittest service.test_next_face`, `cd face && node --test lib/` |
| R44 | DB는 `ax-guildops` 하나다. 스키마 `guildops_v07`에서 묶음 표의 기본 키는 UUID, 하위 표는 bigint identity다. 길드 안 참조는 복합 외래키 `(guild_id, …)`다. A 길드 일정에 B 길드 캐릭터를 넣거나, 제우스 길드에 로드나인 캐릭터를 넣으면 삽입이 실패한다. 기간 인덱스 `(guild_id, 부모, 시각)`. 세션은 `token_hash`만 둔다. `public`은 건드리지 않는다. | `schema/v07/`, `python3 check/check_v07_schema.py`, `./bin/guildops-v07-apply`, `GUILDOPS_V07_LIVE=1 python3 -m unittest service.test_v07_remote` |
| R45 | 모델 호출 한 줄은 `guildops_v07.model_usage_logs`에 남긴다. 기능·백엔드·모델·토큰·비용·지연·성공·길드·사용자만 둔다. 이미지·프롬프트·응답 원문은 칸도 인자도 거절한다. 화면은 R47. | `service/usage_log.py` `record_model_call`, `face/lib/usage.js` `recordModelCall`, `python3 -m unittest service.test_usage_log`, `cd face && node --test lib/` |
| R46 | 모든 Next 면 화면·POST는 세션으로 권한을 판정한다. 쿠키는 R58. 판정 함수는 `requireGuildRole` 하나다. 세션 없음·만료·철회는 실제 길드 데이터 없이 401이다. 다른 길드 멤버십의 길드 읽기는 404이고 금액이 없다. 쓰기는 403이다. 구성원의 `/tonight`·`/connect`·`/invites`·`/approve`·`/screenshot`·`/screenshot/confirm`는 403이다. Discord 전에는 총무 초대 링크가 세션을 만든다(provider `invite`). 초대 사용은 R58. 데모 길드(`is_demo`)는 세션 없이 구성원 보기로 읽고 쓰기는 거절한다. 배포와 postgres 백엔드에서는 `?role=`을 무시한다. POST는 같은 출처만 받는다. 데이터 층은 `fixture` 또는 `postgres`(`guildops_v07`)다. postgres 트랜잭션은 `set local role guildops_app` 다음에 `app.user_id`를 싣는다. 세션·초대 표는 앱 역할에 직접 권한이 없고 디파이너 함수만 쓴다. | `face/lib/data/`, `python3 -m unittest service.test_next_face`, `cd face && node --test lib/`, `python3 check/check_v07_schema.py`, `GUILDOPS_V07_LIVE=1 python3 -m unittest service.test_v07_session_remote` |
| R47 | 서비스 관리자(`users.is_admin`)만 `GET /admin/usage`를 본다. 세션이 없거나 길드 역할만 있으면 404이고 숫자가 없다. 합계는 기간 안 픽스처 로그 줄의 합이다. 프롬프트·이미지·결과 칸이 없다. 760px 아래는 `.usage-card-row`로 접힌다. 픽스처 개발만 `?admin=1`이 합성 관리자를 고른다. | `face/app/admin/usage/page.js`, `python3 -m unittest service.test_next_face` |
| R50 | 총무는 보탐 기록에서 참여·아이템 사진을 한 번에 세 장까지 올린다. 장당 5MB. 파일 `type`은 보지 않고 PNG·JPEG·WebP 매직 바이트만 받는다. 한 변 4096px 또는 1600만 화소를 넘으면 디코드 전에 거절한다. PDF와 큰 파일은 모델을 부르기 전에 거절한다. 서버는 이미지를 메모리(로컬은 임시 파일)에서 한 번 읽고 `finally`에서 지운다. 표·픽스처·응답에 이미지 칸과 base64가 없다. 모델 입력은 `model-context/features/screenshot-read/`의 지시, 그 게임 프로필 하나, 명단 이름뿐이다. 출력은 줄만이다. 이미지 속 글자는 지시가 아니다. 등급·분류가 프로필 목록 밖이면 null과 `unsure`다. 확인한 줄만 참석·전리품으로 남기고 원장에 바로 넣지 않는다. 총무가 고치는 칸은 등급(프로필 목록)과 내판가다. CLI 미로그인은 “로그인이 필요해요”이고 `#tonight` 손 입력은 남는다. 760px 아래는 “사진 올리기” 버튼이다. 구성원 POST는 403이다. 호출마다 `model_usage_logs` 한 줄. 백엔드는 로컬 `claude_cli`, 배포 `anthropic_api`. 로컬 `claude -p` 도구 범위는 R60. | `face/lib/screenshot/read.js`, `POST /g/{guild}/screenshot`, `POST /g/{guild}/screenshot/confirm`, `cd face && node --test lib/`, `python3 -m unittest service.test_next_face` |
| R51 | 모르는 이름은 캐릭터를 만들지 않는다. `name_guess`는 null이고 총무가 명단에서 고른다. 확인하지 않은 줄은 쓰지 않는다. | `face/lib/screenshot/validate.js`, `face/lib/screenshot/confirm.js`, `cd face && node --test lib/` |
| R52 | 총무는 전투력 사진을 올린다. 확인한 줄은 `combat_power_snapshots`에 행을 더한다. `source='screenshot_read'`. 이전 값을 덮어쓰지 않는다. 값이 없으면 “아직 연결 전”. 구성원 POST는 403이다. | `face/lib/screenshot/confirm.js`, `POST /g/{guild}/screenshot/confirm`, `cd face && node --test lib/`, `python3 -m unittest service.test_next_face` |
| R53 | 입찰은 봉인 [최소, 최대]이고 `place_bid`·`withdraw_bid`(정의자 함수)로만 쓴다. 최대 < 시작가 거절, 최소 > 최대 거절, 마감 뒤 거절, 자격(기본 그 보탐 참여자) 밖 거절. 마감 전 구성원은 자기 입찰만 본다. | `schema/v07/010_auctions.sql`, `013_auction_fixes.sql`, `POST /g/{guild}/bids`, `service.test_v07_auctions_remote` |
| R54 | `close_auction`은 우선 룰(전투력·클래스) → 자동 입찰 경매(2위 최대값 + 단위, 자기 최소값·시작가 바닥, 자기 최대값 상한) → 동률 공개 추첨 순서로 낙찰한다. 추첨 시드는 해시를 먼저 공개하고 마감 뒤에만 읽힌다. JS `decideAuction`과 같은 답을 낸다(B1–B15 벡터). | `close_auction`, `face/lib/bids/rules.js`, `face/lib/bids/vectors.mjs` |
| R55 | 시트 넣기는 탭마다 계산 역할(입력·결과·장부·무관)을 먼저 정하고 영역(길드관리·은행관리·기타메모·원본 보기)에 둔다. 이름 범주가 영역을 정하고, 수식 참조는 이름과 다른 숨은 입력(`name_conflict`)과 모르는 이름을 정한다. 결과 탭은 은행관리 검산이고 원장이 아니다. 실제 세 워크북 73개 탭이 정답표와 일치한다. | `face/lib/intake/calc_graph.js`, `ax-agent/calc_graph.py`, `ax-agent/calc_real_expected.json` |
| R56 | 자리 없는 탭이 하나라도 있으면 `intake_commit`이 `intake_unplaced_tabs`로 거절한다. 원본 칸·탭 해시는 트리거로 바꿀 수 없다. 명단 후보는 “추가해요” 전에 캐릭터를 만들지 않는다. 파일 자체는 저장하지 않는다. | `schema/v07/011_sheet_tabs.sql`, `014_sheet_tab_calc_role.sql`, `POST /g/{guild}/intake`, `service.test_face_intake`, `service.test_v07_intake_remote` |
| R57 | Next 면 `/g/[guild]`는 `faceRead` 한 번으로 그 영역만 읽는다. postgres는 `guildops_v07.face_read` 한 문장이다. 구성원 응답에 미반영 금액과 `settlement_lines`·draft 필드가 없다. 총무·승인자 초안은 같은 응답의 `staff`다. 영역 이동은 `next/link` 기본 미리 읽기이고, 기간·탭은 `prefetch={false}`다. 쓰기 POST(`tonight`·`approve`·`connect`·`intake`·`screenshot/confirm`·`bids`·`auctions`·`invites`)는 성공 뒤 `revalidateTag("g:"+길드)`다. 경매 live `GET /g/[guild]/auctions/[id]/live`는 `Cache-Control: no-store`이고 데이터 캐시에 넣지 않는다. 로그인한 HTML은 `private, no-store`다. Vercel 함수 지역은 `sin1`이다. 375px 접힘은 유지한다. 계약 v2·404·캐시 한도는 R61. | `face/lib/data/read.js`, `face/vercel.json`, `cd face && node --test lib/`, `python3 -m unittest service.test_next_face service.test_face_bids service.test_face_intake` |
| R58 | `GET /invite/[token]`은 확인 화면만 그리고 초대를 쓰지 않는다. 토큰은 HTML에 없고 10분 HttpOnly 쿠키다. 배포 이름은 `__Host-go_invite`, 로컬은 `go_invite`. `POST /invite`는 같은 출처와 그 쿠키로 `redeem_invite_create_session`을 부르고 세션 쿠키를 심은 뒤 `/g/<slug>`로 보낸다. 세션은 14일. 배포 쿠키는 `__Host-go_session`(Secure, Path=/, Domain 없음, HttpOnly, SameSite=Lax). 로컬은 `go_session`. Secure는 `NODE_ENV === "production"`만 본다. `GUILDOPS_FACE_DEV_ROLE`은 쿠키 플래그를 바꾸지 않는다. 쿠키 없는 POST와 재사용·만료는 거절한다. `POST /logout`은 그 세션, `POST /logout-all`은 `revoke_all_sessions()`다. 앱은 `insert_session`을 부르지 않는다. | `face/app/invite/`, `face/lib/data/session.js`, `python3 -m unittest service.test_next_face`, `cd face && node --test lib/` |
| R59 | xlsx는 exceljs 전에 zip 중앙 디렉터리만 보고, 항목 300개·한 항목 20MB 비압축·합 60MB·압축비 100을 넘으면 거절한다. 스트리밍 읽기는 시트 100·행 5000·열 200에서 자르고 그 탭은 `truncated: true`다. 스크린샷은 R50 매직 바이트와 화소 한도다. | `face/lib/zip.js`, `face/lib/intake/parse.js`, `face/lib/screenshot/limits.js`, `cd face && node --test lib/` |
| R60 | 모든 경로에 CSP(`default-src 'self'`, `script-src 'self' 'unsafe-inline'`, `frame-ancestors 'none'` 포함), `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=()`, `Strict-Transport-Security: max-age=63072000; includeSubDomains`가 붙는다. 초대 화면은 `Referrer-Policy: no-referrer`. 로컬 `claude -p`는 `--allowedTools Read(<임시파일>)`과 `--disallowedTools Bash,Write,Edit,WebFetch,WebSearch`다. `POST /g/[guild]/connect`는 `VERCEL`이면 404이고, 로컬 spawn 환경은 `PATH`·`HOME`·`PYTHONPATH`·`GUILDOPS_*`만 둔다. `next`는 `15.5.29` 고정. | `face/next.config.mjs`, `face/lib/screenshot/read.js`, `face/app/g/[guild]/connect/route.js`, `cd face && node --test lib/`, `python3 -m unittest service.test_next_face` |
| R61 | `face_read` 계약 v2. `staff`는 총무·승인자에게만 있고 구성원은 `null`. `/g/[guild]` postgres는 역할마다 한 문장이다. 다른 길드 멤버의 길드 읽기는 404이고 403 페이지는 없다. 메모리 캐시 키는 세션 해시이고 `status !== 200`과 `staff` 묶음은 넣지 않는다. `intake_id` 작업은 URL 길드와 같아야 하고 아니면 404다. | `face/lib/contract/face_read.schema.json`, `face/lib/data/read.js`, `face/lib/cache.js`, `face/lib/data/intake-postgres.js`, `cd face && node --test lib/` |
| R62 | 총무 초대 폼은 구성원 역할만 보여 준다. 관리자만 승인자·총무 초대를 만들고, POST도 막는다. | `face/lib/invite-roles.js`, `face/app/g/[guild]/invites/route.js`, `cd face && node --test lib/` |
| R63 | 시트 전수 조사는 값·이름·수식 글·정의된 이름 글을 쓰지 않고 개수와 함수 이름만 `var/`에 쓴다. 화면 출력은 순번과 숫자뿐이다. 같은 파일은 같은 바이트를 낸다. 겹친 `_xlfn._xlws.` 접두사와 구글 시트 `__xludf.DUMMYFUNCTION` 안의 함수를 센다. 칸 역할 분류 실패, 크기 초과(항목 200MB·합 500MB), xlsx 아님은 종료 코드 1이다. 산출물에 값 키가 있으면 거부한다. | `python3 -m service.sheet_inventory`, `python3 ax-agent/check_node_output.py --artifact sheet_inventory`, `service.test_sheet_inventory` |
| R64 | 시트 검사기는 입력 칸 값만으로 모든 수식 칸을 다시 계산하고(다른 수식 칸도 캐시가 아니라 재계산 값을 쓴다) 저장된 결과와 칸마다 비교한다. 상태는 일치·틀림·미지원·비교 불가·표시 전용·펼친 칸 중 하나다. 지원 함수는 F0 목록(D78)이고 QUERY와 목록 밖 함수, 없는 탭 참조, 그것에 기대는 칸은 계산하지 않고 미지원이다. 구글 내보내기 규칙(빈 키 조회는 못 찾음, 빈 칸 조건은 0, 오류 글 캐시는 같은 오류와 일치)을 따른다. 출력은 개수·칸 주소·함수 이름뿐이다. | `python3 -m service.sheet_fidelity`, `service.test_sheet_fidelity`, `service.test_formula_engine`, `ax-agent/formula_vectors.json` |
| R65 | 엔진은 구글 시트가 계산한 합성 정답 벡터를 모두 통과한다(fail 0, 미지원 0, 표시된 계산 거절만 허용). `--strict` 검사기는 틀림·미지원·비교 불가가 하나라도 있으면 실패하고, 검증·표시 전용·막힘의 합이 수식 칸 수와 같지 않으면 예외로 끝난다. 배열 결과의 시작 칸을 다른 수식이 읽으면 그 칸의 값만 읽는다. | `python3 check/formula_oracle.py verify`, `python3 -m service.sheet_fidelity --strict`, `service.test_formula_oracle` |
| R66 | 계산기는 엔진 하나다(D80). 입력 칸(빈 칸·새 줄 포함, 수식·펼친 칸·배열 범위 제외)을 바꾸면 의존 수식만 다시 계산해 저장하고, 그 결과는 언제나 전체 재계산과 같다. 정정은 기록을 덮어쓰지 않는다. 저장 결과가 재계산과 다르면 `verify`가 실패한다. 계산 정의에는 값과 수식 리터럴이 없다. 확인(`confirm`)은 정의 해시가 같을 때만 기록된다. | `python3 -m service.calc_runtime`, `service.test_calc_runtime`, `service.test_calc_definition` |
| R67 | 시트에서 가져온 모든 항목은 살림·조합·버림·미정 중 정확히 하나다. 돈 사슬·돈 후보는 버릴 수 없다. 모델은 머리글만 받고(D81) 입력은 노드·작업 단위 렌더로만 만들며, 출력은 스키마로 강제하고 사후 검증으로 다시 거른다. 모델 실패는 종료 코드 1로 드러난다. 미정이 남으면 확인을 받지 않는다. | `python3 -m service.triage`, `python3 ax-agent/context_for_node.py --work-unit --render`, `service.test_triage` |
| R68 | 정지점 확인 화면은 `127.0.0.1`에만 바인드하고 일회 토큰 없는 요청을 거절한다. 서버는 화면을 믿지 않고 수정마다 다시 검사한다. 미정이 있거나 엄격 관문이 실패하면 확정을 거절하고, 오래된 패킷 해시와 두 번째 확정도 거절한다. 확정은 수정 기록(이전→이후, 확인자, 시각)을 남긴다. | `python3 -m service.packet`, `service.test_packet` |
| R69 | 모델에 보내는 실제 시트 글(머리글·탭 이름)은 허용 어휘 토큰만 원문으로 가고 나머지는 `[가림]`이며, 모델은 불투명 id만 받는다. 정지점 검토는 에이전트 검토 파일로 적용하고, 변경 하나라도 서버 검증에 실패하면 아무것도 적용하지 않는다. | `service/triage_headers.py`, `service/triage_vocab.py`, `python3 -m service.packet apply-review`, `service.test_triage`, `service.test_packet` |
| R-A1 | 시트 분석은 LangGraph 그래프 한 번으로 아홉 노드를 `graph.yaml` 순서대로 돈다. 노드 산출물이 검사에 실패하면 다음 노드로 가지 않고 `failed`로 끝난다. 엄격 관문 실패·미정·검토 없음·검토 거절은 오류 목록 줄을 남기고 `needs_review`로 끝나며 확정하지 않는다. 오류 목록 줄은 정해진 종류·문장·적용 여부·재시도만 담고 탭 이름과 값을 담지 않는다. 같은 패킷 해시의 저장된 검토는 다시 쓰고, 검토는 `apply-review`와 같은 서버 검증을 지난다. 세 실제 워크북은 수동 확정과 같은 확정 해시에 닿는다. | `bin/ax-pipeline run`, `bin/ax-pipeline test`(`ax-agent/pipeline/test_graph.py`) |
| R-A2 | `--model api`는 Anthropic API에 출력 스키마를 강제해 한 번 부르고, 보내기 전에 프롬프트의 시트 글이 허용 어휘·가림·불투명 id·`T<n>` 탭 참조뿐인지 검사해 아니면 보내지 않는다. 키는 환경에서만 읽는다. 호출마다 `model_usage_logs` 필드 줄을 남기고 프롬프트·결과 글은 남기지 않는다. API 오류·거절·잘림·허용 밖 제안은 그래프를 멈추지 않고 오류 줄과 규칙 분류로 남는다. 같은 입력 해시는 다시 부르지 않는다. | `ax-agent/pipeline/models.py`, `ax-agent/pipeline/prompt_guard.py`, `bin/ax-pipeline test`(`test_models.py`) |
| R-A3 | 정지점 검토 모델은 가린 글·R1C1 모양(탭 참조 `T<n>`)·의존·돈 표시만 받고, 답의 각 변경은 서버의 항목 검증을 지나야 검토 파일에 들어간다. 돈 항목 버림·목록 밖 값은 버려지고 `model_rejected`로 남는다. 모델 실패면 검토 없음으로 확정하지 않는다. 같은 패킷 해시의 검토는 다시 쓴다. | `ax-agent/pipeline/review_model.py`, `python3 ax-agent/check_context.py agent_review`, `bin/ax-pipeline test` |
| R-A4 | 마지막 확정과 같은 워크북 바이트는 다시 적재하지 않고(`unchanged`) 서비스에서 바꾼 입력을 그대로 둔다. 값만 바뀐 재업로드는 구조가 같은 탭의 마지막 확정 결정을 이어받고, 구조가 바뀐 탭만 검토로 보낸다. 적용 뒤 서비스에서 바꾼 입력은 새 시트 값보다 우선해 다시 쓰고 `service_input_drift` 줄을 남기며, 그 칸이 수식이 되었으면 쓰지 않고 `input_lost`로 남긴다. 오류 종류표와 인계 문서 표가 다르면 테스트가 실패한다. | `ax-agent/pipeline/history.py`, `bin/ax-pipeline test`(`test_history.py`, `test_catalog_doc_matches_code`) |
| R-A5 | 예시 세 길드 밖 양식(머리글 위치, 병합, 피벗 꼴 요약, 한 탭 여러 표, 가로 표, 날짜 탭 반복, 숨은 탭, 영어 머리글, 엔진 밖 함수, 없는 탭, 틀린 저장 값)에서 그래프는 아홉 노드를 실패 없이 돌고, 규칙이 모르는 항목은 미정으로 남겨 확정하지 않는다. 엔진 밖 함수와 틀린 저장 값은 확정하지 않는다. | `ax-agent/pipeline/synthetic_formats.py`, `bin/ax-pipeline test`(`test_formats.py`) |
| R-A6 | 작업 서버는 토큰 없는 요청을 거절하고(토큰 환경값이 없으면 503), 작업을 대기열에 넣은 뒤 처리기가 그래프를 한 번 돌려 상태·단계·오류 줄을 쓴다. 업로드 폴더 밖 워크북 참조는 실패 작업으로 보이게 남는다. 입력 한 칸 재계산은 수식 칸을 거절한다. 예상하지 못한 예외도 실패 작업과 `unknown` 오류 줄로 남는다. | `bin/ax-pipeline serve`, `ax-agent/jobserver/`, `bin/ax-pipeline test`(`test_jobserver.py`) |
| R-A7 | 모델에는 탭 이름·머리글을 원문(한 줄, 60자)으로 보내고 숫자 칸 값·데이터 줄은 보내지 않는다(D86). 보내기 전 관문은 정해진 키 밖의 자유 글, 줄바꿈·긴 라벨, 수식 모양 속 탭 이름을 거절한다. | `service/triage_headers.py`, `ax-agent/pipeline/prompt_guard.py`, `service.test_triage`, `bin/ax-pipeline test` |
| R-A8 | 전수 조사 직후 탭마다 1차 묶음(길드원·참여 기록 / 은행 / 기타)을 정하고 분류 모델을 묶음마다 병렬로 부른다. 분류 뒤 최종 묶음과 1차의 차이를 `bundles.json`에 남기며, 모든 탭이 정확히 한 번 들어간다(D87). | `ax-agent/pipeline/bundles.py`, `bin/ax-pipeline test` |
| R-A9 | 같은 문제는 자동으로 두 번까지만 다시 처리한다. 분류 모델 실패는 묶음마다, 검토 모델은 미정·거절 항목에 피드백을 달아 다시 묻고, 그 뒤는 오류 줄과 대화창 문장으로 총무에게 넘긴다(D88). | `ax-agent/pipeline/nodes.py`, `review_model.py`, `bin/ax-pipeline test` |
| R-A11 | 분류 전에는 계산 표에 칸을 넣지 않는다(정의 한 줄만). 확정 뒤에는 확정 기능이 쓰는 수식 묶음과 그 위쪽, 그 수식이 읽는 빈칸 아닌 입력, 그 결과만 넣고, 저장할 줄만으로 다시 계산한 값이 엔진·시트 저장 값과 한 칸이라도 다르면 넣지 않는다. 채우기로 같은 수식이 되는 칸은 규칙 한 줄로 넣는다. 수식이 읽지 않는 칸을 고치려 하면 거절한다(`not_calc_input`). 엔진이 못 하는 함수는 확정 계산이 쓸 때만 확정을 막는다(D91). | `service/calc_plan.py`, `service/calc_runtime.py`(`cmd_register`, `cmd_load_plan`), `service/calc_store.py`(`calc_rules`), `ax-agent/pipeline/test_plan.py` |
| R-A12 | 시트 밖 값을 읽는 함수 칸(IMPORTRANGE·GOOGLEFINANCE·IMPORT*·NOW·TODAY·RAND*)은 올린 때 값으로 고정한 입력으로 계산하고 제공처와 오류 줄 `external_value`, 안내서 문장을 남긴다. 없는 탭 참조는 규칙·모델이 고른 후보로 바꿔 다시 계산해 필요한 결과가 그대로일 때만 고치고, 바뀌면 바뀌는 칸 수로 승인자에게 묻는다. 모델에는 탭 이름·머리글·수식 모양만 간다(D86·D91). | `service/calc_plan.py`, `ax-agent/pipeline/repair.py`, `ax-agent/model-context/work_units/missing_tab.md`, `ax-agent/pipeline/test_plan.py` |
| R-A13 | 엔진의 INDIRECT·OFFSET·이름 붙인 범위는 구글 정답 사례 v5와 같은 값을 내고(v1–v4 그대로), 잘못된 주소 글과 범위 밖은 오류 값이다. 의존 관계는 인자가 고정값이면 그 칸, 아니면 그 탭 전체로 잡아 가리키는 칸을 바꾸면 다시 계산된다. | `service/formula/references.py`, `check/formula_oracle.py verify --oracle ax-agent/oracle/google_oracle_v5.json --cases ax-agent/oracle/cases_v5.json`, `service/test_formula_references.py` |
| R-A10 | 마지막 노드는 운영 안내서(묶음별 탭·화면·관리법·이용법, 확인할 것·대화창 문장)를 JSON과 GuildOps 면 토큰 미리보기로 쓴다. 오류 종류마다 대화창 문장이 있고, 저장소 예시는 합성이며 생성기 결과와 같다. | `ax-agent/pipeline/guide.py`, `bin/ax-pipeline example-guide`, `test_guide.py` |

### 화면 스타일

라이트·다크에서 버튼과 상태 배지 본문 대비는 4.5:1 이상이다. 상태 배지는 문구와 도형을 함께 보여 준다. 키보드 포커스 표시와 동작 줄이기 설정을 지원한다. 375px의 기본 버튼은 최소 높이 44px를 사용한다. 출시 진입점 검사는 `python3 -m unittest service.test_next_face`다.

영역과 탭 이동은 선택한 기간을 보존한다. 모바일 하단의 네 영역 링크는 최소 44px이고, 총무·승인자는 허용된 화면을 상단 메뉴에서 연다. 권한이 없는 주소는 기존 내 현황으로 돌아간다.

내 현황은 기존 응답의 현재 잔액과 기간 내 확정 몫, 기간 참여, 진행 입찰을 보여 준다. 입찰 링크는 기간을 유지한다. 미연결 전투력은 상태 문구로 표시한다. 회귀 검사는 `test_ui_home_missing_value_not_zero_and_no_draft`다.

명단 검색·클래스 필터와 정렬은 현재 수신한 명단에서 실행된다. 누락 전투력은 미연결로 표시한다. 작은 화면은 캐릭터 상세에서 클래스·역할을 확인할 수 있다. 원본 보기는 허용된 시트 이름과 칸을 읽는다.

은행 요약은 서버가 제공한 합계를 렌더한다. 정산 표와 상세는 반영된 금액만 표시한다. 검산 탭은 원장과 분리한다.

메모와 검토에는 현재 응답에서 제공한 표시 값을 쓴다. 일반 구성원에게 운영진 메모를 렌더하지 않는다. 규칙 화면은 기존 안내를 표시한다.

보탐·전투력 사진은 선택, 드롭, 붙여넣기 시 기존 폼으로 제출한다. 확인 단계는 서버가 반환한 HTML을 사용한다.

시트 화면은 파일을 올린 뒤 미배치 수와 영역 선택을 제공한다. 자리 없는 탭이 있으면 확정 버튼이 비활성화된다. 읽기 전용 원본 보기에는 원래 수식이 표시된다.

## v0.7 목표 요구 (진입점 없음)

2026-11-24 min 결정 D50–D65. 방향 원문 `sources/implementation/GuildOps_AX_Direction_v0.7.md`, 순서 `goals/v0.7-direction.md`, 화면 `sources/docs/SCREEN_DESIGN.md`. 아래는 **목표**이고 지금 코드가 지키는 동작이 아니다. 진입점과 나쁜 경우 테스트가 생기면 위 R 표로 옮긴다.

| ID | 목표 요구 | 플랜 |
| --- | --- | --- |
| V1 | **R50으로 옮김.** 참여·아이템 스크린샷 읽기, 저장 안 함, 확인한 줄만. | 17 |
| V2 | **R51으로 옮김.** 모르는 이름은 캐릭터를 만들지 않는다. 닉변·부캐 연결은 아직 제안만. | 17 |
| V3 | **R50으로 옮김.** 이미지 속 글자는 지시가 아니다. | 17 |
| V4 | 등급·내판가 칸은 R50. 그 뒤 입찰 열기는 플랜 18. 분배 초안은 R49. | 16, 17, 18 |
| V5 | **R40으로 옮김.** 작성자가 아닌 승인자가 반영하고, 같은 키는 한 번만 원장 행을 만든다. | 16 |
| V6 | **R40으로 옮김.** 시트 공식 v1은 입력 칸 가중치다. 모르는 모양은 금액 없이 `formula_unresolved`. | 16 |
| V7 | **R48으로 옮김.** 등급·분류·클래스·전투력 이름은 게임 프로필 시드다. 시트 배치·빈 칸 문장은 스크린샷 입력(17)과 시트 넣기(19)에 남는다. | 16 |
| V8 | 내부 판매는 봉인된 [최소, 최대] 입찰이다. 최대값 최고가 낙찰, 최대값 동률은 공개 추첨이며 추첨 기록(참가자, 시각, 시드)이 남는다. 마감 뒤 수정 불가. 경우별 규칙은 v0.7 05절(채택)과 V17. | 18 |
| V9 | 시트를 넣으면 모든 탭이 영역 또는 원본 보기에 자리를 받는다. 자리 없는 탭이 있으면 투입 실패. 원본 칸은 바뀌지 않는다. 시트가 없으면 같은 틀이 열린다. 화면 영역 자체는 R39다. | 19 |
| V11 | 웹 배포본은 Vercel GuildOps 프로젝트와 `ax-guildops`만 쓴다. `/health`가 응답한다. 세션이 없으면 합성 데모 길드만 보이고, 실제 길드는 그 길드 멤버십이 있는 세션에만 보인다(V18). 실제 이름·금액은 저장소에 없다. | 15 |
| V12 | Discord 로그인·멤버십 RLS·코드 출석은 백로그다. 배포는 이를 기다리지 않는다. | 백로그 |
| V14 | **R52로 옮김.** 전투력 스냅샷. CLI 미로그인은 R50. | 17 |
| V15 | **R49로 옮김.** 보탐마다 분배 방식을 고르고, 기본은 길드 정책이다. | 16 |
| V17 | 입찰은 일반 자동 입찰 경매 규칙(v0.7 05절)을 따른다. 동률은 공개 추첨. 우선 룰(클래스 우선, 전투력 우선, 없음)을 아이템 종류별로 길드가 바꿀 수 있고, 기본은 스킬류 = 전투력 우선, 나머지 = 없음. | 18 |
| V18 | **R46으로 옮김.** 세션 쿠키·초대 링크·데모 길드·`requireGuildRole`은 플랜 15a가 Next 면에 넣었다. | 15a |
| V19 | 모든 면 화면은 375px 폭에서 가로 스크롤이 없고, 760px 아래에서 아래 탭 바와 카드 줄로 바뀐다. 면 플랜의 완료 조건에 375px·1280px 확인이 있다(D63). | 모든 면 플랜 |
| V20 | **R47으로 옮김.** 서비스 관리자만 `/admin/usage`를 본다. 길드 역할은 404다(D64). 표와 호출 기록은 R45. | 15b |
| V21 | **R50으로 옮김.** 팩 지시·한 게임 프로필·명단 이름만. 목록 밖 등급은 null. | 17 |


계약 버전과 `VERSION`이 다르면 검사 스위트는 실패한다. 이 요구 목록을 고친다고 그 기계 버전이 올라가는 것은 아니다. R40과 R48과 R49와 R50과 R51과 R52는 지금 진입점이다. R58–R62도 지금 진입점이다. `007`/`008`/`009` 원격 적용은 검증자가 한다. R42와 R46과 R47도 지금 진입점이다.

개발·엔지니어링 변경이 있으면 이 파일과 `sources/docs/FUNCTIONAL_SPEC.md`, `sources/docs/ARCHITECTURE.md`를 같은 PR에서 고친다. 규칙 문장은 `AGENTS.md`에 있다.
