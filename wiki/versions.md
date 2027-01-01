# 버전

기계가 읽는 원본은 루트 `VERSION` 하나다. 계약 JSON의 같은 키가 맞아야 한다. 이 페이지의 “지금” 표는 그 값을 보여 주는 창이다. 변경 서사는 `CHANGELOG.md`다.

검사기는 `VERSION`과 계약 JSON이 같은지 확인한다. 다르면 스위트는 실패한다. PR마다 `python3 check/check_pr_docs.py`로 이 표를 확인한다.

다음 버전을 올릴 때 계약 파일 이름을 유지한 채 숫자만 바꾸지 않는다. 새 버전 파일을 추가하고 이전 초안을 남긴다.

## 지금

| 키 | 값 | 파일 |
| --- | --- | --- |
| 파운데이션 | `0.4.0` | `VERSION` (2026-12-02, 매핑 계약 1.0.0 승인, D106) |
| 기준선 | GuildOps AX v0.4, 2026-11-20 | `wiki/sources/` |
| 설계 추가본 | GuildOps AX v0.5 서비스 면 | `wiki/sources/implementation/GuildOps_AX_Service_Face_and_Graph_v0.5.md` |
| 스택 추가본 | GuildOps AX v0.6 Next 면과 SQL | `wiki/sources/implementation/GuildOps_AX_Service_Face_Next_and_SQL_v0.6.md` |
| 방향 추가본 | GuildOps AX v0.7 방향(2026-11-24, D50–D60, 채택) | `wiki/sources/implementation/GuildOps_AX_Direction_v0.7.md`, `VERSION`의 `direction_addendum` |
| 계약 파일 | `ax-agent/feature-context/contracts/mapping-proposal.foundation-0.4.0.json` | `VERSION`의 `contract_file`. 이전 파일 `mapping-proposal.v0.1.unapproved.json`(0.2.8), `foundation-0.3.0.json`, `foundation-0.3.1.json`은 기록 |
| 매핑 계약 | `1.0.0` | `ax-agent/feature-context/contracts/mapping-proposal.foundation-0.4.0.json` |
| 컨텍스트 번들 | `guildops-context-v1.0.0` | 같은 계약과 `ax-agent/feature-context/MODEL_CONTEXT.md` |
| 스킬 | `source-to-schema-v1.0.0` | `ax-agent/skills/source-to-schema/SKILL.md` |
| 계약 상태 | `approved` (2026-12-02 min 승인, D106) | `VERSION`의 `contract_status` |

칸·시트 현재본(기계 버전과 별개 이름): `wiki/sources/docs/DASHBOARD_SPEC.md`, `wiki/sources/docs/SHEET_MERGE.md`. 화면 설계는 `wiki/sources/docs/SCREEN_DESIGN.md`(2026-11-24 채택). 플랜 14가 `product/face/`를 그 화면에 맞췄다. DB 설계는 `wiki/sources/docs/DB_TENANCY_v0.7.md`. 플랜 16a SQL은 `product/db/v07/`이다. 적용은 `./product/bin/guildops-v07-apply`다. 플랜 16 프로필·분배는 `007_profiles_and_splits.sql`과 `008_seed_profiles.sql`이다. 플랜 15a 세션·데이터 층은 `product/face/lib/data/`다. 플랜 15a2 앱 역할은 `product/db/v07/005_app_role.sql`이다. 플랜 15b 사용량 화면은 `/admin/usage`다. 플랜 17 스크린샷 읽기는 `product/face/lib/screenshot/`과 `009_screenshot_writes.sql`이다. 플랜 20b는 `faceRead` 한 번 읽기와 `sin1` 캐시다. 플랜 21b는 면 경화(초대 확인, `__Host-` 쿠키, zip·이미지 상한, CSP, `face_read` v2). 열린 목표는 `goals/v0.7-direction.md`. 플랜 23(웹 업로드 대기열)의 SQL은 `product/db/v07/038_upload_queue.sql`이고 기계 버전은 바꾸지 않았다(`0.3.1` 그대로). G2(한 번 누르면 한 번)의 SQL `045_write_once.sql`도 기계 버전을 바꾸지 않았다. H2(화면 다듬기 11건)는 면만 바꿨고 기계 버전과 SQL을 바꾸지 않았다. 파운데이션은 `0.3.0`이다. D13·D47·D46은 철회. 지금 동작 문서: `wiki/sources/docs/FUNCTIONAL_SPEC.md`, `wiki/sources/docs/REQUIREMENTS.md`, `wiki/sources/docs/ARCHITECTURE.md`. v0.4·v0.5·v0.6 본문은 그대로다.
칸·시트 현재본(기계 버전과 별개 이름): `wiki/sources/docs/DASHBOARD_SPEC.md`, `wiki/sources/docs/SHEET_MERGE.md`. 화면 설계는 `wiki/sources/docs/SCREEN_DESIGN.md`(2026-11-24 채택). 플랜 14가 `product/face/`를 그 화면에 맞췄다. DB 설계는 `wiki/sources/docs/DB_TENANCY_v0.7.md`. 플랜 16a SQL은 `product/db/v07/`이다. 적용은 `./product/bin/guildops-v07-apply`다. 플랜 16 프로필·분배는 `007_profiles_and_splits.sql`과 `008_seed_profiles.sql`이다. 플랜 15a 세션·데이터 층은 `product/face/lib/data/`다. 플랜 15a2 앱 역할은 `product/db/v07/005_app_role.sql`이다. 플랜 15b 사용량 화면은 `/admin/usage`다. 플랜 17 스크린샷 읽기는 `product/face/lib/screenshot/`과 `009_screenshot_writes.sql`이다. 플랜 20b는 `faceRead` 한 번 읽기와 `sin1` 캐시다. 플랜 21b는 면 경화(초대 확인, `__Host-` 쿠키, zip·이미지 상한, CSP, `face_read` v2). 열린 목표는 `goals/v0.7-direction.md`. 플랜 23(웹 업로드 대기열)의 SQL은 `product/db/v07/038_upload_queue.sql`이고 기계 버전은 바꾸지 않았다(`0.3.1` 그대로). G2(한 번 누르면 한 번)의 SQL `045_write_once.sql`도 기계 버전을 바꾸지 않았다. H1(전투력은 시트에서)의 SQL `046_sheet_combat_power.sql`과 새 모델 작업 단위 `power_column`도 기계 버전을 바꾸지 않았다(계약 값 그대로). 파운데이션은 `0.3.0`이다. D13·D47·D46은 철회. 지금 동작 문서: `wiki/sources/docs/FUNCTIONAL_SPEC.md`, `wiki/sources/docs/REQUIREMENTS.md`, `wiki/sources/docs/ARCHITECTURE.md`. v0.4·v0.5·v0.6 본문은 그대로다.

## 이력

2026-12-14 총무 겸 승인자 플랜 25(문서만): 기계 버전·매핑 계약·SQL은 그대로다(`0.4.0`, `1.0.0`).
2026-12-03 오후 운영 배포(SQL 069 원격 적용, Modal·Vercel 운영·미리보기): 기계 버전·매핑 계약·SQL 번호 외 변화 없음(`0.4.0`, `1.0.0`).
2026-12-03 시트 링크 같은 내용 다시 가져오기(ui-22, 작업 서버만): 기계 버전·매핑 계약·SQL은 그대로다(`0.4.0`, `1.0.0`).
2026-12-03 승인 카드 만든 사람 이름(ui-21, SQL 069 `pending_runs.author_name`): 기계 버전·매핑 계약은 그대로다(`0.4.0`, `1.0.0`). `face_read` 계약 v2 `pending_runs`에 선택 칸 `author_name`만 더함. 069는 원격 미적용.
2026-12-03 은행 화면 남은 것(ui-20, 면만): 기계 버전·매핑 계약·`face_read` 계약 v2·SQL은 그대로다(`0.4.0`, `1.0.0`).
2026-12-03 UI 정비 2차 S-F(D110 할 일·보상 등록·입찰, 면만): 기계 버전·매핑 계약·SQL은 그대로다(`0.4.0`, `1.0.0`).
2026-12-03 은행관리 두 탭(UI 정비 P1-3, 면만): 기계 버전·매핑 계약·`face_read` 계약 v2·SQL은 그대로다(`0.4.0`, `1.0.0`).
2026-12-03 분배 방식 화면·원본 장비 점수 칸(ui-16, 면만): 기계 버전·매핑 계약·SQL은 그대로다(`0.4.0`, `1.0.0`).
2026-12-03 샘플 길드 배너·시드 승인 대기 초안(UI 정비 P1-7, 면과 시드만): 기계 버전·매핑 계약·SQL은 그대로다(`0.4.0`, `1.0.0`).
2026-12-03 면 서버 시험 맞춤(ui-19, 시험·CI만): 기계 버전·매핑 계약·SQL은 그대로다(`0.4.0`, `1.0.0`).
2026-12-03 시트 넣기 화면(ui-17, 면만): 기계 버전·매핑 계약·SQL은 그대로다(`0.4.0`, `1.0.0`).
2026-12-03 내 현황 데스크톱 격자(ui-13, 면만): 기계 버전·매핑 계약·SQL은 그대로다(`0.4.0`, `1.0.0`).
2026-12-03 UI 정비 1차 S-E(D110 메뉴·초대, 면만): 기계 버전·매핑 계약·SQL은 그대로다(`0.4.0`, `1.0.0`).
2026-12-03 경매 카드 정비(UI 정비 P0-5, 면만): 기계 버전·매핑 계약·SQL은 그대로다(`0.4.0`, `1.0.0`).
2026-12-03 내 현황 재배치(P0-4, 면만): 기계 버전·매핑 계약·SQL은 그대로다(`0.4.0`, `1.0.0`).
2026-12-03 원본 보기 격자·길드 화면 정리(UI 개선 P0-2·P0-3 길드·P2-1–3, 면만): 기계 버전·매핑 계약·`face_read` 계약 v2·SQL은 그대로다.
2026-12-03 테마는 시스템 설정·§4 토큰(D110, 면만): 기계 버전·매핑 계약·SQL은 그대로다(`0.4.0`, `1.0.0`). 글꼴 Pretendard Variable 1.3.9(OFL)를 면에 넣었다.
2026-12-03 UI/UX 최종 정비 개선안(문서·정적 프로토타입만, `goals/ui-ux-redesign-2026-12-03.md`): 기계 버전·매핑 계약·SQL은 그대로다(`0.4.0`, `1.0.0`).
2026-12-03 시트 넣기를 구글 시트 링크로(D108, SQL 068 `ingest_sheet_links`·일꾼 함수 넷·앱 읽기 하나, 작업 서버 `POST /intake/sheet-link`): 기계 버전·매핑 계약은 그대로다(`0.4.0`, `1.0.0`). 068은 원격 미적용.
2026-12-23 테스트 · 시연 영상 7편(`examples/demo-videos/`, 문서만): 기계 버전·매핑 계약·SQL은 그대로다.

2026-12-19 역할별 AI 대화(플랜 24): 기계 버전·매핑 계약·SQL은 그대로다. 새 기능 팩 `role-assistant`(`role-assistant-norms-v1`). 시트 대화 팩 `operator-chat-norms-v3`은 그대로다.

2026-12-03 AI 대화 진입 하나(D109, 면만): 기계 버전·매핑 계약·규범 팩(`operator-chat-norms-v3`)은 그대로다. 구성원 질문은 모델을 부르지 않아 새 팩이 없다.
2026-12-02 공개 샘플 길드(D107, SQL 067 `is_showcase`·`showcase_users`·`showcase_usage`·세션 provider `showcase`, 작업 서버 `POST /showcase/reset`): 기계 버전·매핑 계약은 그대로다(`0.4.0`, `1.0.0`). 067은 원격 미적용.
2026-12-02 매핑 계약 승인(D106): 파운데이션 `0.3.1` → `0.4.0`, 매핑 계약 `0.1.0-unapproved` → `1.0.0`(`approved`), 컨텍스트 번들 `guildops-context-v1.0.0`, 스킬 `source-to-schema-v1.0.0`. 새 계약 파일 `mapping-proposal.foundation-0.4.0.json`, 이전 세 파일은 그대로 둔다. 같은 PR의 입찰 자격 문장은 면만 바꿨다(SQL 없음).
2026-12-02 수식 의존 그래프의 범위 노드와 글자 칸 한도(SQL 066 `labels_capped`): 기계 버전·매핑 계약·엔진 버전(`ENGINE_VERSION` 1)·계산 정의 형식은 그대로다(정의 해시 같음).
2026-12-02 배포 면 스크린샷 읽기(작업 서버 `POST /screenshot/read`, SQL 065): 기계 버전·매핑 계약은 그대로다. screenshot-read 팩(D65)은 바뀌지 않았고 작업 서버가 같은 파일을 읽는다(사용 기록 `context_hash`는 README·스키마·게임 프로필의 sha256).
2026-12-02 min의 답 D100–D105(SQL 063 시트 넣기는 총무만, 면의 시트 공식 초안은 재화 1 단위 버림 + 길드 잔여): 기계 버전·매핑 계약은 그대로다. 063은 원격 미적용.
2026-12-02 SQL 062(경매 낙찰가는 모두 길드 은행에서, D99): 기계 버전·계약은 그대로다.
2026-12-02 작업이 도는 동안의 기록 쓰기·같은 파일 다시 올리기: 기계 버전·매핑 계약은 그대로다. SQL `064_job_write_guard_binding_retry.sql`(원격 미적용).

2026-12-02 샘플 길드 시드 `--yes`: 기계 버전·계약은 그대로다.

2026-12-02 마무리 회차(문서만): 기계 버전 0.4.0·계약 1.0.0은 #113 그대로다. 원격 `guildops_v07` 001–066.

2026-12-02 실제 시트 미리보기 풀플로우(문서만): 기계 버전·계약은 그대로다. 원격 `guildops_v07` 001–061.

2026-12-02 총무 AI 답 검사(길 안내 답 통과): 기계 버전·매핑 계약·SQL은 그대로다. 대화창 모델 팩은 `operator-chat-norms-v2` → `operator-chat-norms-v3`(`safe_sentence`에 몫·명단 화면). 면의 `boundary.json` 사본도 같다.
2026-12-02 SQL 061(구성원의 기여·입출금·지원은 자기 줄만, D96 보완): 기계 버전·계약은 그대로다.

2026-12-02 Modal 작업 함수(`run_job`, 정체 창 70분, implement 그래프 한 번): 기계 버전·매핑 계약·SQL은 그대로다. 작업 로그에 키 `dispatched`·`jobs`가 늘었다. 배포 설정(`deploy_config`)에 `job`·`cpu`·`memory`·`stale_minutes`가 늘었다.
2026-12-02 배포 면 보상 등록 500(면만, 스크린샷 팩을 번들에): 기계 버전·계약은 그대로다.

2026-12-02 SQL 060(다음 업로드의 화면 저장, 실패 코드 전체): 기계 버전·계약은 그대로다.

2026-12-02 SQL 059(초대로 구성원↔캐릭터 연결, D98): 기계 버전·계약은 그대로다.

2026-12-02 배포 경로 시험 마무리(문서만): 기계 버전·계약은 그대로다.

2026-12-01 SQL 058(구성원 읽기의 나란히 놓인 묶음과 근거, D96 보완): 기계 버전·계약은 그대로다.
2026-12-01 호스팅 재시험 작은 문제 셋(면만, 새 SQL 없음): 기계 버전·계약은 그대로다.

2026-12-01 SQL 056(`binding_labels`, 구성원 자기 줄)·057(시트 분석 모델 호출 기록): 기계 버전·계약은 그대로다.
2026-12-01 배포 면 총무 AI 대화 저장소(작업 서버 `/chat/conversations`, 면 `remote-store.js`, 사용량 입력 토큰에 캐시 포함): 기계 버전·매핑 계약·SQL은 그대로다. 규범 팩도 그대로(`operator-chat-norms-v2`).
2026-12-01 접수 작업 패널 자동 갱신(면만, 새 SQL 없음): 기계 버전·계약은 그대로다.

2026-12-01 Vercel 함수 파일 추적(면 배포만): 기계 버전·계약은 그대로다.

2026-12-01 Modal 이미지 파일 목록(작업 서버 배포만): 기계 버전·계약은 그대로다.

2026-12-01 QA 스킬 apply-sql.sh 실패 판정(도구만): 기계 버전·계약은 그대로다.

2026-12-01 속도(큰 워크북 분석·시트 넣기): 기계 버전·매핑 계약은 그대로다. 결과(인벤토리·충실도 보고서·계산 정의 해시)는 바뀌지 않는다. 면 조각 경로에 `step=whole`이 늘었고, 새 SQL은 없다.
2026-12-01 GuildOps 전용 Supabase CLI 토큰(도구만): 기계 버전·계약은 그대로다.

2026-12-01 바뀐 화면 걷기 8건(SQL 055 `combat_power_roster`의 `unmatched`가 제외한 이름을 뺌): 기계 버전·매핑 계약은 그대로다. 대화창 모델 팩은 `operator-chat-norms-v1` → `operator-chat-norms-v2`(규범 두 줄: 누가 하는지 D95, 화면 지도). 면의 `boundary.json` 사본도 같다.

2026-12-01 작업 서버 DB 다시 시도: 기계 버전·매핑 계약·SQL은 그대로다. 작업 로그에 키 `cause`(값 없는 오류 첫 줄)가 늘었고, DB 오류로 실패한 작업의 이슈 코드가 `DbError` 대신 `db_connect`·`db_lost`·`db_sql:<코드>`다.
2026-12-01 053(제외한 시트 이름은 다음 업로드에서도 빠짐, D97): 기계 버전·매핑 계약은 그대로다. `ingest_job_store_binding` 응답·작업 요약 `binding_store`에 `skipped_excluded`가 늘었다.
2026-12-01 052(시트 넣기 조각 업로드): 기계 버전·매핑 계약은 그대로다. 면 경로 `/g/[guild]/intake/upload`와 SQL 함수 다섯 개가 늘었고, 작업 서버의 파일 읽기 계약(`ingest_job_file`)은 그대로다.

2026-12-01 실제 시트 시험 마무리(문서만): 기계 버전·계약은 그대로다.

2026-12-01 051(구성원은 확정 시트 표에서 자기 줄만, D96): 기계 버전·매핑 계약은 그대로다. `binding_screen_read` 응답에 `member_scope`가 늘었다.
2026-12-01 확정 업로드 뒤 화면(SQL 050: 비율 총무 적용 D95·전투력 열 상태, 대화창 `sheet_job_id`): 기계 버전·매핑 계약은 그대로다. 대화창 모델 팩(`operator-chat-norms-v1`)도 그대로다.
2026-12-01 D94 전투력 열(SQL 049 이슈 종류 `power_unresolved`, 작업 단위 `power_column`은 structure 노드로, 수식 길·규칙 2판 `power_column_rules.json` schema_version 2·명단 후보 거르기): 기계 버전·매핑 계약은 그대로다. 작업 단위 `power_column` 컨텍스트 해시가 바뀌었다(`ax-agent/jobserver/context_manifest.json`).

2026-12-01 히트2 전투력(나란히 놓인 묶음·`empty` 상태, 규칙 `power_column_rules.json` schema_version 3 `empty_below_share`, SQL 054 `ingest_job_store_power`의 `columns`): 기계 버전·매핑 계약은 그대로다. 작업 단위 `power_column` 컨텍스트 해시가 바뀌었다(입력 `columns` 설명, `ax-agent/jobserver/context_manifest.json`).
2026-12-01 비율 승인 대기 시간·접수 실패 로그(면만): 기계 버전·계약은 그대로다.
2026-12-01 새 길드 총무 진입(`guildGate`)·대기열 zip 한도(`QUEUE_ZIP_LIMITS`)·실제 시트 시험 작은 면 4건(초대·승인자 시트 넣기·접수 작업 줄·도는 작업 표시), 면만: 기계 버전·계약은 그대로다.
2026-12-01 048(확정된 업로드 → 화면·명단 후보, D93): 기계 버전·매핑 계약은 그대로다. `face_read` 계약의 후보 출처에 `sheet`가 늘었다. 작업 로그에 `binding_stored` 줄이 늘었다.

2026-12-01 새 길드 총무 진입(`guildGate`)·대기열 zip 한도(`QUEUE_ZIP_LIMITS`), 면만: 기계 버전·계약은 그대로다.

2026-12-01 047(`guild_uuid` 수정): 기계 버전·계약은 그대로다.

2026-11-25 화면 업데이트의 계획과 기준선은 `goals/ui-redesign-master.md`에 있다. UI 토큰 값은 `wiki/sources/references/ui-redesign/token-map.md`에 있고, 위치·기간, 모바일 탐색과 홈 카드 구성은 기능명세에 있다. 기계 버전은 이 페이지의 표에서 확인한다.

세션마다 줄을 이 표에 더하지 않는다. 파운데이션을 올리거나 계약을 바꿀 때의 서사는 `CHANGELOG.md`다. 01–09와 DualConn 기록도 그 파일에 있다.

3차 갈래 B1–B2(2026-11-27, `023`–`025`)와 생성 문서·CI, 폴더 이동(`check/relayout.py`)은 기계 버전을 올리지 않았다.

F4e(2026-11-27)는 기계 버전을 올리지 않았다. 추적 파일의 작업시트 탭 이름에서 개인 이름 접두를 뺀 기록이다.

UI-06 은행의 숫자와 상세는 기능명세에 기록했다.

UI-07 메모·입장 표시는 기능명세에 기록했다.

UI-08 보탐과 전투력 화면 배치는 기능명세에 기록했다.

UI-09 시트 화면의 진행 단계는 기능명세에 기록했다.

2026-11-27 갈래 A1: 그래프 의존성 `langgraph==1.2.24`, `anthropic==2.14.0`을 `requirements-agent.txt`에 고정했다(G28). 기계 버전은 그대로다.
2026-11-27 갈래 A6: 작업 서버 의존성 `fastapi==0.165.0`, `uvicorn==0.54.0`을 같은 파일에 고정했다. 기계 버전은 그대로다.
2026-11-27 갈래 A12–A15(D91): 계산 표에 `calc_rules`(묶음당 규칙 한 줄)를 더했고, 산출물 `service_plan` 판 1, 작업 단위 `missing_tab`, 엔진 정답 사례 v5(`examples/ax-agent/oracle/cases_v5.json`)를 추가했다. 계약 JSON과 기계 버전은 그대로다. 같은 날 2차: 임시 사진·포스트그레스 B3/B5·B1b 핵심(R81–R86). 기계 버전은 그대로다. 같은 날 분배 비율(R87–R90, A 계약 v0.1 제안 형태, 계약 파일 그대로).
2026-11-28 갈래 A18: 서버에 올릴 모델 컨텍스트 목록 `ax-agent/jobserver/context_manifest.json`을 추가했다(노드 팩 세 개의 파일·해시). 팩 글이 바뀌면 `ax-agent/context_manifest.py --write`로 다시 만든다. 계약 JSON과 기계 버전은 그대로다.
2026-11-28 갈래 A19: 오류 종류표에 `classification_failed`를 더했고(20종), 작업 서버 표에 `fresh_classify`·`rerun_of`를 더했다. 서비스 계획 `keep`에 `false_flags_dropped`가 생겼다. 노드 팩 글은 그대로라 `context_manifest.json`·모델 캐시 열쇠는 바뀌지 않았다. 계약 JSON과 기계 버전은 그대로다.
2026-11-28 갈래 B QA 후속: POST 리다이렉트를 같은 출처 경로로 바꿨다(`redirectFace`, `invite-flow`). 계약 JSON과 기계 버전은 그대로다. 같은 날 min 결정 반영: 거절 모달, 정정 사유 선택 입력, 스크린샷 명단 정확 일치 연결(R70·R71). 같은 날 갈래 B 계약(026·027)과 B3·B4·B5 LIVE(R77–R80). 계약 JSON과 기계 버전은 그대로다.
2026-11-28 갈래 A20: 분류 노드 팩 `feature_split.md`가 바뀌었다("자리의 뜻"·"결정 신호"). 렌더된 컨텍스트 해시가 바뀌어 분류 모델 캐시는 새로 쌓이고 `ax-agent/jobserver/context_manifest.json`을 다시 만들었다. 계약 JSON과 기계 버전은 그대로다.
2026-11-30 시험 캡처 정리: 기계 버전·계약은 그대로다.

2026-11-30 QA 스킬과 감독 세션 마무리: 기계 버전·계약은 그대로다.

2026-11-30 작은 화면 6건: 면·fixture·시험만 바뀌었다. SQL·계약·기계 버전은 그대로다.

2026-11-30 최종 점검 마무리(세션 노트·다음 손): 기계 버전·계약은 그대로다.

2026-11-30 원격 SQL 042–045 적용·재배포·5차 시험 기록: 기계 버전·계약은 그대로다.

2026-11-30 F1 경매 열기 폼: 화면·Postgres 경매 열기·시험만 바뀌었다. SQL·계약·기계 버전은 그대로다.
2026-11-30 작은 화면 마무리: 화면·fixture·시험만 바뀌었다. SQL·계약·기계 버전은 그대로다.
2026-11-30 작업 서버 로그 후속: 작업 줄 `summary`에 `ran_on`, 환경 `GUILDOPS_JOB_RUNNER`(Modal 이미지 `modal`). SQL·계약·기계 버전은 그대로다.
2026-11-30 G4 작업은 보낸 서버에서만: SQL `044_job_runner.sql`(`ingest_jobs.runner`, 새 서명 네 개, 옛 서명은 이름 없는 작업만). 면 환경 `GUILDOPS_JOB_RUNNER`. 계약 JSON과 기계 버전은 그대로다.
2026-11-30 접수 작업 패널 F4: 실행 요약에 `guide`·`decisions`, `node_log` 줄에 `model_calls`가 생겼고 작업 줄 `summary`가 그 둘을 싣는다(새 SQL 없음). 인벤토리 스키마는 `unread` 설명만 더했다(값·필드 그대로). 노드 팩·계약 JSON·기계 버전은 그대로다.
2026-11-28 갈래 A22: 분류 노드 팩 `feature_split.md`가 서비스 쓰임 기준으로 바뀌었다(렌더 해시·`context_manifest.json`·분류 캐시 열쇠 변경). 새 문서 계약 `distribution-policy.v0.1.unapproved.json`을 추가했고 `VERSION`의 `contract_file`(매핑 제안 계약)과 기계 버전은 그대로다. 오류 종류표 22종.
2026-11-28 갈래 A23: 분류 노드 팩 `feature_split.md`에 한 문장을 더했다(렌더 해시·`context_manifest.json`·분류 캐시 열쇠 변경). SQL `030_ingest_files_and_worker.sql`을 추가했고(적용 목록·스키마 검사 등록) 분배 정책 계약에 `group`·lift 규칙을 더했다. 오류 종류표 23종. `VERSION`과 매핑 계약은 그대로다.

갈래 A 녹화·시트 기준 비교(2026-11-28)는 기계 버전을 올리지 않았다.

2026-11-29 갈래 A 판매 합계 되짚기: 새 문서 계약 `distribution-policy.v0.2.unapproved.json`을 추가했다(v0.1은 그대로, 비율 그룹 `cut`과 `derived_by`). `VERSION`·매핑 계약·기계 버전은 그대로다.

2026-11-29 갈래 A 증거 패턴: 새 문서 계약 `distribution-policy.v0.3.unapproved.json`(v0.1·v0.2는 그대로)과 패턴 데이터 `rate-evidence.v1.unapproved.json`을 추가했다. 새 모델 작업 단위 `rate_hypothesis`(노드 implement, 기본 꺼짐)가 컨텍스트 목록(`ax-agent/jobserver/context_manifest.json`)에 더해졌다. `VERSION`·매핑 계약·기계 버전은 그대로다.
2026-11-29 갈래 B 판매 합계 화면: 화면 연결만 바뀌었다. `VERSION`·계약 JSON·모델 컨텍스트는 그대로다.
2026-11-29 갈래 B 2차: SQL 037(`distribution_policy_read`에 `created_by`)을 더했다. `VERSION`·계약 JSON·모델 컨텍스트는 그대로다.

2026-11-29 갈래 B 4차: 화면 문장과 기록 엔진 drift 막기만 바뀌었다. SQL 038은 없다. `VERSION`·계약 JSON·모델 컨텍스트는 그대로다.

2026-11-30 초대 참가 수정(같은 출처 검사, Postgres 초대 교환): 기계 버전·계약·SQL은 그대로다.

2026-11-30 `guildops-remote-run` 빌드 뒤 start: 기계 버전·계약·SQL은 그대로다.

2026-11-30 작업 서버 첫 Modal 배포(전역 함수 이름, 컨테이너 안 저장소 위치 수정): 기계 버전·계약·SQL은 그대로다.

2026-11-30 API 키 없이 두 경로(`guildops-modal deploy --no-model`, `guildops-wire-worker --skip-model-key`, `--local-env`, `guildops-remote-run`): 기계 버전·계약·SQL은 그대로다. 배포 때 모델 값 `GUILDOPS_MODAL_PIPELINE_MODEL`(`api`·`none`)만 더해졌다.

2026-11-30 작업 서버 비밀 연결(`product/bin/guildops-wire-worker`): 기계 버전·계약은 그대로다. SQL 파일은 더하지 않았다(로그인 역할은 스크립트가 만든다).

2026-11-30 문서 점검(다음 손·상태 다시 쓰기, 끝난 플랜 보관, CI 브랜치 목록): 기계 버전·계약은 그대로다.

2026-11-30 정리(PR 병합·브랜치 정리·세션 노트): 기계 버전·계약은 그대로다.

2026-11-29 작업 서버 Modal 준비: 기계 버전·계약은 그대로다. 원격 `ax-guildops`의 `guildops_v07`은 `037`까지 적용됐다(표 54개·함수 87개).

갈래 C1–C3 총무 대화창(엔진·라우트·화면)은 기계 버전을 바꾸지 않았다(`0.3.1` 그대로).

2026-11-30 총무 대화창 떠 있는 창: 화면만 바뀌었다. `VERSION`·계약 JSON·모델 컨텍스트는 그대로다.

2026-11-30 플랜 22 대화창 → 작업 서버(D92): 기계 버전·매핑 계약은 그대로다. 새 기능 팩 `ax-agent/feature-context/features/operator-chat/`은 자기 버전 `operator-chat-norms-v1`(`boundary.json`)과 해시를 갖는다(D65 방식, `VERSION`과 별개). SQL `039_operator_chat.sql`을 더했다(원격 미적용).

2026-11-30 G1 경매 마감 이유: SQL `042_auction_close_reasons.sql`을 더했다(원격 미적용). `auction_results.decided_by`에 `no_payable`, 새 표 `auction_exclusions`. 기계 버전·매핑 계약·`face_read` 계약은 그대로다.

2026-11-30 F3 분배 비율 초안: SQL `041_ratio_draft_any_guild.sql`을 더했다(원격 미적용). 분배 정책 계약(v0.1–v0.3)의 `origin: template` 모양을 그대로 쓰므로 계약 파일·`VERSION`·매핑 계약은 그대로다.

2026-11-30 G3 승인된 비율 → 보상 초안: SQL `043_ratio_in_reward_drafts.sql`을 더했다(원격 미적용). 초안의 판 기록은 `settlement_runs.params`(이미 jsonb) 안이라 `face_read` 계약·매핑 계약·`VERSION`은 그대로다.

2026-11-30 F2 반영 대기 수정: 기계 버전·매핑 계약은 그대로다. SQL `040_reward_waits_roster.sql`을 더했다(원격 미적용). `face_read` 계약은 그대로다.

2026-11-30 H3 "처리 중…" 결과까지·접수 작업 목록·노드 초: 기계 버전·매핑 계약·`face_read` 계약은 그대로다. 새 SQL 없음(047은 쓰지 않았다). 작업 로그 줄에 `store_seconds`·`skipped` 키가 늘었다.
